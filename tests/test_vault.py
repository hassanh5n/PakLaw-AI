"""No network, real PDFs and indexes, deterministic stand-in for embedding inference."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import chdir
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import fitz
import numpy as np

from core import ingest_private as vault, retriever


def pdf(name, text):
    with fitz.open() as doc:
        page = doc.new_page()
        if text:
            page.insert_text((40, 50), text)
        doc.save(name)


class Vault(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(chdir(folder))
        self.root = str(Path("indexes").resolve())
        model = self.enterContext(patch("core.ingestion.index_builder.get_embedding_backend"))
        model.return_value.encode.side_effect = lambda texts, **kw: np.ones((len(texts), 4))
        pdf("one.pdf", "First contract provision")
        pdf("two.pdf", "Another contract provision")

    def rows(self):
        index, rows, bm25 = retriever._load_corpus_assets(self.root, "firm", "north")
        self.assertEqual(index.ntotal, len(rows))
        self.assertEqual(len(rows), bm25.corpus_size)
        return rows

    def test_warm_cache_sees_additions_and_replacement(self):
        vault.ingest_firm_pdf("one.pdf", "north")
        self.assertEqual(len(self.rows()), 1)
        vault.ingest_firm_pdf("two.pdf", "north")
        self.assertEqual(len(self.rows()), 2)
        pdf("one.pdf", "Amended contract provision")
        vault.ingest_firm_pdf("one.pdf", "north")
        vault.ingest_firm_pdf("one.pdf", "north")
        self.assertEqual(len(self.rows()), 2)
        self.assertTrue(any("Amended" in r["text"] for r in self.rows()))

    def test_failed_rebuild_preserves_published_files(self):
        vault.ingest_firm_pdf("one.pdf", "north")
        directory = Path(self.root) / "firms/north"
        before = {p: p.read_bytes() for p in directory.glob("firm_north*")}
        with patch.object(vault, "build_bm25_index", side_effect=OSError("simulated failure")):
            with self.assertRaises(OSError):
                vault.ingest_firm_pdf("two.pdf", "north")
        self.assertTrue(all(p.read_bytes() == old for p, old in before.items()))
        self.assertEqual(len(self.rows()), 1)

    def test_mixed_batch_cannot_silently_skip_bad_pdf(self):
        pdf("blank.pdf", "")
        with self.assertRaises(ValueError):
            vault.ingest_firm_pdfs_batch(["one.pdf", "blank.pdf"], "north")

    def test_same_firm_uploads_do_not_lose_a_document(self):
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda name: vault.ingest_firm_pdf(name, "north"), ["one.pdf", "two.pdf"]))
        self.assertEqual({r["source_doc"] for r in self.rows()}, {"one.pdf", "two.pdf"})

    def test_uninitialized_firm_is_searchable_and_empty(self):
        self.assertEqual(retriever.retrieve_chunks("lease", role="user", firm_id="north",
                         corpora=["firm"], expand=False, index_root=self.root), [])

    def test_publication_failure_restores_previous_pdf_and_index(self):
        import os
        from core.firm_paths import firm_directory
        self.assertTrue(hasattr(vault, "store_uploads"))
        payload = Path("one.pdf").read_bytes()
        vault.store_uploads([("one.pdf", payload)], "north", "firm", "data", self.root)
        previous = self.rows()
        replace = os.replace

        def fail_one_move(src, dst):
            if Path(dst).name.endswith("_bm25.pkl") and "stage-" in str(src):
                raise OSError("publication interrupted")
            replace(src, dst)

        with patch("os.replace", side_effect=fail_one_move), self.assertRaises(OSError):
            vault.store_uploads([("one.pdf", Path("two.pdf").read_bytes())], "north", "firm", "data", self.root)
        self.assertEqual((firm_directory("data", "north") / "one.pdf").read_bytes(), payload)
        self.assertEqual(self.rows(), previous)

    def test_private_labels_cannot_be_public(self):
        with self.assertRaises(ValueError):
            vault.ingest_firm_pdf("one.pdf", "north", access_level="public")

    def test_interrupted_publication_blocks_even_warm_cache(self):
        from core.firm_paths import VaultUnavailable
        vault.ingest_firm_pdf("one.pdf", "north")
        self.assertTrue(self.rows())
        (Path(self.root) / "firms/north/.publishing").write_text("interrupted")
        with self.assertRaises(VaultUnavailable):
            self.rows()

    def test_access_cannot_be_downgraded_by_replacement(self):
        vault.ingest_firm_pdf("one.pdf", "north", access_level="admin")
        with self.assertRaises(ValueError):
            vault.ingest_firm_pdf("one.pdf", "north", access_level="firm")
        self.assertEqual(self.rows()[0]["access_level"], "admin")

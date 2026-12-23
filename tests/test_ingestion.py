import pickle
import tempfile
from contextlib import chdir
from unittest.mock import patch
import unittest
from pathlib import Path

import fitz

from core.ingestion.cleaner import clean_text
from core.ingestion.extractor import extract_text_from_pdf
from core.ingestion.tagger import tag_chunks


class IngestionTests(unittest.TestCase):
    def test_preserve_numbers_and_institutions(self):
        self.assertEqual(clean_text("Page 9 of 14\nNational Assembly of Pakistan\n200\nsee page 42"),
                         "National Assembly of Pakistan\n200\nsee page 42")

    def test_identity_includes_content_and_tenant(self):
        def key(text, tenant):
            return tag_chunks([text], "case.pdf", tenant, "firm")[0]["chunk_id"]
        self.assertEqual(len({key("a", "one"), key("b", "one"), key("a", "two")}), 3)

    def test_pdf_pages_contents_and_short_provisions(self):
        from core.ingestion.pipeline import pdf_chunks
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "pakistan_company_act_2017.pdf"
            with fitz.open() as pdf:
                for text in ("CONTENTS\n1. Summary .... 4", "WHEREAS it is expedient\n1. Start here",
                             "", "and continue.\n2. Repealed."):
                    pdf.new_page().insert_text((50, 50), text)
                pdf.save(path)
            self.assertEqual([p for p, _ in extract_text_from_pdf(path)], [1, 2, 4])
            chunks = pdf_chunks(path)
        self.assertFalse(any("Summary" in c["text"] for c in chunks))
        first, second = [c for c in chunks if c["section_hint"]]
        self.assertEqual((first["page_start"], first["page_end"]), (2, 4))
        self.assertEqual(first["law_domain"], "corporate")
        self.assertNotIn("Repealed", first["text"])
        self.assertEqual(second["section_hint"], "Section 2")
        self.assertEqual(second["page_start"], 4)

    def test_amended_articles_and_continuations(self):
        from core.ingestion.pipeline import document_chunks
        pages = [(17, "25.\nRight to education\n2[25A. The State shall " + "provide schooling. " * 100),
                 (18, "26. Another provision.")]
        chunks = document_chunks(pages, "constitution_of_pakistan.pdf")
        self.assertGreater(len(chunks), 3)
        self.assertTrue(all(c["section_hint"] == "Article 25A" for c in chunks[:-1]))
        self.assertEqual(chunks[-1]["section_hint"], "Article 26")
        self.assertEqual(chunks[-2]["page_end"], 17)

    def test_wrapped_citation_does_not_create_a_section(self):
        from core.ingestion.pipeline import document_chunks
        chunks = document_chunks([(1, "33. Powers under Section\n32.\n34. Other powers.")],
                                 "code_of_criminal_procedure_1898.pdf")
        self.assertEqual([c["section_hint"] for c in chunks], ["Section 33", "Section 34"])
        self.assertIn("32.", chunks[0]["text"])

    def test_schedule_items_are_not_articles(self):
        from core.ingestion.pipeline import document_chunks
        pages = [(14, "1. The Republic\n11. (1) The text."),
                 (187, "1[FIRST SCHEDULE\n1. Item one.\n2. Item two.")]
        chunks = document_chunks(pages, "constitution_of_pakistan.pdf")
        self.assertEqual(chunks[0]["section_hint"], "Article 1")
        self.assertEqual(chunks[0]["page_end"], 14)
        self.assertTrue(all(c["section_hint"] == "First Schedule" for c in chunks[1:]))

    def test_acts_in_one_pdf_reset_metadata(self):
        from core.ingestion.pipeline import document_chunks
        pages = [(1, "Page 1 of 2\nTHE FIRST ACT, 1970\nCONTENTS"),
                 (2, "Page 2 of 2\nWHEREAS\n5. First rule"),
                 (3, "Page 1 of 2\nTHE SECOND ACT, 1992\nCONTENTS"),
                 (4, "Page 2 of 2\nWHEREAS\n5. Second rule")]
        pieces = document_chunks(pages, "labour_laws.pdf")
        self.assertEqual({c["law_title"] for c in pieces}, {"First Act, 1970", "Second Act, 1992"})
        self.assertEqual({c["page_start"] for c in pieces}, {2, 4})
        self.assertEqual(len(pieces), len({c["chunk_id"] for c in pieces}))

    def test_firm_entry_points_keep_scope_and_build_matching_indexes(self):
        import faiss
        import numpy as np

        from ingest_private import ingest_firm_pdf, ingest_firm_pdfs_batch

        with tempfile.TemporaryDirectory() as folder, chdir(folder), patch(
            "core.ingestion.index_builder.get_embedding_backend"
        ) as backend:
            backend.return_value.encode.side_effect = lambda texts, **kw: np.ones((len(texts), 4))
            for name in ("a.pdf", "b.pdf"):
                with fitz.open() as pdf:
                    pdf.new_page().insert_text((50, 50), "Section 4. Contents of " + name)
                    pdf.save(name)
            ingest_firm_pdf("a.pdf", "test")
            ingest_firm_pdfs_batch(["b.pdf"], "test", "admin")
            directory = Path("indexes/firms/test")
            rows = pickle.loads((directory / "firm_test_chunks.pkl").read_bytes())
            bm25 = pickle.loads((directory / "firm_test_bm25.pkl").read_bytes())
            index = faiss.read_index(str(directory / "firm_test.faiss"))
            self.assertEqual((index.ntotal, bm25.corpus_size, len(rows)), (2, 2, 2))
            self.assertEqual([r["source_doc"] for r in rows], ["a.pdf", "b.pdf"])
            self.assertEqual([r["access_level"] for r in rows], ["firm", "admin"])
            self.assertTrue(all(r["page_start"] == 1 and r["firm_id"] == "test" for r in rows))

    def test_bounded_windows(self):
        from core.ingestion.chunker import chunk_text
        chunks = chunk_text("x" * 2100)
        self.assertTrue(chunks)
        self.assertLessEqual(max(map(len, chunks)), 800)

    def test_private_upload_cannot_inherit_public_edition_by_filename(self):
        from core.ingestion.pipeline import document_chunks
        pieces = document_chunks([(1, "SECTION 8. Confidential instructions"),
                                  (2, "WHEREAS the parties agree")],
                                 "constitution_of_pakistan.pdf", "one", "firm")
        self.assertEqual(pieces[0]["firm_id"], "one")
        self.assertEqual(pieces[0]["access_level"], "firm")
        self.assertEqual(pieces[0]["page_start"], 1)
        self.assertIsNone(pieces[0]["law_title"])
        self.assertEqual(pieces[0]["section_hint"], "Section 8")

    def test_short_provisions_are_not_captions(self):
        from core.ingestion.pipeline import document_chunks
        pieces = document_chunks([(1, "12. Repealed.\n13. No person shall be detained.")],
                                 "constitution_of_pakistan.pdf")
        self.assertEqual([p["section_hint"] for p in pieces], ["Article 12", "Article 13"])

    def test_blank_and_mixed_pdfs(self):
        from core.ingestion.pipeline import pdf_chunks
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "mixed.pdf"
            with fitz.open() as pdf:
                for _ in range(15):
                    pdf.new_page()
                pdf.save(path)
                self.assertEqual(pdf_chunks(path), [])
                pdf[-1].insert_text((50, 50), "Section 7. Repealed.")
                pdf.save(Path(folder) / "text.pdf")
            self.assertEqual(pdf_chunks(Path(folder) / "text.pdf")[0]["page_start"], 15)

    def test_citations_survive_api_and_prompt_without_prefix_in_quote(self):
        from backend.models.schemas import SourceChunk
        from core.generator import build_user_prompt
        from core.ingestion.pipeline import document_chunks
        passage = document_chunks([(4, "7. Any agreement under"),
                                   (5, "Section 8 of this Act.")], "pakistan_contract_act_1872.pdf")
        self.assertEqual(len(passage), 1)
        source = SourceChunk.from_retrieved(passage[0])
        self.assertEqual(source.law_title, "Contract Act 1872")
        self.assertEqual(source.section_hint, "Section 7")
        self.assertEqual((source.page_start, source.page_end), (4, 5))
        self.assertEqual(source.text, "7. Any agreement under\nSection 8 of this Act.")
        prompt = build_user_prompt("Which section?", passage)
        self.assertIn("PDF pages 4–5", prompt)
        self.assertIn("Text: 7. Any agreement", prompt)
        self.assertEqual(SourceChunk.from_retrieved({"text": "legacy"}).text, "legacy")

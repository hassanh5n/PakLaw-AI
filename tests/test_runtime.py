"""Runtime regression tests with no model downloads or persistent accounts."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
from threading import Barrier, Lock
import time
import unittest
from unittest.mock import Mock, patch

import faiss
import numpy as np
from rank_bm25 import BM25Okapi

from core import inference, retriever
from core.compact_bm25 import CompactBM25
from core.firm_paths import firm_directory
from core.ingestion import index_builder


class RuntimeTests(unittest.TestCase):
    def test_storage_resolution_retries_transient_mismatch_but_rejects_redirect(self):
        base = Path.cwd()
        expected = base / "firms" / "north"
        other = base / "firms" / "south"
        with patch.object(Path, "resolve", side_effect=[base, other, base, expected]):
            self.assertEqual(firm_directory(base, "north"), expected)
        with patch.object(Path, "resolve", side_effect=[base, other, base, other]):
            with self.assertRaises(ValueError):
                firm_directory(base, "north")

    def test_exact_okapi_scores_and_ties(self):
        corpus = [["the", "a", "a"], ["the", "b"], ["the", "b"], ["c"] * 300]
        for params in ({}, {"b": .42, "k1": 2.2, "epsilon": .31}):
            original = BM25Okapi(corpus, **params)
            compact = CompactBM25(original)
            for query in ([], ["absent"], ["the", "a", "b", "the", "absent"], ["c", "b"]):
                expected = original.get_scores(query)
                actual = compact.get_scores(query)
                np.testing.assert_array_equal(actual, expected)
                np.testing.assert_array_equal(np.argsort(actual), np.argsort(expected))

    def test_single_model_even_on_concurrent_first_load(self):
        self.assertIs(index_builder.get_embedding_backend, retriever.get_embedding_backend)
        gate = Barrier(2)
        factory = Mock(side_effect=lambda *a, **kw: (time.sleep(.03), object())[1])
        module = Mock(SentenceTransformer=factory)
        inference._load.cache_clear()
        self.addCleanup(inference._load.cache_clear)

        def load(getter):
            gate.wait(timeout=5)
            return getter()

        with patch.dict("sys.modules", sentence_transformers=module), ThreadPoolExecutor(2) as pool:
            a, b = pool.map(load, [index_builder.get_embedding_backend, retriever.get_embedding_backend])
        self.assertIs(a, b)
        factory.assert_called_once_with(inference.EMBEDDING_MODEL_NAME, local_files_only=True)

    def test_ingestion_streams_all_vectors_in_order(self):
        size = index_builder.EMBEDDING_BATCH_SIZE
        window = index_builder.EMBEDDING_WINDOW
        rows = [{"text": str(i)} for i in range(window + size + 1)]
        model = Mock()
        model.encode.side_effect = lambda texts, **kw: [[float(t), 1] for t in texts]
        with tempfile.TemporaryDirectory() as tmp, patch.object(
                index_builder, "get_embedding_backend", return_value=model):
            index_builder.build_faiss_index(rows, tmp, "sample")
            index = faiss.read_index(str(Path(tmp) / "sample.faiss"))
            vectors = index.reconstruct_n(0, index.ntotal)
        self.assertEqual([len(c.args[0]) for c in model.encode.call_args_list],
                         [size] * (window // size + 1) + [1])
        self.assertEqual(model.encode.call_args_list[0].args[0][0], "10")
        self.assertEqual(index.metric_type, faiss.METRIC_INNER_PRODUCT)
        np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-6)
        np.testing.assert_allclose(vectors[:, 0] / vectors[:, 1], np.arange(len(rows)), rtol=1e-6)

    def test_ingestion_query_and_rerank_do_not_overlap(self):
        active = Lock()
        gate = Barrier(3)

        def compute(value):
            if not active.acquire(blocking=False):
                raise AssertionError("Simultaneous inference")
            try:
                time.sleep(.025)
                return value
            finally:
                active.release()

        model = Mock()
        model.encode.side_effect = lambda *a, **kw: compute([[1, 2]])
        model.predict.side_effect = lambda *a, **kw: compute([2])
        with tempfile.TemporaryDirectory() as tmp, patch.object(
                inference, "_load", return_value=model), ThreadPoolExecutor(3) as pool:
            jobs = [lambda: retriever._embed_query("one"),
                    lambda: retriever._rerank_candidates("two", [{"text": "test"}]),
                    lambda: index_builder.build_faiss_index([{"text": "three"}], tmp, "test")]

            def run(job):
                gate.wait(timeout=5)
                return job()

            list(pool.map(run, jobs))

    def test_cache_evicts_least_recent_firm_and_replaces_old_revision(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
                retriever, "_firm_assets", OrderedDict()) as cache, patch.object(
                retriever, "_read_assets", side_effect=lambda *a: object()) as read:
            def load(name, revision="first"):
                folder = Path(tmp) / "firms" / name
                folder.mkdir(exist_ok=True, parents=True)
                (folder / ".revision").write_text(revision, encoding="ascii")
                return retriever._load_corpus_assets(tmp, "firm", name)

            a, b = load("north"), load("south")
            self.assertIs(load("north"), a)
            load("east")
            self.assertEqual([k.name for k in cache], ["north", "east"])
            self.assertIsNot(load("north", "next"), a)
            self.assertEqual(len(cache), 2)
            self.assertIsNot(load("south"), b)
            self.assertEqual(read.call_count, 5)

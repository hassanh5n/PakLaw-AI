from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from dotenv import load_dotenv

if find_spec("streamlit"):
    import streamlit as st
    from streamlit.testing.v1 import AppTest

from core import inference
import model_backends
import retriever


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(find_spec("streamlit"), "requires the Streamlit environment")
class StartupTests(unittest.TestCase):
    def setUp(self):
        st.cache_resource.clear()
        self.addCleanup(st.cache_resource.clear)
        env = patch.dict(os.environ, PAKLAW_SEED_DEMO_USERS="false", PYTHON_DOTENV_DISABLED="1")
        env.start()
        self.addCleanup(env.stop)

    def app(self):
        return AppTest.from_file(str(ROOT / "app.py"), default_timeout=15)

    def test_page_import_does_not_load_ml_frameworks(self):
        result = subprocess.run(
            [sys.executable, "-c", "import app, sys; "
             "print(sorted({'torch', 'transformers', 'sentence_transformers'} & sys.modules.keys()))"],
            cwd=ROOT, check=True, capture_output=True, text=True,
        )
        self.assertEqual(result.stdout.strip(), "[]")

    def test_first_search_has_dotenv_configuration(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / ".env"
            config.write_text("GROQ_API_KEY=local-test-key\n", encoding="utf-8")
            os.environ.pop("GROQ_API_KEY", None)
            os.environ.pop("PYTHON_DOTENV_DISABLED")
            with patch("dotenv.load_dotenv", side_effect=lambda path: load_dotenv(config)) as load, \
                 patch.object(retriever, "get_embedding_backend"), \
                 patch.object(retriever, "get_reranker_backend"):
                session = self.app().run()
                self.assertFalse(session.exception)
                load.assert_called_once_with(ROOT / ".env")
                self.assertTrue(os.getenv("GROQ_API_KEY") == "local-test-key")

    def test_reruns_and_sessions_share_one_warmup(self):
        started = threading.Event()
        release = threading.Event()
        finished = threading.Event()

        def load_embedding():
            started.set()
            if not release.wait(15):
                raise TimeoutError("Warmup was never released")

        with patch.object(retriever, "get_embedding_backend", side_effect=load_embedding) as load, \
             patch.object(retriever, "get_reranker_backend", side_effect=finished.set):
            try:
                first = self.app().run()
                self.assertTrue(started.wait(5))
                first.run()
                second = self.app().run()
                self.assertTrue(first.button(key="public_search_button").disabled)
                self.assertTrue(second.button(key="public_search_button").disabled)
            finally:
                release.set()
                self.assertTrue(finished.wait(5))
            for session in (first, second):
                session.run()
                self.assertFalse(session.exception)
                self.assertFalse(session.button(key="public_search_button").disabled)
            self.assertEqual(load.call_count, 1)

    def test_failure_stays_visible_until_explicit_retry(self):
        failed = threading.Event()
        recovered = threading.Event()

        def load_reranker():
            if not failed.is_set():
                failed.set()
                raise RuntimeError("offline")
            recovered.set()

        with self.assertLogs(level="ERROR"), \
             patch.object(retriever, "get_embedding_backend"), \
             patch.object(retriever, "get_reranker_backend", side_effect=load_reranker):
            app = self.app().run()
            self.assertTrue(failed.wait(5))
            app.run()
            self.assertTrue(app.error)
            self.assertTrue(app.button(key="public_search_button").disabled)
            self.assertFalse(recovered.is_set())
            app.button(key="retry_models").click().run()
            self.assertTrue(recovered.wait(5))
            app.run()
            self.assertFalse(app.error)
            self.assertFalse(app.button(key="public_search_button").disabled)


class ModelSharingTests(unittest.TestCase):
    def test_ingestion_during_warmup_reuses_search_embedding(self):
        from ingestion import index_builder

        started = threading.Event()
        release = threading.Event()

        def slow_embedding(*args, **kwargs):
            started.set()
            if not release.wait(5):
                raise TimeoutError("Embedding load was never released")
            return object()

        fake = SimpleNamespace(SentenceTransformer=slow_embedding, CrossEncoder=object)
        inference._load.cache_clear()
        self.addCleanup(inference._load.cache_clear)
        with patch.dict(sys.modules, sentence_transformers=fake), ThreadPoolExecutor(2) as pool:
            search = pool.submit(retriever.get_embedding_backend)
            try:
                self.assertTrue(started.wait(5))
                started.clear()
                ingestion = pool.submit(index_builder.get_embedding_backend)
                self.assertFalse(started.wait(0.25), "A second model began loading")
            finally:
                release.set()
            self.assertIs(ingestion.result(), search.result())
            self.assertIs(model_backends.get_embedding_backend(), search.result())

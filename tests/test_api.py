"""Integration tests using the backend dependencies, a temporary DB and synthetic uploads."""
import importlib.util
import os
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

import fitz
import numpy as np
import tempfile


@skipUnless(importlib.util.find_spec("fastapi") and importlib.util.find_spec("httpx"),
            "requires backend dependencies and httpx")
class ApiTests(TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = root
        self.enterContext(patch.dict(os.environ, PAKLAW_EAGER_MODEL_LOAD="false"))
        from fastapi.testclient import TestClient
        import backend.main as main
        from backend import auth
        from backend.routers import auth as accounts, ingest, search
        from core.access_control import create_user
        self.db = str(root / "users.sqlite3")
        for mod in (main, auth, accounts):
            self.enterContext(patch.object(mod, "USERS_DB_PATH", Path(self.db)))
        for mod in (ingest, search):
            self.enterContext(patch.object(mod, "INDEX_ROOT", root / "storage", create=True))
        self.enterContext(patch.object(ingest, "DATA_ROOT", root / "documents"))
        self.enterContext(patch.object(main, "EAGER_MODEL_LOAD", False))
        self.client = self.enterContext(TestClient(main.app))
        self.password = "temporary testing pass"
        create_user("owner", self.password, "admin", "north", self.db)
        self.owner = self.login("owner")

    def login(self, name):
        response = self.client.post("/auth/login", json={"username": name, "password": self.password})
        self.assertEqual(response.status_code, 200)
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    def test_startup_does_not_create_demo_accounts(self):
        from core.access_control import list_users
        self.assertEqual([u.username for u in list_users(self.db)], ["owner"])

    def test_signup_cannot_self_assign_a_firm(self):
        response = self.client.post("/auth/signup", json={
            "username": "newcomer", "password": self.password, "firm_id": "south"})
        self.assertEqual(response.status_code, 422)

    def test_only_admin_can_invite_and_invitation_is_bound_once(self):
        invite = self.client.post("/auth/invitations", headers=self.owner, json={"username": "member"})
        self.assertEqual(invite.status_code, 200)
        form = {"username": "member", "password": self.password, "invite_code": invite.json()["invite_code"]}
        register = lambda payload: self.client.post("/auth/signup", json=payload)
        self.assertEqual(register(dict(form, username="other")).status_code, 403)
        self.assertEqual(register(dict(form, firm_id="south")).status_code, 422)
        member = register(form)
        self.assertEqual(member.status_code, 200)
        self.assertEqual(member.json()["user"]["firm_id"], "north")
        self.assertEqual(member.json()["user"]["role"], "user")
        self.assertEqual(register(form).status_code, 403)
        headers = {"Authorization": "Bearer " + member.json()["access_token"]}
        self.assertEqual(self.client.post("/auth/invitations", headers=headers,
                                          json={"username": "other"}).status_code, 403)
        self.assertEqual(self.client.post("/ingest/firm", headers=headers,
                         files={"file": ("one.pdf", b"dummy")}).status_code, 403)

    def test_logout_revokes_bearer(self):
        self.assertEqual(self.client.get("/user/me", headers=self.owner).status_code, 200)
        self.client.post("/auth/logout", headers=self.owner)
        self.assertEqual(self.client.get("/user/me", headers=self.owner).status_code, 401)

    def test_upload_scope_validation_and_preservation(self):
        with fitz.open() as doc:
            doc.new_page().insert_text((40, 50), "Synthetic contract for unit tests")
            content = doc.tobytes()
        def upload(data, **form):
            return self.client.post("/ingest/firm", headers=self.owner, data=form,
                                    files={"file": ("one.pdf", data, "application/pdf")})
        self.assertEqual(upload(content, firm_id="south").status_code, 403)
        self.assertFalse((self.root / "documents/firms/south").exists())
        self.assertEqual(upload(content, access_level="public").status_code, 422)
        with patch("core.ingestion.index_builder.get_embedding_backend") as model:
            model.return_value.encode.side_effect = lambda xs, **kw: np.ones((len(xs), 4))
            self.assertEqual(upload(content, access_level="admin").status_code, 200)
        self.assertEqual(upload(b"%PDF-broken").status_code, 422)
        self.assertEqual((self.root / "documents/firms/north/one.pdf").read_bytes(), content)
        self.assertTrue((self.root / "storage/firms/north/firm_north.faiss").is_file())

    def test_invalid_credentials_are_not_echoed_in_errors(self):
        result = self.client.post("/auth/signup", json={"username": "member", "password": "shortpw"})
        self.assertEqual(result.status_code, 422)
        self.assertNotIn("shortpw", result.text)

    def test_scan_scope_and_failed_replacement(self):
        from core.ingestion import extractor
        from core.retriever import retrieve_bm25_only
        from tools.ocr_audit import fixture

        path = self.root / "scan.pdf"
        fixture(path, "scan")

        def upload():
            return self.client.post("/ingest/firm", headers=self.owner, data={"access_level": "admin"},
                                    files={"file": ("scan.pdf", path.read_bytes(), "application/pdf")})

        with patch.object(extractor, "_recognize", return_value="Section 12. Preserve the register."), \
             patch("core.ingestion.index_builder.get_embedding_backend") as model:
            model.return_value.encode.side_effect = lambda xs, **kw: np.ones((len(xs), 4))
            self.assertEqual(upload().status_code, 200)
        storage = self.root / "storage"
        revision = storage / "firms/north/.revision"
        before = revision.read_bytes()
        original = path.read_bytes()
        fixture(path, "mixed")
        with patch.object(extractor, "_recognize", side_effect=extractor.OCRError("OCR failed")):
            self.assertEqual(upload().status_code, 422)
        self.assertEqual(revision.read_bytes(), before)
        self.assertEqual((self.root / "documents/firms/north/scan.pdf").read_bytes(), original)

        def search(role, firm):
            return retrieve_bm25_only("register", role, firm, str(storage), corpora=["firm"], expand=False)

        self.assertEqual(search("user", "north"), [])
        self.assertEqual(search("admin", "south"), [])
        row, = search("admin", "north")
        self.assertEqual(row["ocr_pages"], [1])
        self.assertIn("Preserve the register", row["text"])

    def test_private_requests_stay_local_even_if_answers_requested(self):
        for mode in ("firm", "combined"):
            with patch("core.retriever.expand_query", side_effect=AssertionError("external expansion")), \
                 patch("core.retriever._search_corpus", return_value=[]), \
                 patch("core.generator.generate_result", side_effect=AssertionError("external generation")):
                response = self.client.post("/search/" + mode, headers=self.owner,
                                            json={"query": "confidential meeting"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["sources"], [])
                self.assertEqual(response.json()["answer_status"], "local_only")
                self.assertEqual(response.json()["citations"], [])

    def test_combined_with_only_public_hits_still_keeps_query_local(self):
        from tests.test_generation import passage
        with patch("core.retriever.retrieve_chunks", return_value=[passage(rerank_score=6)]) as retrieve, \
             patch("core.generator.generate_result", side_effect=AssertionError("external generation")):
            result = self.client.post("/search/combined", headers=self.owner,
                                      json={"query": "private notes", "expand": True}).json()
        self.assertFalse(retrieve.call_args.kwargs["expand"])
        self.assertEqual(result["answer_status"], "local_only")
        self.assertEqual(len(result["sources"]), 1)

    def test_public_citations_align_with_sources_and_errors_preserve_retrieval(self):
        from tests.test_generation import draft, passage, response
        rows = [passage(chunk_id="first", rerank_score=7, faiss_rank=2, bm25_rank=1),
                passage(chunk_id="second", rerank_score=4)]
        with patch("core.retriever.retrieve_chunks", return_value=rows), \
             patch("core.generator.load_dotenv"), patch.dict(os.environ, GROQ_API_KEY="test"), \
             patch("core.generator._client") as provider:
            def search(enabled=True):
                result = self.client.post("/search/public", json={
                    "query": "What notice is required?", "expand": False, "include_answer": enabled})
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json()["confidence"], "high")
                return result.json()

            disabled = search(False)
            provider.assert_not_called()
            self.assertEqual(disabled["answer_status"], "disabled")
            self.assertIsNone(disabled["answer"])
            provider.return_value.chat.completions.create.side_effect = [
                response(draft(2)), response({"verdict": "supported"}), RuntimeError("hidden detail")]
            answer = search()
            self.assertEqual(answer["answer_status"], "supported")
            citation = answer["citations"][0]
            self.assertEqual(citation["source"], 2)
            self.assertEqual(citation["quote"], answer["sources"][1]["text"])
            failure = search()
            self.assertEqual(failure["answer_status"], "unavailable")
            self.assertEqual(failure["sources"], disabled["sources"])
            self.assertNotIn("hidden detail", failure["answer"])
            self.assertEqual(failure["citations"], [])

    def test_comparison_explains_the_missing_provision_and_preserves_ranks(self):
        from tests.test_generation import draft, passage, response
        rows = [passage(rerank_score=7, section_hint="Section 1"), passage(rerank_score=6)]
        with patch("core.retriever.retrieve_chunks", return_value=rows), \
             patch("core.generator.load_dotenv"), patch.dict(os.environ, GROQ_API_KEY="test"), \
             patch("core.generator._client") as provider:
            provider.return_value.chat.completions.create.side_effect = [
                response(draft(2)), response({"verdict": "supported"})]
            result = self.client.post("/search/public", json={
                "query": "Compare Sections 2 and 3", "expand": False}).json()
        self.assertEqual(result["answer_status"], "partial")
        self.assertIn("Section 3", result["scope_note"])
        self.assertEqual(result["citations"][0]["source"], 2)
        self.assertEqual(len(result["sources"]), 2)

    def test_language_selection_preserves_source_and_original_question(self):
        from tests.test_generation import draft, passage, response
        with patch("core.retriever.retrieve_chunks", return_value=[passage(rerank_score=5)]), \
             patch("core.generator.load_dotenv"), patch.dict(os.environ, GROQ_API_KEY="test"), \
             patch("core.generator._client") as provider:
            for query, preference, language, translation in [
                ("نوٹس کب دینا ہے؟", "auto", "ur", "سات دن کے اندر تحریری نوٹس دینا ضروری ہے۔"),
                ("Notice kab dena hai?", "auto", "ur-Latn", "7 din ke andar tehreeri notice dena zaroori hai."),
                ("Which notice is required?", "ur", "ur", "سات دن کے اندر تحریری نوٹس دینا ضروری ہے۔"),
            ]:
                provider.return_value.chat.completions.create.side_effect = [
                    response(draft()), response({"translations": [translation]}), response({"verdict": "supported"})]
                result = self.client.post("/search/public", json={
                    "query": query, "answer_language": preference, "expand": False}).json()
                self.assertEqual(result["query"], query)
                self.assertEqual(result["answer_language"], language)
                citation = result["citations"][0]
                self.assertEqual(citation["text"], translation)
                self.assertEqual(citation["quote"], result["sources"][0]["text"])
                self.assertEqual(citation["english_text"], draft()["claims"][0]["text"])
            invalid = self.client.post("/search/public", json={"query": "Example", "answer_language": "bad"})
            self.assertEqual(invalid.status_code, 422)

    def test_private_language_requests_skip_expansion_and_generation(self):
        from tests.test_generation import passage
        with patch("core.retriever.retrieve_chunks", return_value=[passage(rerank_score=5)]) as retrieve, \
             patch("core.generator.generate_result", side_effect=AssertionError("provider called")):
            for mode in ("firm", "combined"):
                result = self.client.post("/search/" + mode, headers=self.owner,
                                          json={"query": "راز کی بات", "expand": True}).json()
                self.assertEqual(result["answer_language"], "ur")
                self.assertIn("نجی", result["answer"])
                self.assertEqual(result["answer_status"], "local_only")
                self.assertFalse(result["citations"])
                self.assertFalse(retrieve.call_args.kwargs["expand"])

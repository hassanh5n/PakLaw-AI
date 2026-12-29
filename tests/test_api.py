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

    def test_private_requests_stay_local_even_if_answers_requested(self):
        for mode in ("firm", "combined"):
            with patch("core.retriever.expand_query", side_effect=AssertionError("external expansion")), \
                 patch("core.retriever._search_corpus", return_value=[]), \
                 patch("core.generator.generate_answer", side_effect=AssertionError("external generation")):
                response = self.client.post("/search/" + mode, headers=self.owner,
                                            json={"query": "confidential meeting"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["sources"], [])

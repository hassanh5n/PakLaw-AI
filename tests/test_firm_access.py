"""Exercise real account state in temporary SQLite databases."""
from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path

from core import access_control as accounts


class Accounts(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = str(Path(temp.name) / "accounts.sqlite3")

    def test_duplicate_create_never_replaces_a_member(self):
        accounts.create_user("owner", "temporary pass one", "admin", "north", self.db)
        with self.assertRaises((ValueError, sqlite3.IntegrityError)):
            accounts.create_user(" owner ", "temporary pass two", "user", "south", self.db)
        self.assertEqual(accounts.authenticate_user("owner", "temporary pass one", self.db).role, "admin")

    def test_legacy_membership_is_inactive_until_reverified(self):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("CREATE TABLE users(username TEXT PRIMARY KEY,password_hash TEXT,role TEXT,firm_id TEXT)")
            db.execute("INSERT INTO users VALUES(?,?,?,?)",
                       ("member", accounts.hash_password("old temporary password"), "user", "north"))
        self.assertIsNone(accounts.authenticate_user("member", "old temporary password", self.db))
        self.assertIsNone(accounts.get_user("member", self.db))
        with self.assertRaises(ValueError):
            accounts.create_user("member", "old temporary password", "user", "south", self.db, reverify=True)
        accounts.create_user("member", "new temporary password", "user", "south", self.db, reverify=True)
        self.assertEqual(accounts.authenticate_user("member", "new temporary password", self.db).firm_id, "south")
        self.assertIsNone(accounts.authenticate_user("member", "old temporary password", self.db))

    def test_invalid_or_ambiguous_firm_identity(self):
        for firm in ("", ".", "..", "one/two", "ONE", "con", "x:2", " x"):
            with self.subTest(firm=firm), self.assertRaises(ValueError):
                accounts.create_user("member", "a long test password", "admin", firm, self.db)

    def test_bcrypt_byte_limit(self):
        with self.assertRaises(ValueError):
            accounts.create_user("member", "é" * 40, "user", "north", self.db)

    def test_sessions_and_invites_expire_and_deactivation_revokes(self):
        from unittest.mock import patch
        admin = accounts.create_user("owner", "synthetic testing pass", "admin", "north", self.db)
        token = accounts.start_session(admin, 1, self.db)
        code = accounts.invite(admin, "newcomer", self.db)
        with patch("core.access_control.time.time", return_value=9999999999):
            self.assertIsNone(accounts.session_user(token, self.db))
            with self.assertRaises(PermissionError):
                accounts.accept_invite("newcomer", "temporary password", code, self.db)
        self.assertEqual(accounts.session_user(token, self.db), admin)
        accounts.deactivate("owner", self.db)
        self.assertIsNone(accounts.session_user(token, self.db))
        with self.assertRaises(PermissionError):
            accounts.accept_invite("newcomer", "temporary password", code, self.db)

    def test_operator_provision_and_disable(self):
        from unittest.mock import patch
        import runpy
        import os
        import sys
        with patch.dict(os.environ, PAKLAW_USERS_DB=self.db), patch("getpass.getpass", return_value="operator temporary pass"):
            with patch.object(sys, "argv", ["manage_users", "create", "owner", "north", "--role", "admin"]):
                runpy.run_module("tools.manage_users", run_name="__main__")
            self.assertEqual(accounts.get_user("owner", self.db).firm_id, "north")
            with patch.object(sys, "argv", ["manage_users", "disable", "owner"]):
                runpy.run_module("tools.manage_users", run_name="__main__")
            self.assertIsNone(accounts.get_user("owner", self.db))

    def test_legacy_routing_uses_the_validated_firm_directory(self):
        user = accounts.UserRecord("member", "user", "north")
        result = accounts.route_user_access(user, str(Path(self.db).parent))
        self.assertEqual(result["corpora"], ["public", "firm"])
        self.assertEqual(Path(result["index_paths"][1]), Path(self.db).parent / "firms" / "north")

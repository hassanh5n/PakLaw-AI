"""Verified firm membership, single-use invitations and revocable sessions."""

from __future__ import annotations

from contextlib import closing, contextmanager
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import secrets
import sqlite3
import time

import bcrypt

from core.firm_paths import firm_directory, firm_name


DEFAULT_DB_PATH = os.getenv("PAKLAW_USERS_DB", os.path.join(os.getenv("PAKLAW_DATA_ROOT", "data"), "users.sqlite3"))
VALID_ROLES = {"public", "user", "admin"}


@dataclass(frozen=True)
class UserRecord:
    username: str
    role: str
    firm_id: str | None


@contextmanager
def _store(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        yield db


def initialize_user_store(db_path=DEFAULT_DB_PATH):
    with _store(db_path) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, role TEXT NOT NULL,
            firm_id TEXT, verified INTEGER NOT NULL DEFAULT 0)""")
        if "verified" not in {r["name"] for r in db.execute("PRAGMA table_info(users)")}:
            # Older signups could assert any firm. Keep records but require re-enrolment.
            db.execute("ALTER TABLE users ADD COLUMN verified INTEGER NOT NULL DEFAULT 0")
        db.execute("""CREATE TABLE IF NOT EXISTS invitations (
            digest TEXT PRIMARY KEY, username TEXT UNIQUE, issuer TEXT, firm_id TEXT, expires INTEGER)""")
        db.execute("""CREATE TABLE IF NOT EXISTS sessions (
            digest TEXT PRIMARY KEY, username TEXT, expires INTEGER)""")


def _username(name):
    name = name.strip()
    if not 3 <= len(name) <= 80 or not name.isprintable():
        raise ValueError("Use a username between 3 and 80 characters.")
    return name


def hash_password(password):
    encoded = password.encode("utf8")
    if len(password) < 12 or len(encoded) > 72:
        raise ValueError("Use at least 12 characters and at most 72 UTF-8 bytes.")
    return bcrypt.hashpw(encoded, bcrypt.gensalt()).decode("ascii")


def verify_password(password, password_hash):
    try:
        raw = password.encode("utf8")
        return len(raw) <= 72 and bcrypt.checkpw(raw, password_hash.encode("ascii"))
    except (ValueError, TypeError):
        return False


def create_user(username, password, role, firm_id=None, db_path=DEFAULT_DB_PATH, *, reverify=False):
    """Trusted local provisioning only. Never overwrite an active account."""
    username = _username(username)
    if role not in VALID_ROLES or (role == "public" and firm_id is not None):
        raise ValueError("Invalid role or scope.")
    if role != "public":
        firm_name(firm_id)
    password_hash = hash_password(password)
    initialize_user_store(db_path)
    with _store(db_path) as db:
        if reverify:
            previous = db.execute("SELECT password_hash FROM users WHERE username=? AND verified=0",
                                  (username,)).fetchone()
            if previous and verify_password(password, previous["password_hash"]):
                raise ValueError("Choose a new password for this account.")
            changed = db.execute("""UPDATE users SET password_hash=?,role=?,firm_id=?,verified=1
                                  WHERE username=? AND verified=0""", (password_hash, role, firm_id, username))
            if not changed.rowcount:
                raise ValueError("Expected one inactive account.")
            db.execute("DELETE FROM sessions WHERE username=?", (username,))
        else:
            db.execute("INSERT INTO users(username,password_hash,role,firm_id,verified) VALUES(?,?,?,?,1)",
                       (username, password_hash, role, firm_id))
    return UserRecord(username, role, firm_id)


def _record(row):
    if not row or row["role"] not in VALID_ROLES:
        return None
    if row["role"] == "public":
        return UserRecord(row["username"], "public", None)
    try:
        return UserRecord(row["username"], row["role"], firm_name(row["firm_id"]))
    except ValueError:
        return None


def authenticate_user(username, password, db_path=DEFAULT_DB_PATH):
    initialize_user_store(db_path)
    with _store(db_path) as db:
        row = db.execute("SELECT * FROM users WHERE username=? AND verified=1", (username.strip(),)).fetchone()
    if not row or not verify_password(password, row["password_hash"]):
        return None
    return _record(row)


def get_user(username, db_path=DEFAULT_DB_PATH):
    initialize_user_store(db_path)
    with _store(db_path) as db:
        return _record(db.execute("SELECT * FROM users WHERE username=? AND verified=1",
                                  (username.strip(),)).fetchone())


def list_users(db_path=DEFAULT_DB_PATH):
    initialize_user_store(db_path)
    with _store(db_path) as db:
        return [u for row in db.execute("SELECT * FROM users WHERE verified=1 ORDER BY username")
                if (u := _record(row))]


def _digest(token):
    return hashlib.sha256(token.encode()).digest()


def invite(admin, username, db_path=DEFAULT_DB_PATH):
    username = _username(username)
    code = secrets.token_urlsafe(32)
    with _store(db_path) as db:
        db.execute("BEGIN IMMEDIATE")
        if admin.role != "admin" or not db.execute(
            "SELECT 1 FROM users WHERE username=? AND role='admin' AND firm_id=? AND verified=1",
            (admin.username, admin.firm_id)
        ).fetchone():
            raise PermissionError
        if db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            raise ValueError("Username unavailable.")
        db.execute("DELETE FROM invitations WHERE expires<=? OR (username=? AND firm_id=?)",
                   (int(time.time()), username, admin.firm_id))
        db.execute("INSERT INTO invitations VALUES(?,?,?,?,?)",
                   (_digest(code), username, admin.username, admin.firm_id, int(time.time()) + 86400))
    return code


def accept_invite(username, password, code, db_path=DEFAULT_DB_PATH):
    username = _username(username)
    with _store(db_path) as db:
        invite = db.execute("""SELECT i.firm_id FROM invitations i JOIN users u ON u.username=i.issuer
            WHERE i.digest=? AND i.username=? AND i.expires>? AND u.role='admin'
            AND u.verified=1 AND u.firm_id=i.firm_id""", (_digest(code), username, int(time.time()))).fetchone()
        if not invite:
            raise PermissionError
        firm_id = firm_name(invite["firm_id"])
        password_hash = hash_password(password)
        # Consume and create in one transaction, including issuer revalidation.
        consumed = db.execute("""DELETE FROM invitations WHERE digest=? AND expires>? AND issuer IN
            (SELECT username FROM users WHERE role='admin' AND verified=1 AND firm_id=?)""",
                              (_digest(code), int(time.time()), firm_id))
        if not consumed.rowcount:
            raise PermissionError
        db.execute("INSERT INTO users(username,password_hash,role,firm_id,verified) VALUES(?,?,'user',?,1)",
                   (username, password_hash, firm_id))
    return UserRecord(username, "user", firm_id)


def start_session(user, minutes, db_path=DEFAULT_DB_PATH):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with _store(db_path) as db:
        db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
        db.execute("INSERT INTO sessions VALUES(?,?,?)", (_digest(token), user.username, now + minutes * 60))
    return token


def session_user(token, db_path=DEFAULT_DB_PATH):
    with _store(db_path) as db:
        return _record(db.execute("""SELECT u.* FROM sessions s JOIN users u ON u.username=s.username
            WHERE s.digest=? AND s.expires>? AND u.verified=1""", (_digest(token), int(time.time()))).fetchone())


def end_session(token, db_path=DEFAULT_DB_PATH):
    with _store(db_path) as db:
        db.execute("DELETE FROM sessions WHERE digest=?", (_digest(token),))


def deactivate(username, db_path=DEFAULT_DB_PATH):
    initialize_user_store(db_path)
    with _store(db_path) as db:
        if not db.execute("UPDATE users SET verified=0 WHERE username=?", (username,)).rowcount:
            raise ValueError("Unknown account.")
        db.execute("DELETE FROM sessions WHERE username=?", (username,))
        db.execute("DELETE FROM invitations WHERE issuer=?", (username,))


def get_role_indexes(role: str, firm_id: str | None = None) -> list[str]:
    """
    Map a role to the index corpora it can search.

    Args:
        role: User role.
        firm_id: Firm identifier required for firm index access.

    Returns:
        A list of corpus names in search order.
    """

    normalized_role = role.lower().strip()
    if normalized_role == "public":
        return ["public"]

    if normalized_role in {"user", "admin"}:
        return ["public", "firm"] if firm_id else ["public"]

    raise ValueError(f"Unsupported role: {role}")


def build_index_paths(
    role: str,
    firm_id: str | None = None,
    index_root: str = "indexes",
) -> list[str]:
    """
    Build filesystem paths for the corpora available to a role.

    Args:
        role: User role.
        firm_id: Firm identifier for firm-scoped access.
        index_root: Root directory that contains index folders.

    Returns:
        A list of on-disk index directories the caller may load.
    """

    corpora = get_role_indexes(role, firm_id)
    paths: list[str] = []

    for corpus in corpora:
        if corpus == "public":
            paths.append(os.path.join(index_root, "public"))
        else:
            if not firm_id:
                raise ValueError("firm_id is required for firm index routing")
            paths.append(str(firm_directory(index_root, firm_id)))

    return paths


def route_user_access(user: UserRecord | dict, index_root: str = "indexes") -> dict:
    """
    Normalize a user record into routing metadata for the UI or retriever.

    Args:
        user: UserRecord or dictionary with username, role, and firm_id.
        index_root: Root directory that contains index folders.

    Returns:
        Dictionary with access metadata and resolved index paths.
    """

    if isinstance(user, dict):
        username = str(user.get("username", "")).strip()
        role = str(user.get("role", "public")).lower().strip()
        firm_id = user.get("firm_id")
    else:
        username = user.username
        role = user.role.lower().strip()
        firm_id = user.firm_id

    return {
        "username": username,
        "role": role,
        "firm_id": firm_id,
        "index_paths": build_index_paths(role, firm_id, index_root=index_root),
        "corpora": get_role_indexes(role, firm_id),
    }

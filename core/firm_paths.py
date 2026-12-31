"""Canonical tenant and file names shared by the API and local clients."""
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
import re


def firm_name(value):
    if (not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", value)
            or re.fullmatch(r"con|prn|aux|nul|com[0-9]|lpt[0-9]", value)):
        raise ValueError("Use a lowercase firm ID with letters, digits, underscores or hyphens.")
    return value


def firm_directory(root, firm_id):
    name = firm_name(firm_id)
    # On Windows a racing mkdir can change the extended-path prefix
    # during resolve(). Recompute both paths once, never waive equality.
    for _ in range(2):
        folder = Path(root).resolve() / "firms" / name
        if folder.resolve() == folder:
            return folder
    raise ValueError("Invalid firm storage location.")


def pdf_name(name):
    if (not name or len(name) > 160 or not name.lower().endswith(".pdf")
            or name.startswith((".", " ")) or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or re.fullmatch(r"con|prn|aux|nul|com[0-9]|lpt[0-9]", name.split(".")[0].strip(), re.I)):
        raise ValueError("Choose a valid PDF filename without directory components.")
    return name

class VaultUnavailable(RuntimeError):
    """The firm storage cannot be read consistently."""


@contextmanager
def locked_vault(index_root, firm_id):
    """Serialize readers and publishers across workers sharing a local disk."""
    folder = firm_directory(index_root, firm_id)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with closing(sqlite3.connect(folder / ".lock.sqlite3", timeout=30)) as lock:
            lock.execute("BEGIN IMMEDIATE")
            if (folder / ".publishing").exists():
                raise VaultUnavailable("Interrupted publication. Restore the saved revision before reopening.")
            yield folder
    except sqlite3.Error as exc:
        raise VaultUnavailable("Firm storage is busy or unavailable.") from exc

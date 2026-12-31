"""Trusted local account lifecycle. Run python -m tools.manage_users --help."""

import argparse
import getpass
import os
from pathlib import Path
import sqlite3

from dotenv import load_dotenv

from core.access_control import create_user, deactivate


def main():
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env")
    data = Path(os.getenv("PAKLAW_DATA_ROOT", root / "data"))
    database = Path(os.getenv("PAKLAW_USERS_DB", data / "users.sqlite3")).resolve()
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("create", "reverify", "disable"):
        command = commands.add_parser(name)
        command.add_argument("username")
        if name != "disable":
            command.add_argument("firm_id")
            command.add_argument("--role", choices=("user", "admin"), required=True)
    args = parser.parse_args()
    try:
        if args.action == "disable":
            deactivate(args.username.strip(), database)
        else:
            password = getpass.getpass("New password (12+ characters): ")
            if password != getpass.getpass("Confirm new password: "):
                parser.error("Passwords do not match.")
            create_user(args.username, password, args.role, args.firm_id, database,
                        reverify=args.action == "reverify")
    except sqlite3.IntegrityError:
        parser.error("Username already exists. Verify membership before re-enrolling an inactive account.")
    except ValueError as exc:
        parser.error(str(exc))
    print("Account updated.")


if __name__ == "__main__":
    main()

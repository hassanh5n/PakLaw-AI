"""Compatibility imports for local clients."""
from core.access_control import (
    DEFAULT_DB_PATH, UserRecord, authenticate_user, build_index_paths, create_user,
    get_role_indexes, get_user, hash_password, initialize_user_store, list_users,
    route_user_access, verify_password,
)

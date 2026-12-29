from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.config import COOKIE_NAME, USERS_DB_PATH
from backend.models.schemas import UserOut

from core.access_control import UserRecord, get_role_indexes, session_user


bearer_scheme = HTTPBearer(auto_error=False)


def serialize_user(user: UserRecord) -> UserOut:
    return UserOut(
        username=user.username,
        role=user.role,
        firm_id=user.firm_id,
        corpora=get_role_indexes(user.role, user.firm_id),
    )


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> UserRecord:
    token = credentials.credentials if credentials else request.cookies.get(COOKIE_NAME)
    user = session_user(token, USERS_DB_PATH) if token else None
    if not user:
        raise HTTPException(status_code=401, detail="Please sign in again.")
    return user


def require_roles(*allowed_roles: str):
    allowed = {role.lower() for role in allowed_roles}

    async def dependency(user: Annotated[UserRecord, Depends(get_current_user)]) -> UserRecord:
        if not user.firm_id or user.role.lower() not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user

    return dependency


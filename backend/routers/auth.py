import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials

from backend.auth import bearer_scheme, get_current_user, require_roles, serialize_user
from backend.config import ACCESS_TOKEN_EXPIRE_MINUTES, COOKIE_NAME, COOKIE_SECURE, USERS_DB_PATH
from backend.models.schemas import LoginRequest, LoginResponse, SignupRequest, InviteRequest, UserOut
from core.access_control import UserRecord, accept_invite, authenticate_user, end_session, invite, start_session

router = APIRouter(tags=["auth"])


def _signed_in(user, response):
    token = start_session(user, ACCESS_TOKEN_EXPIRE_MINUTES, USERS_DB_PATH)
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(COOKIE_NAME, token, httponly=True, secure=COOKIE_SECURE,
                        samesite="lax", max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60, path="/")
    return LoginResponse(access_token=token, user=serialize_user(user))


@router.post("/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest, response: Response):
    user = authenticate_user(payload.username, payload.password, USERS_DB_PATH)
    if not user:
        raise HTTPException(401, "Invalid username or password")
    return _signed_in(user, response)


@router.post("/auth/invitations")
def issue(payload: InviteRequest, response: Response, user: UserRecord = Depends(require_roles("admin"))):
    try:
        code = invite(user, payload.username, USERS_DB_PATH)
    except PermissionError:
        raise HTTPException(403, "Administrator access required")
    except (ValueError, sqlite3.IntegrityError):
        raise HTTPException(409, "Username unavailable")
    response.headers["Cache-Control"] = "no-store"
    return {"invite_code": code}


@router.post("/auth/signup", response_model=LoginResponse)
def signup(payload: SignupRequest, response: Response):
    try:
        user = accept_invite(payload.username, payload.password, payload.invite_code, USERS_DB_PATH)
    except PermissionError:
        raise HTTPException(403, "Invalid or expired invitation")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Username unavailable")
    return _signed_in(user, response)


@router.post("/auth/logout")
def logout(request: Request, response: Response, credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)):
    for token in {request.cookies.get(COOKIE_NAME), credentials.credentials if credentials else None}:
        if token:
            end_session(token, USERS_DB_PATH)
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/user/me", response_model=UserOut)
def me(user: UserRecord = Depends(get_current_user)):
    return serialize_user(user)

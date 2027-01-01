"""Authentication endpoints and server-side authorization dependencies."""

import sqlite3
from dataclasses import asdict
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, SecretStr

from api.auth.security import AuthError, check_csrf
from api.auth.settings import load_settings
from api.auth.store import AuthStore, Session, User

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])
Role = Literal["admin", "analyst", "viewer"]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64, strict=True)
    password: SecretStr = Field(min_length=1, max_length=128)


class UserInfo(BaseModel):
    id: str
    username: str
    display_name: str
    role: Role
    active: bool
    must_change_password: bool
    created_at: int


class SessionInfo(BaseModel):
    user: UserInfo
    session_id: str
    csrf_token: str
    expires_at: int
    idle_expires_at: int


class CreateUserRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32, strict=True)
    display_name: str = Field(min_length=1, max_length=80, strict=True)
    role: Role
    password: SecretStr = Field(min_length=15, max_length=128)


class UpdateUserRequest(BaseModel):
    role: Role
    active: bool = Field(strict=True)


class ResetPasswordRequest(BaseModel):
    password: SecretStr = Field(min_length=15, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: SecretStr = Field(min_length=1, max_length=128)
    new_password: SecretStr = Field(min_length=15, max_length=128)


@lru_cache(maxsize=1)
def get_auth_store() -> AuthStore:
    try:
        return AuthStore(load_settings())
    except (sqlite3.Error, OSError, ValueError) as exc:
        raise AuthError(
            503, "identity_unavailable", "Identity storage is unavailable."
        ) from exc


Store = Annotated[AuthStore, Depends(get_auth_store)]


def auth_error_response(error: AuthError) -> JSONResponse:
    headers = {"Cache-Control": "no-store"}
    if error.retry_after:
        headers["Retry-After"] = str(error.retry_after)
    return JSONResponse(
        status_code=error.status,
        headers=headers,
        content={"detail": {"code": error.code, "message": error.message}},
    )


def _host(request: Request, store: AuthStore) -> None:
    if request.headers.get("host", "").lower() not in store.settings.hosts:
        raise AuthError(403, "untrusted_host", "Application host is not trusted.")
    origin = request.headers.get("origin")
    if origin is not None and origin not in store.settings.origins:
        raise AuthError(403, "untrusted_origin", "Request origin is not trusted.")


def _origin(request: Request, store: AuthStore) -> None:
    _host(request, store)
    if request.headers.get("origin") not in store.settings.origins:
        raise AuthError(
            403, "untrusted_origin", "A trusted application origin is required."
        )


def _session(request: Request, store: AuthStore, *, touch: bool) -> Session:
    _host(request, store)
    session = store.session(
        request.cookies.get(store.settings.cookie_name), touch=touch
    )
    if session is None:
        raise AuthError(401, "session_expired", "Sign in to continue.")
    return session


def _csrf(request: Request, store: AuthStore, session: Session) -> None:
    _origin(request, store)
    if not check_csrf(request.headers.get("x-csrf-token"), session.csrf_token):
        raise AuthError(
            403,
            "csrf_failed",
            "The security token is missing or invalid. Refresh and sign in again.",
        )


def _workspace(session: Session) -> Session:
    if session.user.must_change_password:
        raise AuthError(
            403, "password_change_required", "Change your temporary password first."
        )
    return session


def require_workspace_user(request: Request, store: Store) -> Session:
    return _workspace(_session(request, store, touch=True))


def require_workspace_mutation(request: Request, store: Store) -> Session:
    session = _workspace(_session(request, store, touch=False))
    _csrf(request, store, session)
    return _workspace(_session(request, store, touch=True))


def require_analyst_query(request: Request, store: Store) -> Session:
    session = _session(request, store, touch=False)
    _workspace(session)
    if session.user.role not in {"admin", "analyst"}:
        raise AuthError(
            403, "forbidden", "Analyst or administrator access is required."
        )
    _csrf(request, store, session)
    return _workspace(_session(request, store, touch=True))


def _admin(request: Request, store: AuthStore, *, mutate: bool) -> Session:
    session = _workspace(_session(request, store, touch=False))
    if session.user.role != "admin":
        raise AuthError(403, "forbidden", "Administrator access is required.")
    if mutate:
        _csrf(request, store, session)
    return _workspace(_session(request, store, touch=True))


def _user_info(user: User) -> UserInfo:
    return UserInfo.model_validate(asdict(user))


def _info(session: Session) -> SessionInfo:
    return SessionInfo(
        user=_user_info(session.user),
        session_id=session.public_id,
        csrf_token=session.csrf_token,
        expires_at=session.expires_at,
        idle_expires_at=session.idle_expires_at,
    )


def _delete_cookie(response: Response, store: AuthStore) -> None:
    response.delete_cookie(
        store.settings.cookie_name,
        path="/",
        secure=store.settings.secure_cookie,
        httponly=True,
        samesite="strict",
    )


def _address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/login", response_model=SessionInfo)
def login(
    request: Request, response: Response, payload: LoginRequest, store: Store
) -> SessionInfo:
    _origin(request, store)
    if request.headers.get("x-metricloom-request") != "1":
        raise AuthError(
            403, "csrf_failed", "A same-origin application request is required."
        )
    token, session = store.login(
        payload.username,
        payload.password.get_secret_value(),
        _address(request),
        request.cookies.get(store.settings.cookie_name),
    )
    response.set_cookie(
        store.settings.cookie_name,
        token,
        path="/",
        httponly=True,
        secure=store.settings.secure_cookie,
        samesite="strict",
    )
    return _info(session)


@router.get("/me", response_model=SessionInfo)
def me(request: Request, store: Store) -> SessionInfo:
    # A periodic client status check must not extend inactivity expiration.
    return _info(_session(request, store, touch=False))


@router.post("/logout", status_code=204)
def logout(request: Request, store: Store) -> Response:
    session = _session(request, store, touch=False)
    _csrf(request, store, session)
    store.logout(session)
    response = Response(status_code=204)
    _delete_cookie(response, store)
    return response


@router.post("/password", status_code=204)
def change_password(
    request: Request, payload: ChangePasswordRequest, store: Store
) -> Response:
    session = _session(request, store, touch=False)
    _csrf(request, store, session)
    store.change_password(
        session,
        payload.current_password.get_secret_value(),
        payload.new_password.get_secret_value(),
        _address(request),
    )
    response = Response(status_code=204)
    _delete_cookie(response, store)
    return response


@router.get("/users", response_model=list[UserInfo])
def users(request: Request, store: Store) -> list[UserInfo]:
    session = _admin(request, store, mutate=False)
    return [_user_info(user) for user in store.list_users(session.user.id)]


@router.post("/users", status_code=201, response_model=UserInfo)
def create_user(request: Request, payload: CreateUserRequest, store: Store) -> UserInfo:
    session = _admin(request, store, mutate=True)
    return _user_info(
        store.create_user(
            session.user.id,
            payload.username,
            payload.display_name,
            payload.role,
            payload.password.get_secret_value(),
        )
    )


@router.patch("/users/{user_id}", response_model=UserInfo)
def update_user(
    request: Request, user_id: str, payload: UpdateUserRequest, store: Store
) -> UserInfo:
    session = _admin(request, store, mutate=True)
    return _user_info(
        store.update_user(session.user.id, user_id, payload.role, payload.active)
    )


@router.post("/users/{user_id}/password", status_code=204)
def reset_user_password(
    request: Request, user_id: str, payload: ResetPasswordRequest, store: Store
) -> Response:
    session = _admin(request, store, mutate=True)
    store.reset_password(session.user.id, user_id, payload.password.get_secret_value())
    return Response(status_code=204)

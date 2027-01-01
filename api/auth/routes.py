"""Authentication endpoints and server-side authorization dependencies."""

import sqlite3
from dataclasses import asdict
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from api.audit import EVENTS, AuditStore
from api.auth import advanced, invitations
from api.auth.enterprise import domain_status, normalize_email
from api.auth.security import AuthError, check_csrf
from api.auth.settings import load_settings
from api.auth.store import AuthStore, Session, User

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])
Role = Literal["admin", "analyst", "viewer"]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=254, strict=True)
    password: SecretStr = Field(min_length=1, max_length=128)


class UserInfo(BaseModel):
    id: str
    username: str
    display_name: str
    role: Role
    active: bool
    must_change_password: bool
    created_at: int
    work_email: str | None = None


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
    work_email: str | None = Field(default=None, max_length=254)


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


def _request_store(
    request: Request, store: Annotated[AuthStore, Depends(get_auth_store)]
) -> AuthStore:
    request.state.audit_identity_path = store.path
    return store


Store = Annotated[AuthStore, Depends(_request_store)]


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
    request.state.audit_actor_id = session.user.id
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


class DiscoverRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254, strict=True)


class MFAChallengeInfo(BaseModel):
    status: Literal["mfa_required"] = "mfa_required"
    challenge_id: str
    expires_at: int
    trust_available: bool


class FactorRequest(BaseModel):
    code: SecretStr = Field(min_length=6, max_length=64)
    recovery: bool = Field(default=False, strict=True)


class VerifyRequest(FactorRequest):
    challenge_id: str = Field(min_length=43, max_length=43, strict=True)
    trust_device: bool = Field(default=False, strict=True)


class EnrollmentRequest(BaseModel):
    password: SecretStr = Field(min_length=1, max_length=128)


class DisableMFARequest(FactorRequest):
    password: SecretStr = Field(min_length=1, max_length=128)


class EmailRequest(BaseModel):
    work_email: str | None = Field(max_length=254)


def _anonymous_mutation(request: Request, store: AuthStore) -> None:
    _origin(request, store)
    if request.headers.get("x-metricloom-request") != "1":
        raise AuthError(
            403, "csrf_failed", "A same-origin application request is required."
        )


def _set_cookie(response: Response, store: AuthStore, token: str) -> None:
    response.set_cookie(
        store.settings.cookie_name,
        token,
        path="/",
        httponly=True,
        secure=store.settings.secure_cookie,
        samesite="strict",
    )


@router.get("/methods")
def methods(request: Request, store: Store) -> dict:
    _host(request, store)
    return {
        "enterprise_only": store.settings.enterprise_only,
        "username_allowed": not (
            store.settings.enterprise_only or store.settings.allowed_domains
        ),
        "providers": [
            {"id": name, "available": False}
            for name in ("entra", "google", "okta", "passkey")
        ],
    }


@router.post("/discover")
def discover(request: Request, payload: DiscoverRequest, store: Store) -> dict:
    _anonymous_mutation(request, store)
    email = normalize_email(payload.email)
    # A domain policy only: never disclose whether an individual account exists.
    return {
        "domain": email.rsplit("@", 1)[1],
        "mode": domain_status(email, store.settings),
        "sso_available": False,
    }


@router.post("/login", response_model=SessionInfo | MFAChallengeInfo)
def login(
    request: Request, response: Response, payload: LoginRequest, store: Store
) -> SessionInfo | MFAChallengeInfo:
    _anonymous_mutation(request, store)
    result = store.login(
        payload.username,
        payload.password.get_secret_value(),
        _address(request),
        request.cookies.get(store.settings.cookie_name),
        request.cookies.get(store.settings.trust_cookie_name),
    )
    if isinstance(result, advanced.Challenge):
        _delete_cookie(response, store)
        response.status_code = 202
        return MFAChallengeInfo(**asdict(result))
    token, session = result
    request.state.audit_actor_id = session.user.id
    _set_cookie(response, store, token)
    return _info(session)


@router.post("/mfa/verify", response_model=SessionInfo)
def verify_mfa(
    request: Request, response: Response, payload: VerifyRequest, store: Store
) -> SessionInfo:
    _anonymous_mutation(request, store)
    token, session, device = advanced.verify_challenge(
        store,
        payload.challenge_id,
        payload.code.get_secret_value(),
        payload.recovery,
        payload.trust_device,
        _address(request),
        request.cookies.get(store.settings.cookie_name),
    )
    request.state.audit_actor_id = session.user.id
    _set_cookie(response, store, token)
    if device:
        response.set_cookie(
            store.settings.trust_cookie_name,
            device,
            path="/",
            httponly=True,
            secure=True,
            samesite="strict",
            max_age=advanced.TRUST_SECONDS,
        )
    return _info(session)


@router.get("/mfa/status")
def mfa_status(request: Request, store: Store) -> dict:
    return advanced.status(store, require_workspace_user(request, store))


@router.post("/mfa/enroll")
def enroll_mfa(request: Request, payload: EnrollmentRequest, store: Store) -> dict:
    session = require_workspace_mutation(request, store)
    return advanced.start_enrollment(
        store,
        session,
        payload.password.get_secret_value(),
        _address(request),
    )


@router.post("/mfa/confirm")
def confirm_mfa(request: Request, payload: FactorRequest, store: Store) -> dict:
    session = require_workspace_mutation(request, store)
    return advanced.confirm_enrollment(
        store,
        session,
        payload.code.get_secret_value(),
        _address(request),
    )


@router.post("/mfa/disable", status_code=204)
def disable_mfa(request: Request, payload: DisableMFARequest, store: Store) -> Response:
    session = require_workspace_mutation(request, store)
    advanced.disable_mfa(
        store,
        session,
        payload.password.get_secret_value(),
        payload.code.get_secret_value(),
        payload.recovery,
        _address(request),
    )
    response = Response(status_code=204)
    response.delete_cookie(
        store.settings.trust_cookie_name,
        path="/",
        secure=True,
        httponly=True,
        samesite="strict",
    )
    return response


@router.post("/mfa/revoke-devices", status_code=204)
def revoke_devices(request: Request, store: Store) -> Response:
    advanced.revoke_devices(store, require_workspace_mutation(request, store))
    response = Response(status_code=204)
    response.delete_cookie(
        store.settings.trust_cookie_name,
        path="/",
        secure=True,
        httponly=True,
        samesite="strict",
    )
    return response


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
            payload.work_email,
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


@router.put("/users/{user_id}/email", response_model=UserInfo)
def update_email(
    request: Request, user_id: str, payload: EmailRequest, store: Store
) -> UserInfo:
    session = _admin(request, store, mutate=True)
    return _user_info(
        advanced.update_email(store, session.user.id, user_id, payload.work_email)
    )


class InvitationRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32, strict=True)
    work_email: str = Field(min_length=3, max_length=254, strict=True)
    display_name: str = Field(min_length=1, max_length=80, strict=True)
    role: Literal["viewer", "analyst"]


class RegistrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invite_code: SecretStr = Field(min_length=1, max_length=128)
    password: SecretStr = Field(min_length=15, max_length=128)


@router.get("/invitations")
def invitation_list(request: Request, store: Store) -> list[dict]:
    session = _admin(request, store, mutate=False)
    return invitations.list_invitations(store, session.user.id)


@router.post("/invitations", status_code=201)
def create_invitation(
    request: Request, payload: InvitationRequest, store: Store
) -> dict:
    session = _admin(request, store, mutate=True)
    return invitations.create(
        store,
        session.user.id,
        payload.username,
        payload.work_email,
        payload.display_name,
        payload.role,
    )


@router.post("/invitations/{identifier}/revoke", status_code=204)
def revoke_invitation(request: Request, identifier: str, store: Store) -> Response:
    session = _admin(request, store, mutate=True)
    invitations.revoke(store, session.user.id, identifier)
    return Response(status_code=204)


@router.post("/register", status_code=201)
def register(request: Request, payload: RegistrationRequest, store: Store) -> dict:
    _anonymous_mutation(request, store)
    return invitations.redeem(
        store,
        payload.invite_code.get_secret_value().strip(),
        payload.password.get_secret_value(),
        _address(request),
    )



@router.get("/audit")
def audit_events(
    request: Request,
    store: Store,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before: Annotated[int | None, Query(ge=1, le=9223372036854775807)] = None,
    event: Annotated[str | None, Query(max_length=64)] = None,
) -> dict:
    _admin(request, store, mutate=False)
    if event is not None and event not in EVENTS:
        raise AuthError(422, "invalid_audit_event", "Unknown audit event.")
    try:
        return AuditStore(store.path).read(limit, before, event)
    except (sqlite3.Error, OSError, ValueError) as exc:
        raise AuthError(503, "audit_unavailable", "Audit storage unavailable.") from exc

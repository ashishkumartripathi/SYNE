"""FastAPI routes for Signary shared authentication and account identity (/api/v1/auth/*)."""

from __future__ import annotations

import hmac
import secrets
from typing import Any

from fastapi import APIRouter, Depends, Header, Request, Response, status
from fastapi.responses import JSONResponse

from ..errors import Forbidden
from .schemas import (
    LoginRequest,
    LogoutRequest,
    PasswordChangeRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequestBody,
    ProfileUpdateRequest,
    RefreshRequest,
    RegisterRequest,
    VerificationConfirmRequest,
    VerificationRequestBody,
)
from .service import AuthenticatedContext, AuthService, AuthUnavailable, Unauthorized

router = APIRouter(prefix="/auth", tags=["identity"])

ACCESS_COOKIE_NAME = "signary_access"
REFRESH_COOKIE_NAME = "signary_refresh"
CSRF_COOKIE_NAME = "signary_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"


def _auth_service(request: Request) -> AuthService:
    svc: AuthService | None = getattr(request.app.state, "auth_service", None)
    if svc is None:
        raise AuthUnavailable("auth_unavailable", "Authentication service is not initialized.")
    return svc


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _extract_bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        token = parts[1].strip()
        if token:
            return token
    return None


def _require_csrf_if_cookie(request: Request) -> None:
    if request.method.upper() in {"GET", "HEAD", "OPTIONS"}:
        return
    cookie_csrf = request.cookies.get(CSRF_COOKIE_NAME)
    header_csrf = request.headers.get(CSRF_HEADER_NAME)
    if not cookie_csrf or not header_csrf:
        raise Forbidden("csrf_required", "CSRF token header is required for cookie-authenticated requests.")
    if not hmac.compare_digest(cookie_csrf.encode("utf-8"), header_csrf.encode("utf-8")):
        raise Forbidden("csrf_mismatch", "Invalid CSRF token.")


def get_current_auth(
    request: Request,
    authorization: str | None = Header(default=None),
) -> AuthenticatedContext:
    svc = _auth_service(request)
    bearer = _extract_bearer(authorization)
    if bearer:
        return svc.authenticate_access_token(bearer, via_cookie=False)
    cookie_access = request.cookies.get(ACCESS_COOKIE_NAME)
    if cookie_access:
        _require_csrf_if_cookie(request)
        return svc.authenticate_access_token(cookie_access, via_cookie=True)
    raise Unauthorized("missing_credentials", "Authorization Bearer token is required.")


def get_optional_auth(
    request: Request,
    authorization: str | None = Header(default=None),
) -> AuthenticatedContext | None:
    bearer = _extract_bearer(authorization)
    cookie_access = request.cookies.get(ACCESS_COOKIE_NAME)
    if not bearer and not cookie_access:
        return None
    return get_current_auth(request, authorization=authorization)


def _build_session_json_response(
    *,
    request: Request,
    status_code: int,
    payload: dict[str, Any],
    issue_cookie: bool,
) -> JSONResponse:
    body = dict(payload)
    if not issue_cookie:
        return JSONResponse(status_code=status_code, content=body)

    secure = request.url.scheme == "https"
    csrf_token = secrets.token_urlsafe(24)
    body["csrfToken"] = csrf_token
    response = JSONResponse(status_code=status_code, content=body)
    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=str(body["accessToken"]),
        max_age=int(body["expiresIn"]),
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/api/v1",
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=str(body["refreshToken"]),
        max_age=int(body["refreshExpiresIn"]),
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/api/v1/auth",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=int(body["refreshExpiresIn"]),
        httponly=False,
        secure=secure,
        samesite="lax",
        path="/",
    )
    return response


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE_NAME, path="/api/v1")
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/v1/auth")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")


@router.get("/status", summary="Identity backend readiness and policy summary")
def auth_status(request: Request) -> dict[str, Any]:
    svc = _auth_service(request)
    return {
        "databaseConfigured": svc.is_ready(),
        "emailDeliveryConfigured": svc.email_delivery_configured(),
        "passwordPolicy": {
            "minLength": 10,
            "maxLength": 128,
            "requiresUppercase": True,
            "requiresLowercase": True,
            "requiresDigit": True,
        },
        "transports": ["bearer", "cookie_with_csrf"],
    }


@router.post("/register", status_code=status.HTTP_201_CREATED, summary="Create a Signary account")
def register(body: RegisterRequest, request: Request) -> JSONResponse:
    svc = _auth_service(request)
    payload = svc.register(body, client_ip=_client_ip(request))
    return _build_session_json_response(
        request=request,
        status_code=status.HTTP_201_CREATED,
        payload=payload,
        issue_cookie=body.issue_cookie,
    )


@router.post("/login", summary="Sign in with email and password")
def login(body: LoginRequest, request: Request) -> JSONResponse:
    svc = _auth_service(request)
    payload = svc.login(body, client_ip=_client_ip(request))
    return _build_session_json_response(
        request=request,
        status_code=status.HTTP_200_OK,
        payload=payload,
        issue_cookie=body.issue_cookie,
    )


@router.post("/refresh", summary="Rotate refresh token and issue fresh access token")
def refresh(body: RefreshRequest, request: Request) -> JSONResponse:
    svc = _auth_service(request)
    cookie_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not body.refresh_token and cookie_refresh:
        _require_csrf_if_cookie(request)
    payload = svc.refresh(body, raw_cookie_refresh=cookie_refresh, client_ip=_client_ip(request))
    return _build_session_json_response(
        request=request,
        status_code=status.HTTP_200_OK,
        payload=payload,
        issue_cookie=bool(body.issue_cookie or (not body.refresh_token and cookie_refresh)),
    )


@router.post("/logout", summary="Revoke current session or all user sessions")
def logout(
    body: LogoutRequest,
    request: Request,
    response: Response,
    ctx: AuthenticatedContext = Depends(get_current_auth),
) -> dict[str, Any]:
    svc = _auth_service(request)
    result = svc.logout(ctx, body)
    if ctx.via_cookie:
        _clear_auth_cookies(response)
    return result


@router.get("/me", summary="Retrieve current authenticated user and session")
def get_me(
    request: Request,
    ctx: AuthenticatedContext = Depends(get_current_auth),
) -> dict[str, Any]:
    return _auth_service(request).current_profile(ctx)


@router.patch("/me", summary="Update current user profile")
@router.put("/me", summary="Update current user profile")
def update_me(
    body: ProfileUpdateRequest,
    request: Request,
    ctx: AuthenticatedContext = Depends(get_current_auth),
) -> dict[str, Any]:
    return _auth_service(request).update_profile(ctx, body)


@router.patch("/profile", summary="Update current user profile (alias)")
@router.put("/profile", summary="Update current user profile (alias)")
def update_profile_alias(
    body: ProfileUpdateRequest,
    request: Request,
    ctx: AuthenticatedContext = Depends(get_current_auth),
) -> dict[str, Any]:
    return _auth_service(request).update_profile(ctx, body)


@router.get("/sessions", summary="List active sessions for current user")
def list_sessions(
    request: Request,
    ctx: AuthenticatedContext = Depends(get_current_auth),
) -> dict[str, Any]:
    return _auth_service(request).list_sessions(ctx)


@router.delete("/sessions/{session_id}", summary="Revoke a specific session belonging to current user")
def revoke_session_delete(
    session_id: str,
    request: Request,
    ctx: AuthenticatedContext = Depends(get_current_auth),
) -> dict[str, Any]:
    return _auth_service(request).revoke_session(ctx, session_id=session_id)


@router.post("/sessions/{session_id}/revoke", summary="Revoke a specific session belonging to current user")
def revoke_session_post(
    session_id: str,
    request: Request,
    ctx: AuthenticatedContext = Depends(get_current_auth),
) -> dict[str, Any]:
    return _auth_service(request).revoke_session(ctx, session_id=session_id)


@router.post("/password/change", summary="Change password while signed in")
def change_password(
    body: PasswordChangeRequest,
    request: Request,
    ctx: AuthenticatedContext = Depends(get_current_auth),
) -> dict[str, Any]:
    return _auth_service(request).change_password(ctx, body)


@router.post(
    "/verification/request",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request an email verification message via configured provider",
)
def request_verification(
    body: VerificationRequestBody,
    request: Request,
    ctx: AuthenticatedContext | None = Depends(get_optional_auth),
) -> dict[str, Any]:
    return _auth_service(request).request_email_verification(
        body=body,
        ctx=ctx,
        client_ip=_client_ip(request),
    )


@router.post("/verification/confirm", summary="Confirm email ownership with a verification token")
def confirm_verification(
    body: VerificationConfirmRequest,
    request: Request,
) -> dict[str, Any]:
    return _auth_service(request).confirm_email_verification(body)


@router.post(
    "/password-reset/request",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request a password reset message via configured provider",
)
def request_password_reset(
    body: PasswordResetRequestBody,
    request: Request,
) -> dict[str, Any]:
    return _auth_service(request).request_password_reset(body, client_ip=_client_ip(request))


@router.post("/password-reset/confirm", summary="Reset password using a single-use recovery token")
def confirm_password_reset(
    body: PasswordResetConfirmRequest,
    request: Request,
) -> dict[str, Any]:
    return _auth_service(request).confirm_password_reset(body, client_ip=_client_ip(request))

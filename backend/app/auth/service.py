"""Core business logic for Signary shared user identity and session lifecycle."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

from ..errors import ConflictError, Forbidden, InvalidRequest, NotFound, ApiError
from ..privacy_audit import SecurityAuditLog
from .email_provider import (
    EmailDeliveryError,
    EmailDeliveryProvider,
    EmailDispatch,
    EmailProviderUnconfiguredError,
)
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
from .security import (
    AccessTokenClaims,
    AccessTokenError,
    AccessTokenService,
    Argon2PasswordHasher,
    EmailPolicyError,
    OpaqueTokenService,
    PasswordPolicyError,
    normalize_email,
    validate_display_name,
    validate_password_policy,
)
from .store import DuplicateAccountError, IdentityStore, ReplayDetectedError, SessionRecord, UserRecord


class Unauthorized(ApiError):
    def __init__(self, code: str = "unauthorized", message: str = "Authentication is required."):
        super().__init__(401, code, message)


class TooManyRequests(ApiError):
    def __init__(self, retry_after_seconds: int):
        self.retry_after_seconds = max(1, int(retry_after_seconds))
        super().__init__(
            429,
            "rate_limited",
            f"Too many authentication attempts. Try again in {self.retry_after_seconds} seconds.",
        )


class AuthUnavailable(ApiError):
    def __init__(self, code: str, message: str):
        super().__init__(503, code, message)


@dataclass(frozen=True)
class AuthenticatedContext:
    user: UserRecord
    session: SessionRecord
    claims: AccessTokenClaims
    via_cookie: bool = False


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _mask_ip_prefix(client_ip: str | None) -> str | None:
    if not client_ip:
        return None
    raw = client_ip.strip()
    try:
        addr = ipaddress.ip_address(raw)
    except ValueError:
        return None
    if isinstance(addr, ipaddress.IPv4Address):
        net = ipaddress.ip_network(f"{addr}/24", strict=False)
        return str(net)
    net6 = ipaddress.ip_network(f"{addr}/48", strict=False)
    return str(net6)


def serialize_user(user: UserRecord) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "displayName": user.display_name,
        "status": user.status,
        "preferredHand": user.preferred_hand,
        "bio": user.bio,
        "emailVerified": user.email_verified_at is not None,
        "emailVerifiedAt": user.email_verified_at.isoformat() if user.email_verified_at else None,
        "createdAt": user.created_at.isoformat(),
        "updatedAt": user.updated_at.isoformat(),
    }


def serialize_session(session: SessionRecord, *, current_session_id: str | None = None) -> dict:
    return {
        "id": session.id,
        "deviceName": session.device_name,
        "platform": session.platform,
        "ipPrefix": session.ip_prefix,
        "current": current_session_id is not None and session.id == current_session_id,
        "createdAt": session.created_at.isoformat(),
        "lastUsedAt": session.last_used_at.isoformat(),
        "expiresAt": session.expires_at.isoformat(),
        "revokedAt": session.revoked_at.isoformat() if session.revoked_at else None,
    }


class AuthService:
    """Orchestrates account registration, sessions, refresh rotation, profile updates, and recovery."""

    def __init__(
        self,
        *,
        store: IdentityStore | None,
        token_service: AccessTokenService,
        password_hasher: Argon2PasswordHasher,
        email_provider: EmailDeliveryProvider,
        audit_log: SecurityAuditLog | None = None,
        refresh_ttl_seconds: int = 30 * 24 * 3600,
        verification_ttl_seconds: int = 24 * 3600,
        reset_ttl_seconds: int = 15 * 60,
        now_fn: Callable[[], datetime] = _utc_now,
        public_app_url: str = "",
        disable_rate_limits: bool = False,
    ) -> None:
        self._store = store
        self._tokens = token_service
        self._hasher = password_hasher
        self._email = email_provider
        self._audit = audit_log
        self.refresh_ttl_seconds = max(300, int(refresh_ttl_seconds))
        self.verification_ttl_seconds = max(300, int(verification_ttl_seconds))
        self.reset_ttl_seconds = max(300, int(reset_ttl_seconds))
        self._now = now_fn
        self._public_app_url = public_app_url.rstrip("/")
        self._disable_rate_limits = disable_rate_limits

    def is_ready(self) -> bool:
        return self._store is not None

    def email_delivery_configured(self) -> bool:
        return self._email.is_configured()

    def _require_store(self) -> IdentityStore:
        if self._store is None:
            raise AuthUnavailable(
                "auth_database_unconfigured",
                "Identity database is not configured. Set SIGNARY_DATABASE_URL to connect PostgreSQL.",
            )
        return self._store

    def _audit_event(self, event_type: str, outcome: str, **details: object) -> None:
        if self._audit is not None:
            self._audit.record(
                event_type=event_type,
                outcome=outcome,
                actor="identity",
                details=details or None,
            )

    def _enforce_rate_limit(
        self,
        store: IdentityStore,
        *,
        bucket: str,
        limit: int,
        window_seconds: int,
        block_seconds: int,
        now: datetime,
    ) -> None:
        if self._disable_rate_limits:
            return
        res = store.check_and_increment_rate_limit(
            bucket_key=bucket,
            limit=limit,
            window_seconds=window_seconds,
            block_seconds=block_seconds,
            now=now,
        )
        if not res.allowed:
            self._audit_event("auth_rate_limited", "denied", bucketPrefix=bucket.split(":", 1)[0])
            raise TooManyRequests(res.retry_after_seconds)

    def _issue_session_response(
        self,
        *,
        store: IdentityStore,
        user: UserRecord,
        device_name: str,
        platform: str,
        client_ip: str | None,
        now: datetime,
    ) -> dict:
        session_id = str(uuid.uuid4())
        family_id = str(uuid.uuid4())
        raw_refresh, refresh_hash = OpaqueTokenService.mint_token()
        expires_at = now + timedelta(seconds=self.refresh_ttl_seconds)
        session = store.create_session(
            session_id=session_id,
            user_id=user.id,
            family_id=family_id,
            refresh_token_hash=refresh_hash,
            device_name=device_name.strip() or "Signary client",
            platform=platform,
            ip_prefix=_mask_ip_prefix(client_ip),
            expires_at=expires_at,
            now=now,
        )
        access_token, expires_in = self._tokens.issue(
            user_id=user.id,
            session_id=session.id,
            email_verified=user.email_verified_at is not None,
            now=now,
        )
        return {
            "tokenType": "Bearer",
            "accessToken": access_token,
            "expiresIn": expires_in,
            "refreshToken": raw_refresh,
            "refreshExpiresIn": self.refresh_ttl_seconds,
            "session": serialize_session(session, current_session_id=session.id),
            "user": serialize_user(user),
            "emailDeliveryConfigured": self._email.is_configured(),
        }

    def register(self, body: RegisterRequest, *, client_ip: str | None) -> dict:
        store = self._require_store()
        now = self._now()
        ip_key = _digest(client_ip or "unknown")
        self._enforce_rate_limit(
            store,
            bucket=f"register:ip:{ip_key}",
            limit=10,
            window_seconds=900,
            block_seconds=300,
            now=now,
        )
        try:
            email = normalize_email(body.email)
            display_name = validate_display_name(body.display_name)
            validate_password_policy(body.password, email=email, display_name=display_name)
        except (EmailPolicyError, PasswordPolicyError, ValueError) as exc:
            raise InvalidRequest(str(exc)) from exc

        pw_hash = self._hasher.hash_password(body.password)
        try:
            user = store.create_user(
                email=email,
                display_name=display_name,
                password_hash=pw_hash,
                now=now,
            )
        except DuplicateAccountError as exc:
            self._audit_event("auth_register", "conflict", emailDigest=_digest(email))
            raise ConflictError(
                code="account_conflict",
                message="An account could not be registered with these details.",
            ) from exc

        self._audit_event("auth_register", "created", userId=user.id, platform=body.platform)
        return self._issue_session_response(
            store=store,
            user=user,
            device_name=body.device_name,
            platform=body.platform,
            client_ip=client_ip,
            now=now,
        )

    def login(self, body: LoginRequest, *, client_ip: str | None) -> dict:
        store = self._require_store()
        now = self._now()
        ip_key = _digest(client_ip or "unknown")
        try:
            email = normalize_email(body.email)
        except EmailPolicyError:
            self._enforce_rate_limit(
                store, bucket=f"login:ip:{ip_key}", limit=20, window_seconds=300, block_seconds=120, now=now
            )
            self._hasher.dummy_verify(body.password)
            raise Unauthorized("invalid_credentials", "Invalid email or password.")

        email_key = _digest(email)
        self._enforce_rate_limit(
            store, bucket=f"login:ip:{ip_key}", limit=20, window_seconds=300, block_seconds=120, now=now
        )
        self._enforce_rate_limit(
            store, bucket=f"login:acct:{ip_key}:{email_key}", limit=6, window_seconds=300, block_seconds=180, now=now
        )

        user = store.get_user_by_email(email)
        if user is None:
            self._hasher.dummy_verify(body.password)
            self._audit_event("auth_login", "denied_unknown", emailDigest=email_key, platform=body.platform)
            raise Unauthorized("invalid_credentials", "Invalid email or password.")

        if not self._hasher.verify_password(user.password_hash, body.password):
            self._audit_event("auth_login", "denied_bad_password", userId=user.id, platform=body.platform)
            raise Unauthorized("invalid_credentials", "Invalid email or password.")

        if user.status != "active":
            self._audit_event("auth_login", "denied_disabled", userId=user.id, platform=body.platform)
            raise Unauthorized("invalid_credentials", "Invalid email or password.")

        if self._hasher.needs_rehash(user.password_hash):
            new_hash = self._hasher.hash_password(body.password)
            updated = store.update_user_password(user.id, password_hash=new_hash, now=now)
            if updated:
                user = updated

        self._audit_event("auth_login", "succeeded", userId=user.id, platform=body.platform)
        return self._issue_session_response(
            store=store,
            user=user,
            device_name=body.device_name,
            platform=body.platform,
            client_ip=client_ip,
            now=now,
        )

    def refresh(self, body: RefreshRequest, *, raw_cookie_refresh: str | None, client_ip: str | None) -> dict:
        store = self._require_store()
        now = self._now()
        ip_key = _digest(client_ip or "unknown")
        self._enforce_rate_limit(
            store, bucket=f"refresh:ip:{ip_key}", limit=30, window_seconds=300, block_seconds=60, now=now
        )

        presented = body.refresh_token or raw_cookie_refresh
        if not presented or len(presented) < 16:
            raise Unauthorized("invalid_session", "Refresh token is missing or invalid.")

        presented_hash = OpaqueTokenService.hash_token(presented)
        new_raw_refresh, new_refresh_hash = OpaqueTokenService.mint_token()
        new_expires_at = now + timedelta(seconds=self.refresh_ttl_seconds)

        try:
            rotated = store.rotate_refresh_session(
                presented_token_hash=presented_hash,
                new_refresh_token_hash=new_refresh_hash,
                new_expires_at=new_expires_at,
                now=now,
            )
        except ReplayDetectedError as exc:
            self._audit_event("auth_refresh", "denied_replay_detected")
            raise Unauthorized("session_revoked", "Session was revoked after token reuse.") from exc

        if rotated is None:
            self._audit_event("auth_refresh", "denied_expired_or_missing")
            raise Unauthorized("session_expired", "Session expired or is no longer active.")

        session, user = rotated
        access_token, expires_in = self._tokens.issue(
            user_id=user.id,
            session_id=session.id,
            email_verified=user.email_verified_at is not None,
            now=now,
        )
        self._audit_event("auth_refresh", "rotated", userId=user.id, sessionId=session.id)
        return {
            "tokenType": "Bearer",
            "accessToken": access_token,
            "expiresIn": expires_in,
            "refreshToken": new_raw_refresh,
            "refreshExpiresIn": self.refresh_ttl_seconds,
            "session": serialize_session(session, current_session_id=session.id),
            "user": serialize_user(user),
            "emailDeliveryConfigured": self._email.is_configured(),
        }

    def authenticate_access_token(
        self,
        raw_access_token: str,
        *,
        via_cookie: bool = False,
    ) -> AuthenticatedContext:
        store = self._require_store()
        now = self._now()
        try:
            claims = self._tokens.decode(raw_access_token, now=now)
        except AccessTokenError as exc:
            code = "token_expired" if "expired" in str(exc).lower() else "invalid_token"
            raise Unauthorized(code, str(exc)) from exc

        session = store.get_session_by_id(claims.session_id)
        if session is None or session.user_id != claims.user_id:
            raise Unauthorized("session_invalid", "Session is no longer valid.")
        if session.revoked_at is not None:
            raise Unauthorized("session_revoked", "Session has been signed out or revoked.")
        if session.expires_at <= now:
            raise Unauthorized("session_expired", "Session has expired.")

        user = store.get_user_by_id(claims.user_id)
        if user is None or user.status != "active":
            raise Unauthorized("account_unavailable", "Account is unavailable.")

        return AuthenticatedContext(user=user, session=session, claims=claims, via_cookie=via_cookie)

    def current_profile(self, ctx: AuthenticatedContext) -> dict:
        return {
            "user": serialize_user(ctx.user),
            "session": serialize_session(ctx.session, current_session_id=ctx.session.id),
            "emailDeliveryConfigured": self._email.is_configured(),
        }

    def update_profile(self, ctx: AuthenticatedContext, body: ProfileUpdateRequest) -> dict:
        store = self._require_store()
        now = self._now()

        clean_name: str | None = None
        if body.display_name is not None:
            try:
                clean_name = validate_display_name(body.display_name)
            except ValueError as exc:
                raise InvalidRequest(str(exc)) from exc

        clean_bio: str | None = None
        if body.bio is not None:
            candidate = body.bio.strip()
            if any(ord(ch) < 32 and ch not in {"\n", "\t"} for ch in candidate):
                raise InvalidRequest("Bio contains unsupported control characters.")
            clean_bio = candidate[:240]

        if clean_name is None and body.preferred_hand is None and clean_bio is None:
            raise InvalidRequest("Provide at least one profile field to update.")

        updated = store.update_user_profile(
            ctx.user.id,
            display_name=clean_name,
            preferred_hand=body.preferred_hand,
            bio=clean_bio,
            now=now,
        )
        if not updated:
            raise NotFound("User account not found.")

        self._audit_event("auth_profile_update", "updated", userId=updated.id, sessionId=ctx.session.id)
        return {
            "user": serialize_user(updated),
            "session": serialize_session(ctx.session, current_session_id=ctx.session.id),
        }

    def list_sessions(self, ctx: AuthenticatedContext) -> dict:
        store = self._require_store()
        sessions = store.list_sessions_for_user(ctx.user.id, now=self._now())
        return {
            "sessions": [serialize_session(s, current_session_id=ctx.session.id) for s in sessions],
        }

    def revoke_session(self, ctx: AuthenticatedContext, *, session_id: str) -> dict:
        store = self._require_store()
        ok = store.revoke_session(
            session_id=session_id,
            user_id=ctx.user.id,
            reason="user_revoked",
            now=self._now(),
        )
        if not ok:
            raise NotFound("Session not found.")
        self._audit_event("auth_session_revoke", "revoked", userId=ctx.user.id, targetSessionId=session_id)
        return {"revoked": True, "sessionId": session_id}

    def logout(self, ctx: AuthenticatedContext, body: LogoutRequest) -> dict:
        store = self._require_store()
        now = self._now()
        if body.all_devices:
            revoked_count = store.revoke_all_user_sessions(
                user_id=ctx.user.id,
                reason="user_logout_all",
                now=now,
            )
            self._audit_event("auth_logout", "revoked_all", userId=ctx.user.id, count=revoked_count)
            return {"loggedOut": True, "revokedCount": revoked_count}
        store.revoke_session(
            session_id=ctx.session.id,
            user_id=ctx.user.id,
            reason="user_logout",
            now=now,
        )
        self._audit_event("auth_logout", "revoked_current", userId=ctx.user.id, sessionId=ctx.session.id)
        return {"loggedOut": True, "revokedCount": 1}

    def change_password(self, ctx: AuthenticatedContext, body: PasswordChangeRequest) -> dict:
        store = self._require_store()
        now = self._now()
        if not self._hasher.verify_password(ctx.user.password_hash, body.current_password):
            self._audit_event("auth_password_change", "denied_bad_password", userId=ctx.user.id)
            raise Unauthorized("invalid_credentials", "Current password is incorrect.")

        try:
            validate_password_policy(
                body.new_password,
                email=ctx.user.email,
                display_name=ctx.user.display_name,
            )
        except PasswordPolicyError as exc:
            raise InvalidRequest(str(exc)) from exc

        new_hash = self._hasher.hash_password(body.new_password)
        store.update_user_password(ctx.user.id, password_hash=new_hash, now=now)
        revoked_others = 0
        if body.revoke_other_sessions:
            revoked_others = store.revoke_all_user_sessions(
                user_id=ctx.user.id,
                reason="password_changed",
                now=now,
                exclude_session_id=ctx.session.id,
            )
        self._audit_event(
            "auth_password_change",
            "updated",
            userId=ctx.user.id,
            revokedOtherSessions=revoked_others,
        )
        return {"changed": True, "revokedOtherSessions": revoked_others}

    def request_email_verification(
        self,
        *,
        body: VerificationRequestBody,
        ctx: AuthenticatedContext | None,
        client_ip: str | None,
    ) -> dict:
        store = self._require_store()
        now = self._now()
        ip_key = _digest(client_ip or "unknown")
        self._enforce_rate_limit(
            store, bucket=f"verify:ip:{ip_key}", limit=8, window_seconds=900, block_seconds=300, now=now
        )

        if not self._email.is_configured():
            raise AuthUnavailable(
                "email_provider_unconfigured",
                "Email verification delivery is not configured on this server.",
            )

        target_email: str | None = None
        if ctx is not None:
            target_email = ctx.user.email
        elif body.email:
            try:
                target_email = normalize_email(body.email)
            except EmailPolicyError as exc:
                raise InvalidRequest(str(exc)) from exc
        else:
            raise InvalidRequest("Provide an email address or authenticate first.")

        email_key = _digest(target_email)
        self._enforce_rate_limit(
            store, bucket=f"verify:acct:{email_key}", limit=3, window_seconds=900, block_seconds=300, now=now
        )

        user = ctx.user if ctx else store.get_user_by_email(target_email)
        if user and user.status == "active" and user.email_verified_at is None:
            raw_token, token_hash = OpaqueTokenService.mint_token()
            store.create_verification_token(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=now + timedelta(seconds=self.verification_ttl_seconds),
                now=now,
            )
            link_line = (
                f"Verification link: {self._public_app_url}/verify-email?token={raw_token}\n\n"
                if self._public_app_url
                else ""
            )
            try:
                self._email.send(
                    EmailDispatch(
                        to_email=user.email,
                        subject="Verify your Signary account email",
                        text_body=(
                            f"Hello {user.display_name},\n\n"
                            "Use the verification code below in Signary to verify your email address:\n\n"
                            f"{raw_token}\n\n"
                            f"{link_line}"
                            "If you did not request this, you can safely ignore this email."
                        ),
                    )
                )
            except EmailProviderUnconfiguredError as exc:
                raise AuthUnavailable("email_provider_unconfigured", str(exc)) from exc
            except EmailDeliveryError as exc:
                raise AuthUnavailable("email_delivery_failed", "Failed to send verification email.") from exc
            self._audit_event("auth_email_verification_request", "dispatched", userId=user.id)
        else:
            self._audit_event("auth_email_verification_request", "accepted_noop", emailDigest=email_key)

        return {
            "accepted": True,
            "message": "If an unverified account matches that email, verification instructions have been sent.",
        }

    def confirm_email_verification(self, body: VerificationConfirmRequest) -> dict:
        store = self._require_store()
        now = self._now()
        token_hash = OpaqueTokenService.hash_token(body.token.strip())
        user = store.consume_verification_token(token_hash=token_hash, now=now)
        if user is None:
            raise InvalidRequest("Verification token is invalid or has expired.")
        self._audit_event("auth_email_verification_confirm", "verified", userId=user.id)
        return {"verified": True, "user": serialize_user(user)}

    def request_password_reset(self, body: PasswordResetRequestBody, *, client_ip: str | None) -> dict:
        store = self._require_store()
        now = self._now()
        ip_key = _digest(client_ip or "unknown")
        self._enforce_rate_limit(
            store, bucket=f"reset:ip:{ip_key}", limit=8, window_seconds=900, block_seconds=300, now=now
        )

        if not self._email.is_configured():
            raise AuthUnavailable(
                "email_provider_unconfigured",
                "Password recovery email delivery is not configured on this server.",
            )

        try:
            email = normalize_email(body.email)
        except EmailPolicyError as exc:
            raise InvalidRequest(str(exc)) from exc

        email_key = _digest(email)
        self._enforce_rate_limit(
            store, bucket=f"reset:acct:{email_key}", limit=3, window_seconds=900, block_seconds=300, now=now
        )

        user = store.get_user_by_email(email)
        if user and user.status == "active":
            raw_token, token_hash = OpaqueTokenService.mint_token()
            store.create_password_reset_token(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=now + timedelta(seconds=self.reset_ttl_seconds),
                now=now,
            )
            link_line = (
                f"Reset link: {self._public_app_url}/reset-password?token={raw_token}\n\n"
                if self._public_app_url
                else ""
            )
            try:
                self._email.send(
                    EmailDispatch(
                        to_email=user.email,
                        subject="Signary password reset instructions",
                        text_body=(
                            f"Hello {user.display_name},\n\n"
                            "Use the single-use recovery code below to reset your Signary password "
                            "(expires in 15 minutes):\n\n"
                            f"{raw_token}\n\n"
                            f"{link_line}"
                            "If you did not request a password reset, you can safely ignore this message."
                        ),
                    )
                )
            except EmailProviderUnconfiguredError as exc:
                raise AuthUnavailable("email_provider_unconfigured", str(exc)) from exc
            except EmailDeliveryError as exc:
                raise AuthUnavailable("email_delivery_failed", "Failed to send password reset email.") from exc
            self._audit_event("auth_password_reset_request", "dispatched", userId=user.id)
        else:
            self._audit_event("auth_password_reset_request", "accepted_noop", emailDigest=email_key)

        return {
            "accepted": True,
            "message": "If an account matching that email exists, password reset instructions have been sent.",
        }

    def confirm_password_reset(self, body: PasswordResetConfirmRequest, *, client_ip: str | None) -> dict:
        store = self._require_store()
        now = self._now()
        ip_key = _digest(client_ip or "unknown")
        self._enforce_rate_limit(
            store, bucket=f"reset_confirm:ip:{ip_key}", limit=10, window_seconds=900, block_seconds=300, now=now
        )

        try:
            validate_password_policy(body.new_password)
        except PasswordPolicyError as exc:
            raise InvalidRequest(str(exc)) from exc

        new_hash = self._hasher.hash_password(body.new_password)
        token_hash = OpaqueTokenService.hash_token(body.token.strip())
        user = store.consume_password_reset_token(
            token_hash=token_hash,
            new_password_hash=new_hash,
            now=now,
        )
        if user is None:
            self._audit_event("auth_password_reset_confirm", "denied_invalid_or_expired")
            raise InvalidRequest("Recovery token is invalid or has expired.")

        self._audit_event("auth_password_reset_confirm", "reset_completed", userId=user.id)
        return {"reset": True}

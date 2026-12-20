"""Cryptographic primitives and policy helpers for Signary identity."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from email_validator import EmailNotValidError, validate_email

_PASSWORD_UPPER_RE = re.compile(r"[A-Z]")
_PASSWORD_LOWER_RE = re.compile(r"[a-z]")
_PASSWORD_DIGIT_RE = re.compile(r"\d")

_COMMON_WEAK_PASSWORDS = frozenset(
    {
        "password123",
        "password1234",
        "1234567890",
        "qwerty1234",
        "signary123",
        "admin12345",
        "letmein123",
        "welcome123",
    }
)


class PasswordPolicyError(ValueError):
    """Raised when a candidate password fails security policy checks."""


class EmailPolicyError(ValueError):
    """Raised when an email address is syntactically invalid or unsafe."""


class AccessTokenError(ValueError):
    """Raised when an access token is invalid, malformed, or expired."""


@dataclass(frozen=True)
class AccessTokenClaims:
    """Validated claims parsed from a Signary access JWT."""

    user_id: str
    session_id: str
    email_verified: bool
    token_id: str
    issued_at: datetime
    expires_at: datetime


def normalize_email(raw_email: str) -> str:
    """Validate and canonicalize an email address without DNS lookups."""
    if not isinstance(raw_email, str):
        raise EmailPolicyError("Email address must be text.")
    candidate = raw_email.strip()
    if not candidate or len(candidate) > 254 or any(ord(ch) < 32 for ch in candidate):
        raise EmailPolicyError("Enter a valid email address.")
    try:
        info = validate_email(candidate, check_deliverability=False)
    except EmailNotValidError as exc:
        raise EmailPolicyError("Enter a valid email address.") from exc
    return info.normalized.lower()


def validate_display_name(raw_name: str) -> str:
    """Trim and sanitize display name without control characters."""
    if not isinstance(raw_name, str):
        raise ValueError("Display name must be text.")
    cleaned = " ".join(raw_name.strip().split())
    if len(cleaned) < 2 or len(cleaned) > 80:
        raise ValueError("Display name must be between 2 and 80 characters.")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise ValueError("Display name contains unsupported control characters.")
    return cleaned


def validate_password_policy(
    password: str,
    *,
    email: str | None = None,
    display_name: str | None = None,
) -> None:
    """Enforce password strength requirements consistently across registration and resets."""
    if not isinstance(password, str):
        raise PasswordPolicyError("Password must be text.")
    if "\x00" in password:
        raise PasswordPolicyError("Password contains invalid characters.")
    if len(password) < 10:
        raise PasswordPolicyError("Password must be at least 10 characters long.")
    if len(password) > 128:
        raise PasswordPolicyError("Password must not exceed 128 characters.")
    if not _PASSWORD_UPPER_RE.search(password):
        raise PasswordPolicyError("Password must contain at least one uppercase letter.")
    if not _PASSWORD_LOWER_RE.search(password):
        raise PasswordPolicyError("Password must contain at least one lowercase letter.")
    if not _PASSWORD_DIGIT_RE.search(password):
        raise PasswordPolicyError("Password must contain at least one digit.")

    lowered = password.lower()
    if lowered in _COMMON_WEAK_PASSWORDS:
        raise PasswordPolicyError("Choose a stronger, less common password.")
    if email:
        local_part = email.split("@", 1)[0].strip().lower()
        if len(local_part) >= 4 and local_part in lowered:
            raise PasswordPolicyError("Password must not contain your email address.")
    if display_name:
        compact_name = display_name.strip().lower().replace(" ", "")
        if len(compact_name) >= 4 and compact_name in lowered.replace(" ", ""):
            raise PasswordPolicyError("Password must not contain your display name.")


class Argon2PasswordHasher:
    """Argon2id wrapper with dummy verification to keep unknown-email logins constant-work."""

    def __init__(
        self,
        *,
        time_cost: int = 3,
        memory_cost: int = 65536,
        parallelism: int = 2,
    ) -> None:
        self._hasher = PasswordHasher(
            time_cost=time_cost,
            memory_cost=memory_cost,
            parallelism=parallelism,
            hash_len=32,
            salt_len=16,
            type=Type.ID,
        )
        # Precomputed once per instance so unknown accounts pay identical Argon2id cost.
        self._dummy_hash = self._hasher.hash("Signary-Dummy-Timing-Guard-99!")

    def hash_password(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify_password(self, password_hash: str, candidate: str) -> bool:
        if not password_hash or not candidate or "\x00" in candidate:
            self.dummy_verify(candidate or "x")
            return False
        try:
            return bool(self._hasher.verify(password_hash, candidate))
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    def needs_rehash(self, password_hash: str) -> bool:
        try:
            return bool(self._hasher.check_needs_rehash(password_hash))
        except InvalidHashError:
            return True

    def dummy_verify(self, candidate: str) -> None:
        try:
            self._hasher.verify(self._dummy_hash, candidate)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            pass


class OpaqueTokenService:
    """Generates high-entropy opaque tokens and stores only SHA-256 digests server-side."""

    @staticmethod
    def mint_token() -> tuple[str, str]:
        prefix = secrets.token_urlsafe(12)
        secret = secrets.token_urlsafe(32)
        raw = f"{prefix}.{secret}"
        return raw, OpaqueTokenService.hash_token(raw)

    @staticmethod
    def hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @staticmethod
    def constant_time_equals(expected: str, provided: str) -> bool:
        return hmac.compare_digest(expected.encode("utf-8"), provided.encode("utf-8"))


class AccessTokenService:
    """Signs and verifies short-lived HS256 JWT access tokens bound to a live session."""

    ISSUER = "signary-identity"
    AUDIENCE = "signary-clients"

    def __init__(
        self,
        secret: str,
        *,
        ttl_seconds: int = 900,
        now_fn=None,
    ) -> None:
        if len(secret.encode("utf-8")) < 32:
            raise ValueError("JWT signing secret must be at least 32 bytes.")
        self._secret = secret
        self.ttl_seconds = max(60, int(ttl_seconds))
        self._now_fn = now_fn

    def issue(
        self,
        *,
        user_id: str,
        session_id: str,
        email_verified: bool,
        now: datetime | None = None,
    ) -> tuple[str, int]:
        issued = now or datetime.now(timezone.utc)
        expires = issued + timedelta(seconds=self.ttl_seconds)
        jti = secrets.token_hex(16)
        payload = {
            "sub": user_id,
            "sid": session_id,
            "ver": bool(email_verified),
            "jti": jti,
            "iss": self.ISSUER,
            "aud": self.AUDIENCE,
            "iat": int(issued.timestamp()),
            "exp": int(expires.timestamp()),
        }
        token = jwt.encode(payload, self._secret, algorithm="HS256")
        return token, self.ttl_seconds

    def decode(self, token: str, *, now: datetime | None = None) -> AccessTokenClaims:
        if not token or len(token) > 4096:
            raise AccessTokenError("Malformed access token.")
        effective_now = now or (self._now_fn() if self._now_fn is not None else None)
        use_clock_override = self._now_fn is not None
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=["HS256"],
                issuer=self.ISSUER,
                audience=self.AUDIENCE,
                options={
                    "require": ["sub", "sid", "jti", "iat", "exp", "iss", "aud"],
                    "verify_exp": not use_clock_override,
                    "verify_iat": not use_clock_override,
                },
                leeway=5,
            )
        except jwt.ExpiredSignatureError as exc:
            raise AccessTokenError("Access token expired.") from exc
        except jwt.PyJWTError as exc:
            raise AccessTokenError("Invalid access token.") from exc

        issued_at = datetime.fromtimestamp(int(payload["iat"]), tz=timezone.utc)
        expires_at = datetime.fromtimestamp(int(payload["exp"]), tz=timezone.utc)
        if effective_now is not None:
            if issued_at > effective_now + timedelta(seconds=5):
                raise AccessTokenError("Invalid access token.")
            if expires_at <= effective_now:
                raise AccessTokenError("Access token expired.")

        return AccessTokenClaims(
            user_id=str(payload["sub"]),
            session_id=str(payload["sid"]),
            email_verified=bool(payload.get("ver", False)),
            token_id=str(payload["jti"]),
            issued_at=issued_at,
            expires_at=expires_at,
        )

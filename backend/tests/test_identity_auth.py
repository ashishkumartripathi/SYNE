"""Comprehensive identity, session lifecycle, security, and migration tests (Mission 01)."""

from __future__ import annotations

import os
import shutil
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.auth import (
    AccessTokenService,
    Argon2PasswordHasher,
    AuthService,
    PostgresIdentityStore,
    UnconfiguredEmailDeliveryProvider,
)
from app.auth.email_provider import EmailDispatch
from app.auth.security import OpaqueTokenService, PasswordPolicyError, validate_password_policy
from app.auth.store import (
    ActionTokenRecord,
    DuplicateAccountError,
    RateLimitResult,
    ReplayDetectedError,
    SessionRecord,
    UserRecord,
)
from app.config import Settings
from app.main import create_app
from app.privacy_audit import SecurityAuditLog
from app.services import RecognitionService


class InMemoryIdentityStore:
    """Hermetic thread-safe IdentityStore test double for CI when PostgreSQL DSN is unset."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.users: dict[str, UserRecord] = {}
        self.email_index: dict[str, str] = {}
        self.sessions: dict[str, SessionRecord] = {}
        self.verif_tokens: dict[str, ActionTokenRecord] = {}
        self.reset_tokens: dict[str, ActionTokenRecord] = {}
        self.rate_limits: dict[str, tuple[datetime, int, datetime | None]] = {}

    def ensure_migrated(self) -> list[str]:
        return ["001_identity_schema"]

    def ping(self) -> bool:
        return True

    def close(self) -> None:
        return None

    def create_user(
        self,
        *,
        email: str,
        display_name: str,
        password_hash: str,
        now: datetime,
    ) -> UserRecord:
        with self._lock:
            key = email.lower()
            if key in self.email_index:
                raise DuplicateAccountError("Duplicate email")
            uid = str(uuid.uuid4())
            rec = UserRecord(
                id=uid,
                email=email,
                display_name=display_name,
                password_hash=password_hash,
                status="active",
                preferred_hand="unspecified",
                bio="",
                email_verified_at=None,
                created_at=now,
                updated_at=now,
            )
            self.users[uid] = rec
            self.email_index[key] = uid
            return rec

    def get_user_by_email(self, email: str) -> UserRecord | None:
        with self._lock:
            uid = self.email_index.get(email.lower())
            return self.users.get(uid) if uid else None

    def get_user_by_id(self, user_id: str) -> UserRecord | None:
        with self._lock:
            return self.users.get(user_id)

    def update_user_profile(
        self,
        user_id: str,
        *,
        display_name: str | None = None,
        preferred_hand: str | None = None,
        bio: str | None = None,
        now: datetime,
    ) -> UserRecord | None:
        with self._lock:
            cur = self.users.get(user_id)
            if cur is None:
                return None
            nxt = UserRecord(
                id=cur.id,
                email=cur.email,
                display_name=display_name if display_name is not None else cur.display_name,
                password_hash=cur.password_hash,
                status=cur.status,
                preferred_hand=preferred_hand if preferred_hand is not None else cur.preferred_hand,
                bio=bio if bio is not None else cur.bio,
                email_verified_at=cur.email_verified_at,
                created_at=cur.created_at,
                updated_at=now,
            )
            self.users[user_id] = nxt
            return nxt

    def update_user_password(self, user_id: str, *, password_hash: str, now: datetime) -> UserRecord | None:
        with self._lock:
            cur = self.users.get(user_id)
            if cur is None:
                return None
            nxt = UserRecord(
                id=cur.id,
                email=cur.email,
                display_name=cur.display_name,
                password_hash=password_hash,
                status=cur.status,
                preferred_hand=cur.preferred_hand,
                bio=cur.bio,
                email_verified_at=cur.email_verified_at,
                created_at=cur.created_at,
                updated_at=now,
            )
            self.users[user_id] = nxt
            return nxt

    def mark_email_verified(self, user_id: str, *, verified_at: datetime) -> UserRecord | None:
        with self._lock:
            cur = self.users.get(user_id)
            if cur is None:
                return None
            nxt = UserRecord(
                id=cur.id,
                email=cur.email,
                display_name=cur.display_name,
                password_hash=cur.password_hash,
                status=cur.status,
                preferred_hand=cur.preferred_hand,
                bio=cur.bio,
                email_verified_at=cur.email_verified_at or verified_at,
                created_at=cur.created_at,
                updated_at=verified_at,
            )
            self.users[user_id] = nxt
            return nxt

    def disable_user(self, user_id: str) -> None:
        with self._lock:
            cur = self.users[user_id]
            self.users[user_id] = UserRecord(
                id=cur.id,
                email=cur.email,
                display_name=cur.display_name,
                password_hash=cur.password_hash,
                status="disabled",
                preferred_hand=cur.preferred_hand,
                bio=cur.bio,
                email_verified_at=cur.email_verified_at,
                created_at=cur.created_at,
                updated_at=cur.updated_at,
            )

    def create_session(
        self,
        *,
        session_id: str,
        user_id: str,
        family_id: str,
        refresh_token_hash: str,
        device_name: str,
        platform: str,
        ip_prefix: str | None,
        expires_at: datetime,
        now: datetime,
    ) -> SessionRecord:
        with self._lock:
            rec = SessionRecord(
                id=session_id,
                user_id=user_id,
                family_id=family_id,
                refresh_token_hash=refresh_token_hash,
                previous_token_hash=None,
                device_name=device_name,
                platform=platform,
                ip_prefix=ip_prefix,
                expires_at=expires_at,
                last_used_at=now,
                revoked_at=None,
                revoke_reason=None,
                created_at=now,
            )
            self.sessions[session_id] = rec
            return rec

    def get_session_by_id(self, session_id: str) -> SessionRecord | None:
        with self._lock:
            return self.sessions.get(session_id)

    def list_sessions_for_user(self, user_id: str, *, now: datetime) -> list[SessionRecord]:
        with self._lock:
            items = [
                s
                for s in self.sessions.values()
                if s.user_id == user_id and s.revoked_at is None and s.expires_at > now
            ]
            return sorted(items, key=lambda s: s.last_used_at, reverse=True)

    def rotate_refresh_session(
        self,
        *,
        presented_token_hash: str,
        new_refresh_token_hash: str,
        new_expires_at: datetime,
        now: datetime,
    ) -> tuple[SessionRecord, UserRecord] | None:
        with self._lock:
            target = next(
                (
                    s
                    for s in self.sessions.values()
                    if s.refresh_token_hash == presented_token_hash
                    or s.previous_token_hash == presented_token_hash
                ),
                None,
            )
            if target is None:
                return None
            if target.revoked_at is not None or target.previous_token_hash == presented_token_hash:
                for sid, s in list(self.sessions.items()):
                    if s.family_id == target.family_id:
                        self.sessions[sid] = SessionRecord(
                            id=s.id,
                            user_id=s.user_id,
                            family_id=s.family_id,
                            refresh_token_hash=s.refresh_token_hash,
                            previous_token_hash=s.previous_token_hash,
                            device_name=s.device_name,
                            platform=s.platform,
                            ip_prefix=s.ip_prefix,
                            expires_at=s.expires_at,
                            last_used_at=s.last_used_at,
                            revoked_at=s.revoked_at or now,
                            revoke_reason=s.revoke_reason or "refresh_token_reuse_detected",
                            created_at=s.created_at,
                        )
                raise ReplayDetectedError("Replay detected")
            if target.expires_at <= now:
                self.sessions[target.id] = SessionRecord(
                    id=target.id,
                    user_id=target.user_id,
                    family_id=target.family_id,
                    refresh_token_hash=target.refresh_token_hash,
                    previous_token_hash=target.previous_token_hash,
                    device_name=target.device_name,
                    platform=target.platform,
                    ip_prefix=target.ip_prefix,
                    expires_at=target.expires_at,
                    last_used_at=target.last_used_at,
                    revoked_at=now,
                    revoke_reason="expired",
                    created_at=target.created_at,
                )
                return None
            user = self.users.get(target.user_id)
            if not user or user.status != "active":
                return None
            updated = SessionRecord(
                id=target.id,
                user_id=target.user_id,
                family_id=target.family_id,
                refresh_token_hash=new_refresh_token_hash,
                previous_token_hash=target.refresh_token_hash,
                device_name=target.device_name,
                platform=target.platform,
                ip_prefix=target.ip_prefix,
                expires_at=new_expires_at,
                last_used_at=now,
                revoked_at=None,
                revoke_reason=None,
                created_at=target.created_at,
            )
            self.sessions[target.id] = updated
            return updated, user

    def revoke_session(self, *, session_id: str, user_id: str, reason: str, now: datetime) -> bool:
        with self._lock:
            s = self.sessions.get(session_id)
            if not s or s.user_id != user_id or s.revoked_at is not None:
                return False
            self.sessions[session_id] = SessionRecord(
                id=s.id,
                user_id=s.user_id,
                family_id=s.family_id,
                refresh_token_hash=s.refresh_token_hash,
                previous_token_hash=s.previous_token_hash,
                device_name=s.device_name,
                platform=s.platform,
                ip_prefix=s.ip_prefix,
                expires_at=s.expires_at,
                last_used_at=s.last_used_at,
                revoked_at=now,
                revoke_reason=reason,
                created_at=s.created_at,
            )
            return True

    def revoke_all_user_sessions(
        self,
        *,
        user_id: str,
        reason: str,
        now: datetime,
        exclude_session_id: str | None = None,
    ) -> int:
        with self._lock:
            count = 0
            for sid, s in list(self.sessions.items()):
                if s.user_id == user_id and sid != exclude_session_id and s.revoked_at is None:
                    self.sessions[sid] = SessionRecord(
                        id=s.id,
                        user_id=s.user_id,
                        family_id=s.family_id,
                        refresh_token_hash=s.refresh_token_hash,
                        previous_token_hash=s.previous_token_hash,
                        device_name=s.device_name,
                        platform=s.platform,
                        ip_prefix=s.ip_prefix,
                        expires_at=s.expires_at,
                        last_used_at=s.last_used_at,
                        revoked_at=now,
                        revoke_reason=reason,
                        created_at=s.created_at,
                    )
                    count += 1
            return count

    def create_verification_token(
        self,
        *,
        user_id: str,
        token_hash: str,
        expires_at: datetime,
        now: datetime,
    ) -> ActionTokenRecord:
        with self._lock:
            rec = ActionTokenRecord(
                id=str(uuid.uuid4()),
                user_id=user_id,
                token_hash=token_hash,
                expires_at=expires_at,
                consumed_at=None,
                created_at=now,
            )
            self.verif_tokens[token_hash] = rec
            return rec

    def consume_verification_token(self, *, token_hash: str, now: datetime) -> UserRecord | None:
        with self._lock:
            tok = self.verif_tokens.get(token_hash)
            if not tok or tok.consumed_at is not None or tok.expires_at <= now:
                return None
            self.verif_tokens[token_hash] = ActionTokenRecord(
                id=tok.id,
                user_id=tok.user_id,
                token_hash=tok.token_hash,
                expires_at=tok.expires_at,
                consumed_at=now,
                created_at=tok.created_at,
            )
            cur = self.users.get(tok.user_id)
            if not cur:
                return None
            nxt = UserRecord(
                id=cur.id,
                email=cur.email,
                display_name=cur.display_name,
                password_hash=cur.password_hash,
                status=cur.status,
                preferred_hand=cur.preferred_hand,
                bio=cur.bio,
                email_verified_at=cur.email_verified_at or now,
                created_at=cur.created_at,
                updated_at=now,
            )
            self.users[cur.id] = nxt
            return nxt

    def create_password_reset_token(
        self,
        *,
        user_id: str,
        token_hash: str,
        expires_at: datetime,
        now: datetime,
    ) -> ActionTokenRecord:
        with self._lock:
            rec = ActionTokenRecord(
                id=str(uuid.uuid4()),
                user_id=user_id,
                token_hash=token_hash,
                expires_at=expires_at,
                consumed_at=None,
                created_at=now,
            )
            self.reset_tokens[token_hash] = rec
            return rec

    def consume_password_reset_token(
        self,
        *,
        token_hash: str,
        new_password_hash: str,
        now: datetime,
    ) -> UserRecord | None:
        with self._lock:
            tok = self.reset_tokens.get(token_hash)
            if not tok or tok.consumed_at is not None or tok.expires_at <= now:
                return None
            cur = self.users.get(tok.user_id)
            if not cur or cur.status != "active":
                return None
            self.reset_tokens[token_hash] = ActionTokenRecord(
                id=tok.id,
                user_id=tok.user_id,
                token_hash=tok.token_hash,
                expires_at=tok.expires_at,
                consumed_at=now,
                created_at=tok.created_at,
            )
            nxt = UserRecord(
                id=cur.id,
                email=cur.email,
                display_name=cur.display_name,
                password_hash=new_password_hash,
                status=cur.status,
                preferred_hand=cur.preferred_hand,
                bio=cur.bio,
                email_verified_at=cur.email_verified_at,
                created_at=cur.created_at,
                updated_at=now,
            )
            self.users[cur.id] = nxt
            for sid, s in list(self.sessions.items()):
                if s.user_id == cur.id and s.revoked_at is None:
                    self.sessions[sid] = SessionRecord(
                        id=s.id,
                        user_id=s.user_id,
                        family_id=s.family_id,
                        refresh_token_hash=s.refresh_token_hash,
                        previous_token_hash=s.previous_token_hash,
                        device_name=s.device_name,
                        platform=s.platform,
                        ip_prefix=s.ip_prefix,
                        expires_at=s.expires_at,
                        last_used_at=s.last_used_at,
                        revoked_at=now,
                        revoke_reason="password_reset",
                        created_at=s.created_at,
                    )
            return nxt

    def check_and_increment_rate_limit(
        self,
        *,
        bucket_key: str,
        limit: int,
        window_seconds: int,
        block_seconds: int,
        now: datetime,
    ) -> RateLimitResult:
        with self._lock:
            win_start, hits, blocked_until = self.rate_limits.get(bucket_key, (now, 0, None))
            if blocked_until and blocked_until > now:
                return RateLimitResult(allowed=False, retry_after_seconds=max(1, int((blocked_until - now).total_seconds())))
            if (now - win_start).total_seconds() >= window_seconds:
                win_start = now
                hits = 0
                blocked_until = None
            hits += 1
            if hits > limit:
                blocked_until = now + timedelta(seconds=block_seconds)
                self.rate_limits[bucket_key] = (win_start, hits, blocked_until)
                return RateLimitResult(allowed=False, retry_after_seconds=block_seconds)
            self.rate_limits[bucket_key] = (win_start, hits, None)
            return RateLimitResult(allowed=True, retry_after_seconds=0)


class MemoryEmailDeliveryProvider:
    def __init__(self) -> None:
        self.sent: list[EmailDispatch] = []

    def is_configured(self) -> bool:
        return True

    def send(self, dispatch: EmailDispatch) -> None:
        self.sent.append(dispatch)


class MutableClock:
    def __init__(self, start: datetime | None = None) -> None:
        self.current = start or datetime.now(timezone.utc)

    def __call__(self) -> datetime:
        return self.current

    def advance(self, **kwargs: int) -> None:
        self.current = self.current + timedelta(**kwargs)


class _StubService:
    def start(self) -> None:
        return None

    def stop(self) -> None:
        return None

    def health(self) -> dict:
        return {"status": "ok"}


def _build_test_harness(
    tmp_path: Path,
    *,
    email_provider=None,
    disable_rate_limits: bool = False,
    access_ttl: int = 300,
    refresh_ttl: int = 3600,
):
    store = InMemoryIdentityStore()
    clock = MutableClock()
    audit_root = tmp_path / "data"
    audit_path = audit_root / "audit" / "security_audit.jsonl"
    audit_log = SecurityAuditLog(audit_root)
    hasher = Argon2PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)
    tokens = AccessTokenService(
        "test-jwt-secret-key-must-be-at-least-32-bytes-long",
        ttl_seconds=access_ttl,
        now_fn=clock,
    )
    auth_svc = AuthService(
        store=store,
        token_service=tokens,
        password_hasher=hasher,
        email_provider=email_provider or UnconfiguredEmailDeliveryProvider(),
        audit_log=audit_log,
        refresh_ttl_seconds=refresh_ttl,
        now_fn=clock,
        public_app_url="https://signary.local",
        disable_rate_limits=disable_rate_limits,
    )
    src_models = Path(__file__).resolve().parent.parent / "models"
    dst_models = tmp_path / "models"
    shutil.copytree(src_models, dst_models)
    cfg = Settings(model_dir=dst_models, data_dir=tmp_path / "data", inference_workers=1)
    app = create_app(settings=cfg, service=_StubService(), auth_service=auth_svc)  # type: ignore[arg-type]
    return TestClient(app), store, clock, audit_path


def test_argon2id_hashing_and_password_policy():
    hasher = Argon2PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)
    raw = "StrongSignaryPass9!"
    hashed = hasher.hash_password(raw)
    assert hashed.startswith("$argon2id$")
    assert raw not in hashed
    assert hasher.verify_password(hashed, raw) is True
    assert hasher.verify_password(hashed, "WrongPassword9!") is False

    for bad in ("short", "alllowercase12", "ALLUPPERCASE12", "NoDigitsHere!!", "alice.test9A!"):
        with pytest.raises(PasswordPolicyError):
            validate_password_policy(bad, email="alice.test@example.com", display_name="Alice Test")


def test_fail_closed_when_database_unconfigured(tmp_path: Path):
    src_models = Path(__file__).resolve().parent.parent / "models"
    dst_models = tmp_path / "models"
    shutil.copytree(src_models, dst_models)
    cfg = Settings(model_dir=dst_models, data_dir=tmp_path / "data", database_url="", inference_workers=1)
    app = create_app(settings=cfg, service=_StubService())  # type: ignore[arg-type]
    with TestClient(app) as client:
        status_res = client.get("/api/v1/auth/status")
        assert status_res.status_code == 200
        assert status_res.json()["databaseConfigured"] is False

        reg_res = client.post(
            "/api/v1/auth/register",
            json={
                "email": "user@example.com",
                "password": "ValidPassword99!",
                "displayName": "Test User",
            },
        )
        assert reg_res.status_code == 503
        assert reg_res.json()["error"]["code"] == "auth_database_unconfigured"


def test_registration_duplicate_rejection_and_cross_platform_login(tmp_path: Path):
    client, store, _, audit_path = _build_test_harness(tmp_path)
    with client:
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "  Alice@Example.COM ",
                "password": "SignarySecure99!",
                "displayName": "  Alice   Tester ",
                "deviceName": "Pixel 8 Pro",
                "platform": "android_native",
            },
        )
        assert reg.status_code == 201
        android_payload = reg.json()
        assert android_payload["user"]["email"] == "alice@example.com"
        assert android_payload["user"]["displayName"] == "Alice Tester"
        assert android_payload["user"]["emailVerified"] is False
        assert android_payload["session"]["platform"] == "android_native"

        stored = store.get_user_by_email("alice@example.com")
        assert stored is not None
        assert stored.password_hash.startswith("$argon2id$")
        assert "SignarySecure99!" not in stored.password_hash

        # Duplicate registration rejected safely with generic message
        dup = client.post(
            "/api/v1/auth/register",
            json={
                "email": "alice@example.com",
                "password": "OtherPassword99!",
                "displayName": "Someone Else",
            },
        )
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "account_conflict"

        # Same user logs in from Windows Desktop -> creates second independent session
        win_login = client.post(
            "/api/v1/auth/login",
            json={
                "email": "alice@example.com",
                "password": "SignarySecure99!",
                "deviceName": "Windows Workstation",
                "platform": "windows_tauri",
            },
        )
        assert win_login.status_code == 200
        win_payload = win_login.json()
        assert win_payload["user"]["id"] == android_payload["user"]["id"]
        assert win_payload["session"]["id"] != android_payload["session"]["id"]
        assert win_payload["session"]["platform"] == "windows_tauri"

        # Shared profile updated on Windows immediately visible on Android
        patch = client.patch(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {win_payload['accessToken']}"},
            json={"displayName": "Alice Signer", "preferredHand": "left", "bio": "Daily ISL practice"},
        )
        assert patch.status_code == 200
        assert patch.json()["user"]["displayName"] == "Alice Signer"

        me_android = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {android_payload['accessToken']}"},
        )
        assert me_android.status_code == 200
        assert me_android.json()["user"]["displayName"] == "Alice Signer"
        assert me_android.json()["user"]["preferredHand"] == "left"
        assert me_android.json()["user"]["bio"] == "Daily ISL practice"

        sessions = client.get(
            "/api/v1/auth/sessions",
            headers={"Authorization": f"Bearer {android_payload['accessToken']}"},
        )
        assert sessions.status_code == 200
        assert len(sessions.json()["sessions"]) == 2

        # Authenticated password change revokes other sessions while keeping caller alive
        pw_change = client.post(
            "/api/v1/auth/password/change",
            headers={"Authorization": f"Bearer {win_payload['accessToken']}"},
            json={
                "currentPassword": "SignarySecure99!",
                "newPassword": "SignaryRotated99!",
                "revokeOtherSessions": True,
            },
        )
        assert pw_change.status_code == 200
        assert pw_change.json()["revokedOtherSessions"] == 1
        assert (
            client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {android_payload['accessToken']}"},
            ).status_code
            == 401
        )
        assert (
            client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {win_payload['accessToken']}"},
            ).status_code
            == 200
        )

    audit_text = audit_path.read_text(encoding="utf-8")
    assert "SignarySecure99!" not in audit_text
    assert "SignaryRotated99!" not in audit_text
    assert android_payload["refreshToken"] not in audit_text
    assert win_payload["accessToken"] not in audit_text


def test_invalid_credentials_generic_and_user_isolation(tmp_path: Path):
    client, store, _, _ = _build_test_harness(tmp_path, disable_rate_limits=True)
    with client:
        r1 = client.post(
            "/api/v1/auth/register",
            json={"email": "bob@example.com", "password": "BobPassword99!", "displayName": "Bob User"},
        ).json()
        r2 = client.post(
            "/api/v1/auth/register",
            json={"email": "carol@example.com", "password": "ForestRiver99!", "displayName": "Carol User"},
        ).json()

        bad_pw = client.post(
            "/api/v1/auth/login",
            json={"email": "bob@example.com", "password": "WrongPassword99!"},
        )
        unknown_email = client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.com", "password": "WrongPassword99!"},
        )
        store.disable_user(r2["user"]["id"])
        disabled = client.post(
            "/api/v1/auth/login",
            json={"email": "carol@example.com", "password": "ForestRiver99!"},
        )
        assert bad_pw.status_code == unknown_email.status_code == disabled.status_code == 401
        assert (
            bad_pw.json()["error"]["message"]
            == unknown_email.json()["error"]["message"]
            == disabled.json()["error"]["message"]
        )

        # User Bob cannot revoke User Carol's session ID
        cross = client.delete(
            f"/api/v1/auth/sessions/{r2['session']['id']}",
            headers={"Authorization": f"Bearer {r1['accessToken']}"},
        )
        assert cross.status_code == 404


def test_refresh_rotation_replay_detection_expiry_and_logout(tmp_path: Path):
    client, _, clock, _ = _build_test_harness(tmp_path, access_ttl=120, refresh_ttl=600)
    with client:
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": "rot@example.com", "password": "RotatePass99!", "displayName": "Rotate User"},
        ).json()
        refresh1 = reg["refreshToken"]
        access1 = reg["accessToken"]

        # Rotate once -> produces refresh2
        refreshed = client.post("/api/v1/auth/refresh", json={"refreshToken": refresh1})
        assert refreshed.status_code == 200
        refresh2 = refreshed.json()["refreshToken"]
        access2 = refreshed.json()["accessToken"]
        assert refresh2 != refresh1

        # Replaying old refresh1 MUST revoke the entire family
        replay = client.post("/api/v1/auth/refresh", json={"refreshToken": refresh1})
        assert replay.status_code == 401
        assert replay.json()["error"]["code"] == "session_revoked"

        # Current refresh2 and access2 are also dead after replay detection
        after_replay_ref = client.post("/api/v1/auth/refresh", json={"refreshToken": refresh2})
        assert after_replay_ref.status_code == 401
        after_replay_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access2}"})
        assert after_replay_me.status_code == 401

        # New session for expiry + logout tests
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "rot@example.com", "password": "RotatePass99!"},
        ).json()
        # Advance clock past access TTL -> access rejected
        clock.advance(seconds=180)
        expired_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {login_res['accessToken']}"})
        assert expired_me.status_code == 401
        assert expired_me.json()["error"]["code"] == "token_expired"

        # Refresh succeeds before refresh TTL
        r_ok = client.post("/api/v1/auth/refresh", json={"refreshToken": login_res["refreshToken"]})
        assert r_ok.status_code == 200
        active_access = r_ok.json()["accessToken"]

        # Logout revokes session immediately (old un-expired access token rejected right away)
        out = client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {active_access}"},
            json={"allDevices": False},
        )
        assert out.status_code == 200
        post_logout = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {active_access}"})
        assert post_logout.status_code == 401
        assert post_logout.json()["error"]["code"] == "session_revoked"


def test_cookie_csrf_protection_and_rate_limiting(tmp_path: Path):
    client, _, _, _ = _build_test_harness(tmp_path, disable_rate_limits=False)
    with client:
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "cookie@example.com",
                "password": "VaultShield99!",
                "displayName": "Cookie User",
                "issueCookie": True,
            },
        )
        assert reg.status_code == 201
        csrf = reg.json()["csrfToken"]
        assert reg.cookies.get("signary_access")
        assert reg.cookies.get("signary_csrf") == csrf

        # Missing CSRF header fails on state-changing cookie endpoint
        no_csrf = client.patch("/api/v1/auth/me", json={"displayName": "Hacked"})
        assert no_csrf.status_code == 403
        assert no_csrf.json()["error"]["code"] == "csrf_required"

        # Matching CSRF header succeeds
        ok_csrf = client.patch(
            "/api/v1/auth/me",
            headers={"X-CSRF-Token": csrf},
            json={"displayName": "Cookie Safe"},
        )
        assert ok_csrf.status_code == 200
        assert ok_csrf.headers.get("X-Content-Type-Options") == "nosniff"
        assert ok_csrf.headers.get("X-Frame-Options") == "SAMEORIGIN"

        # Cookie logout without CSRF must fail; with CSRF succeeds and clears auth cookies
        bad_logout = client.post("/api/v1/auth/logout", json={"allDevices": False})
        assert bad_logout.status_code == 403
        ok_logout = client.post(
            "/api/v1/auth/logout",
            headers={"X-CSRF-Token": csrf},
            json={"allDevices": False},
        )
        assert ok_logout.status_code == 200
        assert not client.cookies.get("signary_access")

        # Extra unpermitted fields rejected without leaking password
        extra_res = client.post(
            "/api/v1/auth/register",
            json={
                "email": "extra@example.com",
                "password": "VaultShield99!",
                "displayName": "Extra User",
                "unexpectedRole": "admin",
            },
        )
        assert extra_res.status_code == 422

        # Trigger per-account login rate limit
        responses = [
            client.post(
                "/api/v1/auth/login",
                json={"email": "cookie@example.com", "password": "BadPassword99!"},
            )
            for _ in range(7)
        ]
        assert responses[-1].status_code == 429
        assert int(responses[-1].headers.get("Retry-After", "0")) >= 1


def test_email_verification_and_password_recovery_no_bypass(tmp_path: Path):
    # Without email provider configured -> fail closed with 503
    client_no_mail, _, _, _ = _build_test_harness(tmp_path / "nomail")
    with client_no_mail:
        r = client_no_mail.post("/api/v1/auth/password-reset/request", json={"email": "a@example.com"})
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "email_provider_unconfigured"

    # With injected email provider -> works end to end without exposing raw tokens in API
    mailer = MemoryEmailDeliveryProvider()
    client, _, _, audit_path = _build_test_harness(tmp_path / "withmail", email_provider=mailer)
    with client:
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": "rec@example.com", "password": "InitialPass99!", "displayName": "Rec User"},
        ).json()

        vr = client.post(
            "/api/v1/auth/verification/request",
            headers={"Authorization": f"Bearer {reg['accessToken']}"},
            json={},
        )
        assert vr.status_code == 202
        assert len(mailer.sent) == 1
        verif_token = [line.strip() for line in mailer.sent[0].text_body.splitlines() if "." in line and "://" not in line][0]

        vc = client.post("/api/v1/auth/verification/confirm", json={"token": verif_token})
        assert vc.status_code == 200
        assert vc.json()["user"]["emailVerified"] is True

        # Non-enumerating password reset request
        pr = client.post("/api/v1/auth/password-reset/request", json={"email": "rec@example.com"})
        assert pr.status_code == 202
        assert len(mailer.sent) == 2
        reset_token = [line.strip() for line in mailer.sent[1].text_body.splitlines() if "." in line and "://" not in line][0]

        pc = client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": reset_token, "newPassword": "UpdatedResetPass99!"},
        )
        assert pc.status_code == 200

        # Old access session revoked upon password reset
        old_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {reg['accessToken']}"})
        assert old_me.status_code == 401

        # Reusing reset token fails
        reuse = client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": reset_token, "newPassword": "AnotherPass99!"},
        )
        assert reuse.status_code == 400

        # New password works
        new_login = client.post(
            "/api/v1/auth/login",
            json={"email": "rec@example.com", "password": "UpdatedResetPass99!"},
        )
        assert new_login.status_code == 200

    audit_text = audit_path.read_text(encoding="utf-8")
    assert verif_token not in audit_text
    assert reset_token not in audit_text


def test_postgres_migration_file_present_and_live_db_when_configured():
    migration = Path(__file__).resolve().parent.parent / "migrations" / "001_identity_schema.sql"
    sql = migration.read_text(encoding="utf-8")
    for table in ("schema_migrations", "users", "auth_sessions", "email_verification_tokens", "password_reset_tokens", "auth_rate_limits"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in sql

    dsn = os.environ.get("SIGNARY_TEST_DATABASE_URL") or os.environ.get("SIGNARY_DATABASE_URL")
    if not dsn:
        pytest.skip("SIGNARY_DATABASE_URL / SIGNARY_TEST_DATABASE_URL not set in environment; live Postgres integration test skipped.")

    store = PostgresIdentityStore(dsn)
    try:
        assert store.ping() is True
        store.ensure_migrated()
    finally:
        store.close()

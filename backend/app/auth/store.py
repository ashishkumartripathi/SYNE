"""PostgreSQL identity storage, migrations, and atomic session persistence."""

from __future__ import annotations

import queue
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Protocol

import psycopg
from psycopg.errors import UniqueViolation
from psycopg.rows import dict_row


class DuplicateAccountError(RuntimeError):
    """Raised when creating an account with an already-registered email."""


class ReplayDetectedError(RuntimeError):
    """Raised when an already-rotated or revoked refresh token is presented."""


@dataclass(frozen=True)
class UserRecord:
    id: str
    email: str
    display_name: str
    password_hash: str
    status: str
    preferred_hand: str
    bio: str
    email_verified_at: datetime | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class SessionRecord:
    id: str
    user_id: str
    family_id: str
    refresh_token_hash: str
    previous_token_hash: str | None
    device_name: str
    platform: str
    ip_prefix: str | None
    expires_at: datetime
    last_used_at: datetime
    revoked_at: datetime | None
    revoke_reason: str | None
    created_at: datetime


@dataclass(frozen=True)
class ActionTokenRecord:
    id: str
    user_id: str
    token_hash: str
    expires_at: datetime
    consumed_at: datetime | None
    created_at: datetime


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    retry_after_seconds: int


class IdentityStore(Protocol):
    """Repository boundary shared by PostgreSQL and hermetic unit-test stores."""

    def ensure_migrated(self) -> list[str]: ...

    def ping(self) -> bool: ...

    def close(self) -> None: ...

    def create_user(
        self,
        *,
        email: str,
        display_name: str,
        password_hash: str,
        now: datetime,
    ) -> UserRecord: ...

    def get_user_by_email(self, email: str) -> UserRecord | None: ...

    def get_user_by_id(self, user_id: str) -> UserRecord | None: ...

    def update_user_profile(
        self,
        user_id: str,
        *,
        display_name: str | None = None,
        preferred_hand: str | None = None,
        bio: str | None = None,
        now: datetime,
    ) -> UserRecord | None: ...

    def update_user_password(self, user_id: str, *, password_hash: str, now: datetime) -> UserRecord | None: ...

    def mark_email_verified(self, user_id: str, *, verified_at: datetime) -> UserRecord | None: ...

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
    ) -> SessionRecord: ...

    def get_session_by_id(self, session_id: str) -> SessionRecord | None: ...

    def list_sessions_for_user(self, user_id: str, *, now: datetime) -> list[SessionRecord]: ...

    def rotate_refresh_session(
        self,
        *,
        presented_token_hash: str,
        new_refresh_token_hash: str,
        new_expires_at: datetime,
        now: datetime,
    ) -> tuple[SessionRecord, UserRecord] | None: ...

    def revoke_session(
        self,
        *,
        session_id: str,
        user_id: str,
        reason: str,
        now: datetime,
    ) -> bool: ...

    def revoke_all_user_sessions(
        self,
        *,
        user_id: str,
        reason: str,
        now: datetime,
        exclude_session_id: str | None = None,
    ) -> int: ...

    def create_verification_token(
        self,
        *,
        user_id: str,
        token_hash: str,
        expires_at: datetime,
        now: datetime,
    ) -> ActionTokenRecord: ...

    def consume_verification_token(self, *, token_hash: str, now: datetime) -> UserRecord | None: ...

    def create_password_reset_token(
        self,
        *,
        user_id: str,
        token_hash: str,
        expires_at: datetime,
        now: datetime,
    ) -> ActionTokenRecord: ...

    def consume_password_reset_token(
        self,
        *,
        token_hash: str,
        new_password_hash: str,
        now: datetime,
    ) -> UserRecord | None: ...

    def check_and_increment_rate_limit(
        self,
        *,
        bucket_key: str,
        limit: int,
        window_seconds: int,
        block_seconds: int,
        now: datetime,
    ) -> RateLimitResult: ...


def _to_user(row: dict) -> UserRecord:
    return UserRecord(
        id=str(row["id"]),
        email=str(row["email"]),
        display_name=str(row["display_name"]),
        password_hash=str(row["password_hash"]),
        status=str(row["status"]),
        preferred_hand=str(row["preferred_hand"]),
        bio=str(row["bio"]),
        email_verified_at=row["email_verified_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _to_session(row: dict) -> SessionRecord:
    return SessionRecord(
        id=str(row["id"]),
        user_id=str(row["user_id"]),
        family_id=str(row["family_id"]),
        refresh_token_hash=str(row["refresh_token_hash"]),
        previous_token_hash=row["previous_token_hash"],
        device_name=str(row["device_name"]),
        platform=str(row["platform"]),
        ip_prefix=row["ip_prefix"],
        expires_at=row["expires_at"],
        last_used_at=row["last_used_at"],
        revoked_at=row["revoked_at"],
        revoke_reason=row["revoke_reason"],
        created_at=row["created_at"],
    )


def _to_action_token(row: dict) -> ActionTokenRecord:
    return ActionTokenRecord(
        id=str(row["id"]),
        user_id=str(row["user_id"]),
        token_hash=str(row["token_hash"]),
        expires_at=row["expires_at"],
        consumed_at=row["consumed_at"],
        created_at=row["created_at"],
    )


class PostgresIdentityStore:
    """Thread-safe psycopg PostgreSQL store executing ordered SQL migrations."""

    def __init__(
        self,
        dsn: str,
        *,
        migrations_dir: Path | None = None,
        max_pool_size: int = 8,
    ) -> None:
        if not dsn or not dsn.strip():
            raise ValueError("PostgreSQL DSN must not be empty.")
        self._dsn = dsn.strip()
        self._migrations_dir = migrations_dir or (Path(__file__).resolve().parents[2] / "migrations")
        self._pool: queue.LifoQueue[psycopg.Connection] = queue.LifoQueue(maxsize=max_pool_size)

    @contextmanager
    def _connection(self) -> Iterator[psycopg.Connection]:
        conn: psycopg.Connection | None = None
        while not self._pool.empty():
            candidate = self._pool.get_nowait()
            if not candidate.closed:
                conn = candidate
                break
        if conn is None:
            conn = psycopg.connect(
                self._dsn,
                row_factory=dict_row,
                connect_timeout=5,
                autocommit=False,
            )
        try:
            yield conn
            if not conn.closed and conn.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
                conn.commit()
        except Exception:
            if not conn.closed:
                try:
                    conn.rollback()
                except Exception:
                    conn.close()
            raise
        finally:
            if not conn.closed:
                try:
                    self._pool.put_nowait(conn)
                except queue.Full:
                    conn.close()

    def close(self) -> None:
        while not self._pool.empty():
            try:
                conn = self._pool.get_nowait()
                if not conn.closed:
                    conn.close()
            except queue.Empty:
                break

    def ping(self) -> bool:
        try:
            with self._connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 AS ok")
                    row = cur.fetchone()
                    return bool(row and row["ok"] == 1)
        except Exception:
            return False

    def ensure_migrated(self) -> list[str]:
        if not self._migrations_dir.is_dir():
            return []
        sql_files = sorted(self._migrations_dir.glob("*.sql"))
        applied: list[str] = []
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS schema_migrations (
                        version VARCHAR(64) PRIMARY KEY,
                        applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                    """
                )
                cur.execute("SELECT version FROM schema_migrations")
                done = {str(r["version"]) for r in cur.fetchall()}
                for sql_path in sql_files:
                    version = sql_path.stem
                    if version in done:
                        continue
                    sql_text = sql_path.read_text(encoding="utf-8")
                    cur.execute(sql_text)
                    cur.execute(
                        "INSERT INTO schema_migrations (version) VALUES (%s) ON CONFLICT (version) DO NOTHING",
                        (version,),
                    )
                    applied.append(version)
            conn.commit()
        return applied

    def create_user(
        self,
        *,
        email: str,
        display_name: str,
        password_hash: str,
        now: datetime,
    ) -> UserRecord:
        user_id = str(uuid.uuid4())
        try:
            with self._connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO users (id, email, display_name, password_hash, status, preferred_hand, bio, created_at, updated_at)
                        VALUES (%s, %s, %s, %s, 'active', 'unspecified', '', %s, %s)
                        RETURNING *
                        """,
                        (user_id, email, display_name, password_hash, now, now),
                    )
                    row = cur.fetchone()
                conn.commit()
                assert row is not None
                return _to_user(row)
        except UniqueViolation as exc:
            raise DuplicateAccountError("Account with this email already exists.") from exc

    def get_user_by_email(self, email: str) -> UserRecord | None:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM users WHERE LOWER(email) = LOWER(%s) LIMIT 1", (email,))
                row = cur.fetchone()
                return _to_user(row) if row else None

    def get_user_by_id(self, user_id: str) -> UserRecord | None:
        try:
            parsed = str(uuid.UUID(user_id))
        except ValueError:
            return None
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM users WHERE id = %s LIMIT 1", (parsed,))
                row = cur.fetchone()
                return _to_user(row) if row else None

    def update_user_profile(
        self,
        user_id: str,
        *,
        display_name: str | None = None,
        preferred_hand: str | None = None,
        bio: str | None = None,
        now: datetime,
    ) -> UserRecord | None:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE users
                    SET display_name = COALESCE(%s, display_name),
                        preferred_hand = COALESCE(%s, preferred_hand),
                        bio = COALESCE(%s, bio),
                        updated_at = %s
                    WHERE id = %s
                    RETURNING *
                    """,
                    (display_name, preferred_hand, bio, now, user_id),
                )
                row = cur.fetchone()
            conn.commit()
            return _to_user(row) if row else None

    def update_user_password(self, user_id: str, *, password_hash: str, now: datetime) -> UserRecord | None:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE users
                    SET password_hash = %s,
                        updated_at = %s
                    WHERE id = %s
                    RETURNING *
                    """,
                    (password_hash, now, user_id),
                )
                row = cur.fetchone()
            conn.commit()
            return _to_user(row) if row else None

    def mark_email_verified(self, user_id: str, *, verified_at: datetime) -> UserRecord | None:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE users
                    SET email_verified_at = COALESCE(email_verified_at, %s),
                        updated_at = %s
                    WHERE id = %s
                    RETURNING *
                    """,
                    (verified_at, verified_at, user_id),
                )
                row = cur.fetchone()
            conn.commit()
            return _to_user(row) if row else None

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
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO auth_sessions (
                        id, user_id, family_id, refresh_token_hash, previous_token_hash,
                        device_name, platform, ip_prefix, expires_at, last_used_at, created_at
                    )
                    VALUES (%s, %s, %s, %s, NULL, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        session_id,
                        user_id,
                        family_id,
                        refresh_token_hash,
                        device_name[:120],
                        platform,
                        ip_prefix,
                        expires_at,
                        now,
                        now,
                    ),
                )
                row = cur.fetchone()
            conn.commit()
            assert row is not None
            return _to_session(row)

    def get_session_by_id(self, session_id: str) -> SessionRecord | None:
        try:
            parsed = str(uuid.UUID(session_id))
        except ValueError:
            return None
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM auth_sessions WHERE id = %s LIMIT 1", (parsed,))
                row = cur.fetchone()
                return _to_session(row) if row else None

    def list_sessions_for_user(self, user_id: str, *, now: datetime) -> list[SessionRecord]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT * FROM auth_sessions
                    WHERE user_id = %s
                      AND revoked_at IS NULL
                      AND expires_at > %s
                    ORDER BY last_used_at DESC
                    """,
                    (user_id, now),
                )
                return [_to_session(row) for row in cur.fetchall()]

    def rotate_refresh_session(
        self,
        *,
        presented_token_hash: str,
        new_refresh_token_hash: str,
        new_expires_at: datetime,
        now: datetime,
    ) -> tuple[SessionRecord, UserRecord] | None:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT * FROM auth_sessions
                    WHERE refresh_token_hash = %s OR previous_token_hash = %s
                    FOR UPDATE
                    """,
                    (presented_token_hash, presented_token_hash),
                )
                row = cur.fetchone()
                if not row:
                    return None
                session = _to_session(row)

                # Replay detection: token already rotated (matches previous_token_hash) or session already revoked
                if session.revoked_at is not None or session.previous_token_hash == presented_token_hash:
                    cur.execute(
                        """
                        UPDATE auth_sessions
                        SET revoked_at = COALESCE(revoked_at, %s),
                            revoke_reason = COALESCE(revoke_reason, 'refresh_token_reuse_detected')
                        WHERE family_id = %s
                        """,
                        (now, session.family_id),
                    )
                    conn.commit()
                    raise ReplayDetectedError("Refresh token reuse detected; session family revoked.")

                if session.expires_at <= now:
                    cur.execute(
                        """
                        UPDATE auth_sessions
                        SET revoked_at = %s,
                            revoke_reason = 'expired'
                        WHERE id = %s AND revoked_at IS NULL
                        """,
                        (now, session.id),
                    )
                    conn.commit()
                    return None

                cur.execute("SELECT * FROM users WHERE id = %s LIMIT 1 FOR SHARE", (session.user_id,))
                user_row = cur.fetchone()
                if not user_row or user_row["status"] != "active":
                    cur.execute(
                        """
                        UPDATE auth_sessions
                        SET revoked_at = %s,
                            revoke_reason = 'account_inactive'
                        WHERE id = %s
                        """,
                        (now, session.id),
                    )
                    conn.commit()
                    return None

                cur.execute(
                    """
                    UPDATE auth_sessions
                    SET previous_token_hash = refresh_token_hash,
                        refresh_token_hash = %s,
                        expires_at = %s,
                        last_used_at = %s
                    WHERE id = %s
                    RETURNING *
                    """,
                    (new_refresh_token_hash, new_expires_at, now, session.id),
                )
                updated_row = cur.fetchone()
            conn.commit()
            assert updated_row is not None
            return _to_session(updated_row), _to_user(user_row)

    def revoke_session(
        self,
        *,
        session_id: str,
        user_id: str,
        reason: str,
        now: datetime,
    ) -> bool:
        try:
            parsed_sid = str(uuid.UUID(session_id))
            parsed_uid = str(uuid.UUID(user_id))
        except ValueError:
            return False
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE auth_sessions
                    SET revoked_at = COALESCE(revoked_at, %s),
                        revoke_reason = COALESCE(revoke_reason, %s)
                    WHERE id = %s AND user_id = %s AND revoked_at IS NULL
                    RETURNING id
                    """,
                    (now, reason, parsed_sid, parsed_uid),
                )
                row = cur.fetchone()
            conn.commit()
            return row is not None

    def revoke_all_user_sessions(
        self,
        *,
        user_id: str,
        reason: str,
        now: datetime,
        exclude_session_id: str | None = None,
    ) -> int:
        with self._connection() as conn:
            with conn.cursor() as cur:
                if exclude_session_id:
                    cur.execute(
                        """
                        UPDATE auth_sessions
                        SET revoked_at = %s,
                            revoke_reason = %s
                        WHERE user_id = %s AND id <> %s AND revoked_at IS NULL
                        """,
                        (now, reason, user_id, exclude_session_id),
                    )
                else:
                    cur.execute(
                        """
                        UPDATE auth_sessions
                        SET revoked_at = %s,
                            revoke_reason = %s
                        WHERE user_id = %s AND revoked_at IS NULL
                        """,
                        (now, reason, user_id),
                    )
                count = cur.rowcount
            conn.commit()
            return max(0, int(count))

    def create_verification_token(
        self,
        *,
        user_id: str,
        token_hash: str,
        expires_at: datetime,
        now: datetime,
    ) -> ActionTokenRecord:
        tid = str(uuid.uuid4())
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO email_verification_tokens (id, user_id, token_hash, expires_at, created_at)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (tid, user_id, token_hash, expires_at, now),
                )
                row = cur.fetchone()
            conn.commit()
            assert row is not None
            return _to_action_token(row)

    def consume_verification_token(self, *, token_hash: str, now: datetime) -> UserRecord | None:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE email_verification_tokens
                    SET consumed_at = %s
                    WHERE token_hash = %s
                      AND consumed_at IS NULL
                      AND expires_at > %s
                    RETURNING user_id
                    """,
                    (now, token_hash, now),
                )
                tok = cur.fetchone()
                if not tok:
                    conn.commit()
                    return None
                cur.execute(
                    """
                    UPDATE users
                    SET email_verified_at = COALESCE(email_verified_at, %s),
                        updated_at = %s
                    WHERE id = %s
                    RETURNING *
                    """,
                    (now, now, tok["user_id"]),
                )
                user_row = cur.fetchone()
            conn.commit()
            return _to_user(user_row) if user_row else None

    def create_password_reset_token(
        self,
        *,
        user_id: str,
        token_hash: str,
        expires_at: datetime,
        now: datetime,
    ) -> ActionTokenRecord:
        tid = str(uuid.uuid4())
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO password_reset_tokens (id, user_id, token_hash, expires_at, created_at)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (tid, user_id, token_hash, expires_at, now),
                )
                row = cur.fetchone()
            conn.commit()
            assert row is not None
            return _to_action_token(row)

    def consume_password_reset_token(
        self,
        *,
        token_hash: str,
        new_password_hash: str,
        now: datetime,
    ) -> UserRecord | None:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE password_reset_tokens
                    SET consumed_at = %s
                    WHERE token_hash = %s
                      AND consumed_at IS NULL
                      AND expires_at > %s
                    RETURNING user_id
                    """,
                    (now, token_hash, now),
                )
                tok = cur.fetchone()
                if not tok:
                    conn.commit()
                    return None
                user_id = tok["user_id"]
                cur.execute(
                    """
                    UPDATE users
                    SET password_hash = %s,
                        updated_at = %s
                    WHERE id = %s AND status = 'active'
                    RETURNING *
                    """,
                    (new_password_hash, now, user_id),
                )
                user_row = cur.fetchone()
                if not user_row:
                    conn.rollback()
                    return None
                cur.execute(
                    """
                    UPDATE auth_sessions
                    SET revoked_at = %s,
                        revoke_reason = 'password_reset'
                    WHERE user_id = %s AND revoked_at IS NULL
                    """,
                    (now, user_id),
                )
            conn.commit()
            return _to_user(user_row)

    def check_and_increment_rate_limit(
        self,
        *,
        bucket_key: str,
        limit: int,
        window_seconds: int,
        block_seconds: int,
        now: datetime,
    ) -> RateLimitResult:
        window_delta = timedelta(seconds=window_seconds)
        block_until = now + timedelta(seconds=block_seconds)
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM auth_rate_limits WHERE bucket_key = %s FOR UPDATE",
                    (bucket_key,),
                )
                row = cur.fetchone()
                if not row:
                    cur.execute(
                        """
                        INSERT INTO auth_rate_limits (bucket_key, window_started_at, hit_count, blocked_until, updated_at)
                        VALUES (%s, %s, 1, NULL, %s)
                        """,
                        (bucket_key, now, now),
                    )
                    conn.commit()
                    return RateLimitResult(allowed=True, retry_after_seconds=0)

                existing_block = row["blocked_until"]
                if existing_block and existing_block > now:
                    retry = max(1, int((existing_block - now).total_seconds()))
                    conn.commit()
                    return RateLimitResult(allowed=False, retry_after_seconds=retry)

                window_started = row["window_started_at"]
                if (now - window_started) >= window_delta:
                    cur.execute(
                        """
                        UPDATE auth_rate_limits
                        SET window_started_at = %s,
                            hit_count = 1,
                            blocked_until = NULL,
                            updated_at = %s
                        WHERE bucket_key = %s
                        """,
                        (now, now, bucket_key),
                    )
                    conn.commit()
                    return RateLimitResult(allowed=True, retry_after_seconds=0)

                new_hits = int(row["hit_count"]) + 1
                if new_hits > limit:
                    cur.execute(
                        """
                        UPDATE auth_rate_limits
                        SET hit_count = %s,
                            blocked_until = %s,
                            updated_at = %s
                        WHERE bucket_key = %s
                        """,
                        (new_hits, block_until, now, bucket_key),
                    )
                    conn.commit()
                    return RateLimitResult(allowed=False, retry_after_seconds=max(1, block_seconds))

                cur.execute(
                    """
                    UPDATE auth_rate_limits
                    SET hit_count = %s,
                        updated_at = %s
                    WHERE bucket_key = %s
                    """,
                    (new_hits, now, bucket_key),
                )
                conn.commit()
                return RateLimitResult(allowed=True, retry_after_seconds=0)

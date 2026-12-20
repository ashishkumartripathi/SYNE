# SIGNARY — MISSION 01: Shared Identity & Authentication Architecture

**Document Version:** 1.0  
**Scope:** Unified authentication and identity layer shared across FastAPI + PostgreSQL backend, Windows Tauri desktop (`signary-desktop`), and Native Android (`com.signary.mobile`).

---

## 1. Shared Identity Architecture

Signary establishes one account per email across all client surfaces backed by a single PostgreSQL database (`users`, `auth_sessions`, `email_verification_tokens`, `password_reset_tokens`, `auth_rate_limits`) and versioned FastAPI routes under `/api/v1/auth/*`.

```text
┌──────────────────────────────┐        ┌───────────────────────────────┐
│  Android Native (Compose)    │        │  Windows Desktop (Tauri v2)   │
│  - HttpAuthTransport         │        │  - React AuthContext (in-mem) │
│  - KeystoreDataStoreVault    │        │  - Tauri DPAPI Commands       │
│    (AES-256-GCM / KeyStore)  │        │    (CryptProtectData / crypt32│
│  - Offline MediaPipe Intact  │        │  - Offline Recognition Intact │
└──────────────┬───────────────┘        └──────────────┬────────────────┘
               │ HTTPS (Bearer JWT + Opaque Refresh)   │
               └───────────────────┬───────────────────┘
                                   ▼
                 FastAPI Backend (/api/v1/auth/*)
                 ├── Argon2id Password Hasher
                 ├── HS256 Short-Lived Access JWT (sub, sid, jti, ver)
                 ├── Opaque Refresh Rotation + Family Replay Revocation
                 ├── Sliding-Window Rate Limiter (auth_rate_limits)
                 ├── EmailDeliveryProvider (SMTP / Unconfigured Fail-Closed)
                 ├── SecurityAuditLog (Hash-chained JSONL, redacted secrets)
                 └── PostgresIdentityStore (psycopg + ordered SQL migrations)
```

### Offline Preservation Guarantee
- **Android:** `MediaPipeHandLandmarkerClient`, CameraX preview, `UnifiedRecognitionPipeline`, `PracticeScreen`, and local `HistoryRepository` / `DatasetConsentRepository` operate with zero dependency on `AuthRepository` or network reachability.
- **Desktop/Web:** `/app` and `/dataset` routes function independently of `/account/*` authentication state.

---

## 2. Authentication Flow & Session Lifecycle

1. **Registration (`POST /api/v1/auth/register`):**
   - Validates `email`, `displayName` (trimmed, 2–80 chars, control characters stripped), and password policy (`10..128` chars, uppercase, lowercase, digit, common/identity-substring rejection).
   - Canonicalizes email via `email_validator` (`LOWER(email)` unique constraint).
   - Hashes password with Argon2id (`time_cost=3, memory_cost=65536, parallelism=2`).
   - Duplicate email attempts return generic HTTP `409 account_conflict`.
   - Creates a new device session (`auth_sessions`) and returns `{tokenType, accessToken, expiresIn, refreshToken, refreshExpiresIn, session, user, emailDeliveryConfigured}`.

2. **Login (`POST /api/v1/auth/login`):**
   - Rate-limited per IP hash and `(IP hash, email hash)`.
   - Unknown accounts execute a precomputed `dummy_verify()` Argon2id check so timing matches real password checks.
   - Wrong password, unknown account, and disabled account all return identical HTTP `401 invalid_credentials` (`"Invalid email or password."`).
   - Each client device (`windows_tauri`, `android_native`, `web`) obtains its own independent `auth_sessions` row and `family_id`, allowing multi-device concurrent login and selective revocation.

3. **Access Token Validation (`GET /api/v1/auth/me` & protected endpoints):**
   - Access tokens are short-lived HS256 JWTs (`SIGNARY_AUTH_ACCESS_TTL_SECONDS`, default `900s`) containing `{sub, sid, ver, jti, iss="signary-identity", aud="signary-clients", iat, exp}`.
   - Every authenticated request checks **both** cryptographic JWT validity **and** the live `auth_sessions` row (`id = sid`, `revoked_at IS NULL`, `expires_at > now`, `user.status = 'active'`). Revoked or logged-out sessions fail immediately even before JWT `exp`.

4. **Refresh Rotation & Replay Protection (`POST /api/v1/auth/refresh`):**
   - Refresh tokens are high-entropy opaque secrets stored **only** as SHA-256 digests (`refresh_token_hash`).
   - Valid refresh atomically rotates `previous_token_hash = refresh_token_hash` and writes a new `refresh_token_hash` inside a `SELECT ... FOR UPDATE` row lock.
   - If a previously rotated (`previous_token_hash`) or already-revoked token is replayed, the server treats it as credential theft, immediately revokes **every session in `family_id`**, emits `auth_refresh` (`denied_replay_detected`) to `SecurityAuditLog`, and returns `401 session_revoked`.

5. **Logout & Revocation:**
   - `POST /api/v1/auth/logout` with `{ "allDevices": false | true }` revokes either the current session or all active sessions for the user.
   - `DELETE /api/v1/auth/sessions/{session_id}` strictly scopes `WHERE id = %s AND user_id = %s`, returning `404` on foreign session IDs to enforce account-level isolation.

---

## 3. Versioned API Contract (`/api/v1/auth`)

| Method | Endpoint | Auth | Request Body (`extra="forbid"`) | Key Responses / Side Effects |
|---|---|---|---|---|
| `GET` | `/api/v1/auth/status` | Public | — | `200` `{databaseConfigured, emailDeliveryConfigured, passwordPolicy, transports}` |
| `POST` | `/api/v1/auth/register` | Public | `{email, password, displayName, deviceName?, platform?, issueCookie?}` | `201` session bundle; `400` validation; `409 account_conflict`; `429`; `503 auth_database_unconfigured` |
| `POST` | `/api/v1/auth/login` | Public | `{email, password, deviceName?, platform?, issueCookie?}` | `200` session bundle; `401 invalid_credentials`; `429` |
| `POST` | `/api/v1/auth/refresh` | Refresh token / Cookie+CSRF | `{refreshToken?, issueCookie?}` | `200` rotated bundle; `401 session_expired` / `session_revoked` |
| `POST` | `/api/v1/auth/logout` | Bearer JWT / Cookie+CSRF | `{allDevices?}` | `200` `{loggedOut, revokedCount}` |
| `GET` | `/api/v1/auth/me` | Bearer JWT / Cookie+CSRF | — | `200` `{user, session, emailDeliveryConfigured}` |
| `PATCH` / `PUT` | `/api/v1/auth/me` & `/profile` | Bearer JWT / Cookie+CSRF | `{displayName?, preferredHand?, bio?}` | `200` `{user, session}` |
| `GET` | `/api/v1/auth/sessions` | Bearer JWT / Cookie+CSRF | — | `200` `{sessions: AuthSessionInfo[]}` |
| `DELETE` / `POST` | `/api/v1/auth/sessions/{id}` (+`/revoke`) | Bearer JWT / Cookie+CSRF | — | `200` `{revoked: true, sessionId}`; `404` for unknown or other-user session |
| `POST` | `/api/v1/auth/password/change` | Bearer JWT / Cookie+CSRF | `{currentPassword, newPassword, revokeOtherSessions?}` | `200` `{changed, revokedOtherSessions}`; `401` wrong current pw |
| `POST` | `/api/v1/auth/verification/request` | Optional Auth | `{email?}` | `202` generic accepted (via configured provider) or `503 email_provider_unconfigured` |
| `POST` | `/api/v1/auth/verification/confirm` | Public | `{token}` | `200` `{verified: true, user}` |
| `POST` | `/api/v1/auth/password-reset/request` | Public | `{email}` | `202` generic non-enumerating accepted or `503 email_provider_unconfigured` |
| `POST` | `/api/v1/auth/password-reset/confirm` | Public | `{token, newPassword}` | `200` `{reset: true}` (revokes all active sessions) |

*(Note: Both `PATCH` and `PUT` are exposed for profile updates to ensure clean interoperability with web `fetch` and `java.net.HttpURLConnection` on Android.)*

---

## 4. Database Schema (`backend/migrations/001_identity_schema.sql`)

Ordered migrations execute transactionally inside `PostgresIdentityStore.ensure_migrated()` tracked by `schema_migrations`:
- **`users`**: `id (UUID PK)`, `email (VARCHAR(254) NOT NULL)` + `UNIQUE INDEX idx_users_email_lower ON users (LOWER(email))`, `display_name (VARCHAR(80))`, `password_hash (TEXT)`, `status ('active' | 'disabled')`, `preferred_hand ('unspecified' | 'left' | 'right')`, `bio (VARCHAR(240))`, `email_verified_at (TIMESTAMPTZ)`, `created_at`, `updated_at`.
- **`auth_sessions`**: `id (UUID PK)`, `user_id (FK CASCADE)`, `family_id (UUID)`, `refresh_token_hash (CHAR(64) UNIQUE)`, `previous_token_hash (CHAR(64))`, `device_name`, `platform`, `ip_prefix` (masked `/24` or `/48`), `expires_at`, `last_used_at`, `revoked_at`, `revoke_reason`, `created_at`.
- **`email_verification_tokens`** & **`password_reset_tokens`**: `id (UUID PK)`, `user_id (FK CASCADE)`, `token_hash (CHAR(64) UNIQUE)`, `expires_at`, `consumed_at`, `created_at`.
- **`auth_rate_limits`**: `bucket_key (VARCHAR(255) PK)`, `window_started_at`, `hit_count`, `blocked_until`, `updated_at`.

---

## 5. Client Credential Storage

### Native Android (`android/app/src/main/java/com/signary/nativeapp/auth/KeystoreTokenVault.kt`)
- Generates an AES-256-GCM symmetric key (`signary_identity_aes_v1`, hardware-backed where available) inside `AndroidKeyStore`.
- Encrypts JSON `{backendUrl, accessToken, refreshToken, accessExpiresAtEpochSec, session, user}` using random 12-byte GCM IVs stored inside Jetpack DataStore (`signary_identity_vault`).
- `android:allowBackup="false"` remains enforced in [`android/app/src/main/AndroidManifest.xml`](../../android/app/src/main/AndroidManifest.xml).
- Network permissions are restricted strictly to `INTERNET` and `ACCESS_NETWORK_STATE`, and `network_security_config.xml` blocks all cleartext HTTP except loopback/emulator local addresses (`127.0.0.1`, `localhost`, `10.0.2.2`).
- **Plaintext passwords are never stored.**

### Windows Desktop (`frontend/src-tauri/src/lib.rs` & `frontend/src/auth/vault.ts`)
- Tauri commands `auth_store_vault`, `auth_load_vault`, `auth_clear_vault` seal `{backendUrl, refreshToken, sessionId, userId, userEmail, displayName}` using Windows Data Protection API (`CryptProtectData` / `CryptUnprotectData` with `CRYPTPROTECT_UI_FORBIDDEN` and application entropy `b"signary.windows.identity.vault.v1"`), tied to the current Windows user login.
- Sealed ciphertext is written atomically under `%LOCALAPPDATA%\com.signary.desktop\identity_vault.dpapi` and zero-wiped on logout.
- Short-lived access JWTs remain strictly inside React JS heap memory (`AuthContext`), never written to `localStorage`, `sessionStorage`, or plaintext disk files.

---

## 6. Security Controls & Error Handling

- **Argon2id Hashing & Timing Symmetry:** `argon2-cffi` `Type.ID` (`m=64 MiB, t=3, p=2`) + dummy verification on unknown accounts.
- **Token Hygiene:** Refresh, reset, and verification tokens stored strictly as SHA-256 digests; raw tokens never stored in PostgreSQL or `SecurityAuditLog`.
- **Rate Limiting & Brute-Force Protection:** Server-side PostgreSQL sliding window (`auth_rate_limits`) returning HTTP `429 rate_limited` + `Retry-After` header.
- **CSRF Protection for Cookie Transport:** Native desktop and Android clients use Bearer tokens without browser cookies. When browser callers request `issueCookie=true`, `signary_access` and `signary_refresh` use `HttpOnly; SameSite=Lax` alongside a double-submit `signary_csrf` cookie verified against `X-CSRF-Token` using `hmac.compare_digest`.
- **Unified JSON Error Envelope:** All identity errors emit `{error: {code, message, requestId}}` without stack traces or internal SQL/path details.

---

## 7. Email Verification & Password Recovery Provider Requirements

Signary uses a provider-neutral `EmailDeliveryProvider` protocol ([`backend/app/auth/email_provider.py`](../../backend/app/auth/email_provider.py)) with **zero development bypasses**:
- When `SIGNARY_EMAIL_PROVIDER=none` (default), `UnconfiguredEmailDeliveryProvider` fails closed on `/verification/request` and `/password-reset/request` with HTTP `503 email_provider_unconfigured`, and verification/reset tokens are never returned in JSON or logs.
- For production email delivery, set:
  - `SIGNARY_EMAIL_PROVIDER=smtp`
  - `SIGNARY_SMTP_HOST`, `SIGNARY_SMTP_PORT` (`587` STARTTLS or `465` SSL), `SIGNARY_SMTP_FROM`
  - `SIGNARY_SMTP_USERNAME`, `SIGNARY_SMTP_PASSWORD`
  - `SIGNARY_SMTP_USE_STARTTLS=true`, `SIGNARY_SMTP_USE_SSL=false`
  - Optional `SIGNARY_PUBLIC_APP_URL` (for verification/reset URLs alongside single-use tokens).

---

## 8. Future Messaging Integration Points (Mission 02+)

Subsequent messaging missions build directly upon this foundation without re-architecting identity:
1. **`users.id` (UUID) as immutable sender/recipient foreign key** across conversations, contacts, and message delivery receipts.
2. **`get_current_auth` FastAPI dependency** reusing `AccessTokenService` + `auth_sessions` revocation checks for REST and WebSocket upgrade authentication.
3. **`auth_sessions.id` (device session UUID)** enabling multi-device push token registration and per-device session synchronization on Windows and Android.
4. **`users.display_name` & `users.preferred_hand`** exposed consistently for contact cards and accessibility/translation preferences.

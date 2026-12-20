# SIGNARY — MISSION 01: Existing Authentication Audit

**Audit Date:** 2026-12-06  
**Project Root:** `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype`  
**Repository Branch / HEAD:** `feature/signary-3d-experience` @ `d2c46906e00ea2c8c64aab47c42c44e40145455d`  
**Scope:** Phase A pre-modification audit across FastAPI backend, PostgreSQL host availability, Tauri Windows desktop shell, React frontend, and Native Android (Kotlin + Jetpack Compose) client.

---

## 1. Current Authentication Architecture

Signary currently has **no user identity, account, password, cookie, JWT, session, or CSRF subsystem**. The existing backend separates endpoints into two trust zones:

1. **Public Inference & Metadata (`/api/v1/health`, `/api/v1/gestures`, `/api/v1/model/*`, `/api/v1/predict/*`):**
   - Unauthenticated access in [`backend/app/routes.py`](../../backend/app/routes.py).
   - Processes camera frames, uploaded images, and temporal sequences strictly in memory with zero disk persistence.
   - Enforces payload/dimension guards, MIME magic-byte checks, and Pydantic `extra="forbid"` schemas in [`backend/app/schemas.py`](../../backend/app/schemas.py).
2. **Operator-Gated Dataset & Model Governance (`/api/v1/dataset/*`, `/api/v1/models/*`, `/api/v1/audit/events`):**
   - Guarded by `require_operator_access` in [`backend/app/dataset_routes.py`](../../backend/app/dataset_routes.py).
   - Disabled by default (`SIGNARY_ENABLE_DATA_CAPTURE=false`, returning HTTP `403 dataset_capture_disabled`).
   - When enabled, authenticates either via a single shared static secret (`SIGNARY_OPERATOR_TOKEN` checked with `hmac.compare_digest` from `Authorization: Bearer <token>`) or direct loopback client host (`127.0.0.1`, `::1`, `localhost`, `testclient`) when `X-Forwarded-For` and `Forwarded` headers are absent.
3. **Database & Migrations:**
   - **None present.** [`backend/requirements.txt`](../../backend/requirements.txt) contains no PostgreSQL drivers (`psycopg`, `asyncpg`), no ORM/migration tools (`sqlalchemy`, `alembic`), no password hashing packages (`argon2-cffi`, `bcrypt`), and no token libraries (`PyJWT`, `python-jose`).
   - Host check observed Windows service `postgresql-x64-18` (`PostgreSQL Server 18`) running on `127.0.0.1:5432`, **however** no `SIGNARY_DATABASE_URL`, `backend/.env`, database role, or database credentials exist in the repository or environment.
4. **Windows Desktop (`frontend/src-tauri/` + `frontend/src/`):**
   - [`frontend/src-tauri/src/lib.rs`](../../frontend/src-tauri/src/lib.rs) is a minimal Tauri v2 bootstrapper (`tauri = 2`, `serde`, `serde_json`) with zero custom `#[tauri::command]` handlers and `"csp": null` in [`frontend/src-tauri/tauri.conf.json`](../../frontend/src-tauri/tauri.conf.json).
   - [`frontend/src/platform/config.ts`](../../frontend/src/platform/config.ts) stores only the configured backend URL (`signary.backend_url`) in browser `localStorage`; there is no user auth state or OS credential storage bridge.
5. **Native Android (`android/`):**
   - Native Kotlin + Jetpack Compose application (`com.signary.mobile`, `minSdk=28`, `targetSdk=35`).
   - [`android/app/src/main/AndroidManifest.xml`](../../android/app/src/main/AndroidManifest.xml) explicitly strips `android.permission.INTERNET` and `android.permission.ACCESS_NETWORK_STATE` via `tools:node="remove"` from Mission 10 offline-isolation work.
   - Persistence is strictly local via Jetpack DataStore Preferences (`SettingsRepository.kt`, `DatasetConsentRepository.kt`) and SQLite (`HistoryRepository.kt`), with zero HTTP client or account layer.

---

## 2. Existing Reusable Components

| Layer | File / Component | Reusable Capability |
|---|---|---|
| Backend errors | [`backend/app/errors.py`](../../backend/app/errors.py) | Typed HTTP error subclasses (`InvalidRequest` 400, `Forbidden` 403, `NotFound` 404, `ConflictError` 409) rendered as unified `{error: {code, message, requestId}}` JSON envelopes. |
| Backend audit log | [`backend/app/privacy_audit.py`](../../backend/app/privacy_audit.py) | `SecurityAuditLog` thread-safe hash-chained JSONL audit trail with `FORBIDDEN_AUDIT_KEYS` (`password`, `token`, `secret`, `authorization`, `operator_token`, `landmarks`) that recursively sanitizes payloads before writing. |
| Backend CORS & security headers | [`backend/app/main.py`](../../backend/app/main.py), [`backend/app/config.py`](../../backend/app/config.py) | Pre-configured `DEFAULT_CORS_ORIGINS` (`tauri://localhost`, `http(s)://tauri.localhost`, `capacitor://localhost`, local Vite), `X-Request-Id`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`. |
| Backend validation | [`backend/app/dataset_routes.py`](../../backend/app/dataset_routes.py), [`backend/app/schemas.py`](../../backend/app/schemas.py) | Pydantic `ConfigDict(extra="forbid")`, `hmac.compare_digest` constant-time secret comparison, forwarded-header awareness. |
| Backend security tests | [`backend/tests/test_privacy_and_security.py`](../../backend/tests/test_privacy_and_security.py) | Pattern for isolated `Settings`, log leakage assertions (verifying secrets/tokens never appear in audit logs), and error envelope verification. |
| Frontend platform detection | [`frontend/src/platform/config.ts`](../../frontend/src/platform/config.ts), [`frontend/src/lib/api.ts`](../../frontend/src/lib/api.ts) | `detectPlatformKind()` (`windows_tauri`, `android_capacitor`, `web`), dynamic `resolveApiPath()`, `ApiError` retryability classification (`429`, `503`, `0`), request timeouts and `AbortSignal`. |
| Android offline stack | [`android/app/src/main/java/com/signary/nativeapp/data/SettingsRepository.kt`](../../android/app/src/main/java/com/signary/nativeapp/data/SettingsRepository.kt), `SignaryViewModel.kt`, `MainActivity.kt` | Clean Jetpack Compose + `AndroidViewModel` + `StateFlow` architecture and offline DataStore/SQLite repositories that remain completely decoupled from network state. |
| Cached Cargo & Gradle deps | `K:\AI-Engineering\Cargo`, `K:\AI-Engineering\.gradle` | `Cargo.lock` already pins `windows = "0.62.2"`, `windows-sys` (`0.45.0`/`0.61.2`), and `sha2 = "0.11.3"`; Gradle caches DataStore, Lifecycle, Compose, CameraX, and MediaPipe on `K:`. |

---

## 3. Missing Functionality (Relative to Mission 01)

1. **Database layer & migrations:** No PostgreSQL driver, connection pool, schema migration runner, or `users` / `auth_sessions` / recovery / verification tables.
2. **User identity API (`/api/v1/auth/*`):** No registration, password policy enforcement, Argon2id hashing, login, multi-device session issuance, access/refresh token rotation, replay detection, logout/revocation, profile read/update (`/me`), email verification workflow, or password reset workflow.
3. **Abuse & rate-limiting controls:** No server-side IP/account rate limiting or brute-force lockout protection (explicitly noted as absent in [`docs/SECURITY_AND_PRIVACY.md`](../../docs/SECURITY_AND_PRIVACY.md)).
4. **Email provider abstraction:** No SMTP/transactional provider interface or configuration for delivering verification and password-reset tokens without insecure dev bypasses.
5. **Android networking & Keystore credential vault:** No `INTERNET` / `ACCESS_NETWORK_STATE` permissions, no Keystore AES-GCM token vault, and no Auth screens (`Welcome/Sign in`, `Create account`, `Password recovery`, `Profile`, `Account settings`, `Logout`).
6. **Windows Tauri credential vault & Auth UI:** No Rust DPAPI/Credential-Manager commands, no desktop token refresh lifecycle, and no desktop Auth screens (`Sign in`, `Registration`, `Password recovery`, `Profile`, `Account settings`, `Logout`).

---

## 4. Security Gaps & Conflicts Observed

| ID | Gap / Conflict | Risk / Impact | Mitigation in Mission 01 |
|---|---|---|---|
| `AUTH-GAP-01` | **No user authentication or password hashing** | Cannot distinguish users or establish cross-platform identity. | Add Argon2id hashing (`argon2-cffi`), strict server-side validation, and PostgreSQL identity tables. |
| `AUTH-GAP-02` | **No rate limiting on auth/API endpoints** | Brute-force credential stuffing and registration spam. | Implement sliding-window rate limits per client IP and normalized email (`429 rate_limited` + `Retry-After`) backed by PostgreSQL / thread-safe store. |
| `AUTH-GAP-03` | **`CORSMiddleware` lacks `PATCH`/`PUT` & cookies are unconfigured** | Profile `PATCH` or cookie-authenticated web clients would fail preflight or lack CSRF checks. | Add `"PATCH"`/`"PUT"` to CORS `allow_methods`; if cookie transport is used, enforce `HttpOnly`/`SameSite=Lax`/`Secure` and CSRF double-submit header validation. Mobile/Tauri native clients use `Authorization: Bearer` tokens stored in OS Keystore / DPAPI. |
| `AUTH-GAP-04` | **Desktop `"csp": null` in `tauri.conf.json` & token exposure risk** | Keeping long-lived refresh tokens in WebView `localStorage` exposes them to XSS / disk plaintext. | Keep long-lived refresh tokens strictly inside Tauri Rust OS-protected storage (Windows DPAPI `CryptProtectData` / Credential Manager), returning only short-lived access tokens to memory. Tighten Tauri CSP where compatible with Three.js/MediaPipe assets. |
| `AUTH-GAP-05` | **Conflict: Missing PostgreSQL DSN / Credentials (`localhost:5432`)** | PostgreSQL 18 (`postgresql-x64-18`) is running on `:5432`, but no Signary database, role, or `SIGNARY_DATABASE_URL` exists in the repo. Probe/guess of host DB credentials violates access-control boundaries. | Document `SIGNARY_DATABASE_URL` configuration and require operator/user-supplied PostgreSQL DSN (plus explicit test database lifecycle). Do **not** guess host credentials or read cluster state on `C:`. |
| `AUTH-GAP-06` | **Conflict: Python dependency gap & `C:` toolchain paths** | `backend/.venv` lacks `psycopg`, `argon2-cffi`, and `PyJWT`; `cargo.exe`/`rustc.exe` live under `C:\Users\ashis\.cargo\bin\`, while `CARGO_HOME` and `.gradle` caches are on `K:\AI-Engineering\`. | Obtain explicit confirmation for installing Python auth/DB packages on `K:`, using configured `K:\AI-Engineering` caches with installed SDK compilers, and restoring Android `INTERNET`/`ACCESS_NETWORK_STATE` permissions before rebuilding binaries. |

---

## 5. Required Database Changes (PostgreSQL)

Introduce ordered SQL migrations (`backend/migrations/001_identity_schema.sql`) and an idempotent PostgreSQL migration tracker (`schema_migrations`):

1. `users`:
   - `id UUID PRIMARY KEY`, `email CITEXT/TEXT UNIQUE NOT NULL` (plus functional unique index on `LOWER(email)`), `display_name VARCHAR(80) NOT NULL`, `password_hash TEXT NOT NULL`, `status VARCHAR(24) NOT NULL` (`pending_verification` / `active` / `disabled`), `email_verified_at TIMESTAMPTZ NULL`, `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`.
2. `auth_sessions` (multi-device, rotation & replay protection):
   - `id UUID PRIMARY KEY`, `user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE`, `family_id UUID NOT NULL`, `refresh_token_hash CHAR(64) NOT NULL UNIQUE`, `previous_token_hash CHAR(64) NULL`, `device_name VARCHAR(120) NOT NULL`, `platform VARCHAR(32) NOT NULL`, `ip_prefix VARCHAR(64) NULL`, `expires_at TIMESTAMPTZ NOT NULL`, `last_used_at TIMESTAMPTZ NOT NULL`, `revoked_at TIMESTAMPTZ NULL`, `revoke_reason VARCHAR(64) NULL`, `created_at TIMESTAMPTZ NOT NULL`.
   - **Replay rule:** Presenting a previously rotated (`revoked_at IS NOT NULL` or matching `previous_token_hash`) refresh token immediately revokes the entire `family_id` session tree and logs a security audit event.
3. `email_verification_tokens` & `password_reset_tokens`:
   - Store **only SHA-256 hashes** of single-use high-entropy opaque tokens (`token_hash CHAR(64) UNIQUE NOT NULL`), `user_id`, `expires_at`, `consumed_at`, `created_at`.
4. `auth_rate_limits`:
   - `(bucket_key TEXT PRIMARY KEY, window_started_at TIMESTAMPTZ NOT NULL, hit_count INTEGER NOT NULL, blocked_until TIMESTAMPTZ NULL)` for durable rate limiting across workers.

---

## 6. Android & Windows Integration Requirements

### Native Android (`android/`)
- **Permissions:** Remove `tools:node="remove"` on `android.permission.INTERNET` and `android.permission.ACCESS_NETWORK_STATE` in `android/app/src/main/AndroidManifest.xml`; keep `CAMERA` runtime-optional and retain `usesCleartextTraffic` strictly scoped if localhost emulator dev (`10.0.2.2`) is configured safely via `network_security_config.xml`.
- **Credential Vault:** Wrap `android.security.keystore.KeyGenParameterSpec` (`AES/GCM/NoPadding` key in `AndroidKeyStore`, `minSdk=28`) encrypting `{accessToken, refreshToken, sessionId, userSummary, backendUrl}` inside DataStore Preferences. Never store plaintext passwords.
- **Offline Isolation:** Auth state and token refresh run independently from `MediaPipeHandLandmarkerClient`, `RecognizeScreen`, `PracticeScreen`, `HistoryRepository`, and `DatasetConsentRepository`. When offline or expired, inference/learning continues uninterrupted while account views show non-blocking retry/sign-in prompts.
- **Screens:** Welcome / Sign in, Create account, Password recovery, User profile, Account settings, and Logout confirmation.

### Windows Desktop (`frontend/src-tauri/` + `frontend/src/`)
- **Credential Storage:** Implement Tauri Rust commands (`auth_store_tokens`, `auth_load_tokens`, `auth_clear_tokens`) using Windows DPAPI (`CryptProtectData` / `CryptUnprotectData` via `windows-sys` / `windows` already locked in `Cargo.lock`) scoped to the OS user account and stored under `app_data_dir()` — keeping long-lived refresh tokens out of `localStorage`.
- **WebView & API Bridge:** Hold short-lived access tokens strictly in React memory (`AuthContext`), attach `Authorization: Bearer <access_token>` for `/api/v1/auth/*` and protected endpoints, auto-refresh on `401` once via Tauri DPAPI refresh token, and surface clean expiry/offline states without disrupting `/app` or `/dataset`.
- **Screens:** Sign in, Registration, Password recovery, Profile, Account settings, and Logout inside existing React Router layout alongside `/app` and `/dataset`.

---

## 7. Proposed Implementation Architecture

```text
  Android Compose App                    Windows Tauri Desktop
  ├── KeystoreTokenVault (AES-GCM)       ├── Rust DPAPI Vault (CryptProtectData)
  ├── AuthRepository (HttpURLConnection) ├── AuthContext + auth_client.ts (in-mem access JWT)
  └── Offline MediaPipe / Practice / SQLite (unchanged, zero network dependency)
                 │                                       │
                 └─────────── HTTPS / Local API ─────────┘
                                     ▼
                    FastAPI Backend (/api/v1/auth/*)
                    ├── RateLimiter + Non-Enumerating Validation
                    ├── Argon2id Password Hasher + HMAC Access JWT (HS256)
                    ├── Opaque Refresh Token Rotation + Family Replay Revocation
                    ├── EmailDeliveryProvider Abstraction (fail-closed if unconfigured)
                    ├── SecurityAuditLog (redacts secrets/tokens/passwords)
                    └── PostgreSQL (psycopg pool + 001_identity_schema.sql)
```

### Summary of Decisions Needed Before Phase C Execution
1. **PostgreSQL DSN:** Provide `SIGNARY_DATABASE_URL` (e.g., `postgresql://signary:<password>@127.0.0.1:5432/signary`) or confirm whether the database/role has been provisioned on `PostgreSQL Server 18` (`127.0.0.1:5432`).
2. **Backend Dependencies:** Authorize installing `psycopg[binary]`, `argon2-cffi`, and `PyJWT` into the workspace `.venv` (`K:\...\backend` / `.venv`) and updating `backend/requirements.txt`.
3. **Client Toolchains & Permissions:** Authorize invoking already-installed `cargo`/`gradle` using `K:\AI-Engineering` caches to rebuild `signary-desktop.exe` and the Android debug APK after restoring `INTERNET`/`ACCESS_NETWORK_STATE` permissions in `android/app/src/main/AndroidManifest.xml`.

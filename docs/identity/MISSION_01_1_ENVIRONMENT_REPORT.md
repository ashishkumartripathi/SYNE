# SIGNARY — MISSION 01.1: Authentication Environment Preparation & Provisioning Report

**Date:** 2026-12-06  
**Project Root:** `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype`  
**Git Branch / HEAD:** `feature/signary-3d-experience` @ `d2c46906e00ea2c8c64aab47c42c44e40145455d`  
**Constraints Respected in Mission 01.1:** `K:`-only read/write scope, existing working tree preserved without Git mutations, no privileged PostgreSQL modifications performed, no `C:` toolchain binaries executed, no APK rebuild run, and zero application source edits made.

---

## 1. Executive Summary of Environment Readiness

| Area | Status on `K:` | Conflict / Blocker Identified | Action / Decision Needed |
|---|---|---|---|
| PostgreSQL 18 (`127.0.0.1:5432`) | Ready to provision | `psql.exe` is not on `K:`; `backend/.env`, `signary` role, and `signary` / `signary_test` DBs do not exist yet. | Operator provisions DB/role via [POSTGRESQL_PROVISIONING_GUIDE.md](./POSTGRESQL_PROVISIONING_GUIDE.md) and sets `SIGNARY_DATABASE_URL` in `backend/.env`. |
| Python Backend `.venv` | Packages present in `.venv\Lib\site-packages` on `K:` | `.venv\pyvenv.cfg` binds base Python (`3.13.9`) to `home = C:\Users\ashis\anaconda3` (`.exe`/stdlib load from `C:`, packages live on `K:`). | Confirm whether `.venv` reusing `C:` stdlib is acceptable or authorize provisioning a standalone `K:` Python 3.13 base runtime. |
| Android Manifest & SDK | Manifest/network config already updated on `K:`; JDK & Android SDK + Gradle cache live natively on `K:` | APK rebuild paused cleanly per Mission 01.1 (`Do not rebuild the APK yet`). | Approve final APK rebuild during Phase F end-to-end verification. |
| Windows Rust / Tauri | Cargo crate cache (`K:\AI-Engineering\Cargo`) & Node.js (`K:\APPS AND PROGRAMS\Node`) live on `K:` | **No `K:`-resident `cargo.exe` or `rustc.exe` exists.** (`K:\AI-Engineering\Cargo` only holds crates; `K:\DevTools\VeriQ-Migration\home\.rustup` has zero `.exe` files; `K:\AI-Engineering\Tools\Rust-Anything` is source only). | Choose **Option A** (install standalone Rust toolchain to `K:\AI-Engineering\Rust`) or **Option B** (approve invoking existing `C:` `cargo`/`rustc` strictly against `K:` files & caches). |

---

## 2. Task 1 — PostgreSQL Provisioning Preparation

Detailed DDL, least-privilege grants, pooling settings, and `.env` setup are documented in [POSTGRESQL_PROVISIONING_GUIDE.md](./POSTGRESQL_PROVISIONING_GUIDE.md).

- **Verified Repo Database Assets (`K:`):**
  - Migration file: [`backend/migrations/001_identity_schema.sql`](../../backend/migrations/001_identity_schema.sql) (`schema_migrations`, `users`, `auth_sessions`, `email_verification_tokens`, `password_reset_tokens`, `auth_rate_limits`).
  - Pool & migration runner: `PostgresIdentityStore` in [`backend/app/auth/store.py`](../../backend/app/auth/store.py) (`psycopg[binary]`, max 8 connections, parameterized `%s` queries).
  - Config template: [`backend/.env.example`](../../backend/.env.example).
- **Least-Privilege & Extension Decisions:**
  - Dedicated `signary` role (`LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT`).
  - Two isolated UTF-8 databases: `signary` (development/app) and `signary_test` (live DB pytest verification), with `PUBLIC` `CREATE`/`ALL` revoked.
  - **Zero PostgreSQL extensions required** (`uuid.uuid4()` generated in Python; case-insensitive emails indexed with `LOWER(email)`).
- **Blocker:** `backend/.env` does not exist yet (`SIGNARY_DATABASE_URL` unset), and no `psql.exe` executable exists on `K:`. Waiting for operator provisioning + `backend/.env` population.

---

## 3. Task 2 — Python Environment & Dependency Audit

### Inspected State on `K:`
- **Virtual environment config** ([`.venv/pyvenv.cfg`](../../.venv/pyvenv.cfg)):
  ```ini
  home = C:\Users\ashis\anaconda3
  include-system-site-packages = false
  version = 3.13.9
  executable = C:\Users\ashis\anaconda3\python.exe
  command = C:\Users\ashis\anaconda3\python.exe -m venv K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype\.venv
  ```
- **Compliance Finding:**
  - All third-party wheels (`site-packages`) sit on `K:` inside `.venv\Lib\site-packages\`, **however** `.venv` delegates its base interpreter/stdlib (`python.exe`, `Lib/`) to `C:\Users\ashis\anaconda3`. Installing packages using `.venv\Scripts\python.exe` therefore invokes the Python runtime initialized from `C:\Users\ashis\anaconda3`.
  - Pre-existing `K:` Python assets inspected: `K:\AI-Engineering\Environments\kokoro-tts` (Conda env on `K:`) and `K:\APPS AND PROGRAMS\4.5\python` (neither is the Signary `.venv` 3.13 base).
  - Verified packages already present in `K:\...\Sign Language Gesture Recognition Prototype\.venv\Lib\site-packages\` matching [`backend/requirements.txt`](../../backend/requirements.txt) lines 26–29:
    - `psycopg 3.3.9` and `psycopg-binary 3.3.9`
    - `argon2-cffi 25.1.0` (`argon2-cffi-bindings 26.2.0`)
    - `PyJWT 2.15.1`
    - `email-validator 2.4.0`

### Prepared `K:`-Contained Installation Command
Should `.venv` need re-creation or package installation strictly cached on `K:` (assuming base interpreter approval, or after placing a standalone Python 3.13 base on `K:\AI-Engineering\Python313`):

```powershell
$base = "K:\All Project - One Place\SIGN LANGUAGE"
$repo = "$base\Sign Language Gesture Recognition Prototype"
$env:TEMP = "$base\_tmp_signary_flagship"
$env:TMP = "$base\_tmp_signary_flagship"
$env:PIP_CACHE_DIR = "$base\.pip-cache"
& "$repo\.venv\Scripts\python.exe" -m pip install -r "$repo\backend\requirements.txt"
```

---

## 4. Task 3 — Android Networking & Offline Preservation Audit

### Inspected State on `K:`
- **Manifest** ([`android/app/src/main/AndroidManifest.xml`](../../android/app/src/main/AndroidManifest.xml)):
  - Minimum network permissions declared:
    - `<uses-permission android:name="android.permission.INTERNET" />`
    - `<uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />`
  - Existing security protections preserved:
    - `android:allowBackup="false"`
    - `android:networkSecurityConfig="@xml/network_security_config"`
- **Network Security Policy** ([`android/app/src/main/res/xml/network_security_config.xml`](../../android/app/src/main/res/xml/network_security_config.xml)):
  - `<base-config cleartextTrafficPermitted="false" />` blocks plaintext HTTP to all remote servers.
  - `<domain-config cleartextTrafficPermitted="true">` permits HTTP strictly for local/emulator development (`127.0.0.1`, `localhost`, `10.0.2.2`).
- **`K:`-Resident Android Toolchains Verified:**
  - JDK: `K:\AI-Engineering\Tools\Java\bin\` (`java.exe`, `javac.exe`, `jar.exe`, `keytool.exe`)
  - Android SDK & Emulator: `K:\AI-Engineering\Android\Sdk`
  - Gradle Cache: `K:\AI-Engineering\.gradle`
  - Android builds and unit tests can execute **entirely from `K:`** by setting `JAVA_HOME=K:\AI-Engineering\Tools\Java`, `ANDROID_HOME=K:\AI-Engineering\Android\Sdk`, and `GRADLE_USER_HOME=K:\AI-Engineering\.gradle` without touching `C:`.
- **Offline Architecture Verification:**
  - `MediaPipeHandLandmarkerClient`, CameraX analyzer, `UnifiedRecognitionPipeline`, `PracticeScreen`, and `HistoryRepository` / `DatasetConsentRepository` have zero runtime dependency on `AuthRepository` or network availability.
- **APK Status:** Not rebuilt during Mission 01.1 per task scope.

---

## 5. Task 4 — Windows Rust / Tauri Toolchain Investigation

### Read-Only `K:` Toolchain Scan Results
1. **`K:\AI-Engineering\Cargo`:** Contains Cargo registry caches (`registry\cache\`, `registry\index\`, `registry\src\`), **zero `bin\cargo.exe` or `bin\rustc.exe` binaries**.
2. **`K:\DevTools\VeriQ-Migration\home\.rustup`:** Contains zero `.exe` files.
3. **`K:\AI-Engineering\Tools\Rust-Anything`:** Rust project source code (`Cargo.toml`, `src\*.rs`, `tests\*.rs`), not a compiler distribution.
4. **`K:\AI-Engineering\rust-test`:** Sample Rust binary project artifacts (`target\debug\rust-test.exe`), not a compiler.
5. **`K:\APPS AND PROGRAMS\Node`:** Contains `K:`-resident `node.exe`, `npm.cmd`, and `npx.cmd`, so frontend Vite/Vitest (`npm run typecheck`, `npm test`, `npm run build`) can run natively from `K:` without `C:` Node paths.
6. **Conclusion:** **No `K:`-resident Rust compiler toolchain (`cargo.exe` / `rustc.exe`) exists on `K:`.** Existing `cargo`/`rustc` binaries reside under `C:` and were NOT executed in Mission 01.1.

### Approved Alternatives for User Selection
- **Option A — Install a Standalone `K:`-Resident Rust Toolchain (100% `K:`-only):**
  1. Place `rustup-init.exe` under `K:\AI-Engineering\Tools\` (or unpack official portable Rust toolchain to `K:\AI-Engineering\Rust`).
  2. Configure environment strictly on `K:`:
     ```powershell
     $env:RUSTUP_HOME = "K:\AI-Engineering\Rust\.rustup"
     $env:CARGO_HOME = "K:\AI-Engineering\Cargo"
     $env:PATH = "K:\AI-Engineering\Cargo\bin;$env:PATH"
     ```
  3. *(Note: Windows `msvc` target linking also requires MSVC Linker / Windows SDK `link.exe`, unless using `x86_64-pc-windows-gnu` or `K:`-resident MSVC Build Tools.)*
- **Option B — Controlled Dual-Location Execution:**
  - Continue keeping all source files, `frontend/src-tauri/target/`, `CARGO_HOME=K:\AI-Engineering\Cargo`, and `TEMP`/`TMP` strictly on `K:`, while explicitly authorizing invocation of host-installed Rust/MSVC compilers (`cargo`/`rustc`) without accessing any project files on `C:`.

---

## 6. Required User Decisions Before Next Execution Step

1. **PostgreSQL Bootstrap:** Execute [POSTGRESQL_PROVISIONING_GUIDE.md](./POSTGRESQL_PROVISIONING_GUIDE.md) against `postgresql-x64-18` (`127.0.0.1:5432`) and save `SIGNARY_DATABASE_URL` + `SIGNARY_AUTH_JWT_SECRET` in `backend/.env` (and optional `SIGNARY_TEST_DATABASE_URL` for `signary_test`).
2. **Python Runtime Policy:** Confirm whether the existing `.venv` on `K:` (already containing `psycopg`, `argon2-cffi`, `PyJWT`, `email-validator`, inheriting Python 3.13 stdlib from `C:\Users\ashis\anaconda3`) is approved, or if a standalone Python 3.13 base should be provisioned on `K:`.
3. **Windows Rust Toolchain Policy:** Choose **Option A** (provision Rust toolchain inside `K:\AI-Engineering\Rust`) or **Option B** (authorize host `cargo`/`rustc`/`msvc` compiler strictly against `K:` sources/caches) before future desktop binary builds (`cargo test` / `tauri build`), alongside final Android `K:`-JDK/SDK APK verification.

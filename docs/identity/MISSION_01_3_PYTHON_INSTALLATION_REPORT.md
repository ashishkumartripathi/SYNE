# SIGNARY — MISSION 01.3: Standalone CPython 3.13 & K:-Only Environment Report

**Date:** 2026-12-07  
**Project Root:** `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype`  
**Git Baseline Preserved:** `feature/signary-3d-experience` @ `d2c46906e00ea2c8c64aab47c42c44e40145455d`  
**Dependency Inventory:** [`docs/identity/MISSION_01_3_PYTHON_DEPENDENCY_INVENTORY.txt`](./MISSION_01_3_PYTHON_DEPENDENCY_INVENTORY.txt)

---

## 1. Installation Source & Distribution Details

- **Source Index:** `https://www.python.org/downloads/windows/` and official PSF release manifest `https://www.python.org/ftp/python/3.13.9/windows-3.13.9.json` (`id: pythoncore-3.13-64`).
- **Selected Distribution:** `python-3.13.9-amd64.zip` (`https://www.python.org/ftp/python/3.13.9/python-3.13.9-amd64.zip`), Python `3.13.9` (Windows x86_64).
- **Download Path on `K:`:** `K:\AI-Engineering\Downloads\Python\python-3.13.9-amd64.zip` (`33,724,497` bytes).
- **Rationale Over `.exe` MSI Bundle:** `python-3.13.9-amd64.zip` is the official full CPython 3.13.9 Windows x64 archive (including `Lib\venv`, `Lib\ensurepip`, full standard library, headers, `DLLs`, and `python313.dll`) published directly by python.org without a WiX/MSI installer — preventing any writes to `C:\ProgramData\Package Cache` or Windows Registry keys.

---

## 2. Signature & Checksum Verification Evidence

- **SHA-256 Verification (Matches `windows-3.13.9.json`):**
  - Expected: `b87eb2b5d7a31220b56f3ab19b1817065af3dd57997aff752132bc13e7832915`
  - Observed (`Get-FileHash -Algorithm SHA256`): `B87EB2B5D7A31220B56F3AB19B1817065AF3DD57997AFF752132BC13E7832915` (`SHA256_MATCH=True`)
- **Authenticode Signatures (`Get-AuthenticodeSignature` on extracted `K:` binaries):**
  - `K:\AI-Engineering\Python\3.13\python.exe` — `Status: Valid`, `Signer: CN=Python Software Foundation, O=Python Software Foundation, L=Beaverton, S=Oregon, C=US`
  - `K:\AI-Engineering\Python\3.13\python313.dll` — `Status: Valid`, `Signer: CN=Python Software Foundation, O=Python Software Foundation, L=Beaverton, S=Oregon, C=US`

---

## 3. Standalone Python Installation Location

- **Runtime Root:** `K:\AI-Engineering\Python\3.13`
- Contains `python.exe`, `pythonw.exe`, `python3.dll`, `python313.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`, `Lib/` (including `venv/` and `ensurepip/`), `DLLs/`, `include/`, `libs/`, `tcl/`, `Doc/`, `LICENSE.txt`, and `__install__.json`.

---

## 4. Python Runtime & Standard-Library Paths

Verified directly with `K:\AI-Engineering\Python\3.13\python.exe` and the new virtual environment:
- **Base Python (`python.exe`):**
  - `PYTHON_VERSION`: `3.13.9 (tags/v3.13.9:8183fa5, Oct 14 2025, 14:09:13) [MSC v.1944 64 bit (AMD64)]`
  - `sys.executable`: `K:\AI-Engineering\Python\3.13\python.exe`
  - `sys.prefix` / `sys.base_prefix`: `K:\AI-Engineering\Python\3.13`
  - `STDLIB`: `K:\AI-Engineering\Python\3.13\Lib`
- **Virtual Environment Python (`Signary-Python313`):**
  - `sys.executable`: `K:\AI-Engineering\Environments\Signary-Python313\Scripts\python.exe`
  - `sys.prefix`: `K:\AI-Engineering\Environments\Signary-Python313`
  - `sys.base_prefix`: `K:\AI-Engineering\Python\3.13`
  - `STDLIB` (`os.__file__` dir): `K:\AI-Engineering\Python\3.13\Lib`
  - `sysconfig.get_paths()` `purelib` / `platlib`: `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages`
  - `sysconfig.get_paths()` `scripts`: `K:\AI-Engineering\Environments\Signary-Python313\Scripts`
  - `pip`: `pip 25.2` from `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\pip\__init__.py`

---

## 5. Virtual Environment Location

- **Path:** `K:\AI-Engineering\Environments\Signary-Python313`
- Created cleanly with `K:\AI-Engineering\Python\3.13\python.exe -m venv K:\AI-Engineering\Environments\Signary-Python313`.

---

## 6. `pyvenv.cfg` Verification

Exact contents of `K:\AI-Engineering\Environments\Signary-Python313\pyvenv.cfg`:

```ini
home = K:\AI-Engineering\Python\3.13
include-system-site-packages = false
version = 3.13.9
executable = K:\AI-Engineering\Python\3.13\python.exe
command = K:\AI-Engineering\Python\3.13\python.exe -m venv K:\AI-Engineering\Environments\Signary-Python313
```

Confirms `home` and `executable` point exclusively to `K:\AI-Engineering\Python\3.13`, `include-system-site-packages = false`, and zero references to `C:\Users\ashis\anaconda3` or `<PROJECT_ROOT>\.venv`.

---

## 7. Dependency Installation Summary

Installed all constraints from [`backend/requirements.txt`](../../backend/requirements.txt) unmodified using `K:\AI-Engineering\Caches\Python` (`PIP_CACHE_DIR`), `K:\AI-Engineering\Temp\Signary-Mission-01-3` (`TEMP`/`TMP`), and `PYTHONNOUSERSITE=1` (`82` packages frozen in [`MISSION_01_3_PYTHON_DEPENDENCY_INVENTORY.txt`](./MISSION_01_3_PYTHON_DEPENDENCY_INVENTORY.txt)):

| Package | Installed Version | Verified Import Path Root |
|---|---|---|
| `psycopg` | `3.3.9` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\psycopg\__init__.py` |
| `psycopg_binary` | `3.3.9` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\psycopg_binary\__init__.py` |
| `argon2` (`argon2-cffi`) | `25.1.0` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\argon2\__init__.py` |
| `jwt` (`PyJWT`) | `2.15.1` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\jwt\__init__.py` |
| `email_validator` | `2.4.0` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\email_validator\__init__.py` |
| `fastapi` | `0.165.1` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\fastapi\__init__.py` |
| `pydantic` | `2.14.4` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\pydantic\__init__.py` |
| `uvicorn` | `0.55.0` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\uvicorn\__init__.py` |
| `pytest` | `9.2.0` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\pytest\__init__.py` |
| `httpx` | `0.29.0` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\httpx\__init__.py` |
| `numpy` | `2.5.5` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\numpy\__init__.py` |
| `PIL` (`pillow`) | `13.0.0` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\PIL\__init__.py` |
| `mediapipe` | `1.3.0` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\mediapipe\__init__.py` |
| `cv2` (`opencv-contrib-python`) | `5.1.0` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\cv2\__init__.py` |
| `sklearn` (`scikit-learn`) | `1.9.1` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\sklearn\__init__.py` |
| `h5py` | `3.14.0` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\h5py\__init__.py` |
| `tensorflow` | `2.22.0` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\tensorflow\__init__.py` |
| `keras` | `3.16.0` | `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages\keras\__init__.py` |

Zero version conflicts occurred.

---

## 8. Backend Compile & Test Validation (`Signary-Python313` Only)

Executed with `SIGNARY_DATABASE_URL` and `SIGNARY_TEST_DATABASE_URL` unset (no PostgreSQL connections attempted):
1. **`compileall`:** `K:\AI-Engineering\Environments\Signary-Python313\Scripts\python.exe -m compileall -q app tests training run.py` -> **`COMPILEALL_EXIT=0`**.
2. **Import & Runtime Path Smoke Test:** All 19 packages listed above imported cleanly from `K:\AI-Engineering\Environments\Signary-Python313`; `ANY_C_SYS_MODULES= []`.
3. **Full Backend `pytest` Suite (`-ra --disable-warnings`):**
   - **Result:** **`194 passed, 1 skipped, 1 warning in 107.41s (0:01:47)`** (exit code `0`).
   - **Skipped Test:** `SKIPPED [1] tests\test_identity_auth.py:937: SIGNARY_DATABASE_URL / SIGNARY_TEST_DATABASE_URL not set in environment; live Postgres integration test skipped.`

---

## 9. K:-Only Isolation Evidence

- Executable & base Python: `K:\AI-Engineering\Python\3.13\python.exe`, `K:\AI-Engineering\Environments\Signary-Python313\Scripts\python.exe`
- Standard library & DLLs: `K:\AI-Engineering\Python\3.13\Lib`, `K:\AI-Engineering\Python\3.13\DLLs`
- Virtual environment site-packages: `K:\AI-Engineering\Environments\Signary-Python313\Lib\site-packages`
- Runtime check across all loaded modules: `ANY_C_SYS_MODULES= []`
- Pip download cache: `K:\AI-Engineering\Caches\Python` (`PIP_CACHE_ITEMS=495` cached files)
- Temp workspace: `K:\AI-Engineering\Temp\Signary-Mission-01-3` (`TEMP_DIR_EXISTS=True`)
- Zero `C:` Python/Rust binaries were invoked and zero application source files were modified.

---

## 10. Existing `.venv` & Git Preservation Evidence

- Existing `<PROJECT_ROOT>\.venv\pyvenv.cfg` timestamp verified identical before and after installation: **`2026-12-05T07:15:27.6419689Z`**, still pointing to `C:\Users\ashis\anaconda3` untouched.
- Git repository state preserved cleanly on branch **`feature/signary-3d-experience`** @ **`d2c46906e00ea2c8c64aab47c42c44e40145455d`** with all existing workspace modifications and untracked files intact.

---

## 11. Unresolved Items (External to Mission 01.3)

1. **PostgreSQL Provisioning & Live DB Test (`[test_identity_auth.py:937]`):** `signary` role, `signary`/`signary_test` databases, and gitignored `backend/.env` still await operator execution per [`POSTGRESQL_PROVISIONING_GUIDE.md`](./POSTGRESQL_PROVISIONING_GUIDE.md).
2. **Windows Rust Toolchain Residency:** Standalone `K:` Rust toolchain approval (`K_DRIVE_RUNTIME_PLAN.md`) remains pending outside this Python mission.

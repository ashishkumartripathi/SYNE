# SIGNARY — K:-Drive Runtime & Toolchain Resolution Plan (Mission 01.2)

**Audit Date:** 2026-12-07  
**Project Root:** `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype`  
**Scope:** Strictly read-only `K:` investigation of standalone Python 3.13, Rust/Tauri Windows build prerequisites, and Node.js runtimes, without invoking any binary under `C:`.

---

## 1. Python 3.13 Standalone Runtime Plan (`K:`-Only)

### Audit of Existing `K:` Python Paths
Static inspection of `K:` directories and `pyvenv.cfg` files observed:
1. **`K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype\.venv\pyvenv.cfg`** (lines 1–5):
   - `home = C:\Users\ashis\anaconda3`
   - `executable = C:\Users\ashis\anaconda3\python.exe`
   - `version = 3.13.9`
   - `include-system-site-packages = false`
   - **Verdict:** **BLOCKED under strict `K:`-only execution.** Although third-party wheels reside in `.venv\Lib\site-packages` on `K:`, the Python interpreter binary and standard library resolve back to `C:\Users\ashis\anaconda3`.
2. **`K:\DevTools\VeriQ-Migration\venv\pyvenv.cfg`:** Also points to `home = C:\Users\ashis\anaconda3` (`3.13.9`).
3. **`K:\AI-Engineering\Environments\kokoro-tts`:** Standalone Conda environment on `K:`, **but `conda-meta\python-3.11.18-hb00fc5c_0.json` confirms Python 3.11.18** (does not match Signary's pinned Python `3.13.9` environment and belongs to an unrelated TTS workspace).
4. **`K:\AI-Engineering\Android\Sdk\ndk\28.2.13676358\toolchains\llvm\prebuilt\windows-x86_64\python3\python.exe`:** Android NDK internal toolchain Python (not an application runtime; no Signary wheels/pip compatibility).
5. **`K:\APPS AND PROGRAMS\4.5\python`:** Contains only a partial `lib` directory (no `python.exe`).
6. **Conclusion:** No complete standalone Python 3.13 runtime currently exists on `K:`.

### Recommended Standalone `K:` Installation Plan (Requires User Approval)
- **Official Distribution Choice:**
  - Option 1 (**Full `venv` support — Recommended**): **Official python.org CPython 3.13 Windows installer** (`python-3.13.x-amd64.exe` installed via `/quiet InstallAllUsers=0 Include_launcher=0 TargetDir="K:\AI-Engineering\Python\3.13"` OR **Miniforge / standalone CPython build** extracted to `K:\AI-Engineering\Python\3.13`). *(Note: unlike the python.org "embeddable zip", a full non-embeddable CPython 3.13 install includes `venv`, `ensurepip`, headers, and complete standard library needed by `pytest`, `uvicorn`, `pip`, and `mediapipe`/`tensorflow`.)*
- **Target Installation Layout on `K:`:**
  - Base Python 3.13 runtime: `K:\AI-Engineering\Python\3.13\`
  - Recreated project `.venv`: `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype\.venv` (with `.venv\pyvenv.cfg` pointing `home = K:\AI-Engineering\Python\3.13`)
  - Pip download/wheel cache: `K:\All Project - One Place\SIGN LANGUAGE\.pip-cache`
  - Scratch / temp directory: `K:\All Project - One Place\SIGN LANGUAGE\_tmp_signary_flagship`
- **Environment Variables Required Per Session:**
  ```powershell
  $base = "K:\All Project - One Place\SIGN LANGUAGE"
  $repo = "$base\Sign Language Gesture Recognition Prototype"
  $env:PYTHONHOME = $null
  $env:PIP_CACHE_DIR = "$base\.pip-cache"
  $env:TEMP = "$base\_tmp_signary_flagship"
  $env:TMP = "$base\_tmp_signary_flagship"
  ```
- **Reinstall Plan (Zero `C:` Dependencies Once Base Python 3.13 Is on `K:`):**
  ```powershell
  # After installing standalone Python 3.13 at K:\AI-Engineering\Python\3.13:
  # 1. Back up existing site-packages wheel list / preserve wheels if offline needed
  # 2. Create fresh K:-backed .venv
  & "K:\AI-Engineering\Python\3.13\python.exe" -m venv "$repo\.venv"
  # 3. Install dependencies from backend/requirements.txt using K: cache & TEMP
  & "$repo\.venv\Scripts\python.exe" -m pip install --upgrade pip
  & "$repo\.venv\Scripts\python.exe" -m pip install -r "$repo\backend\requirements.txt"
  ```
  *(Note: Keep existing `.venv` untouched until the standalone Python 3.13 runtime on `K:` is downloaded and verified.)*

---

## 2. Windows Rust / Tauri Toolchain Plan (`K:`-Only)

### Audit of Existing `K:` Rust & Node Assets
Static inspection of `K:` directories observed:
1. **`K:\AI-Engineering\Cargo`:** Contains Cargo registry caches (`registry\cache\index.crates.io-1949cf8c6b5b557f\`, `registry\index\`, `registry\src\`), **zero `bin\cargo.exe` or `bin\rustc.exe` binaries**.
2. **`K:\DevTools\VeriQ-Migration\home\.rustup`:** Empty toolchain structure (**zero `.exe` files**).
3. **`K:\AI-Engineering\Tools\Rust-Anything` & `K:\AI-Engineering\rust-test`:** Project sources/samples, not Rust compilers.
4. **Node.js Runtime (Verified `K:`-Resident):**
   - `K:\APPS AND PROGRAMS\Node\node.exe` executed cleanly -> **`v22.21.0`** (`npm.cmd`, `npx.cmd` present in the same directory).
5. **Tauri Build Prerequisites Audit:**
   - `frontend\package.json`: `@tauri-apps/cli ^2.13.0`, `@tauri-apps/api ^2.13.0` installed under `frontend\node_modules\`.
   - `frontend\src-tauri\Cargo.toml`: `tauri = "2"`, `serde`, `serde_json` (`246` crates cached in `K:\AI-Engineering\Cargo\registry\cache\`).
   - WebView2 (`Microsoft Edge WebView2 Runtime`) is required by Tauri v2 on Windows at runtime; linker/SDK prerequisites (`link.exe`, `kernel32.lib`, `crypt32.lib`, Windows SDK headers) are required at Rust compile time for `x86_64-pc-windows-msvc` (or `x86_64-pc-windows-gnu` MinGW-w64 toolchain if avoiding C:-installed Visual Studio Build Tools).
6. **Conclusion:** **No `K:`-resident `cargo.exe`, `rustc.exe`, or `rustup.exe` exists today.**

### Recommended `K:`-Resident Rust Installation Plan (Requires User Approval)
- **Official Distribution:** Official Rustup standalone bootstrapper `rustup-init.exe` (x86_64 Windows, `https://win.rustup.rs/x86_64`) downloaded to `K:\AI-Engineering\Downloads\rustup-init.exe`.
- **Target `K:` Directory Layout:**
  - `RUSTUP_HOME = K:\AI-Engineering\Rust\.rustup`
  - `CARGO_HOME = K:\AI-Engineering\Cargo` (reuses the existing 246-crate offline registry cache in `K:\AI-Engineering\Cargo\registry\`!)
  - Binaries (`cargo.exe`, `rustc.exe`, `rustup.exe`): `K:\AI-Engineering\Cargo\bin\`
  - Toolchain target: `stable-x86_64-pc-windows-gnu` (self-contained GNU linker `x86_64-w64-mingw32` if avoiding C: MSVC Build Tools completely) **OR** `stable-x86_64-pc-windows-msvc` if MSVC Build Tools are also installed/relocated onto `K:\AI-Engineering\BuildTools` (standard MSVC `crypt32.lib` + `kernel32.lib` + `link.exe`).
  - **Important Check for Signary's `windows-msvc` vs `windows-gnu`:** Tauri v2 (`webview2-com` / `windows-rs`) officially targets **`stable-x86_64-pc-windows-msvc`** cleanly (`Cargo.lock` includes MSVC COM crates and `tauri-winres`). Therefore, **if strict zero-`C:` compilation is mandatory**, **both** `rustup` (`K:\AI-Engineering\Rust`) **and** portable/Visual Studio Build Tools + Windows 10/11 SDK (`K:\AI-Engineering\BuildTools`) must be provisioned on `K:`, **or** the user can explicitly approve host-installed MSVC Build Tools (`C:`) while running `cargo`/`rustc` from `K:\AI-Engineering\Cargo\bin`.
- **Required Session Environment & PATH Commands (Post-Install):**
  ```powershell
  $env:RUSTUP_HOME = "K:\AI-Engineering\Rust\.rustup"
  $env:CARGO_HOME = "K:\AI-Engineering\Cargo"
  $env:TEMP = "K:\All Project - One Place\SIGN LANGUAGE\_tmp_signary_flagship"
  $env:TMP = $env:TEMP
  $env:PATH = "K:\APPS AND PROGRAMS\Node;K:\AI-Engineering\Cargo\bin;$env:PATH"
  ```
- **Planned Bootstrap Commands (After Approval Only):**
  ```powershell
  # Download official rustup-init.exe strictly to K: and initialize into K:\AI-Engineering\Rust + Cargo
  & "K:\AI-Engineering\Downloads\rustup-init.exe" -y --no-modify-path --default-toolchain stable-x86_64-pc-windows-msvc
  ```

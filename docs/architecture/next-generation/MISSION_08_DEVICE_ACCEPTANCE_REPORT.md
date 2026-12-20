# SIGNARY — MISSION 08 DEVICE ACCEPTANCE, HUMAN PILOT & RELEASE PACKAGING REPORT

**Status:** `PARTIAL / RELEASE-CANDIDATE PACKAGED (DEVICE ACCEPTANCE COMPLETE ON WINDOWS & ANDROID EMULATOR; PHYSICAL ANDROID DEVICE NOT ATTACHED; HUMAN PILOT PENDING)`  
**Branch:** `feature/signary-3d-experience`  
**Base HEAD:** `d2c46906e00ea2c8c64aab47c42c44e40145455d`  
**Workspace Constraint:** Strictly `K:` drive (`K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype`), preserving existing uncommitted work.  
**Vocabulary Lock:** `G01` (`Clapping`), `G02` (`Good Luck`), `G03` (`Good`), `G04` (`Triangle`) under `landmark_mvp4` (custom prototype symbols only; not a validated signed language such as ISL or ASL).

---

## 1. Honest Stage-by-Stage Acceptance Summary

| Target / Workstream | Built | Installed / Uninstalled | Launched | Camera Stream Tested | Gestures (`G01`–`G04`) Tested | Human Pilot (`>=5` ppl) | Release Packaged | Overall Status |
|---|---|---|---|---|---|---|---|---|
| **Windows Desktop (`signary-desktop.exe` + NSIS)** | PASS | PASS (`Signary_1.0.0_x64-setup.exe`) | PASS (`http://tauri.localhost/`) | PASS (`Integrated Camera (5986:11ad)` `1280×720`, `20` frames @ `5 FPS`, `24 ms`) | PASS (UI upload + confirm/speak) | **PENDING** | PASS (unsigned NSIS installer) | **PASS (Unsigned / Pilot Pending)** |
| **Android Emulator (`Signary_API35` API 35 x86_64)** | PASS | PASS (`adb install -r`) | PASS (`https://localhost/`) | PASS (emulated `camera2 1, facing front` `720×1280`, `42` frames @ `5 FPS`, `26 ms`) | PASS (UI upload + confirm/speak) | **PENDING** | Debug APK (`app-debug.apk`) | **PASS on Emulator (Debug APK)** |
| **Physical Android Device** | N/A | **NOT RUN** | **NOT RUN** | **NOT RUN** | **NOT RUN** | **NOT RUN** | N/A | **BLOCKED (No device via `adb devices -l`)** |
| **Human-Participant Pilot** | Ready | N/A | N/A | N/A | N/A | **PENDING (`0` participants available)** | Protocol ready | **PENDING** |

---

## 2. Preflight & K: Drive Toolchain Inventory

All newly installed Mission 08 tools, caches, AVD disk images, and temporary directories were kept strictly on drive `K:`:

- **Portable NSIS `v3.08`:** `K:\AI-Engineering\Tools\nsis\makensis.exe`
- **Android Emulator (`37.3.10`):** `K:\AI-Engineering\Android\Sdk\emulator\emulator.exe`
- **Android 35 System Image:** `system-images;android-35;google_apis;x86_64` in `K:\AI-Engineering\Android\Sdk`
- **Android AVD (`Signary_API35`):** `K:\AI-Engineering\Android\UserHome\avd\Signary_API35.avd` (configured with hardware GPU `-gpu host`, `hw.ramSize=4096`, `vm.heapSize=512M`, emulated front & back cameras)
- **JDK:** `K:\AI-Engineering\Tools\Java` (Temurin OpenJDK `21.0.13.1`)
- **Gradle User Home:** `K:\AI-Engineering\.gradle` (Gradle `8.11.1`)
- **Temp / Scratch Root:** `K:\All Project - One Place\SIGN LANGUAGE\_tmp_signary_flagship`

No AVDs were created under `C:\Users\ashis\.android\avd` (only pre-existing `Pixel_8.avd` / `Pixel_8.ini` were observed; zero files written there).

---

## 3. Defects Found & Fixed During Real-Device Acceptance Testing

Real-device testing uncovered **three genuine packaging/integration defects** that automated unit tests did not catch. All three were fixed and re-verified on the running targets:

### 3.1 Backend CORS Override Blocked Desktop & Mobile Origins
- **Root Cause:** In [backend/app/config.py](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/backend/app/config.py), `Settings.cors_origins` listed Tauri (`http://tauri.localhost`, `https://tauri.localhost`, `tauri://localhost`) and Capacitor (`https://localhost`, `capacitor://localhost`, `http://localhost`) origins, but `load_settings()` passed only `("http://localhost:5173", "http://127.0.0.1:5173")` as the fallback to `_env_list("SIGNARY_CORS_ORIGINS", ...)`. As a result, `signary-desktop.exe` (`http://tauri.localhost`) hit `No 'Access-Control-Allow-Origin' header` against `http://127.0.0.1:8088`.
- **Fix:** Extracted shared `DEFAULT_CORS_ORIGINS` in [backend/app/config.py](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/backend/app/config.py) so both `Settings.cors_origins` and `load_settings()` use the complete origin tuple by default.
- **Re-verification:** Confirmed `0` CORS errors on `signary-desktop.exe` (`http://tauri.localhost/` -> `http://127.0.0.1:8088`) and `com.signary.mobile` (`https://localhost/`).

### 3.2 Android Capacitor `allowMixedContent: false` Blocked Emulator Host Bridge (`http://10.0.2.2:8088`)
- **Root Cause:** `frontend/android/app/src/main/res/xml/network_security_config.xml` explicitly permits dev HTTP only for `localhost`, `127.0.0.1`, and `10.0.2.2` while disabling global cleartext HTTP (`cleartextTrafficPermitted="false"`). However, [frontend/capacitor.config.ts](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/capacitor.config.ts) set `android.allowMixedContent: false`, causing Chromium Android WebView (`https://localhost/app`) to block every `fetch()` to `http://10.0.2.2:8088` as Mixed Content.
- **Fix:** Updated `android.allowMixedContent` to `true` in [frontend/capacitor.config.ts](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/capacitor.config.ts) (while preserving `network_security_config.xml` to block remote cleartext HTTP at the OS network stack), ran `npx cap sync android`, and rebuilt `app-debug.apk`.
- **Re-verification:** Rebuilt APK connected directly to `http://10.0.2.2:8088` (`Connected (ok) · signary-landmark-core-v1 v1.0.0`) with `adb reverse` cleared. *(Note: Chromium WebView still logs advisory `Mixed Content` warnings in DevTools when accessing non-loopback `http://10.0.2.2:8088` from `https://localhost`; production backends must terminate TLS/HTTPS.)*

### 3.3 Android 15 (API 35) Mandatory Edge-to-Edge Overlap
- **Root Cause:** Because `targetSdkVersion = 35`, Android 15 enforced edge-to-edge drawing beneath the system status bar, causing the OS clock and status icons to overlap the `Signary` header logo and menu icon in `android_landing.png`.
- **Fix:** Added [frontend/android/app/src/main/res/values-v35/styles.xml](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/android/app/src/main/res/values-v35/styles.xml) setting `android:windowOptOutEdgeToEdgeEnforcement = true` for `AppTheme.NoActionBar` and `AppTheme.NoActionBarLaunch`, synced/rebuilt `app-debug.apk`, and verified clean status-bar spacing via `android_landing_v2.png` and `android_studio_portrait_v2.png`.

---

## 4. Release Artifacts & Integrity Checksums

| Artifact | Path (relative to repo root) | Size (bytes) | SHA-256 | Signing Status |
|---|---|---|---|---|
| **Windows Portable Executable** | `frontend/src-tauri/target/release/signary-desktop.exe` | `14,557,184` | `117A03090723C0D2BB5B218C89253689AC7DDB53EFBBAEB36DDD0A6A38C16064` | **Unsigned** (SmartScreen warning expected without Authenticode cert) |
| **Windows NSIS Installer Script** | [signary-setup.nsi](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src-tauri/installer/signary-setup.nsi) | `—` | Source script (`NSIS v3.08`) | `—` |
| **Windows Per-User Setup Installer** | `frontend/src-tauri/target/release/bundle/nsis/Signary_1.0.0_x64-setup.exe` | `7,348,611` | `5D77112C9C2645433944ED4DCCF97DCD9F633727E0929A8E23D255E6B20EA0F8` | **Unsigned** (per-user `$LOCALAPPDATA\Programs\Signary`, no elevation required) |
| **Android Debug APK (Rebuilt)** | `frontend/android/app/build/outputs/apk/debug/app-debug.apk` | `9,951,666` | `77EFAB4775F347ADB27C2CB1D10DB807E84900B5EA1AD2EA861D3F0802CBC060` | **Debug-signed** (`com.signary.mobile`; Play Store release requires signed `.aab` + keystore) |

---

## 5. Windows Desktop Acceptance Verification (`signary-desktop.exe` & `Signary_1.0.0_x64-setup.exe`)

### 5.1 Installer Lifecycle Verification
- Compiled `Signary_1.0.0_x64-setup.exe` cleanly using `K:\AI-Engineering\Tools\nsis\makensis.exe` (`MAKENSIS_EXIT=0`).
- Tested silent installation into isolated directory `K:\All Project - One Place\SIGN LANGUAGE\_tmp_signary_flagship\SignaryInstallVerify` (`SILENT_INSTALL_EXIT=0`):
  - `INSTALLED_EXE_EXISTS=True`, `UNINSTALLER_EXISTS=True` (`Uninstall.exe`)
  - `SHORTCUT_STARTMENU_EXISTS=True`, `SHORTCUT_DESKTOP_EXISTS=True`
  - Launched installed executable directly and confirmed live process (`INSTALLED_EXE_ALIVE=True`)
- Executed silent uninstall (`SILENT_UNINSTALL_EXIT=0`) and verified clean teardown (`POST_UNINSTALL_EXE_EXISTS=False`, `POST_UNINSTALL_STARTMENU_EXISTS=False`, `POST_UNINSTALL_DESKTOP_EXISTS=False`).

### 5.2 Interactive Desktop UI, Camera & Gesture Verification (WebView2 CDP)
- Launched `signary-desktop.exe` at `http://tauri.localhost/` against local backend daemon `http://127.0.0.1:8088`:
  - **Backend Settings & Failure Handling:** Invalid URL `http://127.0.0.1:59999` produced `API OFFLINE — START BACKEND SERVER` and `"Saved URL, but server unreachable: Cannot reach the recognition service."`. Valid `http://127.0.0.1:8088` restored `"Connected (ok) · signary-landmark-core-v1 v1.0.0"` and `"API ONLINE · SIGNARY-LANDMARK-CORE-V1 V1.0.0"` with `0` CORS errors.
  - **Live Host Camera Streaming:** WebView2 acquired the real host `Integrated Camera (5986:11ad)` at `1280×720`, displayed `CAMERA ACTIVE (5 FPS)`, streamed `20` live frames at `24 ms` round-trip latency, and emitted `0` runtime/console errors.
  - **Reference Image Recognition (`landmark_mvp4` via Studio Upload UI):**
    - `Clapping.jpeg` (`G01` static frame) -> `UNCERTAIN` (`CONF 0.0%`, `160 ms`) — correctly rejected static clamping image rather than false-triggering `G01` motion gesture.
    - `Good Luck.jpeg` (`G02`) -> `RECOGNISED` (`Good luck`, `CONF 97.2%`, `MARGIN 97.2`, `321 ms`, `Confirm & speak` enabled).
    - `Good.jpeg` (`G03`) -> `RECOGNISED` (`Good`, `CONF 97.3%`, `MARGIN 97.3`, `289 ms`, `Confirm & speak` enabled).
    - `Triangle.jpeg` (`G04`) -> `RECOGNISED` (`Triangle`, `CONF 97.3%`, `MARGIN 97.3`, `272 ms`, `Confirm & speak` enabled).
  - **Human Confirmation & Speech Synthesis:** Clicking **Confirm & speak** on `Triangle` transitioned Studio state cleanly to `ACCEPTED · TRIANGLE`, `SPEAKING · "TRIANGLE"`, `SPOKEN · TRIANGLE`, and enumerated `3` Windows SAPI voices (`Microsoft David`, `Microsoft Mark`, `Microsoft Zira`) via `window.speechSynthesis`.

---

## 6. Android Emulator Acceptance Verification (`Signary_API35`, API 35 x86_64)

- Booted `Signary_API35` (`1080×2400`, `420 dpi`, Android `15` `sdk_gphone64_x86_64`, `-gpu host`) cleanly in ~`18.1 s` (also confirmed SwiftShader fallback was unstable under WebView/Three.js WebGL initialization until switched to hardware GPU `-gpu host` + `4 GB` RAM).
- Installed rebuilt `app-debug.apk` (`Success`) and granted runtime `android.permission.CAMERA`.
- Verified **direct host bridge connectivity** (`http://10.0.2.2:8088`, with `adb reverse --remove-all` active):
  - `http://127.0.0.1:59999` -> `Saved URL, but server unreachable: Cannot reach the recognition service.`
  - `http://10.0.2.2:8088` -> `Connected (ok) · signary-landmark-core-v1 v1.0.0`
- **Live Emulated Camera Stream:** Acquired `camera2 1, facing front` (`720×1280`), reached `CAMERA ACTIVE (5 FPS)`, and processed `42` live frames at `26 ms` latency.
- **Reference Image Recognition (`landmark_mvp4` via Studio Upload UI):**
  - `Clapping.jpeg` -> `UNCERTAIN` (`CONF 0.0%`, `106 ms`)
  - `Good Luck.jpeg` -> `RECOGNISED` (`Good luck`, `CONF 97.2%`, `80 ms`)
  - `Good.jpeg` -> `RECOGNISED` (`Good`, `CONF 97.3%`, `30 ms`)
  - `Triangle.jpeg` -> `RECOGNISED` (`Triangle`, `CONF 97.3%`, `27 ms`) + `Confirm & speak` clicked (`ACCEPTED · TRIANGLE`).
- **Orientation & Lifecycle:** Verified portrait (`412×842`) -> landscape (`866×364`) responsive reflow, Home background + relaunch restoration to `https://localhost/app`, `0` errors on `logcat -d -s AndroidRuntime:E System.err:W`, and clean `adb emu kill`.
- **Physical Android Device Gap:** `adb devices -l` reported zero physical handsets connected (`List of devices attached` empty); physical-device camera hardware, Android native TTS output quality, battery/thermal throttling, and OEM WebView compatibility remain unexecuted pending a physical handset.

---

## 7. Human-Participant Pilot Readiness Status

- **Execution Status:** `PENDING` (`0` real human participants present during this automated session; zero trials, accuracy metrics, or confusion matrices fabricated).
- **Protocol & Infrastructure State:** [HUMAN_VALIDATION_PROTOCOL_MVP4.md](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/docs/architecture/next-generation/HUMAN_VALIDATION_PROTOCOL_MVP4.md) and the backend `HumanTemporalDatasetStore` (`mvp_four_gestures`, participant-isolated splits, consent gating, landmark-only storage, withdrawal/deletion endpoints) are verified ready to execute when `>= 5` consenting adults perform live `G01`–`G04` trials in front of the desktop or mobile camera.

---

## 8. Post-Edit Regression Verification

Re-ran after all Mission 08 code/config edits (`backend/app/config.py`, `frontend/capacitor.config.ts`, `frontend/android/app/src/main/res/values-v35/styles.xml`):

| Check | Scope | Result |
|---|---|---|
| `python -m compileall -q backend\app` | Backend Python syntax/bytecode | Exit `0` (`PASS`) |
| `pytest tests -q` | Full backend suite (`18` files) | `187` collected tests, `187 passed`, Exit `0` (`PASS`) |
| `npx tsc --noEmit` | Frontend TypeScript typecheck | Exit `0` (`PASS`) |
| `npx vitest run` | Full frontend Vitest suite (`18` files) | `63` tests passed, Exit `0` (`PASS`) |

---

## 9. Exact Remaining Pre-Release Requirements

Before distributing publicly outside local evaluation:

1. **Windows Code Signing:** Sign `signary-desktop.exe` and `Signary_1.0.0_x64-setup.exe` with an organization Authenticode / EV certificate (`signtool.exe`) to avoid Windows SmartScreen warnings.
2. **Android Release Signing & Bundle:** Generate a release keystore and build a signed `.aab` (`./gradlew bundleRelease`) + release `.apk`, and verify against an HTTPS production API endpoint (never deploy non-HTTPS remote URLs).
3. **Physical Android Handset Verification:** Attach at least one physical Android handset via USB/wireless ADB (`adb devices -l`) and repeat camera permission, rear/front lens switching, TTS playback, and live `G01`–`G04` recognition tests.
4. **Live `>= 5`-Participant Human Pilot:** Execute [HUMAN_VALIDATION_PROTOCOL_MVP4.md](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/docs/architecture/next-generation/HUMAN_VALIDATION_PROTOCOL_MVP4.md) with real users (including live two-hand `G01 Clapping` motion cadence tests, which cannot be validated with static JPEGs) and record empirical TP/FP/FN confusion metrics cleanly.

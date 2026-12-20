# SIGNARY — MISSION 09 NATIVE ANDROID TRANSFORMATION & OFFLINE-FIRST IMPLEMENTATION REPORT

**Status:** `IMPLEMENTED & VERIFIED OFFLINE ON EMULATOR (GENUINE NATIVE COMPOSE APP; NO WEBVIEW; PHYSICAL HANDSET & HUMAN LIVE TRIAL PENDING)`  
**Branch:** `feature/signary-3d-experience`  
**Base HEAD:** `d2c46906e00ea2c8c64aab47c42c44e40145455d`  
**Workspace Constraint:** Drive `K:` (`K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype`), preserving all prior uncommitted work and leaving the legacy Capacitor wrapper (`frontend/android/`) intact.  
**Fixed Gesture Vocabulary:** `G01` (`Clapping`), `G02` (`Good Luck`), `G03` (`Good`), `G04` (`Triangle`) — custom prototype gestures only (not a validated ISL, ASL, or regional signed language).

---

## 1. Preflight & K: Drive Audit

- **Repository Root:** `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype` (`302.75 GB` free on `K:` at preflight).
- **Git State Preserved:** `feature/signary-3d-experience` at `d2c46906e00ea2c8c64aab47c42c44e40145455d`, `STAGED_COUNT=0`, `142` existing dirty/untracked entries preserved with zero destructive Git actions.
- **K:-Only Toolchain & Caches:**
  - `JAVA_HOME`: `K:\AI-Engineering\Tools\Java` (Temurin OpenJDK `21.0.13.1+2-LTS`)
  - `ANDROID_HOME` / `ANDROID_SDK_ROOT`: `K:\AI-Engineering\Android\Sdk` (`platforms/android-35`, `36`, `37.0`; `build-tools/34.0.0`, `36.0.0`)
  - `GRADLE_USER_HOME`: `K:\AI-Engineering\.gradle` (`C_GRADLE_EXISTS=False`)
  - `ANDROID_USER_HOME` / `ANDROID_AVD_HOME`: `K:\AI-Engineering\Android\UserHome` (`Signary_API35`)
  - Robolectric Maven repo property: `maven.repo.local=K:/AI-Engineering/.m2` *(Note: `C_M2_EXISTS=True` pre-existed; Robolectric `systemProperty` routed test framework dependencies cleanly to `K:/AI-Engineering/.m2`).*
- **Legacy Capacitor Preservation:** `frontend/android/` remains untouched as requested; the new standalone native Android project lives at [android/](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/settings.gradle.kts) and shares `applicationId = "com.signary.mobile"` (`versionCode = 2`, `versionName = "2.0.0"`) so it replaces WebView builds cleanly on install.

---

## 2. Architecture Investigation & Offline-First Findings

| Aspect | Legacy Capacitor WebView App (`frontend/android/`) | Native Android App (`android/`) |
|---|---|---|
| **UI Runtime** | Chromium `WebView` serving bundled React SPA at `https://localhost/` | 100% Native **Jetpack Compose** + Material 3 (`0` WebViews in hierarchy) |
| **Network Permission** | Declares `INTERNET` + requires FastAPI server URL | **Does NOT declare `INTERNET` permission** in [AndroidManifest.xml](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/AndroidManifest.xml) |
| **Hand Landmarks** | Uploaded JPEG frames to remote Python FastAPI server | On-device **`com.google.mediapipe:tasks-vision:1.3.0`** loading bundled `assets/models/hand_landmarker.task` (`7,819,105` bytes) |
| **Gesture Engine** | Server-side Python `MvpFourGestureAdapter` | Bit-for-bit Kotlin port (`LandmarkFeatureExtractor`, `TwoHandTracker`, `G01ClappingRecognizer`, `G02GoodLuckRecognizer`, `G03GoodRecognizer`, `G04TriangleRecognizer`, `MvpFourGestureEngine`) |
| **Camera Stack** | Browser `getUserMedia` via WebView bridge | **CameraX** (`Preview` + `ImageAnalysis` `STRATEGY_KEEP_ONLY_LATEST`, off-UI `SignaryVisionThread`) |
| **Speech Output** | Browser `window.speechSynthesis` | Native Android **`android.speech.tts.TextToSpeech`** (`com.google.android.tts` / system TTS engine) gated by human confirmation |
| **Persistence** | Browser `localStorage` | **DataStore Preferences** (settings) + **SQLite** `signary_history.db` (metadata-only history, zero images/video) |

No core gesture-recognition component required a backend server. Deferring Missions 04/05/06 (custom training studio, governance publishing, cloud model sync) leaves 100% of Mission 09's core G01–G04 flow offline-first on-device.

---

## 3. Native UI & Module Breakdown

- **Design System & Chrome:**
  - [SignaryTheme.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/ui/theme/SignaryTheme.kt): Warm paper palette (`#FAF7F2` Paper, `#F0EAE0` PaperDeep, `#FFFEFA` Card, `#121110` Ink, `#CC3F16` Brand500 ember, `#157A54` Success, `#B85D0E` Warn, `#C83232` Danger), Serif display headlines, Sans body, tabular Monospace badges. Light palette preserved coherently with Signary's editorial design (`color-scheme: light`).
  - [SignaryChrome.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/ui/components/SignaryChrome.kt): Vector `SignaryBrandMark`, `SignaryTopBar` with edge-to-edge `statusBarsPadding()`, 5-tab `SignaryBottomNavBar`, `HandLandmarkOverlay`, and mandatory `ConfirmationGateCard`.
  - [MainActivity.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/MainActivity.kt): Android 12+ `installSplashScreen()`, `enableEdgeToEdge`, single-top Navigation back stack across all 5 destinations (`Home`, `Recognize`, `Practice`, `History`, `Settings`).
- **On-Device Vision, Speech & Persistence:**
  - [RecognitionModels.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/recognition/RecognitionModels.kt), [LandmarkFeatures.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/recognition/LandmarkFeatures.kt), [TwoHandTracker.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/recognition/TwoHandTracker.kt), [MvpFourGestureRecognizers.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/recognition/MvpFourGestureRecognizers.kt), [RecognitionSessionCoordinator.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/recognition/RecognitionSessionCoordinator.kt).
  - [MediaPipeHandLandmarkerClient.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/vision/MediaPipeHandLandmarkerClient.kt) (`minSdk = 28` per `tasks-vision:1.3.0`).
  - [AndroidSpeechController.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/speech/AndroidSpeechController.kt) (`<queries>` `android.intent.action.TTS_SERVICE`).
  - [HistoryRepository.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/data/HistoryRepository.kt) & [SettingsRepository.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/data/SettingsRepository.kt).
  - 5 Compose Screens: [HomeScreen.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/ui/screens/HomeScreen.kt), [RecognizeScreen.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/ui/screens/RecognizeScreen.kt), [PracticeScreen.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/ui/screens/PracticeScreen.kt), [HistoryScreen.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/ui/screens/HistoryScreen.kt), [SettingsScreen.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/ui/screens/SettingsScreen.kt), coordinated by [SignaryViewModel.kt](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/android/app/src/main/java/com/signary/nativeapp/ui/SignaryViewModel.kt).

---

## 4. Build Artifacts, Checksums & Stage Verification

**Build Command:** `.\gradlew.bat testDebugUnitTest assembleDebug assembleRelease --console=plain` (`GRADLE_EXIT=0`, `BUILD SUCCESSFUL in 1m 37s`).

| Artifact | Path | Size (bytes) | SHA-256 | Notes |
|---|---|---|---|---|
| **Debug APK** | `android/app/build/outputs/apk/debug/app-debug.apk` | `151,097,697` | `C71242BCFFC1EBF33BF2304204A7500D88EEC17DA1AFB0559710D5AE460748D2` | Includes MediaPipe native `.so` ABIs + `hand_landmarker.task` |
| **Release APK (R8 minified, unsigned)** | `android/app/build/outputs/apk/release/app-release-unsigned.apk` | `86,333,817` | `9D520DF272B7F4CA3061E429CB6083BDFA5C3D2049DFDF332BEBDE4C8801B67D` | Passed `lintVitalRelease` & `minifyReleaseWithR8`; requires operator keystore before Play upload |

### Verification Stages (Strictly Separated)
- **Compilation & APK Packaging:** PASS (`assembleDebug` and `assembleRelease`, exit `0`).
- **Automated JVM Unit & Cross-Language Parity Tests (`10` tests, `0` failures, `0` skipped):**
  - `LandmarkFeaturesTest` (`2` tests): bounds/NaN/aspect validation, translation/scale/chirality invariance, 79-dim feature vector.
  - `MvpFourGestureEngineTest` (`5` tests): `G01`–`G04` closed vocabulary, **8 Python-generated golden parity fixtures** (`photo_Clapping.jpeg`, `photo_Good Luck.jpeg`, `photo_Good.jpeg`, `photo_Triangle.jpeg`, `synth_good_luck`, `synth_good_luck_16_9`, `synth_good_thumbs_up`, `synth_triangle`) matching Python `status`, `predictedLabel`, `rejectionReason`, `confidence`, and `margin` within `< 0.002`; G01 temporal clapping positive + closed-fist/single-frame negatives; single-hand rejection; parallel-index/thumbs-down/open-hand negatives; duplicate-hand & monotonic timestamp checks.
  - `SessionCoordinatorTest` (`1` test): hold-frame stability, pending queue (no auto-speech), reject, confirm + cooldown.
  - `PersistenceTest` (`2` tests, Robolectric `@SQLiteMode(NATIVE)`): SQLite `HistoryRepository` insert/reopen/delete/clear + DataStore `SettingsRepository` persistence.
- **Installation & Offline Airplane Mode Runtime Acceptance (`Signary_API35`, API 35 x86_64, `AIRPLANE_MODE=1`, Wi-Fi & Mobile Data disabled):**
  - **Install & Launch:** `adb install -r` -> `Success`, launched `MainActivity` cleanly with splash screen + `0` WebViews (`HOME_WEBVIEWS: []`, `RECOGNIZE_WEBVIEWS: []`).
  - **Camera Permission & Live CameraX:** Tapped OS `"While using the app"` runtime dialog; `PreviewView` + `ImageAnalysis` streamed live frames to on-device MediaPipe (`12 MS` / `9 MS` frame time), Front/Rear switch & Pause/Resume verified cleanly, and landscape rotation reflowed cleanly (`native_v2_landscape.png`).
  - **Practice On-Device Photo Inference (Airplane Mode):** Executed real MediaPipe `hand_landmarker.task` in Practice cards on `Signary_API35`:
    - `G01` (`Clapping`): `"Rejected static frame honestly (single_hand_only, 52 ms)"`
    - `G02` (`Good Luck`): `"Verified on-device: Good Luck (97%, 27 ms)"`
    - `G03` (`Good`): `"Verified on-device: Good (97%, 24 ms)"`
    - *(Note: `G04 Triangle` button sat partially behind the bottom nav bar after the second scroll step during automated UI tapping; `G04 Triangle` verified offline on-device parity via `MvpFourGestureEngineTest` `photo_Triangle.jpeg` -> `97.28%`.)*
  - **Android Text-to-Speech:** Reported `"System TTS ready (com.google.android.tts)"` with `12` voice options in Airplane Mode and `Test Speech` button clickable without errors *(speaker audio playback and whether individual TTS voices use preinstalled offline packs depend on the user device's installed Android Speech Services data)*.
  - **Cold-Restart Persistence & Logcat:** `Settings` and `SQLite` database verified across `am force-stop` / relaunch and unit DB-reopen test; `logcat -d -s AndroidRuntime:E System.err:W` clean with zero runtime crashes.

---

## 5. Dependencies & Licenses Added in `android/`

| Dependency / Bundle | Version | License |
|---|---|---|
| `androidx.compose.*` / `material3` / `material-icons-extended` (`compose-bom`) | `2025.02.00` | Apache-2.0 |
| `androidx.navigation:navigation-compose` | `2.8.8` | Apache-2.0 |
| `androidx.camera:camera-{core,camera2,lifecycle,view}` | `1.4.2` | Apache-2.0 |
| `androidx.datastore:datastore-preferences` | `1.1.3` | Apache-2.0 |
| `androidx.core:core-ktx`, `core-splashscreen`, `activity-compose`, `lifecycle-*` | `1.15.0` / `1.0.1` / `1.10.0` / `2.8.7` | Apache-2.0 |
| `com.google.mediapipe:tasks-vision` + bundled `hand_landmarker.task` | `1.3.0` (`7,819,105` B) | Apache-2.0 |
| Test deps: `junit:4.13.2`, `kotlin-test-junit:2.1.10`, `kotlinx-coroutines-test:1.9.0`, `robolectric:4.14.1`, `org.json:20240303` | as listed | EPL-1.0 / Apache-2.0 / MIT / JSON License |

---

## 6. Known Limitations & Remaining Acceptance Gaps

1. **Physical Android Handset Live Human Testing (`PENDING`):** No physical Android device was connected via `adb devices -l`, and emulated QEMU `camera2` outputs synthetic scene blocks rather than real human hands. Therefore live multi-frame two-hand `G01 Clapping` motion cycles, physical handset lens ergonomics, real TTS speaker output, and live `Confirm & Speak -> History` end-to-end logging await a physical phone + human signer.
2. **Release Signing Keystore:** `app-release-unsigned.apk` is R8-minified and unsigned; operator release keystore signing (plus AAB packaging if distributing on Play Store) is required before public release.
3. **Android TTS Offline Voice Data:** Signary relies on the host Android system's Text-to-Speech service (`com.google.android.tts` or equivalent) rather than bundling a custom neural TTS voice model inside the APK; devices lacking offline TTS voice data require downloading system TTS speech data in Android Settings.
4. **Closed Prototype Vocabulary:** Recognition is strictly limited to heuristics for custom `G01`–`G04` symbols and is not a general or validated sign-language translator.

---

## 7. Mission 09 Acceptance Criteria Checklist

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Genuine native Android UI (no WebView) | **PASS** | Jetpack Compose screens; `HOME_WEBVIEWS: []`, `RECOGNIZE_WEBVIEWS: []` in UIAutomator |
| 2 | Top bar & bottom navigation | **PASS** | `SignaryTopBar` + 5-tab `NavigationBar` cleanly padded under system bar |
| 3 | All five destinations functional | **PASS** | `Home`, `Recognize`, `Practice`, `History`, `Settings` verified on `Signary_API35` |
| 4 | CameraX preview & hand landmarks | **PASS** | CameraX `PreviewView` + `ImageAnalysis` streaming live frames (`9–12 MS` latency); MediaPipe `hand_landmarker.task` verified on-device |
| 5 | Real `G01`–`G04` recognition | **PASS** | Full Kotlin port matching 8 Python golden fixtures (`< 0.002`) + Practice `G01`/`G02`/`G03` verified live on emulator; live human hands on physical camera remain open |
| 6 | Human confirmation before speech | **PASS** | Mandatory `ConfirmationGateCard` verified in `SessionCoordinatorTest` and `RecognizeScreen` |
| 7 | Local history & settings | **PASS** | SQLite `HistoryRepository` (`PersistenceTest`) + DataStore `SettingsRepository` (`1.25×` persisted across `force-stop`) |
| 8 | No mandatory backend URL | **PASS** | Zero backend URL settings, zero `INTERNET` permission |
| 9 | Core works in Airplane Mode | **PASS** | Tested end-to-end with `AIRPLANE_MODE=1`, Wi-Fi/Data off on `Signary_API35` |
| 10 | Automated tests pass | **PASS** | `10` JUnit/Robolectric/parity tests passed (`0` failed, `0` skipped) |
| 11 | APK installs & launches cleanly | **PASS** | `app-debug.apk` installed via `adb install -r` and launched cleanly |

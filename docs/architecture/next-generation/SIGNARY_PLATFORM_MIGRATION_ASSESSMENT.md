# Signary — Windows (Tauri 2) & Android (Capacitor) Readiness Assessment (Mission 00 · Phase G)

**Key Warning:** Packaging Signary's existing `frontend/` React build inside Tauri 2 or Capacitor does **NOT** automatically bundle or run the FastAPI + Python + MediaPipe backend (`backend/app/`)! Without moving landmark detection and model execution to local native/WASM runtimes (`@mediapipe/tasks-vision` + ONNX Runtime), packaged apps remain network-tethered thin clients.

---

## 1. Existing Frontend Compatibility Baseline (`VERIFIED CURRENT IMPLEMENTATION`)

Inspected across [`frontend/package.json`](../../../frontend/package.json), [`vite.config.ts`](../../../frontend/vite.config.ts), [`useCamera.ts`](../../../frontend/src/lib/useCamera.ts), [`useSpeech.ts`](../../../frontend/src/lib/useSpeech.ts), and [`RecognitionApp.tsx`](../../../frontend/src/app/RecognitionApp.tsx):
- Clean static SPA output (`vite build`, `es2020`, relative `/assets/` & `/models/*.glb` & `/images/*.webp` bundled statically). Zero SSR/Node runtime requirement inside UI code!
- External links in Nav/Footer point to `/docs/*.md`, `/LICENSE`, `/api/docs` served by FastAPI today — packaged offline desktop/mobile builds must bundle offline Help/Notices Markdown inside the app bundle or open external docs gracefully when online.
- Heavy 3D chunks (`three ~755 KB`, `r3f ~268 KB`, `motion ~125 KB` + GLBs `~7.0 MB`) fit comfortably inside Windows installers and Android AAB asset limits (`<= 150 MB` Play base limit).

---

## 2. Windows Desktop Evaluation — Tauri 2 vs. Signary Requirements

| Dimension | Finding & Compatibility Assessment | Required Engineering Workspaces |
|---|---|---|
| **Runtime & WebView** | Renders existing React 18 + Three.js WebGL app smoothly via **Microsoft Edge WebView2** (built into Windows 10/11; supports WebGL2, WebAssembly, SIMD, `onnxruntime-web` & `@mediapipe/tasks-vision`). | Bundle local `.wasm` & `hand_landmarker.task` inside Tauri assets (`offline CSP clean`, zero CDN requests to `jsdelivr`/`googleapis`!). |
| **Camera Access (`getUserMedia`)** | WebView2 handles `navigator.mediaDevices.getUserMedia` natively and pops a Windows prompt. **Critical Caveat:** If the user denies access once, WebView2 caches the block permanently inside `AppData\Local\<app>\EBWebView\Default\Preferences` with **no runtime JS API to re-prompt**. | Add a Windows Tauri permission recovery helper instructing the user cleanly or clearing/opening Windows Privacy Camera Settings cleanly before restarting capture. |
| **Microphone Permissions** | Speech output (`useSpeech.ts`) needs no mic; future voice features follow same WebView2 permission rules + Windows Privacy toggle check. | Declare cleanly in app capabilities only when voice input is actually added. |
| **Native Filesystem Boundaries** | Tauri 2 uses capability-scoped `tauri-plugin-fs` + `$APPDATA` / `$APPLOCALDATA`. Strict `capabilities/default.json` prevents arbitrary `C:\` filesystem reads/writes from compromised JS. | Scope FS plugin strictly to `$APPLOCALDATA/signary/{models,packs,datasets,sync}` and verify SHA-256 + Ed25519 inside Rust core before persisting downloads. |
| **Local Inference Speed** | Two clean choices: (1) Run MediaPipe WASM/WebGL + `onnxruntime-web` inside WebView2 WebWorker; (2) Execute ONNX in native Rust (`ort` crate) over landmarks via typed Tauri IPC for minimal overhead. | **Recommended:** `@mediapipe/tasks-vision` (WebGL GPU worker) + `onnxruntime-web` initially for `100%` JS code parity across Web/Tauri, with optional Rust `ort` acceleration later. |
| **Local Model & Token Storage** | Store `.onnx` bundles & packs under `$APPLOCALDATA` encrypted/verified; store user JWT/refresh tokens in Windows Credential Manager (`tauri-plugin-keyring`). | Do NOT store unencrypted bearer tokens in browser `localStorage`! |
| **Offline Speech (`TTS`)** | WebView2 `window.speechSynthesis` delegates to Windows SAPI/OneCore voices cleanly if installed, though headless/stripped Windows SKUs vary. | Wrap `useSpeech` in `SpeechAdapter`: use Web Speech first, fall back to a Tauri Rust command invoking `Windows.Media.SpeechSynthesis` (`WinRT`). |
| **Installer & Auto-Update** | Tauri bundler outputs standard **NSIS (`.exe`) and MSI (`.msi`)** installers (~`10–18 MB` shell + `~15 MB` bundled models/assets) + built-in signed `tauri-plugin-updater`. | Sign both the Windows `.exe`/`.msi` (Authenticode) and updater manifests strictly before external release. |

---

## 3. Android Evaluation — Capacitor vs. Signary Requirements

| Dimension | Finding & Compatibility Assessment | Required Engineering Workspaces |
|---|---|---|
| **Runtime & WebView** | Capacitor packages `dist/` inside Android System WebView (Chromium-based). Configure **`server.androidScheme: "https"`** in `capacitor.config.ts` so `window.isSecureContext` stays `true` (`useCamera.ts#L64` checks `isSecureContext`!). | Ensure Three.js WebGL performance tuning (`dpr`, `42k`-tri `male_presenter.glb` LOD test) on mid-range Android GPUs (`REQUIRES EXTERNAL VALIDATION`). |
| **Android Camera Permissions** | Unlike WebView2, Chromium `getUserMedia` inside Android WebView requires **`AndroidManifest.xml` (`CAMERA`)**, HTTPS scheme, runtime permission dialog via Capacitor (`@capacitor/camera` / custom permission prompt), and **`WebChromeClient.onPermissionRequest`** bridging WebView grants cleanly! | Build thin Kotlin `SignaryCameraPlugin` requesting `Manifest.permission.CAMERA` with explicit `never_ask_again -> Open App Settings` UX (never silently fails). |
| **Microphone Permissions** | Omit `RECORD_AUDIO` from `AndroidManifest.xml` until/unless Signary genuinely adds audio input (`least privilege` Store compliance!). | Do NOT request unused microphone permissions on Google Play! |
| **Application Lifecycle** | Android destroys background WebGL contexts and pauses camera streams on `onPause` / screen lock. `Hero3DScene` and `useCamera` already handle unmount cleanup (`useCamera.ts#L107`), **but need explicit `@capacitor/app` `appStateChange` pause/resume hooks**. | Auto-pause recognition loop & release `Camera` cleanly on app background (`Pause -> Stop camera -> Re-acquire on foreground`). |
| **Local Inference** | Passing `640×480` frames over JS-to-Native JSON bridge at `15 fps` is sluggish; running MediaPipe WebGL WASM inside Android WebView competes with Three.js (`Hero3DScene`) for GPU/RAM on budget phones. | **Recommended:** Native Android Kotlin plugin (`com.google.mediapipe:tasks-vision` + **`com.microsoft.onnxruntime:onnxruntime-android`**) processing `CameraX` `ImageAnalysis` frames natively on GPU/NNAPI, streaming **lightweight 21-landmark JSON events (`~2 KB/frame`)** cleanly up to React UI! Fallback to WASM if non-CameraX file upload. |
| **Encrypted Local Storage** | Store auth tokens in **`Android Keystore` / `EncryptedSharedPreferences`**; store private offline user datasets & packs inside `Context.filesDir` encrypted with AES-GCM keystore keys (`not readable by other apps`). | Zero storage on external SD card (`READ_EXTERNAL_STORAGE` avoided via Scoped Storage picker). |
| **Offline Speech (`TTS`)** | `window.speechSynthesis` is **often incomplete or unavailable inside Android System WebView**! | Mandatory **`AndroidTextToSpeech` Capacitor plugin** (`android.speech.tts.TextToSpeech`) under unified `SpeechAdapter` — supports full offline Android OS voice packs natively! |
| **APK / AAB Packaging** | Builds standard debug `.apk` and Play Store **`.aab` (Android App Bundle)** (`<= 150 MB` base module easily met even with bundled `hand_landmarker.task` `7.8 MB` + GLBs `~7 MB`). | Use Play App Signing + runtime ProGuard rules keeping MediaPipe/ONNX JNI symbols intact. |

---

## 4. Direct Comparison & Recommended Shared Architecture (`PROPOSED DESIGN`)

| Factor | **Tauri 2 (Windows)** | **Capacitor (Android)** | Shared Strategy |
|---|---|---|---|
| **UI Code Reuse** | **`95%+`** existing React/Tailwind/R3F codebase | **`95%+`** existing React/Tailwind/R3F codebase | Single `frontend/src/` codebase; isolate platform specifics inside `frontend/src/platform/{web,tauri,capacitor}/`. |
| **Camera Path** | WebView2 `getUserMedia` + WebGL/WASM MediaPipe in WebWorker | Native `CameraX` + MediaPipe Android Tasks plugin streaming 21 keypoints to UI | Both implement TypeScript `HandLandmarkStream` emitting identical `HandObservation` structs into shared `core/`. |
| **Classifier Path** | `onnxruntime-web` (or Rust `ort`) executing shared `.onnx` | `onnxruntime-android` native inside Kotlin OR `onnxruntime-web` over `2 KB` landmark arrays | Both load identical signed `.onnx` + `manifest.json` + Language Pack bundle. |
| **Speech Output** | Web Speech API + WinRT fallback | **Native Android `TextToSpeech` plugin** | Shared `SpeechAdapter` (`isSpeaking`, `listVoices`, `speak`, `stop`) wired cleanly to `ConfirmationCard`. |
| **Secure Storage** | `$APPLOCALDATA` + Windows Keyring | App internal `filesDir` + Android Keystore | Typed `StorageAdapter` + `SecretVaultAdapter` interfaces injected at `App.tsx` boot. |

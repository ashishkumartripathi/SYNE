# ADR-008: Windows (Tauri 2) & Android (Capacitor) Application Architecture

- **Status:** `Partially Superseded` *(Windows Tauri 2 adopted cleanly; Android Capacitor WebView approach was superseded in Mission 09 by Native Kotlin + Jetpack Compose + CameraX + local MediaPipe Tasks in `android/`, preserving zero WebViews in core mobile recognition.)*

## 1. Context
[`frontend/`](../../../frontend/) is a clean Vite + React 18 + Tailwind + R3F Three.js SPA communicating solely over REST (`api.ts`) with zero SSR dependency, utilizing `getUserMedia` (`useCamera.ts`) and browser `window.speechSynthesis` (`useSpeech.ts`).

## 2. Problem
Signary needs native-feeling installable Windows desktop and Android applications without rewriting UI screens three times, while handling genuine OS differences in WebView camera permissions, background lifecycles, encrypted storage, offline speech synthesis, and GPU inference performance.

## 3. Options Considered
1. **Rebuild native C#/WPF/WinUI and native Jetpack Compose UIs separately:** `3×` frontend engineering and UI drift (`Michelle/Liam` Three.js stage cannot share R3F code directly).
2. **Electron for Windows + pure browser Chrome wrapper on Android:** Electron bloats desktop binaries with duplicate Chromium (`~120+ MB`) vs Windows WebView2; bare Android WebView fails offline camera/storage/TTS ergonomics.
3. **Shared React SPA Core + Platform Adapter Interface (`Tauri 2` on Windows + `Capacitor` on Android):** Share `95%+` UI/Three.js/`core/` TypeScript cleanly; adapt hardware boundaries strictly behind `CameraAdapter`, `InferenceAdapter`, `StorageAdapter`, `SecretVaultAdapter`, and `SpeechAdapter`:
   - **Windows (Tauri 2):** Edge WebView2 UI + WebWorker MediaPipe/ORT + Rust `keyring`/FS capabilities + permission-denial recovery UI + WinRT TTS fallback.
   - **Android (Capacitor):** HTTPS scheme WebView UI + Kotlin `CameraX -> native MediaPipe Tasks + onnxruntime-android` landmark bridge + `Android Keystore` encrypted storage + native `TextToSpeech` plugin + `@capacitor/app` background camera release.

## 4. Recommended Decision
Adopt **Option 3 (Shared React/TS SPA + Platform Adapters over Tauri 2 and Capacitor)**.

## 5. Consequences
- Positive: Maximizes UI/design consistency across Web, Windows, and Android; keeps installers lightweight; solves Android WebView TTS and camera throughput via thin Kotlin plugins.
- Negative: Requires native Kotlin CI build (`Gradle/Android SDK`) and Windows Tauri/Rust CI runners alongside Node/Python.

## 6. Security Implications
- Enforces OS-specific least privilege: strict Tauri `capabilities/` FS whitelist, hardware-backed Android Keystore & Windows Credential Locker for tokens/keys, and omitting `RECORD_AUDIO` until actually used.

## 7. Dependencies
- `ADR-002` (Hybrid execution), `ADR-007` (MediaPipe + ORT), `M6`, `M8`.

## 8. Verification Criteria
- Physical Windows 10/11 & mid-range Android hardware tests pass camera deny/recovery, background lifecycle release, offline `.onnx` + TTS, and code-signing verification (`Gate G9`).

# SYNE — Launch & Public Demo Guide

Welcome to **SYNE**, an offline-first sign-language communication platform uniting real-time hand recognition, human-confirmed text & speech output, Personal Gesture Shortcuts, and a 3D animated presenter.

---

## 1. Quick Start on Windows (Recommended Launch)

All SYNE Python, Node, and model artifacts reside on `K:`.

**Option A — Double-click launcher (simplest):**  
Double-click `Start-SYNE.cmd` in the project root folder. It waits until the local backend is ready (~25–30s on cold import) and then opens your browser directly to SYNE.

**Option B — PowerShell command:**  
Run from PowerShell in the project root:

```powershell
.\scripts\run.ps1 -Open
```

Or to start on a custom port (for example `8088`):

```powershell
.\scripts\run.ps1 -Port 8088
```

Then open directly in your browser (Edge or Chrome recommended for webcam + Speech Synthesis):

- **SYNE Primary Communication Workspace (Demo View):** `http://127.0.0.1:8000/app?demo=1`
- **SYNE Overview Showcase:** `http://127.0.0.1:8000/`

> **Note on Packaged `.exe` Installer:** Source configuration for the Tauri v2 Windows shell (`frontend/src-tauri/tauri.conf.json`) is updated to **Syne**; rebuilding a standalone `.exe` installer requires installing a `K:`-resident Rust/Cargo toolchain (`cargo.exe` / `rustc.exe` are not currently installed on `K:`). Launching via `.\scripts\run.ps1` runs the latest complete verified SYNE build directly.

---

## 2. Step-by-Step Public Demo Walkthrough

1. **Allow Camera Permission:** When prompted on `/app?demo=1`, allow camera access. SYNE initializes MediaPipe WASM hand tracking cleanly on-device (`On-device · Offline ready`).
2. **Test Working Static & Dynamic Signs:**
   - Hold **Open Palm** (`HELLO`), **Thumbs Up** (`YES`), **Thumbs Down** (`NO`), **Peace** (`PEACE`), **OK Sign** (`OK`), or **I Love You** (`I LOVE YOU`) briefly (~`1.6s` dwell by default).
   - Try dynamic **Wave Greeting** (lateral open-hand wave) or two-hand **Clapping** (`G01` -> `Great job!`).
   - Observe uncertain/small/occluded hands failing closed cleanly (`uncertain` / `no hand`) rather than guessing.
3. **Review & Confirm Before Speaking:** Recognized gestures enter the confirmation card. Click **Confirm & Speak** to append to your sentence/transcript and trigger voice synthesis (**Michelle** or **Liam**) + 3D animation.
4. **Personal Gesture Shortcuts (`My Gestures`):** Open **My Gestures**, capture a hand pose from camera, type a custom phrase (e.g., *"Please give me a moment."*), inspect collision warnings if similar to a standard sign, choose priority, and export/import checksum-verified encrypted backups.
5. **Offline Language Libraries & Everyday Phrases:** Open **Language: ASL / ISL** or tap categorized **Everyday Phrases** to speak/insert common sentences offline.

---

## 3. Android Native App Launch (Emulator or Device)

- **APK Output Path:** `android/app/build/outputs/apk/debug/app-debug.apk`
- Runs 100% natively in Compose (`0` WebViews) with offline CameraX + MediaPipe `hand_landmarker.task`, encrypted `AndroidKeyStore` Personal Shortcuts (`My Gestures`), separated ASL/ISL draft composition, and offline Android TTS.
- Install to a connected device or `K:` emulator:
  ```powershell
  adb install -r -g android/app/build/outputs/apk/debug/app-debug.apk
  ```

---

## 4. Honest Scope Disclosure

- **Verified working today:** 12 static single-hand poses, 4 two-hand MVP gestures (`G01–G04`), local lateral wave greeting, Personal Gesture Shortcuts, Everyday Conversation Phrases, confirmation-gated TTS, and 3D Michelle/Liam animation.
- **Experimental / Research:** Generalized continuous multi-sign video translation and full ASL/ISL grammar remain in active research (`linguisticValidated: false`, `0` consented human temporal cohorts on disk). Do not present prototype gesture sets as complete ASL/ISL language translation.

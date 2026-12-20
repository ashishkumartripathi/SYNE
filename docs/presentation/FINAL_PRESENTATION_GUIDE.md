# Signary — Final Technical & Academic Presentation Guide

**Document Status:** Slide Content & Technical Guide Prepared (`2026-12-06`)  
**Workspace:** `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype` (`feature/signary-3d-experience`)  
**Scope & Verification Note:** Android UI and offline workflows are verified on Android Emulator (`Signary_API35`) only (**Emulator Tested** — no physical Android device or human-participant accuracy study has been run). Binary metadata, SHA-256 checksums, and release verification for supplied `.exe` and `.apk` files remain **[Pending owner-supplied artifact paths]** until provided for inspection.

---

## 1. Project Overview

**Signary** is a local-first gesture recognition, accessibility communication, and interactive visual learning platform built to bridge everyday visual-to-spoken communication gaps without requiring cloud video servers or deceptive AI claims. It ships as a web/desktop FastAPI + React system (supporting browser & Windows desktop execution) alongside an offline-first **Native Android application** (`android/`, Kotlin + Jetpack Compose + CameraX + MediaPipe) preserving the full product experience on-device.

---

## 2. Problem Statement

- Globally, **over 1.5 billion people** experience some degree of hearing loss and **~430 million** live with disabling hearing loss requiring rehabilitation (WHO), while **~70+ million deaf people** communicate through **300+ distinct national sign languages** (WFD / UN).
- Daily service desks, clinics, classrooms, and mobile interactions remain overwhelmingly audio/text-first, forcing reliance on ad-hoc note-taking or improvised gestures.
- Naive camera translation prototypes frequently fail in real interactions by **hallucinating forced guesses on empty or ambiguous frames**, **speaking errors automatically without consent**, and **sending raw user video to external servers**.

---

## 3. Project Objectives

1. **Deterministic & Honest Recognition:** Recognize well-defined single-hand and two-hand gestures from 21-point MediaPipe landmarks while explicitly rejecting `no_hand`, `unknown`, `hand_too_small`, and `ambiguous` frames.
2. **Human-in-the-Loop Agency:** Never auto-speak or auto-append raw predictions; require explicit **Confirm & Speak / Reject / Retry** user confirmation before TTS speech or transcript insertion.
3. **Full Cross-Surface Parity Offline on Android:** Deliver Recognition Studio, Unified 1H/2H routing, Transcript Composer, Michelle & Liam presenter voice profiles, Interactive Flashcards & Quiz, 19-Target Reference Index, Dataset Consent Studio, History, and Settings natively on Android without any WebView or backend URL.
4. **Privacy-First Dataset Governance:** Separate camera permission from dataset consent, reject PII in participant identifiers, lock `train`/`val`/`test` splits per participant, and persist landmarks/metadata only — never raw images or video.

---

## 4. Proposed Solution

Signary implements a **Unified On-Device Recognition Architecture** combining:
- **Deterministic 12-Class Static Single-Hand Classifier (`landmark_core`):** `open_palm` (`HELLO`), `closed_fist` (`STOP`), `thumbs_up` (`YES`), `thumbs_down` (`NO`), `ok_sign`, `peace_sign`, `pointing_index`, `three_fingers`, `four_fingers`, `i_love_you`, `call_me`, and `l_sign` (Space control).
- **Custom Four-Gesture Two-Hand Prototype (`landmark_mvp4`):**
  - `G01` — **Clapping** (dynamic temporal cycle analysis across repeated open-palm close/open cycles)
  - `G02` — **Good Luck** (crossed extended index fingers)
  - `G03` — **Good** (both hands displaying upward thumbs-up)
  - `G04` — **Triangle** (open hands forming an upper index-tip apex & horizontal thumb base)
- **Dual-Mode Visual Learning & Communication Studio:** Combines live recognition with Transcript editing (`Space`, `Undo`, `Copy`, `Clear`, `Speak All`), 12 interactive Flashcards, a 12-question Quiz, a 19-target Reference Index (honestly classifying static vs motion/body-anchored signs), and Android Text-to-Speech output tuned per presenter profile (`Michelle` / `Liam`).

---

## 5. System Architecture

### 5.1 Backend + Web / Windows Architecture
- **FastAPI ASGI (`backend/app/main.py`):** Serves built React SPA (`backend/frontend_dist/`), `/api/v1/health`, `/api/v1/gestures`, `/api/v1/predict/frame`, `/api/v1/predict/image`, `/api/v1/predict/sequence`, and operator-gated `/api/v1/dataset/*`.
- **MediaPipe Worker Pool + Engine Registry (`backend/app/services.py`):** Coordinates `landmark_core`, `landmark_ml` (optional), `landmark_temporal` (experimental/fail-closed), and diagnostic-only `asl_cnn`.
- **Frontend (`frontend/src/`):** React 18 + Vite + Tailwind + Three.js (`Michelle` & `Liam` 29-bone WebGL rigs on web landing/studio).

### 5.2 Native Android Architecture (`android/`)
- **UI & Navigation (`MainActivity.kt`, Jetpack Compose + Material 3):** Pure single-activity native navigation across `Home`, `Recognize`, `Learn` (Flashcards / Quiz / Reference), `History`, `Settings`, and `Dataset Studio`. **Zero WebViews.**
- **Camera & Vision (`CameraX 1.4.2` + `MediaPipe Tasks Vision 1.3.0`):** Captures frames on-device into `MediaPipeHandLandmarkerClient` (`hand_landmarker.task` bundled locally in `app/src/main/assets/models/`).
- **Unified Kotlin Engine (`recognition/`):** `LandmarkFeatureExtractor` -> `LandmarkCoreClassifier` (12 static) & `TwoHandTracker` + `MvpFourGestureEngine` (`G01`–`G04`) unified through `UnifiedRecognitionPipeline` and `RecognitionSessionCoordinator`.
- **Local Persistence (`data/`):** SQLite v2 (`HistoryRepository`), Jetpack DataStore (`SettingsRepository`), and file-backed consent/JSONL landmark ledger (`DatasetConsentRepository`).
- **Legacy Preservation:** Capacitor WebView wrapper in `frontend/android/` remains preserved untouched and separate from `android/`.

---

## 6. Technologies Used

- **Core Languages & UI:** Kotlin (`compileSdk 35`, `minSdk 28`), Jetpack Compose (`compose-bom:2025.02.00`), Python `3.13`, TypeScript / React `18.3`, Tailwind CSS, Three.js / React Three Fiber (web landing & studio).
- **Computer Vision & ML Infrastructure:** Google MediaPipe `tasks-vision:1.3.0` (`hand_landmarker.task`, Apache-2.0), CameraX `1.4.2`, custom invariant landmark normalization (`79` features single-hand static; `TwoHandTracker` temporal windowing).
- **Storage & Speech:** Android `TextToSpeech` (offline-capable voices + pitch/rate profiles), Android SQLite, Jetpack DataStore Preferences, FastAPI + Pydantic v2 + Uvicorn.

---

## 7. Single-Hand & Two-Hand Recognition Workflow

1. **Zero Hands Detected:** Returns `NO_HAND` immediately; clears hold candidate counters while honoring temporal grace checks (`G01`).
2. **One Hand Detected:**
   - In `UNIFIED_AUTO` or `SINGLE_HAND_CORE`: checks hand size (`tooSmall` -> `unknown`), normalizes 21 landmarks into 79 rotation/scale/chirality-invariant features, scores all 12 static classes via conjunctive scoring + sharpened softmax with OOD anchor (`0.55`), and rejects low-confidence or narrow-margin poses cleanly.
   - In `TWO_HAND_MVP4`: reports `ONE_HAND` (`single_hand_only`) until the second hand appears.
3. **Two Hands Detected (`UNIFIED_AUTO` or `TWO_HAND_MVP4`):** `TwoHandTracker` assigns canonical hand slots across frames, checks `G01` dynamic open-palm clapping cycles first, then evaluates `G02`/`G03`/`G04` geometry rules with winner-margin rejection (`G02` vs `G03` vs `G04`).
4. **Human Gate & Output:** Requires consecutive hold stability before staging `PendingConfirmation`; speech and transcript insertion occur **only** upon user **Confirm**.

---

## 8. Offline Architecture (Android)

- Stripped transitive `INTERNET` and `ACCESS_NETWORK_STATE` permissions via `tools:node="remove"` in `android/app/src/main/AndroidManifest.xml`.
- All model assets (`hand_landmarker.task`, reference images, vocabulary, 21-point hand glyphs), SQLite history logs, DataStore settings, and JSONL Dataset Studio files reside locally in app assets / `filesDir`.
- Tested on Android Emulator (`Signary_API35`) in **Airplane Mode (`airplane_mode_on = 1`)** with Wi-Fi and mobile data disabled.

---

## 9. Android & Windows Deliverable Details

| Platform | Location | Status |
|---|---|---|
| **Windows Deliverable (`.exe`)** | `[Pending verification — awaiting exact path from user]` | Not yet verified |
| **Android Deliverable (`.apk`)** | `[Pending verification — awaiting exact path from user]` | Awaiting supplied path for final hash & emulator check |
| **Legacy Capacitor Wrapper** | `frontend/android/` | Preserved untouched; excluded from flagship native demonstration |

---

## 10. Privacy & Consent Approach

- **In-Memory Live Frames:** Camera frames are analyzed transiently for 21-point landmarks and recycled immediately; never saved as photos or video.
- **Permission Separation:** Granting Android `CAMERA` runtime permission authorizes live preview/recognition **only** — it never authorizes dataset collection.
- **Consent Ledger (`DatasetConsentRepository`):** Enforces pseudonymous ID slugs (`[a-zA-Z0-9_-]`), rejects PII keywords (`@`, `email`, `phone`, etc.), locks `train`/`val`/`test` split roles to prevent leakage, and supports single-participant **Withdraw & Erase** plus full dataset **Purge All**.

---

## 11. Presentation Slide Structure (Aligned with Existing 16-Slide Storyboard)

The slide narrative aligns with `docs/presentation/SIGNARY_FLAGSHIP_PRESENTATION_STORYBOARD.md`:
- **Slides 01–04 (Why Signary Exists):** Reveal (`#FAF7F2`), Global Scale (`430M+` / `70M+` / `300+`), Everyday Counter Friction (`#0E0D0C`), Honest Pause > Fast Guess.
- **Slides 05–08 (Solution & Architecture):** Local Geometry (21 points), Unified 1H/2H Routing + Confirmation Gate, Web `Michelle`/`Liam` Showcase vs Native Android Capabilities.
- **Slides 09–12 (Live Product Walkthrough & Ethics):** Live Studio (`Unified`, Transcript Composer, Speech Gate), Learn Suite (Flashcards/Quiz/Reference 19), Consent-First Dataset Studio & Zero-Network Android Architecture.
- **Slides 13–16 (Verification Honesty & Roadmap):** What is Verified (automated & emulator tested) vs Known Limits (no human-signer accuracy study yet; native 3D Filament bridge future work), Roadmap & Closing Call.

---

## 12. Known Limitations & Honest Disclosure Boundaries

1. **Custom Prototype Vocabulary ≠ Standardized Sign Language:** `G01`–`G04` are custom four-gesture prototype symbols, and the 12 static classes represent stationary handshape shortcuts; Signary does not constitute validated ISL, ASL, or full signed-language translation.
2. **Android Verified on Emulator Only (`Emulator Tested`):** All runtime checks ran on `Signary_API35` x86_64 emulator using simulated virtual camera feed (`66–70 ms` frame path on emulator) and bundled reference images (`Test Photo` is supplementary pipeline proof, **not** live real-world accuracy). Physical handset hardware & human participant accuracy trials remain future work.
3. **3D GLB Avatar Animation Boundary:** Interactive rigged `michelle.glb` and `male_presenter.glb` Three.js WebGL avatars run on the web/Windows frontend, whereas Native Android currently provides **presenter profile switching (`Michelle` / `Liam`), tuned TTS rate & pitch, animated `SpeechWaveform`, and 21-point `HandGlyphCanvas`**; native Android Filament GLB bone retargeting + `michelle.glb` license replacement remain deferred.

---

## 13. Future Development Roadmap

1. **Physical Handset & IRB/Consent-Gated Human Pilot:** Conduct multi-participant accuracy, lighting, and latency evaluations across the 12 static and `G01`–`G04` classes.
2. **Native Filament 3D Presenter Bridge + CC0 Replacement Asset:** Port skeletal animation from `presenterRig.ts` to Google Filament `gltfio-android` and replace `michelle.glb` with an explicitly CC0/MIT-cleared mesh.
3. **Validated Temporal Engine Promotion:** Collect real human temporal datasets via Dataset Studio and evaluate sequence models against pre-declared promotion gates (`landmark_temporal`).

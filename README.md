<div align="center">

<h1 align="center">
  <img src="docs/assets/syne-banner.svg" alt="SYNE — Offline-First Sign Language Communication Platform" width="1200" />
</h1>

**Offline-first 21-point hand landmark recognition, human-confirmed speech output, encrypted personal gesture shortcuts, and holistic multimodal dataset governance.**

![Python](https://img.shields.io/badge/Python-3.13-1F4B43?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-1F4B43?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18%20%2B%20TypeScript-1F4B43?style=for-the-badge&logo=react&logoColor=white)
![MediaPipe](https://img.shields.io/badge/MediaPipe-21--Point%20Vision-D9542B?style=for-the-badge)
![Android](https://img.shields.io/badge/Android-Kotlin%20%2B%20Compose-1F4B43?style=for-the-badge&logo=android&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-236%20Pytest%20%C2%B7%2084%20Vitest%20%C2%B7%2028%20Android-2ea043?style=for-the-badge)
![License](https://img.shields.io/badge/License-MIT-33383F?style=for-the-badge)

**[Quickstart](#-getting-started)** • **[Capabilities](#-current-capabilities)** • **[Recognition Pipeline](#-recognition-pipeline)** • **[Architecture](#-architecture-overview)** • **[API Reference](#-api-surface)** • **[Limitations](#-limitations--honest-scope)**

</div>

---

## About SYNE

**SYNE** is an independent, offline-first sign-language communication platform designed to bridge everyday sign-to-text and sign-to-speech interaction across **Windows Desktop**, **Web**, and **Native Android**—without relying on cloud inference or remote servers for core recognition.

SYNE is engineered with strict **scientific and product honesty**:

| Maturity Tier | What Exists Today in SYNE |
|:---|:---|
| **Active On-Device Runtime** | Local MediaPipe 21-point hand tracking (WASM offline on Web/Windows; CameraX + Tasks Vision on Android) supporting **12 static baseline handshapes** (`HELLO`, `STOP`, `YES`, `NO`, `OK`, `PEACE`, `ATTENTION`, `THREE`, `FOUR`, `I LOVE YOU`, `CALL`, `SPACE`), **4 two-hand MVP gestures (`G01–G04`)**, local wave greeting detection, encrypted **Personal Gesture Shortcuts ("My Gestures")**, and categorized **Everyday Conversation Phrases**. |
| **Experimental Research Stack** | Holistic `(24, 48)` sequence pipeline (`syne.holistic_48d` v1.1.0), contiguous boundary segmentation, 8-clause contributor consent & provenance governance, and `TCN-Attention` / `ExtraTrees` training infrastructure. Remains **fail-closed** (`usable: false`, `humanValidated: false`, `linguisticValidated: false`) until consented multi-signer ASL and ISL cohorts complete collection and qualified linguistic review. |
| **Quarantined Legacy Model** | Inherited `signary-cnn-v1` scored `3.85%` (`1/26`) on external evaluation ([`docs/eval_smoke/report.json`](docs/eval_smoke/report.json)) and remains permanently disabled (`usable: false`). |

---

## Current Capabilities

| | |
|:---|:---|
| **Offline Recognition Studio (`/app?demo=1`)**<br/>Real-time 21-point landmark overlay, probability-space confidence & margin gates (`top_raw >= 0.72` floor), anatomical collapsed-hand rejection, and strict isolation blocking single-image uploads in `landmark_temporal` mode. | **Human-Confirmed Speech & 3D Presenter**<br/>Mandatory **Confirm & Speak** gate before transcript insertion or Web Speech TTS playback, synchronized **Michelle / Liam** Three.js 3D presenter with SVG WebGL fallback, editable transcript, and `Speaking… (Stop)` cancellation. |
| **Encrypted Personal Shortcuts ("My Gestures")**<br/>User-defined gesture-to-sentence shortcuts stored locally with `WebCrypto` AES-GCM (Web/Desktop) and `AndroidKeyStore` AES-256-GCM (Android), collision detection against standard signs, and SHA-256 export/import. | **Native Android & ASL/ISL Pack Foundation**<br/>Zero-WebView Kotlin + Jetpack Compose app (`com.signary.mobile`) verified offline in Airplane Mode on emulator, with independent ASL and ISL `LanguageLibraryManager` and `DataStore` persistence. |
| **Dataset Studio & 8-Clause Consent (`/dataset`)**<br/>Opt-in operator capture workflow preserving 3D `[x, y, z]` dual-hand landmarks, upper-body pose anchors, facial NMS cues, monotonic timestamps, and immediate `ProvenanceStore` withdrawal cascades. | **Strict Local-First Privacy**<br/>Live camera inference runs strictly in RAM (`0` frames persisted to disk). Dataset capture endpoints return `HTTP 403` by default unless `SIGNARY_ENABLE_DATA_CAPTURE=true` is explicitly configured. |

> [!NOTE]
> **Live Application Screenshots:** Interactive Chrome DevTools capture (`DevToolsActivePort`) is unavailable in the current headless host environment, so live browser PNG screenshots (`syne-landing.png`, `syne-recognition-studio.png`, `syne-dataset-studio.png`) are omitted rather than fabricated. Launch `.\scripts\run.ps1 -Open` locally on Windows to inspect the live 3D landing page, Recognition Studio, and Dataset Studio directly.

---

## Recognition Pipeline

<div align="center">
  <img src="docs/assets/syne-recognition-pipeline.svg" alt="SYNE Verified Recognition Pipeline" width="1160" />
</div>

1. **Input Capture:** WebRTC (`useCamera.ts`), Android CameraX, or static image upload (explicitly blocked when `landmark_temporal` is active).
2. **MediaPipe Vision:** 21-point hand landmarks (`hand_landmarker.task`), upper-body pose anchors (`pose_landmarker_lite.task`), and facial NMS cues (`face_landmarker.task`) via offline WASM or native runtimes.
3. **Anatomical Normalization:** Wrist-centered, palm-scaled, chirality-aligned 79D static features (`landmark_features.py`) and `(24, 48)` holistic sequences (`syne.holistic_48d` v1.1.0), rejecting collapsed/implausible digit bone chains and non-contiguous jitter spikes.
4. **Decision & Uncertainty Gates:** `LandmarkCoreClassifier` enforces `top_raw >= 0.72` plus probability-space confidence and margin thresholds, exposing `raw_margin` separately.
5. **Human Confirmation & Communication:** Calibrated static dwell (`1.6s` default) queues a confirmation card before committing to the editable transcript or Web Speech TTS.

---

## Architecture Overview

<div align="center">
  <img src="docs/assets/syne-architecture.svg" alt="SYNE System Architecture" width="1160" />
</div>

---

## Technology Stack

- **Frontend & Windows Desktop:** React 18, TypeScript, Vite, Tailwind CSS, Three.js / React Three Fiber, Framer Motion, `@mediapipe/tasks-vision`, Tauri configuration (`frontend/src-tauri/`).
- **Backend & ML Governance:** Python 3.13, FastAPI, Uvicorn, Pydantic, MediaPipe, NumPy, scikit-learn, TensorFlow Lite / Keras (training & evaluation pipelines under `backend/training/`).
- **Native Android:** Kotlin, Jetpack Compose, CameraX, MediaPipe Tasks Vision, `DataStore`, `AndroidKeyStore`.

---

## Getting Started

### Windows Quick Launch

```powershell
# Launch SYNE FastAPI server + built web workspace and open http://127.0.0.1:8000/app?demo=1
.\scripts\run.ps1 -Open
```

- **Recognition Studio:** `http://127.0.0.1:8000/app?demo=1`
- **Overview Landing:** `http://127.0.0.1:8000/`
- **Interactive API Docs:** `http://127.0.0.1:8000/api/docs`

### Manual Development Setup

```powershell
# Backend (from backend/)
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend (from frontend/)
npm install
npm run dev      # development server
npm run build    # emits production bundle to backend/frontend_dist/
```

See [`docs/LAUNCH_GUIDE.md`](docs/LAUNCH_GUIDE.md) and [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) for environment configuration and Android APK installation.

---

## API Surface

| Endpoint | Purpose |
|:---|:---|
| `GET /api/v1/health` | Runtime readiness and detector status |
| `GET /api/v1/gestures?engine=...` | Engine-scoped vocabulary (`landmark_core`, `landmark_ml`, `landmark_mvp4`, `landmark_temporal`, `asl_cnn`) |
| `GET /api/v1/model` | Active model metadata, calibration flags, and decision policy |
| `GET /api/v1/model/holistic-contract` | Formal `syne.holistic_48d` (`1.1.0`) tensor specification |
| `POST /api/v1/predict/image` | Static single-image recognition |
| `POST /api/v1/predict/frame` | Single camera frame recognition |
| `POST /api/v1/predict/sequence` | Sliding-window temporal sequence recognition (`DELETE /api/v1/predict/sequence/{session_id}` cleans up buffers) |
| `POST /api/v1/dataset/*` | Consent, session, and holistic capture routes (disabled by default via `SIGNARY_ENABLE_DATA_CAPTURE=false`) |

Full request/response schemas are documented in [`docs/API_DOCUMENTATION.md`](docs/API_DOCUMENTATION.md).

---

## Dataset Governance & Privacy

- **Zero-Video Live Inference:** Webcam frames during recognition remain strictly in memory and are never saved to disk.
- **8-Clause Un-Preselected Consent:** First-party dataset collection requires explicit un-preselected consent across 7 mandatory clauses (`recording_permission`, `storage_and_processing`, `commercial_model_training`, `feature_extraction_and_landmarks`, `research_and_evaluation`, `withdrawal_procedure`, `retention_and_deletion`) with `demonstration_usage` strictly optional and separate.
- **Fail-Closed Commercial Provenance:** `ProvenanceStore` and `CommercialProvenancePolicyEngine` block research-only or unclear-licence sources from commercial training and immediately cascade participant withdrawals.
- **ASL & ISL Isolation:** ASL and ISL datasets, sessions, vocabularies, and linguistic review ledgers are enforced separately (`language_mismatch` `HTTP 409` on cross-language writes).

See [`docs/SECURITY_AND_PRIVACY.md`](docs/SECURITY_AND_PRIVACY.md) and [`docs/DATASET_DOCUMENTATION.md`](docs/DATASET_DOCUMENTATION.md).

---

## Testing & Validation

Verified across the current codebase:

| Suite | Command | Latest Result |
|:---|:---|:---|
| **Backend (`pytest`)** | `python -m pytest -ra --disable-warnings` | **`236 passed, 1 skipped`** (`test_identity_auth.py:962` skipped without live PostgreSQL URL) |
| **Frontend (`Vitest` + `tsc`)** | `npm run build` & `npx vitest run --testTimeout=15000` | **`25 passed (25)` files, `84 passed (84)` tests** + clean Vite/TypeScript build (`1,040` modules) |
| **Android (`Gradle` offline)** | `.\gradlew.bat testDebugUnitTest --offline --no-daemon` | **`BUILD SUCCESSFUL`** (`28` actionable tasks) |

See [`docs/TESTING_REPORT.md`](docs/TESTING_REPORT.md) and [`docs/AI_MODEL_CARD.md`](docs/AI_MODEL_CARD.md).

---

## Limitations & Honest Scope

- **Not Full Sign-Language Translation:** SYNE currently recognizes **12 static core handshapes** and **4 custom two-hand MVP gestures (`G01–G04`)** on-device. It does **not** claim comprehensive ASL or ISL translation, full continuous grammar, or certified assistive/clinical deployment.
- **Pending Human Cohorts:** `0` first-party consented continuous human cohorts exist on disk today. Models remain fail-closed (`humanValidated: false`, `linguisticValidated: false`, `promoted: false`) until owner-authorized multi-signer collection and qualified ASL/ISL linguistic reviews are completed.
- **Pending Physical Hardware & Chrome E2E:** Windows and Android runtime benchmarks beyond headless/emulator tests require physical device execution and interactive Chrome remote-debugging access.

---

## Roadmap

- **Completed Engineering Foundations:** Offline-first desktop/mobile runtime, 3D presenter & WebGL fallback, encrypted personal gesture shortcuts, `syne.holistic_48d` (`1.1.0`) capture contract, commercial provenance engine, and Mission 10/11 recognition & pipeline remediation.
- **Planned (Owner-Authorized):** First-party consented ASL and ISL multi-signer cohorts (`>= 6–15+` signers per language), independent 2-reviewer linguistic validation, unseen-signer 5-way temporal evaluations, and physical Windows/Android hardware benchmarking.

See [`docs/IMPLEMENTATION_ROADMAP.md`](docs/IMPLEMENTATION_ROADMAP.md) and [`docs/ARCHITECTURE_DECISIONS.md`](docs/ARCHITECTURE_DECISIONS.md).

---

## Repository Layout

```text
backend/    FastAPI inference/sync API, vision extractors, provenance & training pipelines, pytest suite
frontend/   React 18 + TypeScript + Tailwind + Three.js 3D presenter + Tauri desktop configuration
android/    Native Kotlin + Jetpack Compose application (com.signary.mobile)
scripts/    K:-isolated Windows launcher (scripts/run.ps1)
docs/       Public model card, API docs, dataset governance, architecture & SVG assets (docs/assets/)
legacy/     Original upstream MIT files preserved for reference
```

---

## Attribution & License

Derived in part from `314Harsh/Sign-Language-Translator` (MIT, © 2025 314Harsh; preserved in `legacy/`). SYNE source code is licensed under the **MIT License** — see [`LICENSE`](LICENSE) and [`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md). Compatibility-critical internal identifiers (`com.signary.*`, `SIGNARY_*`, DB role `signary`) are preserved cleanly to avoid breaking existing vaults and deployments.

<div align="center">
  <sub>Built for accessible, local-first sign-language communication · <a href="https://github.com/ashishkumartripathi/SYNE">github.com/ashishkumartripathi/SYNE</a></sub>
</div>

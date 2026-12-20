# Signary — Current State Engineering Baseline Audit (Mission 00 · Phase A)

**Classification:** Read-Only Baseline Inspection  
**Workspace:** `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype`  
**Audit Date:** `2026-12-06`  
**Implementation Authority:** None (Zero source, dependency, model, or Git mutations executed)

---

## 1. Repository Structure & Git Baseline

### Git State (`VERIFIED CURRENT IMPLEMENTATION`)
- **Active Branch:** `feature/signary-3d-experience`
- **`HEAD` Commit:** `d2c46906e00ea2c8c64aab47c42c44e40145455d` (*"Mission 07: human dataset infrastructure, sessions, quality, annotation, splitting, and versioning"*)
- **Recent History (`git log -n 5 --oneline`):**
  - `d2c4690` — Mission 07 (human dataset infra)
  - `8290098` — Mission 06 (privacy foundation, consent, retention, audit)
  - `d843871` — Mission 05 (isolated temporal foundation)
  - `eba9308` — Mission 04 (19-sign vocabulary feasibility, arch gap analysis)
  - `e085823` — Mission 03 (landmark reliability, UX, eval workflow)
- **Working Tree State (Dirty — Preserved Intact):**
  - Staged files: **`0`**
  - Modified tracked files: **`59`** (spanning backend vision/dataset modules, canonical docs, and frontend React/Tailwind UI components — CRLF/LF warnings emitted on Windows checkout)
  - Untracked paths: **`95`** (includes `docs/mission09/`..`docs/mission17/`, `docs/presentation/`, `frontend/public/models/male_presenter.glb`, `frontend/public/images/*.webp`, `frontend/src/landing/vocabulary/`, and Mission 13–17 Vitest specs)
- **Ignored Paths (`.gitignore`):** `.venv/`, `node_modules/`, `.env`, `.env.*` (except `!.env.example`), `backend/frontend_dist/`, `backend/data/`, `backend/.cache/`, `.pytest_cache/`. No root `.env` file is present on disk (`Get-ChildItem .env*` returned zero matches; defaults load from [`backend/app/config.py`](../../../backend/app/config.py) and [`backend/.env.example`](../../../backend/.env.example)).

### Top-Level Directory Layout (`VERIFIED CURRENT IMPLEMENTATION`)
| Path | Role | Persistence / State |
|---|---|---|
| [`backend/app/`](../../../backend/app/) | FastAPI ASGI runtime, configuration, schemas, routes, services, registry, dataset governance | Source Python modules |
| [`backend/app/vision/`](../../../backend/app/vision/) | Hand detection, image safety decode, feature extraction, classifiers, temporal buffer, rejection policy | Source Python modules |
| [`backend/app/dataset/`](../../../backend/app/dataset/) | File-backed static & temporal dataset stores, consent ledger, quality gates, group splitter, SHA-256 versioning | Source + runtime `backend/data/` (gitignored, currently empty) |
| [`backend/training/`](../../../backend/training/) | Offline/CLI/route-triggered evaluation, corpus prep, group splitters, sklearn trainers | Source Python modules |
| [`backend/models/`](../../../backend/models/) | `registry.json`, MediaPipe `hand_landmarker.task` (`7.82 MB`), inherited `signary-cnn-v1/` (`model.h5` `8.29 MB`, `labels.json`) | Committed model artifacts |
| [`backend/tests/`](../../../backend/tests/) | `pytest` unit and integration suite (`15` test files) | Verified against local `.venv` |
| [`backend/frontend_dist/`](../../../backend/frontend_dist/) | Built Vite static bundle served at `/` by FastAPI | Gitignored local build output |
| [`frontend/src/`](../../../frontend/src/) | React 18 SPA (`/`, `/app`, `/dataset`), R3F 3D stage, API client, transcripts, vocabulary UX | Source TypeScript / TSX |
| [`frontend/public/`](../../../frontend/public/) | `models/michelle.glb` (`3.28 MB`), `models/male_presenter.glb` (`3.71 MB`), `images/*.webp`, `favicon.svg` | Static client assets |
| [`docs/`](../../../docs/) | Canonical specs, Mission 04–17 reports, `eval_smoke/`, and `presentation/` deliverables | Markdown / JSON docs |
| [`legacy/`](../../../legacy/) | Archived upstream `314Harsh/Sign-Language-Translator` MIT source reference (`not executed`) | Read-only archive |
| [`scripts/`](../../../scripts/) | [`scripts/run.ps1`](../../../scripts/run.ps1) one-command local Windows launcher + setup scripts | Helper scripts |

---

## 2. Technology Stack & Exact Dependencies

### Backend Stack (`backend/requirements.txt`)
- **Framework & Server:** `fastapi==0.165.1`, `uvicorn[standard]==0.55.0`, `pydantic==2.14.4`, `python-multipart==0.0.34`
- **Vision, Numeric & ML Runtime:** `mediapipe==1.3.0`, `opencv-contrib-python==5.1.0.95`, `numpy>=2.0.2,<3.0.0` (`2.5.5` in `.venv`), `pillow==13.0.0`, `scikit-learn==1.9.1`, `tensorflow==2.22.0`, `keras==3.16.0`, `h5py==3.14.0`
- **Tooling & Test:** `httpx==0.29.0`, `pytest==9.2.0` (`backend/pytest.ini`: `testpaths = tests`, `addopts = -q --strict-markers`)

### Frontend Stack (`frontend/package.json`)
- **Core UI & Routing:** `react==18.3.1`, `react-dom==18.3.1`, `react-router-dom==6.28.0`
- **3D & Motion:** `three==0.169.0`, `@react-three/fiber==8.17.10`, `@react-three/drei==9.114.3`, `framer-motion==11.11.17`
- **Toolchain & Test:** `vite==5.4.11` (proxies `/api` -> `http://127.0.0.1:8000` in dev; builds to `../backend/frontend_dist` in ES2020), `typescript==5.6.3`, `tailwindcss==3.4.15`, `vitest==2.1.5`, `jsdom==25.0.1`, `@testing-library/react==16.0.1`

---

## 3. Environment Configuration & Feature Flags (`backend/app/config.py`)

No secrets exist in source control. All configuration keys read from `os.environ` via `load_settings()` cleanly into a frozen `Settings` dataclass:
- **Engine / Model Flags:** `SIGNARY_MODEL_DIR`, `SIGNARY_MODEL_ID`, `SIGNARY_DEFAULT_ENGINE` (`landmark_core`), `SIGNARY_INFERENCE_BACKEND` (`auto`), `SIGNARY_PREFER_TFLITE` (`true`), `SIGNARY_HAND_MODEL_PATH`.
- **Policy & Safety Bounds:** `SIGNARY_CONFIDENCE_THRESHOLD` (`0.55` fallback vs. `0.62` in `registry.json` / `LandmarkCoreClassifier`), `SIGNARY_MARGIN_THRESHOLD` (`0.20` fallback vs. `0.14` in `registry.json`), `SIGNARY_HAND_DETECTION_CONFIDENCE` (`0.55`), `SIGNARY_HAND_TRACKING_CONFIDENCE` (`0.5`), `SIGNARY_MAX_HANDS` (`2`), `SIGNARY_MIN_HAND_FRACTION` (`0.04`), `SIGNARY_CROP_PADDING` (`0.28`).
- **Input & Concurrency Limits:** `SIGNARY_MAX_UPLOAD_BYTES` (`8 MiB`), `SIGNARY_MAX_FRAME_BYTES` (`3 MiB`), `SIGNARY_MAX_BASE64_CHARS` (`12 MiB`), `SIGNARY_MAX_IMAGE_PIXELS` (`24,000,000`), `SIGNARY_INFERENCE_WORKERS` (`2`), `SIGNARY_INFERENCE_QUEUE_TIMEOUT` (`5.0s`).
- **Dataset & Operator Gate:** `SIGNARY_DATA_DIR` (`backend/data`), `SIGNARY_ENABLE_DATA_CAPTURE` (**`false` by default**), `SIGNARY_OPERATOR_TOKEN` (**unset/empty in `.env.example`**), `SIGNARY_DATASET_RETENTION_DAYS` (`30`).
- **Transport:** `SIGNARY_CORS_ORIGINS` (`http://localhost:5173, http://127.0.0.1:5173`), `SIGNARY_STATIC_DIR` (`backend/frontend_dist`), `SIGNARY_HOST` (`127.0.0.1`), `SIGNARY_PORT` (`8000`).

---

## 4. Database, Persistence & Storage Architecture

- **Database / ORM / Migrations (`NOT IMPLEMENTED`):** Zero `.db`, `.sqlite`, `.sqlite3`, SQL engines, ORM models, or Alembic migrations exist anywhere in the repository (`DB / MIGRATION CHECK` returned empty).
- **Current Persistence Mechanism (`VERIFIED CURRENT IMPLEMENTATION`):**
  - Live inference routes (`/predict/*`) hold **zero persistent state**; temporal streaming buffers (`SessionBufferStore` in `backend/app/vision/temporal_buffer.py`) live solely in an in-process LRU RAM `OrderedDict` (`max_sessions=64`).
  - Operator dataset & governance storage writes flat local JSON, append-only JSONL, compressed NumPy `.npz`, and `.json` frame sequences inside `SIGNARY_DATA_DIR`:
    - `consent/consent_ledger.json` & `participants/` (`ConsentLedger`)
    - `temporal/sessions/<dataset>.jsonl`, `temporal/samples/<dataset>.jsonl`, `temporal/sequences/<dataset>/<sample>.json` (`HumanTemporalDatasetStore`)
    - `versions/<dataset>/<version>.json` (`DatasetVersionManager`)
    - `audit/security_audit.jsonl` (`SecurityAuditLog`)
  - Model artifacts and `registry.json` persist on disk under `SIGNARY_MODEL_DIR` (`backend/models/`). Locally trained models save as Python **`pickle` (`model.pkl`)** via `pickle.dump` (`train_landmark.py`, `train_temporal.py`).
  - Client-side browser state persists **only** `signary.presenter.v1` in `window.localStorage` (`frontend/src/lib/presenter.tsx`); transcripts, gesture definitions, and models are never cached offline in IndexedDB or Service Workers.

---

## 5. Recognition Engines, Model Inventory & Provenance (`backend/models/registry.json`)

1. **`landmark_core` — `signary-landmark-core-v1` (`1.0.0`) (`VERIFIED CURRENT IMPLEMENTATION`):**
   - **Active Default** (`usable: true, validated: true, trained: false, calibrated: false`).
   - Deterministic anatomical geometry rules (`LandmarkCoreClassifier`) over **79-dim** normalized single-hand vectors (`landmark_features.py`) covering `12` closed static shapes (`open_palm`, `closed_fist`, `thumbs_up`, `thumbs_down`, `ok_sign`, `peace_sign`, `pointing_index`, `three_fingers`, `four_fingers`, `i_love_you`, `call_me`, `l_sign`).
   - **Limitation:** Verified on `120` synthetic poses (`100%`, `2.61 ms` classifier median); **`humanCorpusEvaluation: null`** (`REQUIRES EXTERNAL VALIDATION`).
2. **`landmark_ml` — Optional `sklearn` Static Family (`PARTIALLY IMPLEMENTED`):**
   - **`activeByEngine.landmark_ml: null` out of box.** Code supports training `extra_trees`, `random_forest`, and calibrated `rbf_svm` on group-split operator features (`train_landmark.py`) -> pickled artifact (`LandmarkMLClassifier`), selectable at runtime via `?engine=landmark_ml` (`503 ModelUnavailable` until trained & promoted).
   - **Bug:** `GET /api/v1/gestures?engine=landmark_ml` rejects with `HTTP 400 InvalidRequest` (`routes.py#L149-L150`).
3. **`landmark_temporal` — `signary-temporal-foundation-v1` (`0.1.0`) (`PARTIALLY IMPLEMENTED`):**
   - **Experimental Scaffold** (`activeByEngine.landmark_temporal: null, usable: false, trained: false, validated: false, rawClasses: []`).
   - Full sequence ingestion (`POST /api/v1/predict/sequence`), ring buffer (`SessionBufferStore`), dual-hand 44-dim kinematic extractor (`temporal_features.py`), and fail-closed `TemporalFoundationRecognizer` exist cleanly alongside `train_temporal.py`. Zero consented human clips exist (`backend/data` absent), keeping dynamic signs blocked.
4. **`asl_cnn` — `signary-cnn-v1` (`1.0.0`) (`VERIFIED CURRENT IMPLEMENTATION` — Diagnostic Blocked):**
   - Inherited MIT weights (`model.h5` `8.29 MB` SHA-256 `271becca...`, `labels.json` `336 B`, `model.tflite` absent on disk) from `314Harsh/Sign-Language-Translator`. Padded `64×64` hand crop classifier executed via `NumPy` (`numpy_cnn.py`) or `Keras`.
   - Scored **`3.85%` (`1/26`, chance)** in [`docs/eval_smoke/report.json`](../../eval_smoke/report.json); pinned `status: "failed_evaluation", usable: false` and blocked from promotion (`ModelRegistry.promote` raises `RegistryError`).

---

## 6. Frontend Routes, Speech, 3D Presenters & Verification Inventory

### Frontend Surfaces (`frontend/src/App.tsx`)
- **`/` ([`LandingPage.tsx`](../../../frontend/src/landing/LandingPage.tsx)):** Editorial introduction, Hero 3D demonstration, `Problem`, `Solution`, `HowItWorks`, `LiveDemo`, `Features`, `Technology`, `VocabularyShowcase` (`Explore Cards` flashcard deck + `Test Yourself` quiz + collapsed `GestureReferenceIndex`), `Limitations`, `AccessibilityPrivacy`, `FinalCTA`, and `Footer`.
- **`/app` ([`RecognitionApp.tsx`](../../../frontend/src/app/RecognitionApp.tsx)):** Camera (`useCamera` at `4 fps` capture into `<= 640px` JPEG `0.72`) or Image upload (`Stage.tsx`), `RecognitionPanel`, `PresenterViewport`, mandatory **Human Confirmation Gate** ([`ConfirmationCard.tsx`](../../../frontend/src/app/ConfirmationCard.tsx)), editable `TranscriptPanel`, and static `VocabularyStrip`.
- **`/dataset` ([`DatasetStudio.tsx`](../../../frontend/src/pages/DatasetStudio.tsx)):** Operator UI for participant enrollment, consent grant/withdraw, static & temporal capture, annotation state transitions, version creation, retention purge, and training triggers (blocked by `403` unless capture is explicitly enabled server-side).

### Speech, Accessibility & 3D Implementation (`VERIFIED CURRENT IMPLEMENTATION`)
- **Speech (`frontend/src/lib/useSpeech.ts`):** Wraps browser `window.speechSynthesis` and `SpeechSynthesisUtterance`; filters English voices, matches female/male hints per presenter, allows rate (`0.75x / 1.0x / 1.2x`), mute, and replay. **Completely dependent on host OS/browser SpeechSynthesis API** (zero server/offline TTS audio synthesis engine bundled).
- **3D Presenters (`HeroHumanModel.tsx`, `Hero3DScene.tsx`, `PresenterViewport.tsx`, `presenterRig.ts`):** Dual rigged humanoids (**Michelle** `michelle.glb` Adobe Mixamo/Three.js — *redistribution legal review pending*, and **Liam** `male_presenter.glb` MIT VALID avatar). Isolated per mount via `SkeletonUtils.clone`, dynamically basis-adjusted via `computeBoneBasisAdjustments()`, animating arm/hand keyframe poses (`signAnimations.ts` — `12` static poses, **`0` facial morph targets**), degrading cleanly to SVG (`HeroFallbackGraphic`) when WebGL is absent.

### Automated Tests & Baseline Health (`VERIFIED CURRENT IMPLEMENTATION` / `PARTIAL`)
- **Frontend:** `npx tsc --noEmit -p tsconfig.app.json` (`exit 0`), `npx vitest run` (`15` test files, `56/56` tests in `jsdom`, passing after Mission 16.1), `npm run build` (`1018` modules -> `backend/frontend_dist/`).
- **Backend:** `15` test modules in `backend/tests/`; earlier Mission 14/15 uncontended run recorded `126/126`, whereas quick sequential runs in Mission 16/17 observed 2 test timing/threshold failures (`test_landmark_training_evaluation_registry_promotion_and_rollback` 1s timestamp model-ID collision; `test_participant_disjoint_temporal_training_promotion_and_runtime_gates` `validated == False`). Zero Rust or WASM tests/crates exist.

---

## 7. Major Gaps Toward Hybrid Next-Generation Platform (`NOT IMPLEMENTED`)

| Target Capability | Current Codebase Status | Primary Architectural Gap |
|---|---|---|
| **Offline Recognition** | `NOT IMPLEMENTED` | Zero browser/desktop/mobile landmark detector (`MediaPipe` runs Python server-side only); zero client classifier runtime or offline model storage |
| **Multi-User Auth & Ownership** | `NOT IMPLEMENTED` | Single global `SIGNARY_OPERATOR_TOKEN` or loopback check; no user accounts, JWT/sessions, RBAC, or multi-tenant ownership isolation |
| **User-Submitted Model Review & Publication** | `NOT IMPLEMENTED` | Local `ModelRegistry` promotes local `.pkl` artifacts synchronously; no sandboxed model format (`.onnx`), cryptographic signing, submission workflow, or reviewer queues |
| **Isolated Async Training Workers** | `NOT IMPLEMENTED` | `train_landmark_model` & `train_temporal_model` execute synchronously inside FastAPI HTTP handler threads (`dataset_routes.py`) |
| **Two-Hand Spatial & Temporal Prod Models** | `PARTIALLY IMPLEMENTED` | Static pipeline ignores secondary hand (`obs.landmarks` only); temporal buffer/44-D features exist (`temporal_features.py`) but `0` trained models / `0` human recordings |
| **Multi-Language Sign Packs** | `PARTIALLY IMPLEMENTED` | Temporal sessions accept `sign_language`/`vocabulary_id` strings, but runtime vocabulary & 3D poses are hardcoded (`vocabulary.py`, `signAnimations.ts`) |
| **Windows & Android Native Clients** | `NOT IMPLEMENTED` | Pure browser SPA + Python Uvicorn host; no Tauri 2 or Capacitor shell, native camera/FS/storage adapters, or encrypted local sync queue |

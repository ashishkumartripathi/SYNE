# ARCHITECTURE — Signary

Last reconciled: **2026-12-08** (Mission 07) on `feature/signary-3d-experience` against [`backend/app/`](../backend/app/), [`frontend/src/`](../frontend/src/), and [`frontend/vite.config.ts`](../frontend/vite.config.ts).

---

## 1. Unified Runtime Topology

One origin, one FastAPI ASGI process (`uvicorn`, default port `8000` via [`backend/run.py`](../backend/run.py)), serving the built React SPA ([`backend/frontend_dist/`](../backend/frontend_dist/)), `/api/v1/*`, `/docs/*.md`, `/api/docs`, and `/LICENSE`:

```text
                       Browser (http://127.0.0.1:8000 or Vite dev :5173 -> :8000)
          ┌───────────────────────────┬──────────────────────────┬────────────────────────┐
          │ /  Landing + 3D Michelle  │ /app  Recognition Studio │ /dataset  Studio (Opt) │
          └────────────┬──────────────┴────────────┬─────────────┴───────────┬────────────┘
                       │ GET /api/v1/health        │ POST /api/v1/predict/*  │ /api/v1/dataset/*
                       │ GET /api/v1/gestures      │ DELETE /predict/sequence│ /api/v1/models/*
                       │ HEAD /models/*.glb        │ /api/v1/model/info      │ /api/v1/audit/*
                       └───────────────────────────┴─────────────────────────┴────────────┘
                                                   ▼
                          FastAPI ASGI Server (backend/app/main.py, default port 8000)
                          ├── Middleware: X-Request-Id, X-Response-Time-Ms,
                          │               X-Content-Type-Options: nosniff,
                          │               X-Frame-Options: SAMEORIGIN,
                          │               Referrer-Policy: strict-origin-when-cross-origin,
                          │               optional CORSMiddleware (GET, POST, OPTIONS on :5173)
                          ├── routes.py ──────────▶ RecognitionService
                          │                           ├── ModelRegistry (SHA-256 + promotion gates)
                          │                           ├── LandmarkCoreClassifier (active default)
                          │                           ├── LandmarkMLClassifier (optional local sklearn)
                          │                           ├── TemporalFoundationRecognizer / optional
                          │                           │     TemporalSequenceClassifier (experimental)
                          │                           ├── CnnClassifier (signary-cnn-v1 diagnostic only)
                          │                           ├── SessionBufferStore (temporal ring buffers)
                          │                           └── EnginePool (N=2 MediaPipe HandLandmarker workers)
                          ├── dataset_routes.py ──▶ require_operator_access
                          │                           ├── DatasetStore (static samples)
                          │                           ├── HumanTemporalDatasetStore & ConsentLedger
                          │                           ├── DatasetVersionManager & splitting / eval prep
                          │                           ├── SecurityAuditLog (hash-chained events)
                          │                           └── train_landmark_model / train_temporal_model
                          └── Static hosting: GET/HEAD /{full_path:path} -> backend/frontend_dist/,
                                              GET /docs, GET /docs/{filename}, GET /LICENSE
```

### Development Proxy Mode
During local frontend development, [`frontend/vite.config.ts`](../frontend/vite.config.ts) serves the React/Vite app on port `5173` (`strictPort: true`) and proxies `/api` requests to `VITE_API_TARGET` (default `http://127.0.0.1:8000`), preserving a single browser origin across development and production. Production bundles (`npm run build`) emit directly to `backend/frontend_dist/` and split chunks cleanly across app routes and vendor trees (`three`, `r3f`, `motion`).

### Production SPA `HEAD` Asset Probes
`serve_spa` in [`backend/app/main.py`](../backend/app/main.py) explicitly binds `methods=["GET", "HEAD"]` so `frontend/src/lib/presenter.tsx` can probe static `.glb` assets (`HEAD /models/michelle.glb` returns `200 application/octet-stream`, whereas missing files fall through to `index.html` `200 text/html` and are rejected cleanly in client validation).

---

## 2. Inference Pipeline (Verified 10-Stage Call Chain)

Live single-frame requests (`POST /api/v1/predict/image`, `POST /api/v1/predict/frame`) and sequence steps (`POST /api/v1/predict/sequence`) execute in memory via [`RecognitionService`](../backend/app/services.py) with zero disk retention:

1. **Image/Frame Ingestion (`routes.py` / `services.py`):**
   - `predict/image` accepts `multipart/form-data` (`file` or `image`, optional `includePreview` and `engine`) or JSON (`ImageUrlRequest` with `imageBase64`).
   - `predict/frame` accepts JSON (`FrameRequest` with `image` data URI/base64, `confidenceThreshold`, `marginThreshold`, `engine`).
   - `predict/sequence` accepts JSON (`SequenceRequest` with `frames` batch or `sessionId` + `frame` + `timestampMs`, `windowSize` `8..32`, `resetBuffer`, `engine="landmark_temporal"`).
2. **File-Size & Pixel Limits (`routes.py`, `services.py`, `imageops.py`):**
   - Pre-guards `Content-Length` on `/predict/image` and payload sizes on all routes: `SIGNARY_MAX_UPLOAD_BYTES` (`8 MiB`), `SIGNARY_MAX_FRAME_BYTES` (`3 MiB`), `SIGNARY_MAX_BASE64_CHARS` (`12 MiB` chars), and `SIGNARY_MAX_IMAGE_PIXELS` (`24,000,000` pixels enforced via `Image.MAX_IMAGE_PIXELS` before raster allocation).
3. **Image Format Validation (`imageops.sniff_mime` / `decode_rgb`):**
   - Inspects leading magic bytes rather than client `Content-Type`; allows only `image/png`, `image/jpeg`, `image/webp`, and `image/bmp`, explicitly refusing animated GIFs (`UnsupportedMediaType`) and unrecognized payloads.
4. **EXIF Orientation Handling (`imageops.decode_rgb`):**
   - Calls `PIL.ImageOps.exif_transpose` so portrait captures arrive upright before hand detection, then converts to contiguous `(H, W, 3)` `uint8` RGB.
5. **Hand Detection (`HandDetector.detect` via `EnginePool`):**
   - Bounded worker pool (`SIGNARY_INFERENCE_WORKERS=2`, `SIGNARY_INFERENCE_QUEUE_TIMEOUT=5.0s`) runs MediaPipe Tasks `HandLandmarker` (`IMAGE` mode, up to `max_hands=2`).
6. **No-Hand & Size Gate (`_run_landmark`, `_run`):**
   - If `obs.present` is false or landmarks are missing, immediately returns `status: "no_hand"` (`no_hand_detected`) without invoking downstream classifiers.
   - If detected bounding-box height falls below `min_hand_fraction` (`0.04`), marks `hand.tooSmall = true` and returns `status: "unknown"` (`hand_too_small`).
7. **Feature Extraction:**
   - Static landmark paths (`extract_landmark_features` in [`landmark_features.py`](../backend/app/vision/landmark_features.py)) validate normalized coordinate bounds (`[-0.5, 1.5]`, `|z| <= 2.0`), apply `aspect_ratio` correction, normalize translation/scale/2D rotation, compute palm normals, and emit a **79-dim** vector (`63` canonical coordinates + `5` finger extensions + `5` straightness + `6` relational/tilt scalars). Raises `LandmarkValidationError` on degenerate/corrupted hands (`status: "unknown"`).
   - Sequence paths accumulate chronological frames per `sessionId` in [`SessionBufferStore`](../backend/app/vision/temporal_buffer.py) (`window_size=20`, `min_frames=8`, `max_age_ms=2500`, `max_gap_ms=900`, LRU `max_sessions=64`) and extract a **44-dim** multi-hand trajectory/kinematic summary (`extract_window_kinematics` in [`temporal_features.py`](../backend/app/vision/temporal_features.py)).
8. **Recognition Engine Dispatch (`RecognitionService._run` & `predict_sequence`):**
   - **`landmark_core` (Active Default):** Runs deterministic anatomical rules in `LandmarkCoreClassifier`.
   - **`landmark_ml` (Optional):** Evaluates a locally trained/promoted scikit-learn artifact via `LandmarkMLClassifier` on the 79-dim feature vector (`503` if none promoted).
   - **`landmark_temporal` (Experimental / Fail-Closed):** Dispatches to active validated temporal artifact if promoted, otherwise `TemporalFoundationRecognizer` (`signary-temporal-foundation-v1`, `trained=False`, `usable=False`). Never falls back to static rules.
   - **`asl_cnn` (Diagnostic-Only, Unusable):** Crops padded hand ROI (`crop_hand`), resizes to `64x64` (`cnn.py::preprocess`), executes `CnnClassifier` (`tflite` -> `numpy` -> `keras`), merges `A_aug` -> `A`.
9. **Rejection Policy:**
   - Enforces per-request or default confidence/margin gates bounded to `[0.2, 0.99]` / `[0.0, 0.99]` (`recognized`, `uncertain`, `unknown`, `rest`, `no_hand`), incomplete-sequence guards (`insufficient_temporal_window`, `interrupted_hand_dropout`, `insufficient_motion`, `missing_second_hand_for_two_hand_sign`), and `temporal_model_untrained` fail-closed rejection.
10. **API Response Construction:**
    - Returns structured JSON with `status`, `predictionCategory`, `gesture`, `confidence`, `margin`, `rejection`, `alternatives`, `hand`, `windowStats` (for `sequence`), `frame`, `timing`, `source`, `model`, optional `modelWarning`, and optional base64 `debugPreview` crop.

---

## 3. Repository Directory Structure

### Active Application Code
- [`backend/app/`](../backend/app/): `main.py`, `config.py`, `errors.py`, `logging_setup.py`, `schemas.py`, `routes.py`, `dataset_routes.py`, `services.py`, `model_registry.py`, `privacy_audit.py`, `vocabulary.py`.
- [`backend/app/dataset/`](../backend/app/dataset/): `__init__.py`, `acquisition.py`, `consent.py`, `evaluation_prep.py`, `provenance.py`, `quality.py`, `registry.py`, `splitting.py`, `store.py`, `temporal_store.py`, `versioning.py`, `video_ingestion.py`.
- [`backend/app/vision/`](../backend/app/vision/): `imageops.py`, `hand_detector.py`, `holistic_detector.py`, `feature_contract.py`, `landmark_features.py`, `landmark_classifier.py`, `multimodal_sequence.py`, `pipeline.py`, `rejection.py`, `temporal_buffer.py`, `temporal_features.py`, `temporal_classifier.py`, `two_hand_tracker.py`, plus diagnostic CNN loaders (`cnn.py`, `numpy_cnn.py`).
- [`backend/app/recognition/`](../backend/app/recognition/): `linguistic_translator.py`, `linguistic_validation.py`, `mvp_four_recognizer.py`, `landmark_core_adapter.py`, `interfaces.py`, `contracts.py`.
- [`frontend/src/`](../frontend/src/): React 18 + TypeScript + Tailwind 3.4 + Three.js/`@react-three/fiber`/`@react-three/drei` SPA across `/` ([`LandingPage.tsx`](../frontend/src/landing/LandingPage.tsx)), `/app` ([`RecognitionApp.tsx`](../frontend/src/app/RecognitionApp.tsx)), and `/dataset` ([`DatasetStudio.tsx`](../frontend/src/pages/DatasetStudio.tsx)), with unified [`PresenterProvider`](../frontend/src/lib/presenter.tsx) & `michelle.glb` rig validation ([`presenterRig.ts`](../frontend/src/lib/presenterRig.ts)).
- [`scripts/run.ps1`](../scripts/run.ps1) & [`backend/run.py`](../backend/run.py): Local launch helpers (note `scripts/run.ps1` preserves exact baseline bytes).

### Optional Integrations, Experimental & Diagnostic Components
- **Optional Local ML (`landmark_ml`):** Unpopulated by default (`activeByEngine.landmark_ml: null`); trainable locally when `SIGNARY_ENABLE_DATA_CAPTURE=true` via `POST /api/v1/dataset/{dataset_id}/train`.
- **Experimental Temporal Scaffold (`landmark_temporal`):** `TemporalFoundationRecognizer`, `SessionBufferStore`, 44-D `temporal_features.py`, `temporalCommitter.ts` (9-state frontend FSM). Remains untrained and blocked (`activeByEngine.landmark_temporal: null`) pending consented human sequence data.
- **Diagnostic-Only Legacy CNN (`asl_cnn`):** [`backend/models/signary-cnn-v1/`](../backend/models/signary-cnn-v1/) (`model.h5`, `labels.json`, `usable: false`, `status: "failed_evaluation"`).

### Training, Evaluation & Test Suites
- [`backend/training/`](../backend/training/): `corpus.py`, `prepare_corpus.py`, `split_dataset.py`, `evaluate.py`, `evaluate_landmarks.py`, `evaluate_human_temporal.py`, `evaluate_mvp4_validation.py`, `train_landmark.py`, `train_cnn.py`, `train_temporal.py`, `train_multimodal_sequence.py`.
- [`backend/tests/`](../backend/tests/): **`220` active passing pytest tests (`1` live-Postgres skip when DB URLs unset)** including Mission 05 (`test_mission05_human_data_foundation.py`), Mission 07 (`test_mission07_commercial_data.py`), and confidentiality checks (`test_internal_docs_confidentiality.py`).
- [`frontend/src/**/*.test.{ts,tsx}`](../frontend/src/): **`81` Vitest tests across `24` test files**.
- [`android/`](../android/): Native Kotlin + Jetpack Compose (`com.signary.mobile`), offline unit test suite & `app-debug.apk`.

### Documentation, Legacy Archive & Generated Build Output
- [`docs/`](../docs/): Canonical technical documentation, model/eval audits, ADRs, and Mission 04–15 reports.
- [`legacy/`](../legacy/): Upstream `314Harsh/Sign-Language-Translator` scripts and `LICENSE` preserved verbatim for provenance (not executed by Signary).
- [`backend/frontend_dist/`](../backend/frontend_dist/): **Gitignored** Vite production build artifacts (`npm run build`), excluded from source control.

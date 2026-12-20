# Signary — End-to-End Recognition System Audit (Mission 00 · Phase B)

**Scope:** Line-by-line trace of Signary's complete live recognition path as verified in source code on branch `feature/signary-3d-experience`. Every claim cites exact implementation files, inputs/outputs, limitations, test coverage, and offline reuse assessment.

---

## 1. Full Pipeline Trace (Stages 1–9)

```text
[1 Camera Input] -> [2 Frame Capture] -> [3 Hand Detection] -> [4 Landmark Extraction]
-> [5 Feature Normalization] -> [6 Recognition Engine] -> [7 Prediction Validation]
-> [8 User Confirmation] -> [9 Transcript & Speech Output]
```

### Stage 1: Camera Input & File Upload (`VERIFIED CURRENT IMPLEMENTATION`)
- **Entry Points:** `frontend/src/lib/useCamera.ts` (`useCamera`), `frontend/src/app/Stage.tsx`, `frontend/src/landing/LiveDemo.tsx`.
- **Implementation:** Requests `navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30, max: 30 } }, audio: false })`; attaches `MediaStream` to hidden/mirrored `<video>` (`scale-x-[-1]`) or reads `File` objects via HTML5 drag-drop / input picker.
- **I/O Structures:** Browser `MediaStream` or `File` (`PNG/JPEG/WebP/BMP`, client-capped `<= 8 MB`).
- **Dependencies:** Browser WebRTC MediaDevices API + secure context (`window.isSecureContext`: HTTPS or `localhost`).
- **Error Handling:** Explicit enum states `idle | requesting | active | denied | unavailable | insecure | error` mapped from `DOMException.name` (`NotAllowedError`, `NotFoundError`, `NotReadableError`, `OverconstrainedError`, `AbortError`).
- **Limitations:** No multi-camera selector UI; WebView2 permission denial lock-out risk on Windows; unmirrored raw sensor stream vs CSS mirrored `<video>`.
- **Tests:** [`RecognitionApp.test.tsx`](../../../frontend/src/app/RecognitionApp.test.tsx) (`NotAllowedError` / `NotFoundError` mocked).
- **Offline Reuse:** **Direct reuse** inside Electron/Tauri WebView2 or Capacitor HTTPS scheme, requiring native permission wrappers on Android & Windows.

### Stage 2: Frame Capture & Transport Ingestion (`VERIFIED CURRENT IMPLEMENTATION`)
- **Entry Points:** `frontend/src/lib/useRecognition.ts` (`capture`, `loop`), `backend/app/routes.py` (`predict_image`, `predict_frame`, `predict_sequence`), `backend/app/vision/imageops.py` (`decode_base64_image`, `decode_rgb`).
- **Implementation:** Client draws active video frame to offscreen 2D `<canvas>` scaled to `maxEdge = 640px`, encodes `JPEG` at quality `0.72` (~`40–70 KB`), and posts JSON base64 (`4 Hz` target loop, pauses when `document.visibilityState !== 'visible'`). Backend validates `Content-Length`, checks payload caps (`8 MiB` image / `3 MiB` frame / `12 MiB` chars), sniffs leading magic bytes (refuses animated GIFs), transposes EXIF (`ImageOps.exif_transpose`), enforces `MAX_IMAGE_PIXELS = 24_000_000`, and converts to contiguous `(H, W, 3) uint8` RGB.
- **Dependencies:** Canvas 2D API, `fetch` (`AbortController`), FastAPI, Pillow `13.0.0`, Pydantic v2 (`FrameRequest`, `SequenceRequest`, `extra="forbid"`).
- **Error Handling:** `ApiError` retries cleanly on `429`/`503`/`0`; backend raises `PayloadTooLarge` (`413`), `UnsupportedMediaType`, `ImageDecodeError`, `InvalidRequest` (`422`/`400`), `InferenceBusy` (`503`).
- **Limitations:** Serial HTTP round-trip on single-image MediaPipe CPU averages **~1,028–1,176 ms** (`PRODUCT_REQUIREMENTS.md` baseline), throttling actual effective loop rate below `1 fps` despite `4 Hz` target. Sending JPEG frames over HTTP fails when offline.
- **Tests:** [`test_imageops.py`](../../../backend/tests/test_imageops.py) (`10` tests), [`test_api.py`](../../../backend/tests/test_api.py) (`20` tests).
- **Offline Reuse:** **Must be bypassed offline** — offline mode should pass raw `ImageBitmap`/`VideoFrame` or native byte buffers directly into local MediaPipe WASM/Android Tasks without JPEG round-tripping.

### Stage 3: Hand Detection (`VERIFIED CURRENT IMPLEMENTATION`)
- **Entry Points:** `backend/app/vision/hand_detector.py` (`HandDetector.detect`), `backend/app/vision/pipeline.py` (`EnginePool`).
- **Implementation:** Pool of `2` thread-locked `HandDetector` workers (`SIGNARY_INFERENCE_WORKERS=2`) wrapping `mediapipe.tasks.python.vision.HandLandmarker` configured with `RunningMode.IMAGE`, `num_hands=2` (`max_hands`), `min_hand_detection_confidence=0.55`, loading bundled `backend/models/mediapipe/hand_landmarker.task` (`7.82 MB`). Flips MediaPipe `Left`/`Right` labels (`_swap_label`) assuming unmirrored browser sensor input.
- **I/O Structures:** Input `(H, W, 3) uint8` RGB -> Output `HandObservation(present, hand_count, landmarks, landmarks_px, handedness, score, bbox_px, too_small, hands: tuple[DetectedHand, ...])`. Orders `hands` descending by detection `score`; flags `too_small = True` if bbox width/height `< 40 px` (or `< min_hand_fraction * min_dim` / `0.04`).
- **Error Handling:** Invalid shapes discard cleanly into `EMPTY` (`present=False`); malformed non-21 landmark matrices or NaNs drop individual detections safely.
- **Limitations:**
  - `RunningMode.IMAGE` re-runs full palm detector on every request (high latency; zero inter-frame bounding-box tracking).
  - Swapping handedness assumes unmirrored RGB frames — **uploaded mirrored screenshots or front-camera uploads that pre-mirror pixels will invert physical Left/Right handedness**.
  - `EnginePool` (`N=2`) caps concurrent multi-user requests tightly.
- **Tests:** [`test_pipeline.py`](../../../backend/tests/test_pipeline.py) (`11` tests).
- **Offline Reuse:** **Reusable conceptually, runtime replaced:** Reuse identical `hand_landmarker.task` bundle via `@mediapipe/tasks-vision` (Web/Tauri WASM+WebGL `RunningMode.VIDEO` or `IMAGE`) and `com.google.mediapipe:tasks-vision` on Android.

### Stage 4 & Stage 5: Landmark Extraction & Feature Normalization (`VERIFIED CURRENT IMPLEMENTATION`)
- **Entry Points:** `backend/app/vision/landmark_features.py` (`extract_landmark_features`) & `backend/app/vision/temporal_features.py` (`extract_window_kinematics`).
- **Static Single-Hand Path (`landmark_features.py`):**
  - Validates shape `(21, 3)`, finite coords inside `[-0.5, 1.5]` (`|z| <= 2.0`), non-collapsed bbox (`bbox_area >= 1e-4`), flags `edge_clipped` (`< 0.012` / `> 0.988`).
  - Restores isotropic geometry (`x *= aspect_ratio`, `z *= aspect_ratio`), translates origin to `WRIST (0)`, scales by `max(palm_len_3d, palm_width_3d, 1e-4)`, aligns 2D axis (`WRIST -> MIDDLE_MCP`) vertically upward, canonicalizes X chirality across `Left` vs `Right` handedness, computes 3D palm orientation normal (`compute_palm_orientation`), finger extension ratios, straightness cosines, pinch/spread ratios -> outputs `NormalizedHandFeatures` containing a fixed **`79`-dim `feature_vector` (`float32`)** (`63` coords + `5` extensions + `5` straightness + `6` relational scalars).
- **Temporal Window Path (`temporal_features.py` + `temporal_buffer.py`):**
  - Accumulates `TemporalFrameSample` per `sessionId` in RAM `SessionBufferStore` (`window_size=20`, `min_frames=8`, `max_age_ms=2500`, `max_gap_ms=900`, `max_sessions=64`).
  - Assigns detected hands into `(Right, Left)` slots (`_extract_rl_pair`), picks dominant track by cumulative palm-normalized path length (`_track_energy`), extracts **`44`-dim (`TEMPORAL_FEATURE_DIM = 44`) `TemporalWindowFeatures`** (motion displacement, speed/accel RMS, X/Y reversals, onset/peak/offset boundaries, mean palm normals & delta, inter-hand distances, finger articulation ranges, dropout stats).
- **Limitations:** Static path operates **strictly on the single highest-scoring hand** (`obs.landmarks`); secondary hand in `obs.hands` is discarded in `services.py::_run_landmark`. `44`-dim temporal summary discards ordered frame-by-frame spatio-temporal pose trajectories (collapsing whole window into summary statistics).
- **Tests:** [`test_vision.py`](../../../backend/tests/test_vision.py) (`22` tests including rotation/scale/aspect invariance); [`test_temporal_foundation.py`](../../../backend/tests/test_temporal_foundation.py) (`7` tests).
- **Offline Reuse:** **High portability!** Pure mathematical NumPy equations (< 300 LOC) cleanly portable to pure TypeScript (`Float32Array`) and Kotlin/Rust with golden-test numerical parity.

### Stage 6: Recognition Engine Dispatch (`VERIFIED CURRENT IMPLEMENTATION` / `PARTIAL`)
- **Entry Points:** `backend/app/services.py` (`RecognitionService._run`, `_run_landmark`, `predict_sequence`), `landmark_classifier.py`, `temporal_classifier.py`, `cnn.py`.
- **Implemented Engines:**
  1. `landmark_core` (`LandmarkCoreClassifier`): Deterministic conjunctive anatomical membership rules across 12 poses + temperature-10 softmax with fixed `0.55` OOD logit anchor. **Zero learned parameters.** (`usable: true`).
  2. `landmark_ml` (`LandmarkMLClassifier`): Loads local pickled `sklearn` `Pipeline` (`StandardScaler` + `ExtraTrees`/`RandomForest`/`CalibratedSVC`) on the 79-dim vector. **No model shipped (`activeByEngine.landmark_ml: null`).**
  3. `landmark_temporal` (`TemporalFoundationRecognizer` default / optional `TemporalSequenceClassifier`): Runs buffer & 44-dim kinematics, then returns **`unknown` (`temporal_model_untrained`)** with `predictionCategory: "motion_awaiting_validation"` because no human sequence model exists.
  4. `asl_cnn` (`CnnClassifier` -> `NumpyCnn` / `Keras`): Diagnostic only over `64×64` padded RGB crop; `3.85%` top-1 (`failed_evaluation`), blocked from promotion.
- **Limitations:** `pickle.load()` prevents safe cross-platform browser/Android execution and introduces RCE exposure; zero engine currently outputs calibrated true posterior probabilities (`calibrated: false` everywhere).
- **Offline Reuse:** **Needs format migration:** Replace `pickle` with **ONNX** (executed on ONNX Runtime across Python/Web/Tauri/Android) + port `LandmarkCoreClassifier` rules directly to TypeScript/Kotlin.

### Stage 7: Prediction Validation & Rejection Policy (`VERIFIED CURRENT IMPLEMENTATION`)
- **Entry Points:** `landmark_classifier.py` (inner gates), `services.py::_run_landmark`, `vision/rejection.py` (`decide` for CNN), `schemas.py` (bounds `[0.2, 0.99]` conf / `[0.0, 0.99]` margin).
- **Rules Applied (`landmark_core`):** Rejects cleanly on `no_hand` (`no_hand_detected`), `obs.too_small` (`hand_too_small`), `LandmarkValidationError`, `top_raw < 0.72` or `prob < conf_gate` (`0.62` default), or `raw_margin < 0.08` / `prob_margin < margin_gate` (`0.14` default). Maps weak failures (`< 0.35` conf) to `status: "unknown"`, borderline to `"uncertain"`, else `"recognized"`.
- **Known Bug Logged (`REC-01`):** In `landmark_classifier.py#L183`, the low-confidence rejection returns `round(raw_margin, 4)` instead of `calibrated_margin` (unit mismatch vs accepted/ambiguous returns), documented in Mission 09. Note also subtle mismatch between landing copy (`0.55` / `0.20` — matching `config.py` `Settings` defaults) and active `LandmarkCoreClassifier` / `registry.json` (`0.62` / `0.14`).
- **Tests:** [`test_rejection.py`](../../../backend/tests/test_rejection.py) (`11` tests), [`test_vision.py`](../../../backend/tests/test_vision.py).
- **Offline Reuse:** Pure deterministic arithmetic; trivially shared in `core/` across all platforms.

### Stage 8 & Stage 9: User Confirmation, Transcript & Speech Output (`VERIFIED CURRENT IMPLEMENTATION`)
- **Entry Points:** `frontend/src/app/RecognitionApp.tsx`, `frontend/src/lib/transcript.ts`, `frontend/src/app/useTranscript.ts`, `frontend/src/app/ConfirmationCard.tsx`, `frontend/src/app/TranscriptPanel.tsx`, `frontend/src/lib/useSpeech.ts`, `frontend/src/components/PresenterViewport.tsx`.
- **Implementation:** `useTranscript.feed()` filters raw stream via `transcript.ts` (`windowSize: 3`, `maxGapMs: 1400`, `cooldownMs: 1200`, `allowSingleFlicker: true`, `requireReleaseAfterCommit: true`). Rather than auto-committing to text/voice, `RecognitionApp` queues a `PendingConfirmation` card displaying `Confirm & speak`, `Reject`, and `Retry`. Confirming appends the word/space cleanly to the transcript box, triggers 3D presenter pose signing (`Michelle` or `Liam` in `Hero3DScene`), and optionally calls `speech.speak()` via `window.speechSynthesis`. Separate client FSM [`temporalCommitter.ts`](../../../frontend/src/lib/temporalCommitter.ts) supports 9 temporal lifecycle states and neutral-return gating.
- **Limitations:** No offline downloadable neural TTS voice packs (depends solely on browser/OS voices); no multi-language pack vocabulary remapping beyond static `CORE_LANDMARK_MAP` + `signAnimations.ts`.
- **Tests:** [`transcript.test.ts`](../../../frontend/src/lib/transcript.test.ts) (`15`), [`temporalCommitter.test.ts`](../../../frontend/src/lib/temporalCommitter.test.ts) (`3`), [`RecognitionApp.confirmation.test.tsx`](../../../frontend/src/app/RecognitionApp.confirmation.test.tsx) (`3`).
- **Offline Reuse:** `transcript.ts`, `temporalCommitter.ts`, and `ConfirmationCard` require **zero network** and reuse verbatim everywhere; `useSpeech` needs native TTS plugins (`Android TextToSpeech` / Windows WinRT) wrapped behind a unified `SpeechAdapter`.

---

## 2. Verified Capability Matrix (Strict Truthfulness Boundaries)

| Dimension | Exact Current Capability (`VERIFIED`) | Not Implemented / Unverified Boundary |
|---|---|---|
| **Static vs. Temporal** | Only **static single-frame handshapes (`12`)** are active & usable via `landmark_core`. | Temporal engine (`landmark_temporal`) is **untrained (`0` classes, `usable: false`)** and fails closed. |
| **One-Hand vs. Two-Hand** | `HandDetector` runs `num_hands=2`; `temporal_features` tracks RL slots when called. | Active static pipeline (`_run_landmark`) classifies **1 primary hand only**; `0` trained two-hand models exist. |
| **Rules vs. Trained ML** | Default recognizer uses **deterministic geometric rules (`trained: false`)**. | Shipped CNN failed (`3.85%`); `landmark_ml` has `0` shipped weights; `0` calibrated probabilities. |
| **Synthetic vs. Human Eval** | `120/120` synthetic pose checks pass (`registry.json`); `15/15` Vitest specs pass. | **`0` human study recordings (`humanCorpusEvaluation: null`)**; real signer lighting/diversity unmeasured. |
| **Gestures vs. Sign Language** | Recognizes 12 isolated static communication shapes / shortcuts (`l_sign` -> space). | **Zero continuous ASL/ISL syntax, facial non-manual markers, body anchoring, or translation.** |

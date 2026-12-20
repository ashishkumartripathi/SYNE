# SIGNARY — MISSION 02.1 LIVE VALIDATION REPORT

**Mission:** Live Camera Validation, Recognition Reliability & Human Dataset Readiness  
**Workspace:** `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype`  
**Branch:** `feature/signary-3d-experience`  
**Vocabulary Lock:** `G01` (`Clapping`), `G02` (`Good Luck`), `G03` (`Good`), `G04` (`Triangle`) — no added gestures, no ISL/ASL claims, no neural-network training, no DB migration.

---

## 1. Executive Honesty Summary

Automated backend (`186 passed`) and frontend (`60 passed`) suites, TypeScript compilation, production bundle build (`backend/frontend_dist`), host webcam frame streaming (`Integrated Camera`, `640×480`), and live HTTP API inference (`http://127.0.0.1:8088`) are verified. Real human signing sessions across participants (`>= 5`) and interactive desktop Chrome DevTools inspection (`DevToolsActivePort` not active on host) were **not** completed in this execution and remain **explicitly pending / unverified** without any fabricated metrics.

---

## 2. Pipeline Audit & Defects Fixed (Tasks A, F, G)

Inspecting every boundary of the camera-to-recognition-to-confirmation pipeline surfaced four genuine defects fixed in this mission:

1. **Sample Capture Enrollment & Session Schema Bugs (`frontend/src/components/MvpSampleCapturePanel.tsx`, `frontend/src/lib/api.ts`):**
   - `MvpSampleCapturePanel` previously called `api.enrollParticipant({ participant_id, notes: ... })`, sending an unpermitted `notes` field rejected with HTTP `422` (`ParticipantEnrollRequest` uses `extra="forbid"`), and swallowed errors via `.catch(() => undefined)`.
   - `createRecordingSession` omitted `session_id`, causing session mismatches on `addTemporalSample`.
   - **Fix:** Updated `api.ts` and `MvpSampleCapturePanel.tsx` to use the exact backend contract (`preferred_hand`, explicit `session_id`, optional lighting/distance tags, real measured `camera_fps` and `camera_resolution`), ignore only `participant_already_enrolled` / `duplicate_session_id` `409`s while surfacing real errors, and expose a **Withdraw & delete** control.
2. **Server-Side Participant Split Isolation (`backend/app/dataset/temporal_store.py`):**
   - Added validation in `create_session` and `add_temporal_sample` rejecting invalid `split_role` values (`422`) and rejecting attempts by the same `participant_id` to record into conflicting `train` / `val` / `test` splits (`409 participant_split_conflict`).
3. **Camera Lifecycle & Partial-Stream Compatibility (`frontend/src/lib/useCamera.ts`, `frontend/src/lib/useRecognition.ts`, `frontend/src/app/Stage.tsx`, `frontend/src/app/RecognitionApp.tsx`):**
   - Added multi-camera device enumeration/switching (`devices`, `selectedDeviceId`, `selectDevice`) that stops prior tracks before opening a replacement stream, plus a `MediaStreamTrack` `ended` listener so USB unplugs/permission revocations transition cleanly out of `'active'`.
   - Guessed optional `getVideoTracks?.()[0] ?? getTracks?.()[0]` safely for partial stream mocks.
   - Enforced strictly monotonic millisecond `timestampMs` in `useRecognition` to avoid out-of-order/duplicate timestamp `422` errors, dropped late/cross-engine responses, tracked `droppedFrames` when busy ticks are skipped (preventing unbounded queues), displayed true loop target FPS (`5 FPS` for `landmark_mvp4` vs `4 FPS` for `landmark_core`), and exposed a camera preview Mirror On/Off toggle.
4. **Recogniser Rejection-Reason Consistency (`backend/app/recognition/mvp_four_gestures.py`):**
   - Aligned `G02`, `G03`, and `G04` internal `rejection_reason` cutoffs cleanly at `< 0.65` (matching `matched = score >= 0.65`) so unmatched candidates in `[0.62, 0.65)` always report a specific diagnostic reason rather than `None`.

---

## 3. Live Developer / Operator Diagnostic Mode (Task B)

Added [LiveDiagnosticsPanel.tsx](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/components/LiveDiagnosticsPanel.tsx), opened via the **`Live diagnostics`** button in Recognition Studio's toolbar and closed via **`Close diagnostics`**. It stays separate from the standard user workflow (`false` by default) and renders real runtime measurements only:

- Camera state (`idle`..`active`/`unavailable`), active device label, track resolution/FPS, and preview mirror mode.
- Live `/api/v1/health` connection status (`Connected (ok)` / `Degraded` / `Disconnected`), poll time, consecutive failures, and last error.
- Configured target FPS vs measured request frequency (`req/s`), `framesSent`, and `droppedFrames`.
- Rolling client round-trip `avgLatencyMs`, latest RTT, and backend `detect` / `classify` / `total` timing (`ms`).
- Detected hand count, `Left` / `Right` handedness + confidence %, sent frame resolution, active sequence `sessionId` (`#sequenceIndex`), temporal `frameCount/20` & `twoHandFraction`, active candidate/rejection reason, temporal streak progress, pending confirmation candidate, and speech status.

---

## 4. Multi-Category Recognition Evaluation (Tasks C, E)

All results are stored in [mvp4_evaluation_summary.json](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/docs/architecture/next-generation/mvp4_evaluation_summary.json) and strictly **never** merged across categories.

### Category 1 — Automated Verification Suites (Software & Governance Only)
- **Python compile (`python -m compileall -q app training tests`):** `exit 0`.
- **Targeted MVP4 + Validation (`pytest tests/test_mvp_four_gestures.py tests/test_mvp_four_gestures_validation.py -ra`):** `13 passed, 1 warning in 8.39s` (upstream `fastapi/telemetry/_api.py:10` warning). Covers all Task C perturbations and Task G consent/split/duplicate/withdrawal/no-raw-video invariants.
- **Full backend suite (`pytest -ra`):** `186 passed, 1 warning in 34.54s`.
- **Frontend TypeScript (`npx tsc --noEmit`):** `exit 0`.
- **Frontend Vitest (`npx vitest run --testTimeout=15000`):** `17` test files passed, `60` tests passed.
- **Frontend Production Build (`npm run build`):** Built cleanly into `backend/frontend_dist`.

### Category 2 — Synthetic Geometric & Temporal Perturbation Suite (`24` trials; NOT real-world accuracy)
Executed cleanly by [evaluate_mvp4_validation.py](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/backend/training/evaluate_mvp4_validation.py) across positive perturbations and adversarial negative controls:

| Gesture | Attempts (`Pos`/`Neg`) | TP | FP | FN | Precision | Recall | F1 Score | Rejection Rate | Avg Mean Latency (`ms`) | Failure Categories |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `G01` (`Clapping`) | `24` (`5`/`19`) | `4` | `0` | `1` | `1.0000` | `0.8000` | `0.8889` | `0.4583` | `2.538` | `unsupported_or_low_confidence: 1` (`g01_slow` scored `0.52` vs OOD anchor `0.60` / gate `0.62`; thresholds preserved cleanly per Task F) |
| `G02` (`Good Luck`) | `24` (`3`/`21`) | `3` | `0` | `0` | `1.0000` | `1.0000` | `1.0000` | `0.4583` | `2.538` | `—` |
| `G03` (`Good`) | `24` (`3`/`21`) | `3` | `0` | `0` | `1.0000` | `1.0000` | `1.0000` | `0.4583` | `2.538` | `—` |
| `G04` (`Triangle`) | `24` (`3`/`21`) | `3` | `0` | `0` | `1.0000` | `1.0000` | `1.0000` | `0.4583` | `2.538` | `—` |

Notice all single-frame (`g01_neg_single_frame`), static-close (`g01_neg_static_close`), oscillating-fist (`g01_neg_fists_oscillating`), approach-only (`g01_neg_approach_only`), uncrossed-parallel (`g02_neg_uncrossed_parallel`), single-hand (`g02_neg_single_hand`), one-thumb-only (`g03_neg_one_thumb_one_open`), inverted-thumb (`g03_neg_thumbs_down`), incomplete-triangle (`g04_neg_incomplete_open`), and inverted-triangle (`g04_neg_inverted`) adversarial controls were rejected with `0` false positives.

### Category 3 — Owner Reference Photos via Real MediaPipe + Live Server (`http://127.0.0.1:8088`)
Verified both inside `evaluate_mvp4_validation.py` (`detect` + `classify`) and via live HTTP `POST /api/v1/predict/frame` (`engine="landmark_mvp4"`):

- `Clapping.jpeg`: `status="uncertain"`, `predicted=None`, `confidence=0.0`, `reason="single_hand_only"`, `hands=1` (`24.94 ms` engine / `291.7 ms` live HTTP RTT) — single still image safely rejected.
- `Good Luck.jpeg`: `status="recognized"`, `predicted="G02"`, `confidence=0.9724`, `hands=2` (`29.14 ms` engine / `235.1 ms` live HTTP RTT).
- `Good.jpeg`: `status="recognized"`, `predicted="G03"`, `confidence=0.9730`, `hands=2` (`25.53 ms` engine / `330.3 ms` live HTTP RTT).
- `Triangle.jpeg`: `status="recognized"`, `predicted="G04"`, `confidence=0.9726`, `hands=2` (`25.29 ms` engine / `294.8 ms` live HTTP RTT).

### Category 4 — Actual Host Webcam Hardware Streaming Check
Opened the host Windows `Integrated Camera` (`USB\VID_5986&PID_11AD&MI_00\6&6A0ACCC&1&0000`) at `640×480` via OpenCV, encoded `5` real live frames to JPEG (`q=72`), and streamed sequentially into `RecognitionService.predict_sequence(..., engine_override="landmark_mvp4")`:

- `framesCaptured=5`, `handCountsPerFrame=[1, 1, 1, 1, 1]` (unoccupied room scene without a human signer).
- `statusesObserved=["uncertain", "uncertain", "uncertain", "uncertain", "uncertain"]` (`0` false accepts).
- `avgEndToEndMs=22.07 ms` (`latenciesMs=[29.95, 20.88, 19.77, 19.82, 19.92]`).

### Category 5 — Human-Participant Validation (**PENDING**)
- **Status:** **`PENDING`** (`0` participants evaluated).
- **Protocol Prepared:** [HUMAN_VALIDATION_PROTOCOL_MVP4.md](file:///K:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/docs/architecture/next-generation/HUMAN_VALIDATION_PROTOCOL_MVP4.md) (`>= 5` consenting participants, strict participant-split isolation, voluntary handedness, independent attempts across slow/normal/fast/distance/lighting/occlusion conditions, landmark-only storage).

---

## 5. Untested Conditions & Unresolved Items

1. **Interactive Human Signing Trials (`G01`–`G04`):** Live signing across real participants (`>= 5`), varied skin tones, lighting, backgrounds, camera distances, and overlapping `G01` self-occlusion must still be executed using the prepared protocol.
2. **Slow Clapping Boundary (`g01_slow`):** As measured in Category 2, very slow ~2.5s `1.6`-cycle claps fell at confidence `0.52` against the `0.60` OOD anchor / `0.62` gate (`Recall = 0.80`). Thresholds were intentionally not relaxed; real human temporal distribution data should guide future calibration.
3. **Interactive Desktop Chrome Tab Inspection:** Attempted via `browser` subagent against `http://127.0.0.1:8088/app`, blocked by missing Chrome remote debugging port (`C:\Users\ashis\AppData\Local\Google\Chrome\User Data\DevToolsActivePort` ENOENT).

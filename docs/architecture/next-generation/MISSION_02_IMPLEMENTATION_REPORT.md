# SIGNARY — MISSION 02 IMPLEMENTATION REPORT

**Mission:** Four-Gesture Working Application MVP (`G01`–`G04`)  
**Workspace:** `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype`  
**Branch:** `feature/signary-3d-experience`  
**Scope Lock:** Custom 4-gesture prototype (`G01`, `G02`, `G03`, `G04`); preserves existing `12` static gestures (`landmark_core`) and `/api/v1/*` backward compatibility.

---

## 1. Exact Gesture Vocabulary Lock (`signary_mvp_4`)

The MVP implements exclusively the four owner-defined prototype gestures defined in `backend/app/vocabulary.py` (`MvpGestureSpec`, `MVP_FOUR_VOCABULARY`, `MVP_FOUR_MAP`, `public_mvp4_vocabulary()`), matching the owner reference photos copied into `frontend/public/images/mvp4/` and built into `backend/frontend_dist/images/mvp4/`:

| ID | Label | Definition | Spoken Phrase | Owner Reference Asset |
|---|---|---|---|---|
| `G01` | `Clapping` | Two hands repeatedly moving together and apart in a clapping motion (temporal multi-frame sequence) | `"Clapping"` | `/images/mvp4/clapping.jpeg` |
| `G02` | `Good Luck` | Two index fingers crossed | `"Good luck"` | `/images/mvp4/good-luck.jpeg` |
| `G03` | `Good` | Both hands displaying thumbs-up | `"Good"` | `/images/mvp4/good.jpeg` |
| `G04` | `Triangle` | Both hands forming a triangular shape (upper apex + horizontal thumb base across frames) | `"Triangle"` | `/images/mvp4/triangle.jpeg` |

> **Prototype Boundary Notice:** `G01`–`G04` are custom prototype labels built for this application MVP (`signary_mvp_4` / `CUSTOM`). They do not constitute a validated or standardized regional sign language (such as ISL or ASL).

---

## 2. Architecture Reuse & Implemented Backend Components

Mission 02 builds directly on the Mission 01 versioned recognition contract and adapter architecture rather than creating a disconnected parallel stack:

1. **Owner Reference Assets (`verified`):**
   - Copied `Clapping.jpeg`, `Good Luck.jpeg`, `Good.jpeg`, and `Triangle.jpeg` from `K:\All Project - One Place\SIGN LANGUAGE\Signs_Hand_Images\` into `frontend/public/images/mvp4/` (`clapping.jpeg`, `good-luck.jpeg`, `good.jpeg`, `triangle.jpeg`) and emitted them into `backend/frontend_dist/images/mvp4/`.
2. **Additive 3D Landmarks (`backend/app/vision/hand_detector.py`):**
   - Extended `DetectedHand.as_public()` with additive `"landmarks3d"` (`(21, 3)` floats) alongside existing 2D `"landmarks"` so browser/session inspection has access to real 3D coordinates without auto-persisting frames.
3. **Order-Independent Two-Hand Tracking (`backend/app/vision/two_hand_tracker.py`):**
   - Implemented `TwoHandTracker`, `TwoHandSequenceSessionStore`, `TrackedHand`, `TrackedTwoHandFrame`, `deduplicate_hands`, `extract_palm_center`, `estimate_palm_size`, and `normalize_handedness`.
   - Assigns canonical `slot_a` / `slot_b` tracks via wrist and handedness affinity without assuming `hands[0]` is always `Left`.
   - Suppresses duplicate MediaPipe predictions on a single physical hand, supports camera mirror flipping, handles hands entering/leaving frame, and rejects undersized (`hand_too_small`) or low-confidence (`low_hand_confidence`) hands.
4. **Four Independently Testable Recognisers & Mission 01 Adapter (`backend/app/recognition/mvp_four_gestures.py`):**
   - Implemented `G01ClappingRecognizer`, `G02GoodLuckRecognizer`, `G03GoodRecognizer`, `G04TriangleRecognizer`, `GestureMatchResult`, and `MvpFourGestureAdapter` (`engineFamily="landmark_mvp4"`, `engineId="signary-landmark_mvp4"`, `engineVersion="1.0.0"`, `vocabularySize=4`, `requiresHumanConfirmation=True`, zero FastAPI imports).
   - `G01ClappingRecognizer` requires multi-frame approach/proximity/separation oscillations (with safe 1-frame self-occlusion trough bridging flanked by close open palms) and cleanly rejects single still frames or static closed fists.
5. **Versioned Contract, Schemas & Routes (`backend/app/recognition/contract.py`, `landmark_core_adapter.py`, `__init__.py`, `schemas.py`, `services.py`, `routes.py`):**
   - Extended contracts with `SequenceHandContract`, `SequenceObservationContract`, optional `secondaryLandmarks`, `secondaryHandMetadata`, `sequenceFrames`, `mirrored`, `inputType="sequence"`, and optional `window_stats` / `prediction_category` in `contract_response_to_legacy_v1`.
   - Registered `MvpFourGestureAdapter` (`aliases=("landmark_mvp4",)`), added `TwoHandSequenceSessionStore(window_size=20)` on `RecognitionService`, and wired `landmark_mvp4` across `SUPPORTED_ENGINES`, `FrameRequest`, `ImageUrlRequest`, `SequenceRequest`, `/predict/frame`, `/predict/image`, `/predict/sequence`, `DELETE /predict/sequence/{session_id}`, `/gestures?engine=landmark_mvp4`, and `/model/info` while keeping `defaultEngine = "landmark_core"` and all `12` static gestures intact.
6. **Consent-Gated Dataset Capture & Validation (`backend/app/dataset/quality.py`, `temporal_store.py`):**
   - Added `"signary_mvp_4"` to `ALLOWED_VOCABULARIES` and `"CUSTOM"` to `ALLOWED_SIGN_LANGUAGES`; enforced `sign_id in {"G01", "G02", "G03", "G04"}` (`spec_requires_two_hands=True`, `spec_requires_temporal=(id == "G01")`) and allowed `split_role` and `mvp_session` session metadata keys.

---

## 3. Implemented Frontend & Recognition Studio Experience

1. **Engine & Streaming Pipeline (`frontend/src/lib/types.ts`, `status.ts`, `api.ts`, `useRecognition.ts`, `RecognitionApp.tsx`):**
   - Added `'landmark_mvp4'`, `DetectedHandPublic`, extended `HandInfo.hands`, `GestureEntry` fields, rejection explanations, `mirrored` option, and 5 Hz `predictSequenceStep` streaming when `landmark_mvp4` is active.
   - Added `Four-Gesture MVP · G01–G04` in `#engine-select` and auto-selected `landmark_mvp4` when `/api/v1/model/info` reports `engines.landmark_mvp4.usable === true` (preserving existing stubbed `landmark_core` tests).
   - Routed `landmark_mvp4` predictions through `temporalCommitter` stability gating into the pending confirmation queue.
2. **Two-Hand Overlay, Reference Panel & Speech Confirmation (`Stage.tsx`, `VocabularyStrip.tsx`, `RecognitionPanel.tsx`, `ConfirmationCard.tsx`):**
   - `Stage.tsx`: `LandmarkOverlay` renders up to `2` hands (`#F28C28` and `#38BDF8`) with bounding boxes, handedness/score labels, and a 2-hand header indicator.
   - `VocabularyStrip.tsx`: Displays the 4-card `G01`–`G04` Reference Panel with `/images/mvp4/*.jpeg` owner photos and explicit prototype notice when `engine === 'landmark_mvp4'`.
   - `RecognitionPanel.tsx`: Displays `X hands tracked (Left + Right)` in `landmark_mvp4` / `landmark_temporal` (preserving `X hands · primary only` in `landmark_core`), plus score semantics explanation under the gate bar.
   - `ConfirmationCard.tsx`: Displays the matching `G01`–`G04` photo thumbnail and triggers speech synthesis (`"Clapping"`, `"Good luck"`, `"Good"`, `"Triangle"`) strictly on explicit **Confirm & speak** action—never automatically on raw predictions.
3. **Real-Data Sample Capture Workflow (`frontend/src/components/MvpSampleCapturePanel.tsx`):**
   - Allows authorized operators/participants to select `G01`–`G04`, participant ID, split role (`train`/`val`/`test`), session ID, and operator token; check explicit recording consent; capture frames strictly in browser memory; inspect counts or discard; and upload consented sequences to `signary_mvp_4`.

---

## 4. Verification Results

All automated checks and build verification ran on `K:` against the final codebase:

- **Python bytecode compilation (`python -m compileall -q app training tests`):** `exit 0` (`COMPILE=0`).
- **Targeted MVP4 suite (`pytest tests/test_mvp_four_gestures.py -ra`):** `8 passed, 1 warning in 8.70s` (`MVP4_PY=0`).
  - Verified exact 4-label vocabulary lock (`G01`–`G04`), rejection of non-vocabulary labels (`G05`), unit + false-positive + mirroring + scale tests for `G01`–`G04`, `TwoHandTracker` deduplication / confidence / single-hand rejection, HTTP API integration + consented `signary_mvp_4` capture, and real MediaPipe `HandDetector` + `RecognitionService` execution on all four owner reference images (`Good Luck.jpeg` -> `G02`, `Good.jpeg` -> `G03`, `Triangle.jpeg` -> `G04`, `Clapping.jpeg` rejected cleanly as a single still frame).
- **Full backend test suite (`pytest -ra` in `backend/tests`):** `181 passed, 1 warning in 28.97s` (upstream `fastapi/telemetry/_api.py:10` `DeprecationWarning`).
- **Frontend typecheck (`npx tsc --noEmit`):** `exit 0`.
- **Frontend test suite (`npx vitest run`):** `16 test files passed, 57 tests passed in 9.39s` (including `frontend/src/app/Mission02Mvp4.test.tsx`).
- **Frontend production build (`npm run build`):** Built in `5.82s`, emitting `backend/frontend_dist` including `backend/frontend_dist/images/mvp4/{clapping.jpeg,good-luck.jpeg,good.jpeg,triangle.jpeg}`.
- **Repository safety invariants:** `STAGED=0`; `scripts/run.ps1` SHA-256 unchanged (`782A6525DA86E6563BC5874C182C3D1CCEEC80BEB3B8A08656797885985A2578`).

---

## 5. Honest Scope & Readiness Assessment (Section 12)

### 1. Implemented and Working
- Additive two-hand 3D landmark extraction (`DetectedHand.as_public()`), order-independent `TwoHandTracker` (`slot_a`/`slot_b` + deduplication + mirror support), and `TwoHandSequenceSessionStore`.
- Rule-based and temporal `G01`–`G04` recognisers wrapped in Mission 01's `MvpFourGestureAdapter` (`landmark_mvp4`) alongside preserved `landmark_core` (`12` static gestures) and `/api/v1/*` routes.
- Recognition Studio MVP4 UI (`landmark_mvp4` auto-selection when usable, 2-hand skeleton overlay, 4-card owner photo reference strip, stability-gated pending confirmation card with speech only on explicit confirm, and consent-gated `signary_mvp_4` capture panel).
- Verified by `181 passed` backend tests (including real MediaPipe execution on the 4 owner still photos), `57 passed` frontend tests across `16` test files, `tsc`, and `vite build`.

### 2. Implemented, Not Yet Validated on Diverse Human Data
- Real-world geometric/temporal accuracy and false-positive rates of `G01`–`G04` across multiple human participants, varied webcam distances, lighting conditions, skin tones, camera angles, and continuous live signing. Only synthetic landmark sequences and the 4 owner still photos (`Signs_Hand_Images/*.jpeg`) have been tested to date.

### 3. Not Implemented
- Trained supervised/temporal ML weights specifically fitted for `G01`–`G04`.
- ONNX/mobile model export, Windows/Android native packaging, personalized/cloned speech synthesis, and database-backed multi-user storage migration.

### 4. Known Limitations
- **`G01` (`Clapping`) requires motion:** Because clapping is inherently temporal (approach/close-palm/separation cycles), single still images (including `Clapping.jpeg` alone) are intentionally rejected rather than misclassified as a clap.
- **Tight clap self-occlusion & webcam sensitivity:** Tight palm-on-palm overlap during live camera clapping, low illumination, or cropped wrists can cause transient hand dropout or threshold misses until calibrated with collected human corpus samples via the consent-gated `signary_mvp_4` workflow.
- **Single-node storage:** Recorded consented datasets remain file-backed (`JSON`/`JSONL`) on the local K: workspace.

# Signary — Testing & Verification Report

Last reconciled: **2026-12-06** (Mission 15 documentation reconciliation on `feature/signary-3d-experience`, `K:` drive workspace).  
Primary evidence sources: [`docs/mission14-preparation/PRE_COMMIT_VERIFICATION_REPORT.md`](mission14-preparation/PRE_COMMIT_VERIFICATION_REPORT.md) (generated `2026-12-06` via live clean test/build runs) and [`docs/mission09-13/MISSIONS_09_13_CONSOLIDATED_AUDIT.md`](mission09-13/MISSIONS_09_13_CONSOLIDATED_AUDIT.md). *(Note: `docs/mission14-preparation/CLEAN_ROOM_VERIFICATION_FINAL_REPORT.md` does not exist in this repository.)*

Every item below classifies current status explicitly as **Verified**, **Synthetic-only**, **Partially verified**, **Not verified**, or **Failed** / **N/A (Not Present in Signary)**.

---

## 1. Backend Unit Tests (`Verified`)

Executed cleanly uncontended in `backend/` (Python `3.13.9`, `pytest 9.2.0`, `K:` temp & cache paths):
```powershell
..\.venv\Scripts\python.exe -m pytest -ra --basetemp="<K_TMP>\pytest_full" -o "cache_dir=<K_TMP>\pytest_cache"
```
**Full Suite Result:** **`126 passed, 1 warning in 301.43s (0:05:01)`**, `exit=0`, `0` failed, `0` skipped *(single warning is upstream `fastapi/telemetry/_api.py:10` `DeprecationWarning` on `opentelemetry._logs`)*.

| Test Module | Collected & Passed | Scope Verified | Classification |
|---|---:|---|---|
| `tests/test_vision.py` | `22` | Coordinate normalization/bounds, all 12 static poses (Right & Left), aspect projection & rotation/scale invariance, boundary separations, `LandmarkValidationError`, `< 10 ms` latency guard | Synthetic-only / Verified |
| `tests/test_vocabulary.py` | `9` | 29-class + 12-gesture `CORE_LANDMARK_VOCABULARY` consistency, `A_aug` merge | Verified |
| `tests/test_vocabulary_readiness.py` | `5` | 19-sign feasibility tally, `capability_registry()`, `/api/v1/gestures` exposure | Verified |
| `tests/test_imageops.py` | `10` | Magic-byte sniffing, MIME/GIF rejection, EXIF transpose, pixel bomb guard, base64 limits | Verified |
| `tests/test_numpy_cnn.py` | `7` | NumPy forward pass vs TensorFlow/Keras numerical parity (`signary-cnn-v1`) | Verified |
| `tests/test_rejection.py` | `11` | Confidence/margin rejection gates and decision states | Verified |
| `tests/test_temporal_foundation.py` | `7` | `TEMPORAL_FEATURE_DIM == 44`, `REC-03` jitter/dropout boundary immunity, `REC-04` left-hand tracking, two-hand & fail-closed guards | Synthetic-only / Verified |

---

## 2. Backend Integration Tests (`Verified`)

Included in the same `126 passed` (`exit=0`) `pytest -ra` run:

| Test Module | Collected & Passed | Scope Verified | Classification |
|---|---:|---|---|
| `tests/test_api.py` | `20` | Health, `/gestures`, `/model/info`, `/predict/image`, `/predict/frame`, error envelopes, middleware headers, invalid bounds | Verified |
| `tests/test_pipeline.py` | `11` | End-to-end `RecognitionService` detection gating, `no_hand`, crop framing, registry metadata | Verified |
| `tests/test_evaluation_workflow.py` | `4` | `evaluate_landmarks.py` P/R/F1, Wilson CIs, false-accept rates, `check_participant_leakage`, `build_pending_human_evaluation_status` | Verified |
| `tests/test_training_and_dataset.py` | `5` | Failed CNN promotion block (`RegistryError`), consent/duplicate checks, group splits, `train_landmark` + rollback, zero disk retention | Verified |
| `tests/test_privacy_and_security.py` | `5` | Operator boundary (`SIGNARY_ENABLE_DATA_CAPTURE=false` `403`, token auth, forwarded header check), path traversal defense, hash-chained `SecurityAuditLog` | Verified |
| `tests/test_human_dataset_infrastructure.py` | `5` | Temporal sessions, multi-hand 3D sequences, quality/annotation transitions, participant-disjoint splits | Verified |
| `tests/test_mission10_evaluation_infra.py` | `3` | Purpose-specific consent ledger, PII rejection, `/dataset/temporal/detect-frame`, withdrawal cascades, retention purge, version manifest invalidation | Verified |
| `tests/test_temporal_training_pipeline.py` | `2` | `train_temporal.py` promotion gate failures (`PREDECLARED_PROMOTION_THRESHOLDS`), stationary OOD probe, tamper/gate rejection | Synthetic-only / Verified |

---

## 3. Frontend Unit & Component Tests (`Verified` in `jsdom`)

Executed from `frontend/` (`vitest 2.1.5`, `jsdom 25.0.1`, WebGL canvas unavailable/fallback cleanly exercised, `navigator.mediaDevices` and Web Speech mocked):
```powershell
.\node_modules\.bin\vitest.cmd run
```
**Result:** **`12 passed (12)` test files, `46 passed (46)` tests**, `0` failed, `0` skipped in `32.86s` (`exit=0`).

| Test File | Tests | Scope Verified | Environment Caveat |
|---|---:|---|---|
| `src/lib/ballPhysics.test.ts` | `3` | Ambient physics ball kinematics | Pure JS unit |
| `src/lib/temporalCommitter.test.ts` | `3` | All 9 `TemporalLifecycleState` transitions & confirmation hold | Pure TS unit |
| `src/lib/signAnimations.test.ts` | `2` | 12 static poses + disabled dynamic phrases (`my_name_is`, `thank_you` `undefined`) | Pure TS unit |
| `src/lib/transcript.test.ts` | `15` | Stability window, 1-frame flicker tolerance, cooldown, hold-lock duplicate suppression | Pure TS unit |
| `src/lib/presenterRig.test.ts` | `5` | `29` required + `15` left Mixamo bones (`indexMixamoBones`), `auditAllValidatedPoses()`, disposal | Pure TS unit |
| `src/lib/presenter.test.tsx` | `3` | `HEAD /models/*.glb` MIME check (`text/html` rejection for missing Liam), `PresenterProvider` fallback | `jsdom` mocked fetch |
| `src/pages/DatasetStudio.test.tsx` | `1` | Governance disclosure, withdrawal control, retention dry-run UI | `jsdom` mocked API |
| `src/app/RecognitionApp.walkthrough.test.tsx` | `1` | Predefined simulated walkthrough separation from live transcript | `jsdom`, WebGL fallback |
| `src/app/RecognitionApp.test.tsx` | `5` | Permission denied (`NotAllowedError`), unavailable camera, pause/stop, upload errors | `jsdom`, mocked camera/API |
| `src/pages/Mission13Ux.test.tsx` | `3` | Cross-route nav links, honest static copy, 5-group `VocabularyShowcase` separation | `jsdom` |
| `src/app/RecognitionApp.confirmation.test.tsx` | `3` | Pending confirmation gate, reject/retry, unified `TranscriptPanel` speech trigger, temporal anti-fallback (`ARC-02`) | `jsdom`, mocked Speech/API |
| `src/landing/LandingPage.test.tsx` | `2` | Hero CTAs, graceful 2D WebGL fallback, `prefers-reduced-motion`, unavailable phrase labeling | `jsdom`, WebGL fallback |

---

## 4. TypeScript Checks (`Verified`)

Executed from `frontend/`:
```powershell
.\node_modules\.bin\tsc.cmd --noEmit -p tsconfig.app.json
```
- **Result:** `exit=0` (`0` compiler diagnostics). *(Note latent wire-type items documented in [`API_DOCUMENTATION.md`](API_DOCUMENTATION.md) §5: `ARC-04` type casts in `VocabularyShowcase.tsx` and unused optional `notes?: string` in `api.ts#L214`.)*

---

## 5. Node / WASM Parity (`N/A — Not Present in Signary`)

Signary contains **zero** Rust or WebAssembly (`*.rs`, `*.wasm`, `Cargo.toml`) targets. Historical template figures sometimes referenced externally (`338` manifest files, `9/9` Node/WASM parity) do **not** belong to this repository.

---

## 6. Rust Tests (`N/A — Not Present in Signary`)

Zero Rust crates exist in Signary (`20/20 Rust tests` is inapplicable / absent from this codebase).

---

## 7. WASM Compilation and Binding Generation (`N/A — Not Present in Signary`)

Zero WASM compilation or `wasm-bindgen` artifacts exist in Signary.

---

## 8. Production Build (`Verified`)

Executed from `frontend/` (`tsc -b && vite build`):
```powershell
npm run build
```
- **Result:** `exit=0`, **`1012` modules transformed in `14.17s`**, emitted cleanly to `backend/frontend_dist/` (`index.html 1.78 kB`, CSS `43.00 kB`, chunks `Hero3DScene`, `DatasetStudio`, `RecognitionApp`, `index`, `motion`, `r3f`, and `three 754.50 kB`).

---

## 9. API Integration Checks (`Verified`)

Verified both in `pytest` (`test_api.py`, `test_mission10_evaluation_infra.py`) and via live FastAPI `127.0.0.1:8088` HTTP requests recorded in [`MISSIONS_09_13_CONSOLIDATED_AUDIT.md`](mission09-13/MISSIONS_09_13_CONSOLIDATED_AUDIT.md):
- `HTTP 200`: `/`, `/app`, `/dataset`, `/api/v1/health`, `/api/v1/model/info`, `/api/v1/gestures?engine=landmark_core`, `/api/v1/gestures?engine=landmark_temporal`, `/docs/AI_MODEL_CARD.md`, `HEAD /models/michelle.glb` (`application/octet-stream`, `3,276,888` B).
- `HTTP 200 text/html`: `HEAD /models/male_presenter.glb` (SPA HTML fallback, rejected by `PresenterProvider` so `Liam` remains `available: false`).
- `HTTP 403`: `GET /api/v1/dataset/consent/policy` (`dataset_capture_disabled` when `SIGNARY_ENABLE_DATA_CAPTURE=false`).
- **Known Open API Bug (`Failed` / `ARC-06`):** `GET /api/v1/gestures?engine=landmark_ml` returns `HTTP 400 invalid_request`.

---

## 10. Browser Checks (`Not Verified`)

Interactive desktop Chromium / Chrome DevTools rendering, responsive CSS layout across mobile/desktop breakpoints, live WebGL `michelle.glb` visual fidelity, and computed WCAG contrast / keyboard focus visuals were **not verified** because host Chromium DevTools socket attachment failed (`DevToolsActivePort` missing). Automated frontend tests ran only in `jsdom` with WebGL fallback.

---

## 11. Manual Hardware Checks (`Not Verified`)

- **Physical Webcam & Live Signer Capture:** Not executed.
- **GPU Frame Rate & VRAM Behavior:** Only CPU skeletal/kinematic cost (`20.736 µs/frame` across 10,000 frames in Mission 11 V8 benchmark) and Three.js disposal hooks were verified; real GPU FPS/VRAM on user hardware is unverified.
- **OS Web Speech Synthesis Audio & Assistive Technologies (NVDA/VoiceOver):** Mocked in `jsdom`; real speaker audio and screen-reader announcements are unverified.

---

## 12. Human Participant Evaluation (`Not Verified` / `Blocked`)

- **`backend/data/raw/` holds `0` consented human recordings** and **`0` human study participants** were recruited (`MISSION_13_USABILITY_REPORT.md` discloses this transparently).
- Static 12-gesture accuracy (`landmark_core`) has only been measured on synthetic perturbation checks (`120/120` synthetic poses); human-corpus static and dynamic metrics remain **`null`**, and temporal promotion remains **`BLOCKED`**.

---

## 13. Performance Profiling (`Partially Verified`)

- **Mission 14 Clean Uncontended Landmark Micro-Profile (5 × 50 iterations of `extract_landmark_features` + `LandmarkCoreClassifier.predict`, `2026-12-06`):** `median = 0.267–0.678 ms`, `p95 (sorted idx 47) = 0.293–1.320 ms`, `max = 1.523 ms` (`> 7.5x` headroom under `10.0 ms` threshold).
- **Mission 11 V8 CPU Kinematic Frame Cost:** `20.736 µs/frame` (`0.124%` of 60 FPS frame budget for 29 bones + 150 particles, CPU-only).
- **Historical Mission 04 Baseline HTTP/MediaPipe Profiling (`backend/training/` + Uvicorn `127.0.0.1:8011`):** `decode_rgb` (`640×360` JPEG) `p50 = 1.93 ms`; `HandDetector.detect` (empty `640×360`) `p50 = 11.84 ms`, `p95 = 16.00 ms`; keep-alive `127.0.0.1` HTTP `p50 = 18.63 ms`, `p95 = 44.49 ms`; `signary-cnn-v1` external Keras `evaluate.py` `detectP50 = 146.12 ms`, `classifyP50 = 928.60 ms`.

---

## 14. Known Flaky Tests (`Resolved Under Uncontended Run; Benchmark Hardening Recommended`)

- **`backend/tests/test_vision.py#L265-L277` (`test_landmark_core_classification_latency_regression_budget`):**
  - **Prior Failure:** During the sustained consolidated audit `pytest` run under concurrent host/Node CPU load, `p95 = sorted(timings_ms)[47]` recorded `10.80 ms` vs `< 10.0 ms` (`125 passed, 1 failed`).
  - **Clean-Run Resolution (`2026-12-06`):** Passed `3/3` standalone runs (`0.19s`, `0.24s`, `0.21s`) and passed inside the full uncontended `pytest -ra` run (`126 passed`, `exit=0`).
  - **Diagnosis & Guidance:** Failure stems from un-warmed single-batch wall-clock timing (`time.perf_counter()` without GC pause control at the 96th percentile `[47/50]`) reacting to OS thread contention, rather than an inference regression. Keep the `< 10.0 ms` threshold intact; harden the test with warmup + `gc.collect()` + median-of-batches in a later maintenance task.

---

## 15. Unverified Environments & Failed Diagnostic Entry

- **Unverified:** Linux/macOS host targets, mobile browsers/touch viewports, live GPU WebGL acceleration, physical cameras, multi-signer field lighting/occlusion variance, and screen-reader assistive flows.
- **Failed Diagnostic Model (`signary-cnn-v1`):** Evaluated on 26 external images (`Marxulia/asl_sign_languages_alphabets_v03`) in [`docs/eval_smoke/report.json`](eval_smoke/report.json): **`0.0385` (`3.85%`, `1/26` top-1 — chance level)**, permanently blocked (`usable: false`).

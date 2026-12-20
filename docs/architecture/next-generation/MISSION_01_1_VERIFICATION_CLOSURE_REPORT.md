# Signary — Mission 01.1 Verification Closure & Integrity Report
**Title:** Verification Closure, Regression Investigation & Architecture Integrity  
**Branch:** `feature/signary-3d-experience`  
**HEAD:** `d2c46906e00ea2c8c64aab47c42c44e40145455d`  
**Working Directory:** `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype` (`K:` drive only)  
**Deliverable Path:** `docs/architecture/next-generation/MISSION_01_1_VERIFICATION_CLOSURE_REPORT.md`

---

## 1. Initial Git State

Captured before any Mission 01.1 edits:

- **Branch / HEAD:** `feature/signary-3d-experience` @ `d2c46906e00ea2c8c64aab47c42c44e40145455d`
- **Staged changes (`git diff --cached --name-only`):** `0` files
- **Unstaged pre-existing + Mission 01 tracked changes:** `59` tracked files modified across root `README.md`, `docs/`, `frontend/`, `scripts/run.ps1`, and `backend/`, alongside untracked Mission 08–17 artifacts and Mission 00 architecture docs.
- **Files created/modified by Mission 01:**
  - Created: `backend/app/recognition/__init__.py`, `backend/app/recognition/contract.py`, `backend/app/recognition/interface.py`, `backend/app/recognition/landmark_core_adapter.py`, `backend/tests/fixtures/landmark_core_golden_v1.json`, `backend/tests/test_recognition_foundation.py`, `docs/architecture/next-generation/MISSION_01_IMPLEMENTATION_REPORT.md`
  - Modified: `backend/app/routes.py`, `backend/app/services.py`
- **Preserved unchanged:** Zero commits, zero staging, zero resets/cleans/checkouts, zero edits to Mission 00 / Mission 01 reports, and `scripts/run.ps1` SHA-256 unchanged (`782A6525DA86E6563BC5874C182C3D1CCEEC80BEB3B8A08656797885985A2578`).

---

## 2. Failure Investigation

Both full-suite failures reported at the end of Mission 01 were independently reproduced before any code changes:

1. **`tests/test_temporal_training_pipeline.py::test_participant_disjoint_temporal_training_promotion_and_runtime_gates`**
   - **Independent reproduction:** `1 failed, 1 warning in 14.24s` (`EXIT1=1`)
   - **Failing assertion (`L164`):** `assert body["validated"] is True` received `False`.
   - **Diagnostic trace (`metrics.promotion_gates`):**
     - `participant_disjoint`: `True` (6 participants: `4` train, `1` val, `1` test, zero overlap)
     - `ood_far_gate`: `True` (`0.0333 <= 0.15`), `stationary_far_gate`: `True` (`0.0`), `calibration_gate`: `True`, `latency_gate`: `True`
     - Failing gates: `macro_f1_gate`, `per_class_f1_gate`, `subgroup_gate`
     - Selected architecture: `calibrated_linear_svc_temporal`
     - Confusion matrix: `[[0, 0, 0, 1], [0, 0, 0, 1], [0, 0, 0, 1], [0, 0, 0, 0]]` (`false_rejection_rate = 1.0`, `per_class f1 = 0.0` for `bathroom`, `more`, `where`)
     - Candidate `predict_proba` scores on held-out test sequences (`seed=42`, `val_count=4`):
       - `extra_trees_temporal`: `where=0.9750`, `more=0.9500`, `bathroom=0.9500`
       - `random_forest_temporal`: `where=1.0000`, `more=0.9250`, `bathroom=0.8750`
       - `calibrated_linear_svc_temporal`: `where=0.6464`, `more=0.5908`, `bathroom=0.4933`
       - `mlp_temporal`: `where=0.9976`, `more=0.9883`, `bathroom=0.7629` (failed `val_ood_far = 1.0`)

2. **`tests/test_training_and_dataset.py::test_landmark_training_evaluation_registry_promotion_and_rollback`**
   - **Independent reproduction:** `1 failed, 1 warning in 4.06s` (`EXIT2=1`)
   - **Failing traceback:** `training/train_landmark.py:231` -> `ModelRegistry.register_landmark_ml()` -> `ModelRegistry._register_sklearn_family()` (`app/model_registry.py:377`):
     `app.model_registry.RegistryError: Model id 'signary-landmark-ml-bench_ds-20261206-055503' already exists.`
   - **Execution behavior:** Test runs `res1 = train_landmark_model(...)` then immediately runs `res2 = train_landmark_model(...)` on a 36-sample synthetic dataset (`seed=99`).

---

## 3. Root Cause Conclusions

### 3.1 Temporal Training Failure — Pre-Existing Model-Selection Defect
- **Relationship to Mission 01:** **Pre-existing defect, zero regression from Mission 01.** Mission 01 never edited `training/train_temporal.py`, `app/vision/temporal_classifier.py`, or `app/vision/temporal_features.py`.
- **Root Cause:** In `backend/training/train_temporal.py` (`train_temporal_model`, validation loop), candidate models were ranked solely on **ungated** `pipe.predict(x_val)` accuracy/F1 (`val_f1`), OOD safety (`val_ood_far <= max_ood_far`), and `-val_med_ms` latency. Because `calibrated_linear_svc_temporal` (`CalibratedClassifierCV(LinearSVC, cv=3)`) achieved `val_f1 = 1.0` on argmax and `val_ood_far = 0.05`, it tied `random_forest_temporal` (`val_ood_far = 0.0`) and `extra_trees_temporal` (`val_ood_far = 0.1`) and won the tiebreak strictly on faster latency (`1.619ms` vs `1.857ms` / `1.935ms`).
- However, runtime & test evaluation (`_evaluate_temporal_pipeline`) runs `TemporalSequenceClassifier` with explicit rejection gates (`min_confidence = 0.65`, `min_margin = 0.15`). Platt sigmoid calibration over tiny 4-sample-per-class training folds compressed all `calibrated_linear_svc_temporal` top probabilities below `0.65` (`0.4933–0.6464`), causing 100% of in-vocabulary test sequences to be rejected (`macro_f1 = 0.0`).

### 3.2 Duplicate Model ID Failure — Pre-Existing Second-Precision ID Collision
- **Relationship to Mission 01:** **Pre-existing timing-dependent defect, zero regression from Mission 01.**
- **Root Cause:** Both `backend/training/train_landmark.py` and `backend/training/train_temporal.py` generated model IDs and version tags using only 1-second UTC timestamps (`%Y%m%d-%H%M%S`), without consulting existing `ModelRegistry` entries or disk directories before writing `model.pkl`. Whenever two sequential or concurrent training runs finished inside the same wall-clock second (standard on fast CPUs for 36-sample training), `res2` overwrote `res1`'s artifact directory and collided on `model_id in self._entries` inside `ModelRegistry._register_sklearn_family`.

---

## 4. Corrective Changes

Three minimal, strictly scoped fixes and corresponding regression tests were applied:

1. **Collision-Resistant Model ID Allocation (`backend/app/model_registry.py`, `backend/training/train_landmark.py`, `backend/training/train_temporal.py`):**
   - Preserved `ModelRegistry._register_sklearn_family`'s strict duplicate `model_id` rejection (`RegistryError: Model id ... already exists`).
   - Added `ModelRegistry.allocate_unique_model_id(prefix, *, stamp=None, family_dir=None)` returning `(model_id, version_tag)` with deterministic `-r02`, `-r03`, ... disambiguation whenever `model_id in self._entries` OR `(family_dir / model_id).exists()`.
   - Updated `ModelRegistry.rollback()` tie-breaker sorting from `e.created_at` to `(e.created_at, e.id)`.
   - Wired both `train_landmark_model()` and `train_temporal_model()` to allocate IDs via `registry.allocate_unique_model_id(...)` prior to writing artifacts.
   - **Regression test added:** `backend/tests/test_training_and_dataset.py::test_registry_unique_model_id_allocation_and_duplicate_rejection`.

2. **Gate-Aligned Validation Selection (`backend/training/train_temporal.py`):**
   - Updated candidate selection in `train_temporal_model()` to evaluate validation predictions under the exact `min_confidence` / `min_margin` gate (`val_gated_macro_f1`), ranking by `(round(val_gated_f1, 4), ood_safe, round(val_f1, 4), -val_med_ms)` and logging `val_gated_macro_f1` & `val_gated_coverage` into `val_leaderboard`.
   - Zero validation thresholds, confidence gates, or participant-disjoint safeguards were relaxed.

3. **Runtime / Requested-Model Enforcement Gap Found During Audit (`backend/app/recognition/interface.py`, `backend/app/recognition/landmark_core_adapter.py`):**
   - During Task B audit, inspection showed that `RecognitionEngineRegistry.predict()` accepted requests targeting `"planned"` runtimes (`"typescript_browser"`, `"onnx_runtime"`, `"android_local"`) against `"python_server"` adapters without raising `unsupported_runtime`, and `requestedModelId` was not checked against `engine.descriptor.engine_id`.
   - Tightened both `RecognitionEngineRegistry.predict()` and `LandmarkCoreAdapter.validate_request()` to reject inactive/mismatched `runtimeId` (`unsupported_runtime`) and mismatched `requestedModelId` (`unsupported_engine`), while preserving all future `RuntimeAdapterDescriptor` compatibility entries.
   - **Regression tests added:** `test_planned_runtime_and_mismatched_model_id_are_rejected` and `test_http_v1_backward_compatibility_across_outcomes` in `backend/tests/test_recognition_foundation.py`.

---

## 5. API Backward Compatibility Findings (Task C)

Verified across source (`routes.py`, `services.py`, `landmark_core_adapter.py`, `frontend/src/lib/api.ts`, `frontend/src/lib/types.ts`) and live HTTP `TestClient` execution:
- **`/api/v1/predict/frame` & `/api/v1/predict/image`:** Preserve exact `Prediction` keys (`status`, `gesture`, `confidence`, `margin`, `rejection: {reason, confidenceAccepted}`, `alternatives`, `hand`, `frame`, `timing`, `source`, `model`, optional `debugPreview`) across `recognized`, `uncertain`, `unknown`, `tooSmall` (`hand_too_small`), `no_hand` (`no_hand_detected`), and `LandmarkValidationError`.
- **`/api/v1/gestures` & `/api/v1/model/info`:** Preserve all existing keys, `schemaVersion: 2`, `counts`, `decisionPolicy`, `engines`, and `runtime`, while exposing additive `recognitionContract` metadata (`contractVersion`, `engines`, `runtimes`) ignored safely by structural frontend TypeScript consumers.
- **`LandmarkValidationError` minor note:** Previously returned a 4-key `model` dict (`id`, `version`, `engine`, `usable`); now returns the standardized 7-key `EngineModelSummary` dict (also including `engineType`, `trained`, `calibrated`). Additive and backward-compatible with `Prediction["model"]`.

---

## 6. Contract Integrity Findings (Task B)

Verified on `backend/app/recognition/*`:
- `CONTRACT_VERSION = "2.0.0"` strictly enforced (`SUPPORTED_CONTRACT_VERSIONS = {"2.0.0"}`); version `2.0.0` explicitly distinguishes the new framework-independent `RecognitionRequestContract` / `RecognitionResponseContract` from legacy `/api/v1/*` HTTP routes bridged via `contract_response_to_legacy_v1()`.
- Rejects unsupported `contractVersion` (`invalid_contract_version`), unknown `featureSchemaId` (`incompatible_feature_schema`), wrong `(21, 3)` / `79` shapes (`invalid_input_dimensions`), `NaN`/`Inf` values (`non_finite_input`), missing/invalid `handMetadata` (`missing_hand_metadata` / `invalid_hand_metadata`), unknown engines / mismatched `requestedModelId` (`unsupported_engine`), and non-active or mismatched `runtimeId` (`unsupported_runtime`).
- `ScoreSemantics` strictly reports `"uncalibrated_heuristic_softmax"`, `calibrated=False`, `oodAnchorLogit=0.55`; every prediction carries uncalibrated warnings and `requiresHumanConfirmation: Literal[True] = True`.

---

## 7. Architectural Separation & Coupling Findings (Task D)

Searched `backend/` for all occurrences of `LandmarkCoreClassifier`, `_landmark_core`, `._registry`, and `._get_temporal_recognizer`:

| Location | Usage | Classification |
| :--- | :--- | :--- |
| `app/vision/landmark_classifier.py` | Class definition | **Legitimate internal engine implementation** |
| `app/recognition/landmark_core_adapter.py` | Wraps `LandmarkCoreClassifier` behind `RecognitionEngineInterface` | **Legitimate engine adapter** |
| `app/services.py` | Holds `self._landmark_core`, `self._registry`, `_engine_registry`, `_get_temporal_recognizer()` | **Legitimate service-layer orchestration** |
| `training/evaluate_landmarks.py` | Offline evaluation benchmark harness | **Offline training/eval utility** |
| `tests/test_vision.py`, `tests/test_recognition_foundation.py`, `tests/test_temporal_training_pipeline.py` | Direct classifier/harness assertions | **Test-only usage** |
| `app/routes.py` | Zero direct imports/calls to `LandmarkCoreClassifier`, `._landmark_core`, `._registry`, or `._get_temporal_recognizer()` | **Verified clean (zero route coupling)** |

- **Minor cleanup note (non-blocking):** Inside `app/services.py` (`L475-483` for `landmark_ml` branch and `L1104-1109` threshold readout), `services.py` still calls `ml_clf.predict(...)` (`landmark_ml` is out of Mission 01 adapter scope) and reads `self._landmark_core.min_confidence`. Route handlers (`app/routes.py`) are 100% decoupled from internals.
- AST check confirms `backend/app/recognition/*` imports zero `fastapi`, `starlette`, or `uvicorn` modules.

---

## 8. Golden Fixture Findings (Task E)

Reviewed all `18` records in `backend/tests/fixtures/landmark_core_golden_v1.json`:
- **Determinism:** Every case stores fixed `21x3` finite `rawLandmarks` and `79`-float `normalizedFeatures` generated deterministically from `tests.test_vision.make_hand_landmarks`.
- **Coverage:** Covers all `12` supported `landmark_core` static poses (`Right`), `2` `Left`-hand mirrored/rotated variants, `3` genuine rejection cases (`ood_ring_only` -> `unknown`, `ood_middle_ring_only` -> `unknown`, `ood_sideways_thumb` -> `uncertain`), and `1` `edge_too_small_open_palm` (`unknown`, `hand_too_small`).
- **Dual-path parity:** Both `raw_landmarks` and `normalized_features` inputs match live `LandmarkCoreClassifier.predict()` within `< 1e-6`.
- **Explicit claim boundary:** **Golden fixture parity establishes implementation consistency** between `LandmarkCoreAdapter` and `LandmarkCoreClassifier` on canonical synthetic landmarks; **it does NOT measure or guarantee real-world recognition accuracy** across unseen human signers, lighting, backgrounds, or continuous signing.

---

## 9. Exact Verification Results

All checks executed on `K:` drive using `K:\All Project - One Place\SIGN LANGUAGE\_tmp_signary_flagship`:

| Check | Outcome | Timing / Notes |
| :--- | :--- | :--- |
| `python -m compileall -q app training tests` | **Passed** (`exit 0`) | Clean bytecode compile across app, training, tests |
| Targeted 8-file suite (`test_recognition_foundation`, `test_vision`, `test_api`, `test_pipeline`, `test_rejection`, `test_temporal_foundation`, `test_vocabulary_readiness`, `test_evaluation_workflow`) | **`126 passed`** (`0 failed`, `0 skipped`) | `7.18s`; `1` upstream FastAPI/opentelemetry deprecation warning |
| Repeated same-second model-ID uniqueness & rollback check (`3/3` consecutive runs) | **Passed** (`3/3` runs clean) | Covers both `test_landmark_training_evaluation_registry_promotion_and_rollback` and `test_registry_unique_model_id_allocation_and_duplicate_rejection` |
| Full `backend/tests` suite (`pytest -ra`) | **`173 passed`** (`0 failed`, `0 skipped`) | `51.01s`; `1` upstream deprecation warning (`fastapi/telemetry/_api.py:10`) |
| Git & workspace invariants | **Verified** | `0` staged files; `scripts/run.ps1` SHA-256 unchanged; zero C: project usage |

---

## 10. Remaining Risks

1. **Empirical generalization gap:** `landmark_core` remains an uncalibrated rule-based baseline (`12` static single-hand poses); `173 passed` backend tests validate synthetic/contract invariants rather than diverse human-participant accuracy.
2. **File-backed registry concurrency:** `ModelRegistry.allocate_unique_model_id` prevents same-process sequential and artifact-directory collisions; true multi-process parallel writes to `registry.json` still depend on future database/locking storage.
3. **`landmark_ml` adapter deferred:** `LandmarkMLClassifier` still runs directly inside `services.py` (`landmark_ml` branch) without a dedicated `RecognitionEngineInterface` adapter yet.

---

## 11. Recommended Next Mission

**Mission 02 — Offline/Multi-Engine Adapter Completion (`LandmarkMLAdapter` & Temporal Contract Alignment):**  
Adapt `LandmarkMLClassifier` and `TemporalRecognizer` onto versioned `RecognitionEngineInterface` contracts and define the shared JSON/feature schema test vectors consumed identically by Python and the planned TypeScript browser evaluator (`typescript_browser`).

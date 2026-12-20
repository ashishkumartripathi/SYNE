# Mission 08 — Static Recognition Hardening & Evaluation Report

**Repository:** `ashishkumartripathi/SIGN`  
**Branch:** `feature/signary-3d-experience`  
**Scope:** Phase C — Static Landmark Hardening & Reproducible Evaluation Framework (`landmark_core` + `backend/training/evaluate_landmarks.py`)  

---

## 1. Honest Separation of Benchmark Types

> [!IMPORTANT]
> **No real human benchmark scores are claimed or fabricated.**  
> All diagnostic numbers reported below are strictly `synthetic_diagnostic` measurements produced by deterministic landmark generators (`tests/test_vision.py`) across left/right mirrorings, scale (`0.7x`–`1.0x`), orientation tilt (`-28°` to `+28°`), relaxed thumb/spread edge cases, and out-of-vocabulary negative shapes. End-to-end human evaluation (`evaluationType = "real_human_recorded"`) remains **`pending_consented_human_dataset`** via `build_pending_human_evaluation_status()` until multi-participant consented image sequences are collected in `/dataset`.

---

## 2. Static Recognition Hardening (`landmark_core`)

### 2.1 Boundary Failure Modes Verified & Resolved

1. **Out-of-Bounds Corrupted Landmark Coordinates (`landmark_features.py`)**
   - **Pre-fix behavior:** Shifted or corrupted coordinates outside image space (`pts + 10.0`) passed normalization and classified silently as `open_palm` (`0.9794`).
   - **Fix applied:** Added normalized image plausibility bounds checking in `extract_landmark_features()` (`x, y ∈ [-0.5, 1.5]`, `|z| ≤ 2.0`), raising `LandmarkValidationError` cleanly so callers map corrupted inputs to safe non-accepted states.
   - **Post-fix verification:** Raises `LandmarkValidationError("Hand landmarks fall outside plausible normalized image coordinate bounds [-0.5, 1.5].")`.

2. **`open_palm` vs. `four_fingers` Margin Collapse on Relaxed Thumb (`landmark_classifier.py`)**
   - **Pre-fix behavior:** When `open_palm` was signed with a partially relaxed thumb (`thumb extension = 0.623`, `spread = 0.045`), `four_fingers` scored `0.7775` against `open_palm` (`0.8495`), causing a raw margin of `0.072 < 0.08` and triggering an unwarranted `ambiguous_margin` rejection (`conf = 0.6391`).
   - **Fix applied:** Tightened `four_thumb_tucked` upper range bound in `LandmarkCoreClassifier.predict()` from `0.52` to `0.44` (requiring clear thumb tuck for `four_fingers`) and relaxed `open_palm` `spread_ok` lower bound from `0.18` to `0.15`.
   - **Post-fix verification:** The same relaxed-thumb `open_palm` sample cleanly classifies as `open_palm` with `conf = 0.8927` and margin `0.3161` over `four_fingers` (`0.5334` raw / `0.0379` prob), while canonical `four_fingers` remains >`0.95`.

---

## 3. Evaluation Framework Extensions (`backend/training/evaluate_landmarks.py`)

`compute_landmark_metrics()` and `evaluate_consented_dataset()` were extended while preserving backwards compatibility with all existing fields:

- **Confidence distribution:** Emits `confidenceDistribution` (`count`, `min`, `p25`, `median`, `p75`, `max`, `mean`) computed across all evaluated samples (`evaluate_consented_dataset()` now records `confidence` per sample).
- **Explicit FAR / FRR aliases:** Exposes `falseAcceptanceRate` (matching `oovFalseRecognitionRate`) and `falseRejectionRate` (matching `unknownRejectionRate`) directly under `metrics`.
- **Participant leakage verification:** Added `check_participant_leakage(train_records, eval_records)` verifying strict case-insensitive `subject_id` disjointness (`leakageFree`, `sharedParticipantIds`, `trainParticipants`, `evalParticipants`).
- **Explicit human-dataset gate:** Added `build_pending_human_evaluation_status(dataset_dir)` returning `status: "pending_consented_human_dataset"` (`reportedHumanMetrics: null`) when no human manifest is present.

---

## 4. Synthetic Diagnostic Results (`evaluationType = "synthetic_diagnostic"`)

Executed across `148` controlled synthetic samples (`144` across all `12` static classes × rotation × `0.7/1.0` scale × Left/Right + `4` unsupported OOV shapes):

| Metric | Synthetic Diagnostic Result |
|---|---|
| `overallAccuracy` | `1.0` (`144 / 144`) |
| `accuracyWhenAnswered` | `1.0` |
| `coverage` | `1.0` |
| `falseRejectionRate` (`unknownRejectionRate`) | `0.0` |
| `falseAcceptanceRate` (`oovFalseRecognitionRate`) | `0.0` (`0 / 4` OOV accepted) |
| `macroPrecision` / `macroRecall` / `macroF1` | `1.0` / `1.0` / `1.0` |
| `confidenceDistribution` (`min` / `median` / `p75` / `max` / `mean`) | `0.1316` / `0.975` / `0.977` / `0.98` / `0.9472` |
| `classifyP50` / `classifyP95` (landmark extractor + classifier) | `0.349 ms` / `0.875 ms` |
| Consented Real-Human Corpus Status | **`pending_consented_human_dataset`** |

---

## 5. Automated Verification Scope

- `pytest tests/test_vision.py tests/test_evaluation_workflow.py -q`: **26 passed**.

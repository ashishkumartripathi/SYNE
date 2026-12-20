# Mission 08 — Temporal Foundation, Boundaries & Prediction Taxonomy

**Repository:** `ashishkumartripathi/SIGN`  
**Branch:** `feature/signary-3d-experience`  
**Scope:** Phase D — Sequence Boundaries, 5-State Category Separation, and Temporal Isolation  

---

## 1. Sequence Boundary Detection (`backend/app/vision/temporal_features.py`)

`extract_window_kinematics()` now runs `detect_sequence_boundaries()` over normalized frame-to-frame primary-hand wrist displacement speeds (`speed_floor = 0.08` normalized palm widths/sec) and attaches a structured `boundaries` object inside `TemporalWindowFeatures.summary()` (surfaced in `/api/v1/predict/sequence` under `windowStats.boundaries`):

- `onsetFrameIndex` (`int | null`): First frame participating in sustained active motion above the displacement floor.
- `peakFrameIndex` (`int | null`): Frame index at maximum hand speed within the active motion interval.
- `offsetFrameIndex` (`int | null`): Last frame participating in active motion.
- `activeFrameCount` (`int`): Count of distinct valid frames spanning active motion (`0` for stationary hands).
- `activeDurationMs` (`float`): Wall-clock duration in milliseconds from onset to offset (`0.0` for stationary hands).
- `hasMotionSpan` (`bool`): `true` only when real motion above noise floor occurs across frames.

Stationary single-frame poses held repeatedly across a window cleanly report `hasMotionSpan = false` and zero active duration instead of masquerading as motion gestures.

---

## 2. Explicit 5-State Prediction Category Taxonomy

`TemporalClassificationOutput` and `SignRecognitionService` (`predict_sequence` & static `_run`) emit `predictionCategory` cleanly separating production certainty from experimental or incomplete inputs:

| Category | Meaning & Source |
|---|---|
| `static_verified` | Recognized deterministic single-frame geometry (`landmark_core`) with confidence and margin gates met. |
| `motion_awaiting_validation` | Complete dual-hand temporal window inspected by `TemporalFoundationRecognizer`, rejected fail-closed (`temporal_model_untrained`) until held-out human sequence evaluation passes. |
| `incomplete_sequence` | Rejected window caused by missing hand (`no_hand_detected`), short window (`insufficient_temporal_window`), hand dropout (`interrupted_hand_dropout`), insufficient motion (`insufficient_motion`), or missing second hand (`missing_second_hand_for_two_hand_sign`). |
| `experimental_model_output` | Output from an unvalidated or experimental ML artifact (`validated=False`). |
| `unrecognized` | Rejected low-confidence (`low_confidence`) or narrow-margin (`ambiguous_margin`) input, or unaccepted static fallback. |

*(When a human-validated temporal model with `validated=True` is promoted in `registry.json`, `classify_temporal_category()` returns `motion_verified`.)*

---

## 3. Pipeline Isolation & Honesty Guarantees

- `/api/v1/predict/sequence` strictly rejects non-temporal engine overrides (`landmark_temporal` only) and never falls back silently to static single-frame guessing when dynamic motion fails.
- Production `backend/models/registry.json` keeps `"landmark_temporal": null` unpromoted (`usable: false`, `trained: false`, `validated: false`) until real participant-disjoint consented human sequences are collected and verified.
- `pytest tests/test_temporal_foundation.py tests/test_temporal_training_pipeline.py -q`: **8 passed** (verified on synthetic multi-participant fixtures & unit boundary cases).

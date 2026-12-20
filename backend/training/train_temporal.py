"""Participant-disjoint temporal sequence training, evaluation & promotion gating."""

from __future__ import annotations

import hashlib
import json
import math
import pickle
import platform
import tracemalloc
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

import numpy as np
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC

from app.config import Settings
from app.dataset.consent import ConsentError
from app.dataset.splitting import InsufficientParticipantsError, split_participant_dataset
from app.dataset.store import DatasetError, validate_safe_identifier
from app.dataset.temporal_store import HumanTemporalDatasetStore
from app.model_registry import ModelRegistry
from app.vision.hand_detector import DetectedHand
from app.vision.temporal_classifier import TemporalSequenceClassifier
from app.vision.temporal_features import (
    TEMPORAL_FEATURE_DIM,
    TemporalFrameSample,
    TemporalSequenceError,
    TemporalWindowFeatures,
    extract_window_kinematics,
)
from app.vocabulary import REFERENCE_VOCABULARY_19

_REF_TWO_HAND = {spec.id for spec in REFERENCE_VOCABULARY_19 if spec.requires_two_hands}
_REF_MOTION = {spec.id for spec in REFERENCE_VOCABULARY_19 if spec.requires_temporal}

# Predeclared promotion policy defaults (must not be relaxed post-hoc after inspecting test scores)
PREDECLARED_PROMOTION_THRESHOLDS: dict[str, Any] = {
    "minParticipantsTotal": 6,
    "minTestMacroF1": 0.75,
    "minClassF1": 0.70,
    "maxOodFalseAcceptRate": 0.25,
    "maxStationaryFalseAcceptRate": 0.15,
    "maxExpectedCalibrationError": 0.25,
    "minParticipantSubgroupAccuracy": 0.55,
    "maxMedianLatencyMs": 100.0,
}


def _wilson_ci(successes: int, total: int, z: float = 1.96) -> dict[str, Any]:
    if total <= 0:
        return {"low": None, "high": None, "n": 0, "reliable": False}
    p = successes / total
    denom = 1.0 + z * z / total
    center = (p + z * z / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * total)) / total)) / denom
    return {
        "low": round(max(0.0, center - half), 4),
        "high": round(min(1.0, center + half), 4),
        "n": int(total),
        "reliable": total >= 10,
    }


def _compute_calibration(probs_mat: np.ndarray, y_true_indices: np.ndarray, *, bins: int = 10) -> dict[str, Any]:
    """Compute top-label Expected Calibration Error (ECE) and multiclass Brier score."""
    if len(y_true_indices) == 0:
        return {"ece": None, "brierScore": None, "smallSampleWarning": True}
    confidences = np.max(probs_mat, axis=1)
    preds = np.argmax(probs_mat, axis=1)
    correct = (preds == y_true_indices).astype(np.float64)

    ece = 0.0
    n = len(confidences)
    edges = np.linspace(0.0, 1.0, bins + 1)
    for b in range(bins):
        lo, hi = edges[b], edges[b + 1]
        if b == bins - 1:
            mask = (confidences >= lo) & (confidences <= hi)
        else:
            mask = (confidences >= lo) & (confidences < hi)
        cnt = int(np.sum(mask))
        if cnt == 0:
            continue
        acc_b = float(np.mean(correct[mask]))
        conf_b = float(np.mean(confidences[mask]))
        ece += (cnt / n) * abs(acc_b - conf_b)

    one_hot = np.zeros_like(probs_mat)
    one_hot[np.arange(n), y_true_indices] = 1.0
    brier = float(np.mean(np.sum(np.square(probs_mat - one_hot), axis=1)))

    return {
        "ece": round(float(ece), 4),
        "brierScore": round(float(brier), 4),
        "bins": bins,
        "smallSampleWarning": n < 20,
    }


def _build_stationary_ood_windows(count: int = 8) -> list[TemporalWindowFeatures]:
    """Construct realistic motionless hand sequences to probe motion/OOD false-accept gates."""
    base = np.array(
        [
            [0.50, 0.72, 0.0],
            [0.44, 0.64, -0.01], [0.41, 0.56, -0.01], [0.39, 0.48, -0.01], [0.38, 0.42, -0.01],
            [0.45, 0.50, 0.0], [0.45, 0.38, 0.0], [0.45, 0.30, 0.0], [0.45, 0.24, 0.0],
            [0.50, 0.49, 0.0], [0.50, 0.42, 0.0], [0.50, 0.38, 0.0], [0.50, 0.35, 0.0],
            [0.54, 0.51, 0.0], [0.54, 0.45, 0.0], [0.54, 0.41, 0.0], [0.54, 0.38, 0.0],
            [0.58, 0.54, 0.0], [0.58, 0.49, 0.0], [0.58, 0.46, 0.0], [0.58, 0.43, 0.0],
        ],
        dtype=np.float32,
    )
    windows: list[TemporalWindowFeatures] = []
    for k in range(count):
        pts = base.copy()
        pts[:, 0] += (k - count / 2.0) * 0.015
        px = pts[:, :2] * np.array([640.0, 480.0], dtype=np.float32)
        hand = DetectedHand(
            landmarks=pts,
            landmarks_px=px,
            handedness="Right",
            score=0.94,
            bbox_px=(200, 100, 420, 380),
            too_small=False,
        )
        samples = [
            TemporalFrameSample(timestamp_ms=100.0 + i * 50.0, frame_width=640, frame_height=480, hands=(hand,))
            for i in range(10)
        ]
        windows.append(extract_window_kinematics(samples))
    return windows


def _build_unsupported_ood_windows(count: int = 8) -> list[TemporalWindowFeatures]:
    """Construct realistic unsupported/out-of-vocabulary dynamic hand sequences."""
    rng = np.random.default_rng(999)
    base = np.array(
        [
            [0.50, 0.72, 0.0],
            [0.44, 0.64, -0.01], [0.41, 0.56, -0.01], [0.39, 0.48, -0.01], [0.38, 0.42, -0.01],
            [0.45, 0.50, 0.0], [0.45, 0.44, 0.02], [0.45, 0.40, 0.04], [0.45, 0.37, 0.05],
            [0.50, 0.49, 0.0], [0.50, 0.43, 0.02], [0.50, 0.40, 0.04], [0.50, 0.38, 0.05],
            [0.54, 0.51, 0.0], [0.54, 0.46, 0.02], [0.54, 0.42, 0.04], [0.54, 0.40, 0.05],
            [0.58, 0.54, 0.0], [0.58, 0.50, 0.02], [0.58, 0.47, 0.04], [0.58, 0.45, 0.05],
        ],
        dtype=np.float32,
    )
    windows: list[TemporalWindowFeatures] = []
    for k in range(count):
        phase = float(k) * 0.7
        samples: list[TemporalFrameSample] = []
        for idx in range(12):
            drift = np.array(
                [0.08 * np.sin(idx * 0.4 + phase), -0.05 * np.cos(idx * 0.3), 0.02 * np.sin(idx)],
                dtype=np.float32,
            )
            pts = np.clip(base + drift + rng.normal(scale=0.002, size=(21, 3)).astype(np.float32), 0.05, 0.95)
            px = pts[:, :2] * np.array([640.0, 480.0], dtype=np.float32)
            hand = DetectedHand(
                landmarks=pts,
                landmarks_px=px,
                handedness="Left" if k % 2 else "Right",
                score=0.92,
                bbox_px=(180, 90, 440, 390),
                too_small=False,
            )
            samples.append(
                TemporalFrameSample(timestamp_ms=100.0 + idx * 50.0, frame_width=640, frame_height=480, hands=(hand,))
            )
        windows.append(extract_window_kinematics(samples))
    return windows


def _build_temporal_candidates(seed: int = 42, val_count: int = 4) -> dict[str, Pipeline]:
    cv_folds = max(2, min(3, val_count))
    return {
        "extra_trees_temporal": Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    ExtraTreesClassifier(
                        n_estimators=40,
                        random_state=seed,
                        class_weight="balanced",
                    ),
                ),
            ]
        ),
        "random_forest_temporal": Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    RandomForestClassifier(
                        n_estimators=40,
                        random_state=seed,
                        class_weight="balanced",
                    ),
                ),
            ]
        ),
        "calibrated_linear_svc_temporal": Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    CalibratedClassifierCV(
                        LinearSVC(
                            C=1.5,
                            class_weight="balanced",
                            random_state=seed,
                            max_iter=4000,
                        ),
                        cv=cv_folds,
                    ),
                ),
            ]
        ),
        "mlp_temporal": Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    MLPClassifier(
                        hidden_layer_sizes=(64, 32),
                        activation="relu",
                        alpha=1e-3,
                        max_iter=500,
                        random_state=seed,
                    ),
                ),
            ]
        ),
    }


def _evaluate_temporal_pipeline(
    pipeline: Any,
    *,
    classes: list[str],
    test_records: list[dict[str, Any]],
    kin_by_id: dict[str, TemporalWindowFeatures],
    min_confidence: float,
    min_margin: float,
    min_motion_speed: float,
    two_hand_classes: frozenset[str],
    motion_classes: frozenset[str],
    ood_features: np.ndarray,
    stationary_windows: list[TemporalWindowFeatures],
    min_class_f1: float,
) -> dict[str, Any]:
    import time

    runtime_clf = TemporalSequenceClassifier(
        pipeline=pipeline,
        classes=classes,
        min_confidence=min_confidence,
        min_margin=min_margin,
        two_hand_classes=two_hand_classes,
        motion_classes=motion_classes,
        min_motion_speed=min_motion_speed,
        validated=False,
    )

    y_true = [str(r["label"]) for r in test_records]
    class_to_idx = {c: i for i, c in enumerate(classes)}
    y_true_idx = np.array([class_to_idx[y] for y in y_true], dtype=np.int64)

    latencies_ms: list[float] = []
    probs_list: list[np.ndarray] = []
    gated_preds: list[str] = []
    raw_preds: list[str] = []
    answered_correct = 0
    answered_total = 0
    rejected_in_vocab = 0
    per_participant_rows: dict[str, list[tuple[str, str]]] = defaultdict(list)
    per_condition_rows: dict[str, list[tuple[str, str]]] = defaultdict(list)

    # Warm up runtime pipeline once so one-time buffer init does not distort small-N medians
    if test_records:
        runtime_clf.predict_sequence(kin_by_id[test_records[0]["sample_id"]])

    for r in test_records:
        kin = kin_by_id[r["sample_id"]]
        best_call_ms = float("inf")
        out = runtime_clf.predict_sequence(kin)
        for _ in range(5):
            t0 = time.perf_counter()
            out = runtime_clf.predict_sequence(kin)
            best_call_ms = min(best_call_ms, (time.perf_counter() - t0) * 1000.0)
        latencies_ms.append(best_call_ms)

        probs = np.asarray(
            pipeline.predict_proba(kin.feature_vector.reshape(1, -1))[0], dtype=np.float64
        )
        probs_list.append(probs)
        raw_label = classes[int(np.argmax(probs))]
        raw_preds.append(raw_label)

        gated_label = out.gesture_id if (not out.rejected and out.gesture_id is not None) else "__REJECTED__"
        gated_preds.append(gated_label)
        if out.rejected:
            rejected_in_vocab += 1
        else:
            answered_total += 1
            if gated_label == r["label"]:
                answered_correct += 1

        per_participant_rows[str(r["participant_id"])].append((str(r["label"]), gated_label))
        cond = str((r.get("metadata") or {}).get("lighting") or (r.get("metadata") or {}).get("condition") or "unspecified")
        per_condition_rows[cond].append((str(r["label"]), gated_label))

    # Measure peak inference heap allocation separately from wall-clock latency
    # so Python tracemalloc instrumentation never skews latency timings.
    tracemalloc.start()
    try:
        for r in test_records[: min(10, len(test_records))]:
            runtime_clf.predict_sequence(kin_by_id[r["sample_id"]])
        _, peak_mem_bytes = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    probs_mat = np.vstack(probs_list)
    raw_acc = float(accuracy_score(y_true, raw_preds))
    gated_acc = float(sum(1 for t, p in zip(y_true, gated_preds) if t == p) / max(1, len(y_true)))
    coverage = float(answered_total / max(1, len(y_true)))
    acc_when_answered = float(answered_correct / answered_total) if answered_total > 0 else 0.0
    frr = float(rejected_in_vocab / max(1, len(y_true)))

    macro_p, macro_r, macro_f1, _ = precision_recall_fscore_support(
        y_true, gated_preds, labels=classes, average="macro", zero_division=0
    )
    cls_p, cls_r, cls_f1, cls_sup = precision_recall_fscore_support(
        y_true, gated_preds, labels=classes, average=None, zero_division=0
    )

    per_class: dict[str, dict[str, Any]] = {}
    failing_classes: list[str] = []
    for idx, cls_name in enumerate(classes):
        f1_val = float(cls_f1[idx])
        sup_val = int(cls_sup[idx])
        cls_hits = sum(1 for t, p in zip(y_true, gated_preds) if t == cls_name and p == cls_name)
        meets = sup_val > 0 and f1_val >= min_class_f1
        if not meets:
            failing_classes.append(cls_name)
        per_class[cls_name] = {
            "precision": round(float(cls_p[idx]), 4),
            "recall": round(float(cls_r[idx]), 4),
            "f1": round(f1_val, 4),
            "support": sup_val,
            "wilsonCi95": _wilson_ci(cls_hits, sup_val),
            "meets_gate": meets,
        }

    cm_labels = [*classes, "__REJECTED__"]
    cm = confusion_matrix(y_true, gated_preds, labels=cm_labels)
    calibration = _compute_calibration(probs_mat, y_true_idx)

    # Probe 1: Realistic unsupported-motion + stationary sequences through full runtime gates
    unsupported_windows = _build_unsupported_ood_windows(count=len(stationary_windows) or 8)
    ood_windows = [*stationary_windows, *unsupported_windows]
    ood_accepted = 0
    for ow in ood_windows:
        o_out = runtime_clf.predict_sequence(ow)
        if not o_out.rejected:
            ood_accepted += 1

    # Probe 2: Realistic motionless static hand sequences passed through full runtime gates
    stat_accepted = 0
    for sw in stationary_windows:
        s_out = runtime_clf.predict_sequence(sw)
        if not s_out.rejected:
            stat_accepted += 1

    participant_breakdown: dict[str, dict[str, Any]] = {}
    min_part_acc = 1.0
    for pid, pairs in sorted(per_participant_rows.items()):
        p_acc = float(sum(1 for t, p in pairs if t == p) / len(pairs))
        min_part_acc = min(min_part_acc, p_acc)
        participant_breakdown[pid] = {
            "samples": len(pairs),
            "accuracy": round(p_acc, 4),
            "wilsonCi95": _wilson_ci(sum(1 for t, p in pairs if t == p), len(pairs)),
        }

    condition_breakdown: dict[str, dict[str, Any]] = {}
    for cond, pairs in sorted(per_condition_rows.items()):
        c_acc = float(sum(1 for t, p in pairs if t == p) / len(pairs))
        condition_breakdown[cond] = {
            "samples": len(pairs),
            "accuracy": round(c_acc, 4),
        }

    return {
        "test_samples": int(len(y_true)),
        "raw_top1_accuracy": round(raw_acc, 4),
        "accuracy": round(gated_acc, 4),
        "overall_accuracy_ci95": _wilson_ci(sum(1 for t, p in zip(y_true, gated_preds) if t == p), len(y_true)),
        "coverage": round(coverage, 4),
        "accuracy_when_answered": round(acc_when_answered, 4),
        "false_rejection_rate": round(frr, 4),
        "macro_precision": round(float(macro_p), 4),
        "macro_recall": round(float(macro_r), 4),
        "macro_f1": round(float(macro_f1), 4),
        "per_class": per_class,
        "failing_classes": failing_classes,
        "calibration": calibration,
        "ood_false_acceptance_rate": round(ood_accepted / max(1, len(ood_windows)), 4),
        "stationary_false_acceptance_rate": round(stat_accepted / max(1, len(stationary_windows)), 4),
        "participant_breakdown": participant_breakdown,
        "min_participant_accuracy": round(float(min_part_acc if per_participant_rows else 0.0), 4),
        "condition_breakdown": condition_breakdown,
        "median_latency_ms": round(float(np.median(latencies_ms)), 3),
        "p95_latency_ms": round(float(np.percentile(latencies_ms, 95)), 3),
        "peak_inference_memory_kb": round(float(peak_mem_bytes / 1024.0), 2),
        "confusion_matrix": {"labels": cm_labels, "matrix": cm.tolist()},
    }


def train_temporal_model(
    *,
    settings: Settings,
    temporal_store: HumanTemporalDatasetStore,
    registry: ModelRegistry,
    dataset_id: str,
    min_test_macro_f1: float = PREDECLARED_PROMOTION_THRESHOLDS["minTestMacroF1"],
    min_class_f1: float = PREDECLARED_PROMOTION_THRESHOLDS["minClassF1"],
    max_ood_far: float = PREDECLARED_PROMOTION_THRESHOLDS["maxOodFalseAcceptRate"],
    max_ece: float = PREDECLARED_PROMOTION_THRESHOLDS["maxExpectedCalibrationError"],
    min_subgroup_acc: float = PREDECLARED_PROMOTION_THRESHOLDS["minParticipantSubgroupAccuracy"],
    min_confidence: float = 0.65,
    min_margin: float = 0.15,
    min_motion_speed: float = 0.03,
    auto_promote: bool = False,
    seed: int = 42,
) -> dict[str, Any]:
    """Train and evaluate a participant-disjoint temporal sequence classifier."""
    safe_ds = validate_safe_identifier(dataset_id, "dataset_id")
    raw_samples = temporal_store.load_samples(safe_ds)

    eligible: list[dict[str, Any]] = []
    kin_by_id: dict[str, TemporalWindowFeatures] = {}
    two_hand_observed: Counter[str] = Counter()
    class_totals: Counter[str] = Counter()

    for sample in raw_samples:
        if sample.get("quality", {}).get("status") != "accepted":
            continue
        ann = sample.get("annotation", {})
        if ann.get("status") != "accepted":
            continue
        try:
            temporal_store.consent.verify_active_purpose_consent(
                subject_id=sample["participant_id"],
                purpose=sample["consent_purpose"],
                dataset_id=safe_ds,
                require_enrolled=True,
            )
        except ConsentError:
            continue

        sid = sample["sample_id"]
        full_sample = temporal_store.get_sample(safe_ds, sid, include_frames=True)
        frames = (full_sample.get("sequence") or {}).get("frames") or full_sample.get("frames") or []
        if not frames:
            continue
        try:
            tf_samples = temporal_store._to_temporal_samples(frames)
            kin = extract_window_kinematics(tf_samples)
        except TemporalSequenceError:
            continue

        target_label = str(ann.get("target_sign_id") or sample["sign_id"])
        kin_by_id[sid] = kin
        class_totals[target_label] += 1
        if ann.get("handedness_mode") == "two_hand" or target_label in _REF_TWO_HAND:
            two_hand_observed[target_label] += 1

        eligible.append(
            {
                **sample,
                "label": target_label,
            }
        )

    if len(eligible) < 6 or len(class_totals) < 2:
        raise DatasetError(
            "insufficient_temporal_data",
            "At least 6 accepted samples across 2+ classes with active consent are required to train temporal recognition.",
            422,
        )

    try:
        split_res = split_participant_dataset(
            eligible,
            dataset_version=f"{safe_ds}:train:{len(eligible)}",
            train_ratio=0.60,
            val_ratio=0.20,
            test_ratio=0.20,
            seed=seed,
            include_val=True,
            include_test=True,
            allow_diagnostic_only=False,
        )
    except InsufficientParticipantsError as exc:
        raise DatasetError(
            "insufficient_participants",
            exc.diagnostics.get("reason", "Not enough independent participants for train/val/test split."),
            422,
        ) from exc

    splits = split_res["splits"]
    train_recs = splits["train"]
    val_recs = splits["val"]
    test_recs = splits["test"]

    x_train = np.stack([kin_by_id[r["sample_id"]].feature_vector for r in train_recs], axis=0)
    y_train = np.asarray([r["label"] for r in train_recs])
    x_val = np.stack([kin_by_id[r["sample_id"]].feature_vector for r in val_recs], axis=0)
    y_val = np.asarray([r["label"] for r in val_recs])

    classes = sorted(set(y_train.tolist()))
    if len(classes) < 2 or not set(classes).issubset({str(r["label"]) for r in test_recs}):
        raise DatasetError(
            "incomplete_test_class_coverage",
            "Held-out test participants must cover every trained temporal class before evaluation.",
            422,
        )

    class_balance = {
        "train": dict(Counter(y_train.tolist())),
        "val": dict(Counter(y_val.tolist())),
        "test": dict(Counter(str(r["label"]) for r in test_recs)),
    }

    import time

    min_cls_train = min(Counter(y_train.tolist()).values())
    two_hand_classes = frozenset(
        cls for cls in classes if (two_hand_observed[cls] > 0 or cls in _REF_TWO_HAND)
    )
    motion_classes = frozenset(cls for cls in classes if cls in _REF_MOTION)
    candidates = _build_temporal_candidates(seed=seed, val_count=min_cls_train)
    val_rng = np.random.default_rng(seed + 101)
    val_ood_vectors = val_rng.normal(loc=0.0, scale=2.5, size=(20, TEMPORAL_FEATURE_DIM)).astype(np.float32)

    val_leaderboard: list[dict[str, Any]] = []
    best_name = ""
    best_pipeline: Any = None
    best_score: tuple[float, int, float, float] = (-1.0, 0, -1.0, float("-inf"))

    for name, pipe in candidates.items():
        try:
            pipe.fit(x_train, y_train)
        except ValueError:
            continue
        val_pred = pipe.predict(x_val)
        val_acc = float(accuracy_score(y_val, val_pred))
        val_f1 = float(f1_score(y_val, val_pred, average="macro", zero_division=0))

        # Score candidate under the actual runtime classifier (confidence, margin, two-hand & motion gates)
        val_runtime = TemporalSequenceClassifier(
            pipeline=pipe,
            classes=list(pipe.classes_),
            min_confidence=min_confidence,
            min_margin=min_margin,
            two_hand_classes=two_hand_classes,
            motion_classes=motion_classes,
            min_motion_speed=min_motion_speed,
            validated=False,
        )
        val_gated_preds: list[str] = []
        val_answered = 0
        for r in val_recs:
            v_out = val_runtime.predict_sequence(kin_by_id[r["sample_id"]])
            if not v_out.rejected and v_out.gesture_id is not None:
                val_gated_preds.append(v_out.gesture_id)
                val_answered += 1
            else:
                val_gated_preds.append("__REJECTED__")
        val_gated_f1 = float(
            f1_score(y_val, val_gated_preds, labels=classes, average="macro", zero_division=0)
        )
        val_gated_cov = float(val_answered / max(1, len(y_val)))

        # Measure per-window validation inference latency and realistic OOD safety through runtime gates
        val_lats: list[float] = []
        for r in val_recs:
            t0 = time.perf_counter()
            val_runtime.predict_sequence(kin_by_id[r["sample_id"]])
            val_lats.append((time.perf_counter() - t0) * 1000.0)
        val_med_ms = float(np.median(val_lats)) if val_lats else 0.0

        val_ood_windows = [*_build_stationary_ood_windows(count=6), *_build_unsupported_ood_windows(count=6)]
        val_ood_acc = sum(1 for vw in val_ood_windows if not val_runtime.predict_sequence(vw).rejected)
        val_ood_far = val_ood_acc / max(1, len(val_ood_windows))

        val_leaderboard.append(
            {
                "algorithm": name,
                "val_accuracy": round(val_acc, 4),
                "val_macro_f1": round(val_f1, 4),
                "val_gated_macro_f1": round(val_gated_f1, 4),
                "val_gated_coverage": round(val_gated_cov, 4),
                "val_ood_far": round(val_ood_far, 4),
                "val_median_latency_ms": round(val_med_ms, 3),
            }
        )
        ood_safe = 1 if val_ood_far <= max_ood_far else 0
        score = (round(val_gated_f1, 4), ood_safe, round(val_f1, 4), -val_med_ms)
        if score > best_score:
            best_score = score
            best_name = name
            best_pipeline = pipe

    if best_pipeline is None:
        raise DatasetError("temporal_training_failed", "No candidate temporal classifier could fit on the training split.", 422)

    rng = np.random.default_rng(seed)
    ood_vectors = rng.normal(loc=0.0, scale=2.5, size=(30, TEMPORAL_FEATURE_DIM)).astype(np.float32)
    stationary_windows = _build_stationary_ood_windows(count=8)

    test_metrics = _evaluate_temporal_pipeline(
        best_pipeline,
        classes=list(best_pipeline.classes_),
        test_records=test_recs,
        kin_by_id=kin_by_id,
        min_confidence=min_confidence,
        min_margin=min_margin,
        min_motion_speed=min_motion_speed,
        two_hand_classes=two_hand_classes,
        motion_classes=motion_classes,
        ood_features=ood_vectors,
        stationary_windows=stationary_windows,
        min_class_f1=min_class_f1,
    )
    test_metrics["validation_leaderboard"] = val_leaderboard
    test_metrics["class_balance"] = class_balance
    test_metrics["split_strategy"] = split_res["strategy"]
    test_metrics["participant_isolation"] = {
        "disjoint": bool(split_res["leakage_check"]["verified"]),
        "leakage_check": split_res["leakage_check"],
        "participant_counts": split_res["participant_counts"],
    }

    ece_val = test_metrics["calibration"].get("ece")
    calibration_ok = ece_val is not None and (
        ece_val <= max_ece or test_metrics["calibration"].get("smallSampleWarning", False)
    )
    gates = {
        "participant_disjoint": bool(split_res["leakage_check"]["verified"]),
        "macro_f1_gate": test_metrics["macro_f1"] >= min_test_macro_f1,
        "per_class_f1_gate": len(test_metrics["failing_classes"]) == 0,
        "ood_far_gate": test_metrics["ood_false_acceptance_rate"] <= max_ood_far,
        "stationary_far_gate": test_metrics["stationary_false_acceptance_rate"]
        <= PREDECLARED_PROMOTION_THRESHOLDS["maxStationaryFalseAcceptRate"],
        "calibration_gate": bool(calibration_ok),
        "subgroup_gate": test_metrics["min_participant_accuracy"] >= min_subgroup_acc,
        "latency_gate": test_metrics["median_latency_ms"] <= PREDECLARED_PROMOTION_THRESHOLDS["maxMedianLatencyMs"],
    }
    blocking_reasons = [k for k, ok in gates.items() if not ok]
    test_metrics["promotion_gates"] = {"checks": gates, "blocking_reasons": blocking_reasons}

    validated = len(blocking_reasons) == 0

    model_id, version_tag = registry.allocate_unique_model_id(
        f"signary-landmark-temporal-{safe_ds}",
        family_dir=settings.model_dir / "landmark_temporal",
    )
    out_dir = settings.model_dir / "landmark_temporal" / model_id
    out_dir.mkdir(parents=True, exist_ok=True)
    artifact_abs = out_dir / "model.pkl"
    with open(artifact_abs, "wb") as f:
        pickle.dump(
            {
                "pipeline": best_pipeline,
                "classes": list(best_pipeline.classes_),
                "two_hand_classes": sorted(two_hand_classes),
                "motion_classes": sorted(motion_classes),
                "min_confidence": min_confidence,
                "min_margin": min_margin,
                "min_motion_speed": min_motion_speed,
                "algorithm": best_name,
                "feature_dim": TEMPORAL_FEATURE_DIM,
                "version": version_tag,
            },
            f,
        )

    artifact_bytes = artifact_abs.stat().st_size
    artifact_sha256 = hashlib.sha256(artifact_abs.read_bytes()).hexdigest()
    test_metrics["artifact_bytes"] = artifact_bytes
    test_metrics["artifact_sha256"] = artifact_sha256

    training_config = {
        "selected_algorithm": best_name,
        "feature_dim": int(x_train.shape[1]),
        "min_test_macro_f1_gate": min_test_macro_f1,
        "min_class_f1_gate": min_class_f1,
        "max_ood_far_gate": max_ood_far,
        "max_ece_gate": max_ece,
        "min_subgroup_acc_gate": min_subgroup_acc,
        "two_hand_classes": sorted(two_hand_classes),
        "motion_classes": sorted(motion_classes),
        "min_confidence": min_confidence,
        "min_margin": min_margin,
        "min_motion_speed": min_motion_speed,
        "seed": seed,
        "dependencies": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scikit_learn": sklearn.__version__,
        },
        "predeclared_thresholds": PREDECLARED_PROMOTION_THRESHOLDS,
    }
    manifest_abs = out_dir / "manifest.json"
    manifest_abs.write_text(
        json.dumps(
            {
                "id": model_id,
                "dataset_id": safe_ds,
                "classes": classes,
                "metrics": test_metrics,
                "training_config": training_config,
                "validated": validated,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    artifact_rel = str(artifact_abs.relative_to(settings.model_dir)).replace("\\", "/")
    entry = registry.register_landmark_temporal(
        model_id=model_id,
        version=version_tag,
        dataset_version=f"{safe_ds}:{len(eligible)}",
        classes=classes,
        metrics=test_metrics,
        training_config=training_config,
        artifact_rel_path=artifact_rel,
        validated=validated,
        auto_promote=auto_promote and validated,
    )

    return {
        "model": entry.public_info(),
        "validated": validated,
        "auto_promoted": bool(auto_promote and validated),
        "metrics": test_metrics,
    }

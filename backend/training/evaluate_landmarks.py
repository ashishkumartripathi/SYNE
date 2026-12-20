"""Repeatable evaluation workflow for Signary landmark recognition engines.

Strictly separates real consented human recordings (evaluated end-to-end from saved
images through HandDetector -> normalization -> classifier) from synthetic sanity
benchmarks so synthetic accuracy can never be reported as real-world performance.

Usage (from ``backend`` directory):
    python -m training.evaluate_landmarks --dataset-dir data/raw/eval_human_v1 --out ../docs/eval_human_report.json
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EVALUATION_TIERS = frozenset(
    {
        "synthetic_diagnostic",
        "development_set",
        "validation_set",
        "held_out_human_evaluation",
        "real_human_recorded",
        "external_evaluation",
    }
)


def _wilson_ci(successes: int, total: int, z: float = 1.96) -> dict[str, Any] | None:
    """Return 95% Wilson score confidence interval only when sample size >= 10."""
    if total < 10:
        return None
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return {
        "low": round(max(0.0, center - half), 4),
        "high": round(min(1.0, center + half), 4),
        "n": total,
        "confidenceLevel": 0.95,
    }

import numpy as np
from PIL import Image

from app.config import load_settings
from app.vision.hand_detector import HandDetector
from app.vision.imageops import ImageDecodeError
from app.vision.landmark_classifier import LandmarkCoreClassifier, LandmarkMLClassifier
from app.vision.landmark_features import LandmarkValidationError, extract_landmark_features
from app.vocabulary import CORE_LANDMARK_VOCABULARY

NEGATIVE_LABELS = frozenset({"__unknown__", "__no_hand__", "unknown", "no_hand", "negative"})


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(float(ordered[0]), 3)
    idx = (len(ordered) - 1) * p
    lo = int(idx)
    hi = min(len(ordered) - 1, lo + 1)
    frac = idx - lo
    return round(float(ordered[lo] * (1.0 - frac) + ordered[hi] * frac), 3)


def compute_landmark_metrics(
    records: list[dict[str, Any]],
    *,
    classes: list[str] | None = None,
    evaluation_type: str = "real_human_recorded",
    stability_required_frames: int = 3,
) -> dict[str, Any]:
    """Compute precision, recall, confusion matrix, rejection/false-accept rates,
    consecutive-frame stability, and p50/p95 latency from evaluation records.

    Each record requires: ``truth``, ``pred`` (or ``None`` if rejected/no_hand),
    ``status`` (``recognized | uncertain | unknown | no_hand``), ``detect_ms``,
    ``classify_ms``, ``total_ms``, and optional ``subject_id``, ``session_id``,
    ``handedness``, ``lighting``, ``background``, ``distance_tag``.
    """
    vocab = list(classes) if classes is not None else [g.id for g in CORE_LANDMARK_VOCABULARY]
    in_vocab = [r for r in records if r["truth"] not in NEGATIVE_LABELS]
    oov_records = [r for r in records if r["truth"] in NEGATIVE_LABELS]

    total = len(in_vocab)
    answered = [r for r in in_vocab if r["status"] == "recognized" and r["pred"] is not None]
    rejected = [r for r in in_vocab if r["status"] != "recognized" or r["pred"] is None]
    correct = sum(1 for r in answered if r["pred"] == r["truth"])
    wrong_accepted = sum(1 for r in answered if r["pred"] != r["truth"])

    per_class: dict[str, dict[str, Any]] = {}
    precisions: list[float] = []
    recalls: list[float] = []
    f1s: list[float] = []

    for label in vocab:
        tp = sum(1 for r in answered if r["pred"] == label and r["truth"] == label)
        fp = sum(1 for r in answered if r["pred"] == label and r["truth"] != label)
        fn = sum(1 for r in in_vocab if r["truth"] == label and r["pred"] != label)
        support = sum(1 for r in in_vocab if r["truth"] == label)
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
        if support > 0:
            precisions.append(precision)
            recalls.append(recall)
            f1s.append(f1)
        per_class[label] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "support": support,
            "answered": sum(1 for r in answered if r["truth"] == label),
            "rejected": sum(1 for r in rejected if r["truth"] == label),
        }

    matrix_cols = vocab + ["__rejected__"]
    label_to_col = {lbl: idx for idx, lbl in enumerate(matrix_cols)}
    matrix = [[0 for _ in matrix_cols] for _ in vocab]
    row_index = {lbl: idx for idx, lbl in enumerate(vocab)}
    for r in in_vocab:
        ti = row_index.get(r["truth"])
        if ti is None:
            continue
        col_key = r["pred"] if (r["status"] == "recognized" and r["pred"] in label_to_col) else "__rejected__"
        ci = label_to_col[col_key]
        matrix[ti][ci] += 1

    # Consecutive-frame stability computed inside ordered (subject_id, session_id, truth) streams
    streams: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        key = (
            str(r.get("subject_id") or "unknown_subject"),
            str(r.get("session_id") or "default_session"),
            str(r["truth"]),
        )
        streams[key].append(r)

    pair_total = 0
    pair_same = 0
    stabilized_flips = 0
    stabilized_windows = 0

    for _key, seq in streams.items():
        if len(seq) < 2:
            continue
        for a, b in zip(seq, seq[1:]):
            pair_total += 1
            if (a["status"], a["pred"]) == (b["status"], b["pred"]):
                pair_same += 1

        # Simulate stability window over sequence
        streak_label: str | None = None
        streak_count = 0
        misses = 0
        commits: list[str] = []
        for item in seq:
            if item["status"] == "recognized" and item["pred"] is not None:
                misses = 0
                if item["pred"] == streak_label:
                    streak_count += 1
                else:
                    streak_label = item["pred"]
                    streak_count = 1
                if streak_count == stability_required_frames:
                    commits.append(streak_label)
            elif item["status"] == "no_hand":
                streak_label = None
                streak_count = 0
                misses = 0
            else:
                if streak_label is not None and misses < 1:
                    misses += 1
                else:
                    streak_label = None
                    streak_count = 0
                    misses = 0
        if len(seq) >= stability_required_frames:
            stabilized_windows += 1
            if len(set(commits)) > 1:
                stabilized_flips += 1

    detect_lat = [float(r["detect_ms"]) for r in records]
    classify_lat = [float(r["classify_ms"]) for r in records]
    total_lat = [float(r["total_ms"]) for r in records]

    # Breakdowns across handedness & conditions when metadata tags exist
    def _slice_accuracy(field: str) -> dict[str, dict[str, Any]]:
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in in_vocab:
            val = r.get(field)
            if val:
                grouped[str(val)].append(r)
        out: dict[str, dict[str, Any]] = {}
        for k, items in sorted(grouped.items()):
            ans = [x for x in items if x["status"] == "recognized" and x["pred"] is not None]
            corr = sum(1 for x in ans if x["pred"] == x["truth"])
            out[k] = {
                "samples": len(items),
                "accuracy": round(corr / len(items), 4),
                "rejectionRate": round((len(items) - len(ans)) / len(items), 4),
            }
        return out

    oov_false_accepts = sum(
        1 for r in oov_records if r["status"] == "recognized" and r["pred"] is not None
    )
    confidences = [
        float(r["confidence"])
        for r in records
        if r.get("confidence") is not None and np.isfinite(float(r["confidence"]))
    ]
    if confidences:
        confidence_distribution = {
            "count": len(confidences),
            "min": round(float(min(confidences)), 4),
            "p25": _percentile(confidences, 0.25),
            "median": _percentile(confidences, 0.50),
            "p75": _percentile(confidences, 0.75),
            "max": round(float(max(confidences)), 4),
            "mean": round(float(statistics.mean(confidences)), 4),
        }
    else:
        confidence_distribution = {
            "count": 0,
            "min": None,
            "p25": None,
            "median": None,
            "p75": None,
            "max": None,
            "mean": None,
        }

    far = round(oov_false_accepts / len(oov_records), 4) if oov_records else None
    frr = round(len(rejected) / total, 4) if total else 0.0

    status_counts = Counter(str(r.get("status") or "unknown") for r in records if r["status"] != "recognized")
    reason_counts = Counter(
        str(r.get("rejection_reason") or r.get("status") or "rejected")
        for r in records
        if r["status"] != "recognized" or r.get("pred") is None
    )
    rejection_distribution = {
        "totalRejectedOrNonAccepted": sum(status_counts.values()),
        "byStatus": dict(sorted(status_counts.items())),
        "byReason": dict(sorted(reason_counts.items())),
    }

    per_participant: dict[str, dict[str, Any]] = {}
    grouped_p: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in in_vocab:
        pid = r.get("subject_id")
        if pid:
            grouped_p[str(pid)].append(r)
    for pid, items in sorted(grouped_p.items()):
        ans = [x for x in items if x["status"] == "recognized" and x["pred"] is not None]
        corr = sum(1 for x in ans if x["pred"] == x["truth"])
        per_participant[pid] = {
            "samples": len(items),
            "answered": len(ans),
            "correct": corr,
            "accuracy": round(corr / len(items), 4),
            "accuracyWhenAnswered": round(corr / len(ans), 4) if ans else 0.0,
            "rejectionRate": round((len(items) - len(ans)) / len(items), 4),
        }

    participant_count = len({r.get("subject_id") for r in records if r.get("subject_id")})
    eval_tier = evaluation_type if evaluation_type in EVALUATION_TIERS else "unspecified_tier"

    return {
        "evaluationType": evaluation_type,
        "evaluationTier": eval_tier,
        "smallSampleWarning": total < 30 or participant_count < 5,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "sampleCount": len(records),
        "inVocabCount": total,
        "oovNegativeCount": len(oov_records),
        "participants": participant_count,
        "sessions": len({(r.get("subject_id"), r.get("session_id")) for r in records}),
        "metrics": {
            "overallAccuracy": round(correct / total, 4) if total else 0.0,
            "accuracyWhenAnswered": round(correct / len(answered), 4) if answered else 0.0,
            "coverage": round(len(answered) / total, 4) if total else 0.0,
            "unknownRejectionRate": frr,
            "falseRejectionRate": frr,
            "inVocabFalseRecognitionRate": round(wrong_accepted / total, 4) if total else 0.0,
            "oovFalseRecognitionRate": far,
            "falseAcceptanceRate": far,
            "macroPrecision": round(statistics.mean(precisions), 4) if precisions else 0.0,
            "macroRecall": round(statistics.mean(recalls), 4) if recalls else 0.0,
            "macroF1": round(statistics.mean(f1s), 4) if f1s else 0.0,
        },
        "confidenceIntervals": {
            "overallAccuracy": _wilson_ci(correct, total),
            "coverage": _wilson_ci(len(answered), total),
            "falseRejectionRate": _wilson_ci(len(rejected), total),
            "falseAcceptanceRate": _wilson_ci(oov_false_accepts, len(oov_records)) if oov_records else None,
            "note": (
                "Wilson 95% confidence intervals omitted when n < 10 to avoid overinterpreting small sample sizes."
            ),
        },
        "rejectionDistribution": rejection_distribution,
        "perParticipant": per_participant,
        "confidenceDistribution": confidence_distribution,
        "stability": {
            "sequenceCount": len(streams),
            "consecutivePairCount": pair_total,
            "rawConsecutiveAgreement": round(pair_same / pair_total, 4) if pair_total else None,
            "stabilizedWindowCount": stabilized_windows,
            "stabilizedLabelFlipRate": (
                round(stabilized_flips / stabilized_windows, 4) if stabilized_windows else None
            ),
        },
        "latencyMs": {
            "detectP50": _percentile(detect_lat, 0.50),
            "detectP95": _percentile(detect_lat, 0.95),
            "classifyP50": _percentile(classify_lat, 0.50),
            "classifyP95": _percentile(classify_lat, 0.95),
            "totalP50": _percentile(total_lat, 0.50),
            "totalP95": _percentile(total_lat, 0.95),
        },
        "breakdowns": {
            "handedness": _slice_accuracy("handedness"),
            "lighting": _slice_accuracy("lighting"),
            "background": _slice_accuracy("background"),
            "distanceTag": _slice_accuracy("distance_tag"),
        },
        "perClass": per_class,
        "confusionMatrix": {
            "rowsTruth": vocab,
            "colsPred": matrix_cols,
            "counts": matrix,
        },
    }


def evaluate_consented_dataset(
    dataset_dir: Path,
    *,
    engine_name: str = "landmark_core",
    ml_artifact_path: Path | None = None,
    detector: HandDetector | None = None,
    require_consent: bool = True,
) -> dict[str, Any]:
    """Run end-to-end detection + classification over a consented DatasetStore manifest."""
    manifest_path = Path(dataset_dir) / "manifest.jsonl"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Evaluation manifest not found: {manifest_path}")

    raw_records: list[dict[str, Any]] = []
    unconsented_skipped = 0
    with open(manifest_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if require_consent and not bool(rec.get("consent_granted")):
                unconsented_skipped += 1
                continue
            raw_records.append(rec)

    if not raw_records:
        raise ValueError(
            "No consented samples found in manifest; recording requires explicit consent_granted=true."
        )

    owns_detector = detector is None
    if detector is None:
        settings = load_settings()
        detector = HandDetector(
            model_path=settings.hand_model_path,
            detection_confidence=settings.hand_detection_confidence,
            tracking_confidence=settings.hand_tracking_confidence,
            max_hands=settings.max_hands,
        )

    if engine_name == "landmark_ml":
        if ml_artifact_path is None:
            raise ValueError("ml_artifact_path is required when engine_name='landmark_ml'.")
        classifier: Any = LandmarkMLClassifier(artifact_path=ml_artifact_path)
    else:
        classifier = LandmarkCoreClassifier()

    eval_records: list[dict[str, Any]] = []
    try:
        for rec in raw_records:
            img_path = Path(dataset_dir) / str(rec["image_path"])
            if not img_path.exists():
                raise FileNotFoundError(f"Missing evaluation image: {img_path}")
            with Image.open(img_path) as im:
                rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
            h, w = rgb.shape[:2]
            aspect_ratio = w / max(1, h)

            t0 = time.perf_counter()
            obs = detector.detect(rgb)
            detect_ms = (time.perf_counter() - t0) * 1000.0

            if not obs.present or obs.landmarks is None:
                total_ms = (time.perf_counter() - t0) * 1000.0
                status = "no_hand"
                pred = None
                confidence = 0.0
                classify_ms = 0.0
            else:
                t1 = time.perf_counter()
                confidence = 0.0
                try:
                    feats = extract_landmark_features(
                        obs.landmarks,
                        handedness=obs.handedness or rec.get("handedness") or "Right",
                        aspect_ratio=aspect_ratio,
                    )
                    cls_out = classifier.predict(feats)
                    confidence = round(float(cls_out.confidence), 4)
                    if obs.too_small:
                        status, pred = "unknown", None
                    elif cls_out.rejected or not cls_out.gesture_id:
                        status = (
                            "unknown"
                            if cls_out.rejection_reason == "unsupported_or_low_confidence"
                            and cls_out.confidence < 0.35
                            else "uncertain"
                        )
                        pred = None
                    else:
                        status, pred = "recognized", cls_out.gesture_id
                except (LandmarkValidationError, ImageDecodeError):
                    status, pred = "unknown", None
                classify_ms = (time.perf_counter() - t1) * 1000.0
                total_ms = (time.perf_counter() - t0) * 1000.0

            eval_records.append(
                {
                    "sample_id": rec.get("sample_id"),
                    "truth": rec["label"],
                    "pred": pred,
                    "status": status,
                    "confidence": confidence,
                    "detect_ms": detect_ms,
                    "classify_ms": classify_ms,
                    "total_ms": total_ms,
                    "subject_id": rec.get("subject_id"),
                    "session_id": rec.get("session_id"),
                    "handedness": obs.handedness or rec.get("handedness"),
                    "lighting": rec.get("lighting"),
                    "background": rec.get("background"),
                    "distance_tag": rec.get("distance_tag"),
                }
            )
    finally:
        if owns_detector:
            detector.close()

    report = compute_landmark_metrics(
        eval_records,
        evaluation_type="real_human_recorded",
    )
    report["engine"] = engine_name
    report["datasetDir"] = str(dataset_dir)
    report["unconsentedSkipped"] = unconsented_skipped
    return report


def check_participant_leakage(
    train_records: list[dict[str, Any]],
    eval_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Verify strict participant-disjoint isolation between train and evaluation sets."""
    train_ids = {
        str(r.get("subject_id")).strip().lower()
        for r in train_records
        if str(r.get("subject_id") or "").strip()
        and str(r.get("subject_id")).strip().lower() != "unknown_subject"
    }
    eval_ids = {
        str(r.get("subject_id")).strip().lower()
        for r in eval_records
        if str(r.get("subject_id") or "").strip()
        and str(r.get("subject_id")).strip().lower() != "unknown_subject"
    }
    shared = sorted(train_ids & eval_ids)
    return {
        "leakageFree": len(shared) == 0,
        "sharedParticipantIds": shared,
        "trainParticipants": len(train_ids),
        "evalParticipants": len(eval_ids),
    }


def build_pending_human_evaluation_status(dataset_dir: Path | str | None = None) -> dict[str, Any]:
    """Return an explicit status report when consented human evaluation recordings do not yet exist."""
    checked_path = Path(dataset_dir) if dataset_dir is not None else None
    manifest_exists = bool(checked_path and (checked_path / "manifest.jsonl").exists())
    return {
        "evaluationType": "real_human_recorded",
        "status": "ready_to_evaluate" if manifest_exists else "pending_consented_human_dataset",
        "humanCorpusAvailable": manifest_exists,
        "manifestPath": str(checked_path / "manifest.jsonl") if checked_path else None,
        "reportedHumanMetrics": None,
        "note": (
            "Consented human manifest present; run evaluate_consented_dataset to measure held-out performance."
            if manifest_exists
            else "Real human evaluation is pending consented multi-participant capture; synthetic fixtures are strictly separated."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Signary landmark engine on consented recordings.")
    parser.add_argument("--dataset-dir", type=Path, required=True, help="Path containing manifest.jsonl and images.")
    parser.add_argument("--engine", choices=["landmark_core", "landmark_ml"], default="landmark_core")
    parser.add_argument("--ml-artifact", type=Path, default=None, help="Required if --engine landmark_ml.")
    parser.add_argument("--out", type=Path, required=True, help="Output JSON report path.")
    args = parser.parse_args()

    report = evaluate_consented_dataset(
        args.dataset_dir,
        engine_name=args.engine,
        ml_artifact_path=args.ml_artifact,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"written": str(args.out), "metrics": report["metrics"], "latencyMs": report["latencyMs"]}, indent=2))


if __name__ == "__main__":
    main()

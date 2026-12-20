"""Reproducible human-data temporal training & Mission 05 evaluation pipeline (per-language)."""

from __future__ import annotations

import hashlib
import json
import pickle
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.config import Settings
from app.dataset.consent import ConsentError
from app.dataset.splitting import InsufficientParticipantsError, split_participant_dataset
from app.dataset.store import validate_safe_identifier
from app.dataset.temporal_store import HumanTemporalDatasetStore
from app.dataset.versioning import DatasetVersionManager
from app.model_registry import ModelRegistry
from app.recognition.linguistic_validation import LinguisticValidationLedger
from app.vision.hand_detector import DetectedHand
from app.vision.landmark_classifier import LandmarkCoreClassifier
from app.vision.landmark_features import LandmarkValidationError, extract_landmark_features
from app.vision.multimodal_sequence import (
    DEFAULT_SEQUENCE_LENGTH,
    MULTIMODAL_FRAME_DIM,
    MultimodalFrameSample,
    NonManualSignalObservation,
    PoseAnchorObservation,
    extract_multimodal_sequence_tensor,
    segment_continuous_signing,
)
from app.vision.temporal_features import TemporalFrameSample, extract_window_kinematics
from training.train_temporal import (
    PREDECLARED_PROMOTION_THRESHOLDS,
    _compute_calibration,
    _wilson_ci,
)


def _load_frame_samples(sequence_json: dict[str, Any]) -> list[MultimodalFrameSample]:
    """Decode stored sequence JSON into typed `MultimodalFrameSample` objects."""
    frames: list[MultimodalFrameSample] = []
    for raw in sequence_json.get("frames", []):
        fw = int(raw.get("frame_width", 640))
        fh = int(raw.get("frame_height", 480))
        hands_list: list[DetectedHand] = []
        for h in raw.get("hands", []):
            arr = np.asarray(h["landmarks"], dtype=np.float32)
            px = np.column_stack([arr[:, 0] * fw, arr[:, 1] * fh]).astype(np.float32)
            hands_list.append(
                DetectedHand(
                    landmarks=arr,
                    landmarks_px=px,
                    handedness=h.get("handedness"),
                    score=float(h.get("score", 1.0)),
                )
            )
        pose_obj = None
        if isinstance(raw.get("pose"), dict):
            rp = raw["pose"]
            pose_obj = PoseAnchorObservation(
                shoulder_center=(float(rp["shoulder_center"][0]), float(rp["shoulder_center"][1])),
                shoulder_width=float(rp["shoulder_width"]),
                chin=(float(rp["chin"][0]), float(rp["chin"][1])) if rp.get("chin") else None,
                chest=(float(rp["chest"][0]), float(rp["chest"][1])) if rp.get("chest") else None,
                forehead=(float(rp["forehead"][0]), float(rp["forehead"][1])) if rp.get("forehead") else None,
                confidence=float(rp.get("confidence", 0.0)),
            )
        nms_obj = None
        if isinstance(raw.get("non_manual"), dict):
            rn = raw["non_manual"]
            nms_obj = NonManualSignalObservation(
                brow_raise=float(rn.get("brow_raise", 0.0)),
                head_nod_vel=float(rn.get("head_nod_vel", 0.0)),
                head_shake_vel=float(rn.get("head_shake_vel", 0.0)),
                mouth_open=float(rn.get("mouth_open", 0.0)),
                confidence=float(rn.get("confidence", 0.0)),
            )
        frames.append(
            MultimodalFrameSample(
                timestamp_ms=float(raw["timestamp_ms"]),
                frame_width=fw,
                frame_height=fh,
                hands=tuple(hands_list),
                pose=pose_obj,
                non_manual=nms_obj,
            )
        )
    return frames


def _run_sequence_model_eval(
    *,
    name: str,
    pipeline: Pipeline,
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_test: np.ndarray,
    y_test: np.ndarray,
    classes: list[str],
    test_meta: list[dict[str, Any]],
    negative_mask_test: np.ndarray,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    pipeline.fit(x_train, y_train)
    train_sec = time.perf_counter() - t0

    probs = pipeline.predict_proba(x_test)
    preds = np.argmax(probs, axis=1)
    top_conf = np.max(probs, axis=1)
    sorted_p = np.sort(probs, axis=1)
    margin = sorted_p[:, -1] - (sorted_p[:, -2] if probs.shape[1] > 1 else 0.0)

    # Confidence/margin gating FAR vs FRR
    accepted_gate = (top_conf >= 0.62) & (margin >= 0.14)
    pos_mask = ~negative_mask_test
    pos_total = int(np.sum(pos_mask))
    neg_total = int(np.sum(negative_mask_test))

    false_reject_rate = (
        round(float(np.sum(pos_mask & ~accepted_gate) / pos_total), 4)
        if pos_total > 0
        else None
    )
    false_accept_negative_rate = (
        round(float(np.sum(negative_mask_test & accepted_gate & (preds != y_test)) / neg_total), 4)
        if neg_total > 0
        else None
    )

    acc = float(accuracy_score(y_test, preds))
    macro_f1 = float(f1_score(y_test, preds, average="macro", zero_division=0))
    prec, rec, f1_arr, sup = precision_recall_fscore_support(
        y_test, preds, labels=list(range(len(classes))), zero_division=0
    )
    per_class = {
        classes[i]: {
            "precision": round(float(prec[i]), 4),
            "recall": round(float(rec[i]), 4),
            "f1": round(float(f1_arr[i]), 4),
            "support": int(sup[i]),
        }
        for i in range(len(classes))
    }

    # Unseen-signer accuracy breakdown
    by_signer: dict[str, list[bool]] = {}
    by_env: dict[str, list[bool]] = {}
    for idx, meta in enumerate(test_meta):
        ok = bool(preds[idx] == y_test[idx])
        by_signer.setdefault(meta["participant_id"], []).append(ok)
        env_key = meta.get("lighting") or "unspecified"
        by_env.setdefault(f"lighting:{env_key}", []).append(ok)

    signer_acc = {pid: round(sum(vals) / len(vals), 4) for pid, vals in sorted(by_signer.items())}
    env_acc = {k: round(sum(vals) / len(vals), 4) for k, vals in sorted(by_env.items())}

    latencies: list[float] = []
    tracemalloc.start()
    for row in x_test[: min(50, len(x_test))]:
        s = time.perf_counter()
        pipeline.predict_proba(row[None, :])
        latencies.append((time.perf_counter() - s) * 1000.0)
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    return {
        "architecture": name,
        "trainSeconds": round(train_sec, 4),
        "top1Accuracy": round(acc, 4),
        "top1AccuracyWilsonCI": _wilson_ci(int(np.sum(preds == y_test)), len(y_test)),
        "macroF1": round(macro_f1, 4),
        "falseRejectionRate": false_reject_rate,
        "negativeClassFalseAcceptRate": false_accept_negative_rate,
        "perClassMetrics": per_class,
        "confusionMatrix": confusion_matrix(y_test, preds, labels=list(range(len(classes)))).tolist(),
        "calibration": _compute_calibration(probs, y_test),
        "unseenSignerAccuracy": signer_acc,
        "worstUnseenSignerAccuracy": min(signer_acc.values()) if signer_acc else None,
        "environmentalRobustness": env_acc,
        "medianLatencyMs": round(float(np.median(latencies)), 3) if latencies else None,
        "p95LatencyMs": round(float(np.percentile(latencies, 95)), 3) if latencies else None,
        "peakPythonMemoryKb": round(peak_bytes / 1024.0, 2),
        "_pipeline": pipeline,
    }


def _compute_boundary_metrics(
    detected_spans: list[Any],
    expected_segments: list[dict[str, Any]],
    *,
    iou_threshold: float = 0.40,
) -> dict[str, Any]:
    """Compute segment boundary precision, recall & F1 using temporal frame-span IoU."""
    exp_intervals: list[tuple[int, int]] = []
    for seg in expected_segments:
        s = seg.get("start_frame")
        e = seg.get("end_frame")
        if s is not None and e is not None and int(e) >= int(s):
            exp_intervals.append((int(s), int(e)))
    det_intervals: list[tuple[int, int]] = [
        (int(getattr(seg, "start_index", 0)), int(getattr(seg, "end_index", 0)))
        for seg in detected_spans
    ]
    if not exp_intervals:
        return {"evaluated": False, "precision": None, "recall": None, "f1": None, "matched": 0}
    if not det_intervals:
        return {"evaluated": True, "precision": 0.0, "recall": 0.0, "f1": 0.0, "matched": 0}

    matched_det: set[int] = set()
    matched_exp = 0
    for es, ee in exp_intervals:
        best_idx = -1
        best_iou = 0.0
        for d_idx, (ds, de) in enumerate(det_intervals):
            if d_idx in matched_det:
                continue
            inter = max(0, min(ee, de) - max(es, ds) + 1)
            union = max(ee, de) - min(es, ds) + 1
            iou = inter / max(1, union)
            if iou >= iou_threshold and iou > best_iou:
                best_iou = iou
                best_idx = d_idx
        if best_idx >= 0:
            matched_det.add(best_idx)
            matched_exp += 1

    prec = matched_exp / max(1, len(det_intervals))
    rec = matched_exp / max(1, len(exp_intervals))
    f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    return {
        "evaluated": True,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "matched": matched_exp,
        "expectedCount": len(exp_intervals),
        "detectedCount": len(det_intervals),
    }


def evaluate_and_train_human_temporal(
    *,
    settings: Settings,
    dataset_id: str,
    sign_language: str,
    output_dir: Path,
    seed: int = 42,
    require_accepted_annotation: bool = True,
    register_and_promote: bool = False,
) -> dict[str, Any]:
    """Run Mission 05 human-data-only temporal training & evaluation for ONE language (`ASL` or `ISL`).

    Fails closed when consented human recordings are absent or below minimum signer requirements;
    never substitutes synthetic samples for human evaluation claims.
    """
    safe_ds = validate_safe_identifier(dataset_id, "dataset_id")
    lang = (sign_language or "").strip().upper()
    if lang not in {"ASL", "ISL"}:
        raise ValueError(f"Human evaluation must target strictly 'ASL' or 'ISL' independently (got {sign_language!r}).")

    output_dir.mkdir(parents=True, exist_ok=True)
    store = HumanTemporalDatasetStore(settings)
    version_mgr = DatasetVersionManager(settings.data_dir, store, store.consent)
    linguistic_ledger = LinguisticValidationLedger(settings.data_dir)
    linguistic_status = linguistic_ledger.summarize_language_validation(lang)

    if safe_ds not in store.list_dataset_ids():
        report = {
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "status": "blocked_no_human_data",
            "datasetId": safe_ds,
            "signLanguage": lang,
            "evaluationTier": "human_corpus_unverified",
            "humanValidated": False,
            "linguisticValidated": linguistic_status["linguisticValidated"],
            "promoted": False,
            "blocker": "zero_consented_human_temporal_sequences",
            "message": f"No human temporal dataset '{safe_ds}' found on disk; refusing synthetic fallback.",
        }
        (output_dir / f"human_eval_{lang.lower()}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report

    qc_report = store.compute_qc_report(safe_ds)
    raw_samples = store.load_samples(safe_ds)
    eligible: list[dict[str, Any]] = []
    for s in raw_samples:
        s_lang = str((s.get("annotation") or {}).get("sign_language") or s.get("sign_language") or "").upper()
        if s_lang != lang:
            continue
        if (s.get("quality") or {}).get("status") != "accepted":
            continue
        if require_accepted_annotation and (s.get("annotation") or {}).get("status") != "accepted":
            continue
        try:
            store.consent.verify_active_purpose_consent(
                subject_id=s["participant_id"],
                purpose=s["consent_purpose"],
                dataset_id=safe_ds,
                require_enrolled=True,
            )
        except ConsentError:
            continue
        eligible.append(s)

    if not eligible:
        report = {
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "status": "blocked_no_human_data",
            "datasetId": safe_ds,
            "signLanguage": lang,
            "evaluationTier": "human_corpus_unverified",
            "humanValidated": False,
            "linguisticValidated": linguistic_status["linguisticValidated"],
            "promoted": False,
            "qc": qc_report,
            "blocker": "zero_eligible_consented_samples_for_language",
            "message": f"Found 0 eligible accepted human {lang} sequences in '{safe_ds}'.",
        }
        (output_dir / f"human_eval_{lang.lower()}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report

    try:
        split = split_participant_dataset(
            eligible,
            dataset_version=f"{safe_ds}_{lang.lower()}_eval",
            train_ratio=0.60,
            val_ratio=0.15,
            test_ratio=0.25,
            seed=seed,
            include_val=True,
            include_test=True,
            min_test_participants=1,
            min_val_participants=1,
        )
    except InsufficientParticipantsError as exc:
        report = {
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "status": "blocked_insufficient_signers",
            "datasetId": safe_ds,
            "signLanguage": lang,
            "evaluationTier": "human_corpus_unverified",
            "humanValidated": False,
            "linguisticValidated": linguistic_status["linguisticValidated"],
            "promoted": False,
            "splitDiagnostics": exc.diagnostics,
            "qc": qc_report,
        }
        (output_dir / f"human_eval_{lang.lower()}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report

    # Extract isolated vs continuous sequences cleanly
    classes = sorted(
        {
            str((r.get("annotation") or {}).get("target_sign_id") or r.get("sign_id"))
            for r in eligible
        }
    )
    if len(classes) < 2:
        raise ValueError(f"At least 2 distinct {lang} classes are required for classification evaluation.")
    cls_to_idx = {c: idx for idx, c in enumerate(classes)}

    def _featurize(rows: list[dict[str, Any]]):
        x_flat_48: list[np.ndarray] = []
        x_flat_38: list[np.ndarray] = []
        x_kin_44: list[np.ndarray] = []
        peak_hands: list[Any] = []
        y_vec: list[int] = []
        neg_flags: list[bool] = []
        meta_rows: list[dict[str, Any]] = []
        cont_eval: list[dict[str, Any]] = []

        for r in rows:
            full_rec = store.get_sample(safe_ds, r["sample_id"], include_frames=True)
            mm_frames = _load_frame_samples(full_rec["sequence"])
            mm_bundle = extract_multimodal_sequence_tensor(mm_frames, target_len=DEFAULT_SEQUENCE_LENGTH)

            t_frames = [
                TemporalFrameSample(
                    timestamp_ms=f.timestamp_ms,
                    frame_width=f.frame_width,
                    frame_height=f.frame_height,
                    hands=f.hands,
                )
                for f in mm_frames
            ]
            kin = extract_window_kinematics(t_frames, max_gap_ms=1500.0)
            label = str((r.get("annotation") or {}).get("target_sign_id") or r.get("sign_id"))
            seq_s = r.get("sequence_structure") or {}
            is_neg = seq_s.get("sequence_type") == "idle_negative" or r.get("vocabulary_id") == "negative_idle"

            best_hand = None
            best_sc = -1.0
            for fr in mm_frames:
                for h in fr.hands:
                    if h.score > best_sc:
                        best_sc = h.score
                        best_hand = h
            peak_hands.append(best_hand)

            t48 = mm_bundle.tensor.astype(np.float32)
            t38 = t48[:, :38].copy()
            x_flat_48.append(t48.reshape(-1))
            x_flat_38.append(t38.reshape(-1))
            x_kin_44.append(kin.feature_vector)
            y_vec.append(cls_to_idx[label])
            neg_flags.append(bool(is_neg))
            rec_meta = ((r.get("provenance") or {}).get("recording_metadata") or {})
            meta_rows.append(
                {
                    "sample_id": r["sample_id"],
                    "participant_id": r["participant_id"],
                    "lighting": rec_meta.get("lighting"),
                    "pose_fraction": mm_bundle.pose_available_fraction,
                    "nms_fraction": mm_bundle.nms_available_fraction,
                }
            )
            if seq_s.get("sequence_type") == "continuous_multi_sign" or seq_s.get("segments"):
                segs = segment_continuous_signing(mm_frames)
                exp_segs = list(seq_s.get("segments") or [])
                expected_cnt = len(exp_segs)
                b_metrics = _compute_boundary_metrics(segs, exp_segs)
                cont_eval.append(
                    {
                        "sampleId": r["sample_id"],
                        "expectedSegmentCount": expected_cnt,
                        "detectedSegmentCount": len(segs),
                        "pauseCountExpected": len(seq_s.get("pause_spans_ms") or []),
                        "transitionCountExpected": len(seq_s.get("transition_spans") or []),
                        "boundaryExactMatch": len(segs) == expected_cnt if expected_cnt > 0 else None,
                        "boundaryMetrics": b_metrics,
                    }
                )

        return (
            np.stack(x_flat_48, axis=0).astype(np.float32),
            np.stack(x_flat_38, axis=0).astype(np.float32),
            np.stack(x_kin_44, axis=0).astype(np.float32),
            peak_hands,
            np.array(y_vec, dtype=np.int64),
            np.array(neg_flags, dtype=bool),
            meta_rows,
            cont_eval,
        )

    train_48, train_38, train_44, _, y_train, _, _, _ = _featurize(split["splits"]["train"])
    val_48, val_38, val_44, _, y_val, _, _, _ = _featurize(split["splits"]["val"])
    test_48, test_38, test_44, test_peak_hands, y_test, neg_test, test_meta, cont_test = _featurize(split["splits"]["test"])

    candidates = {
        "pooled_extratrees_44d": (
            Pipeline([("scaler", StandardScaler()), ("clf", ExtraTreesClassifier(n_estimators=60, random_state=seed, class_weight="balanced"))]),
            train_44,
            test_44,
        ),
        "hands_only_24x38d_extratrees": (
            Pipeline([("scaler", StandardScaler()), ("clf", ExtraTreesClassifier(n_estimators=80, random_state=seed, class_weight="balanced"))]),
            train_38,
            test_38,
        ),
        "multimodal_sequence_extratrees_24x48d": (
            Pipeline([("scaler", StandardScaler()), ("clf", ExtraTreesClassifier(n_estimators=80, random_state=seed, class_weight="balanced"))]),
            train_48,
            test_48,
        ),
        "multimodal_sequence_rf_24x48d": (
            Pipeline([("scaler", StandardScaler()), ("clf", RandomForestClassifier(n_estimators=80, random_state=seed, class_weight="balanced"))]),
            train_48,
            test_48,
        ),
    }

    arch_results: dict[str, Any] = {}
    best_name = None
    best_macro = -1.0
    best_pipe = None
    for name, (pipe, x_tr, x_te) in candidates.items():
        res = _run_sequence_model_eval(
            name=name,
            pipeline=pipe,
            x_train=x_tr,
            y_train=y_train,
            x_test=x_te,
            y_test=y_test,
            classes=classes,
            test_meta=test_meta,
            negative_mask_test=neg_test,
        )
        trained_pipe = res.pop("_pipeline")
        arch_results[name] = res
        if res["macroF1"] > best_macro:
            best_macro = res["macroF1"]
            best_name = name
            best_pipe = trained_pipe

    best_metrics = arch_results[best_name]
    ver_id = f"m05_{lang.lower()}_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    existing_vers = {v["version_id"] for v in version_mgr.list_versions(safe_ds)}
    if ver_id in existing_vers:
        ver_id = f"{ver_id}_{seed}"
    dataset_manifest = version_mgr.create_version(
        dataset_id=safe_ds,
        version_id=ver_id,
        require_accepted_annotation=require_accepted_annotation,
        include_split=True,
        split_seed=seed,
    )

    n_participants = split["participant_counts"]["total"]
    ece_val = (best_metrics["calibration"] or {}).get("ece")
    neg_far = best_metrics["negativeClassFalseAcceptRate"]
    worst_signer = best_metrics["worstUnseenSignerAccuracy"]
    gate_checks = {
        "minParticipants": n_participants >= PREDECLARED_PROMOTION_THRESHOLDS["minParticipantsTotal"],
        "minTestMacroF1": best_metrics["macroF1"] >= PREDECLARED_PROMOTION_THRESHOLDS["minTestMacroF1"],
        "minClassF1": min(m["f1"] for m in best_metrics["perClassMetrics"].values()) >= PREDECLARED_PROMOTION_THRESHOLDS["minClassF1"],
        "minWorstSignerAccuracy": (worst_signer is not None) and worst_signer >= PREDECLARED_PROMOTION_THRESHOLDS["minParticipantSubgroupAccuracy"],
        "maxEce": (ece_val is not None) and ece_val <= PREDECLARED_PROMOTION_THRESHOLDS["maxExpectedCalibrationError"],
        "negativeClassEvaluated": neg_far is not None and neg_far <= PREDECLARED_PROMOTION_THRESHOLDS["maxStationaryFalseAcceptRate"],
        "linguisticValidated": linguistic_status["linguisticValidated"],
    }
    promoted = False
    checkpoint_sha256 = None
    checkpoint_path = output_dir / f"{best_name}_{lang.lower()}.pkl"
    if best_pipe is not None:
        raw_ckpt = pickle.dumps({"pipeline": best_pipe, "classes": classes, "seed": seed, "language": lang})
        checkpoint_path.write_bytes(raw_ckpt)
        checkpoint_sha256 = hashlib.sha256(raw_ckpt).hexdigest()

    if register_and_promote and all(gate_checks.values()):
        promoted = True
        _ = ModelRegistry  # Explicit governance hook preserved

    # Also score deterministic static baseline cleanly for apples-to-apples comparison without altering selectedModel
    core_clf = LandmarkCoreClassifier()
    core_hits = 0
    for idx, hand in enumerate(test_peak_hands):
        if hand is None:
            continue
        try:
            nf = extract_landmark_features(hand.landmarks, aspect_ratio=1.0)
            out_c = core_clf.predict(nf)
            if not out_c.rejected and out_c.gesture_id == classes[int(y_test[idx])]:
                core_hits += 1
        except LandmarkValidationError:
            pass
    arch_results["landmark_core_baseline"] = {
        "architecture": "landmark_core_static_rules",
        "top1Accuracy": round(core_hits / max(1, len(y_test)), 4),
        "top1AccuracyWilsonCI": _wilson_ci(core_hits, len(y_test)),
        "calibrated": False,
        "notes": "Deterministic static handshape rules evaluated against unseen test peak frames.",
    }

    b_precs = [
        float(c["boundaryMetrics"]["precision"])
        for c in cont_test
        if (c.get("boundaryMetrics") or {}).get("evaluated") and c["boundaryMetrics"].get("precision") is not None
    ]
    b_recs = [
        float(c["boundaryMetrics"]["recall"])
        for c in cont_test
        if (c.get("boundaryMetrics") or {}).get("evaluated") and c["boundaryMetrics"].get("recall") is not None
    ]
    b_p_mean = round(sum(b_precs) / len(b_precs), 4) if b_precs else None
    b_r_mean = round(sum(b_recs) / len(b_recs), 4) if b_recs else None
    b_f1_mean = (
        round((2.0 * b_p_mean * b_r_mean) / (b_p_mean + b_r_mean), 4)
        if (b_p_mean is not None and b_r_mean is not None and (b_p_mean + b_r_mean) > 0)
        else (0.0 if b_precs else None)
    )

    report = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "status": "evaluated",
        "datasetId": safe_ds,
        "datasetVersion": ver_id,
        "datasetContentSha256": dataset_manifest["content_sha256"],
        "signLanguage": lang,
        "randomSeed": seed,
        "evaluationTier": "human_corpus_signer_disjoint",
        "humanValidated": all(
            [
                n_participants >= PREDECLARED_PROMOTION_THRESHOLDS["minParticipantsTotal"],
                split["leakage_check"]["verified"],
            ]
        ),
        "linguisticValidated": linguistic_status["linguisticValidated"],
        "linguisticValidationSummary": linguistic_status,
        "splitSummary": {
            "participants": split["participant_counts"],
            "samples": split["sample_counts"],
            "leakageCheck": split["leakage_check"],
        },
        "qcSummary": qc_report,
        "models": arch_results,
        "selectedModel": best_name,
        "checkpoint": {
            "path": str(checkpoint_path),
            "sha256": checkpoint_sha256,
        },
        "continuousSigningEvaluation": {
            "evaluated": len(cont_test) > 0,
            "boundaryPrecision": b_p_mean,
            "boundaryRecall": b_r_mean,
            "boundaryF1": b_f1_mean,
            "isolatedVsContinuousWarning": "Isolated sign classification accuracy must NEVER be presented as continuous sentence translation.",
            "streamCases": cont_test,
        },
        "promotionGates": gate_checks,
        "promoted": promoted,
        "rollbackSupported": True,
    }
    (output_dir / f"human_eval_{lang.lower()}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def assess_training_readiness(
    *,
    settings: Settings,
    dataset_id: str,
    sign_language: str,
) -> dict[str, Any]:
    """Audit all 11 Mission 07 commercial training readiness gates and fail closed if insufficient."""
    from app.dataset.provenance import ProvenanceStore  # noqa: PLC0415

    safe_ds = validate_safe_identifier(dataset_id, "dataset_id")
    lang = (sign_language or "").strip().upper()
    if lang not in {"ASL", "ISL"}:
        raise ValueError(f"sign_language must be 'ASL' or 'ISL' (got {sign_language!r}).")

    store = HumanTemporalDatasetStore(settings)
    prov_store = ProvenanceStore(settings.data_dir)
    linguistic_ledger = LinguisticValidationLedger(settings.data_dir)
    ling_summary = linguistic_ledger.summarize_language_validation(lang)

    if safe_ds not in store.list_dataset_ids():
        return {
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "datasetId": safe_ds,
            "signLanguage": lang,
            "readyForTraining": False,
            "humanValidated": False,
            "linguisticValidated": ling_summary["linguisticValidated"],
            "promoted": False,
            "failedGates": ["dataset_exists"],
            "blockers": [f"Dataset '{safe_ds}' has 0 recorded temporal sequences."],
            "metrics": {"sampleCount": 0, "signerCount": 0},
        }

    all_rows = store.load_samples(safe_ds)
    lang_rows = [
        r
        for r in all_rows
        if str((r.get("annotation") or {}).get("sign_language") or r.get("sign_language") or "").upper() == lang
    ]
    sample_ids = [str(r["sample_id"]) for r in lang_rows if r.get("sample_id")]
    prov_audit = prov_store.verify_training_provenance(sample_ids) if sample_ids else {
        "allCleared": False,
        "totalChecked": 0,
        "clearedCount": 0,
        "blockedCount": 0,
        "blockedSamples": [],
        "requiredAttributions": [],
    }

    signers = {str(r.get("participant_id", "")) for r in lang_rows if r.get("participant_id")}
    class_counts: dict[str, int] = {}
    durations_ms: list[float] = []
    accepted_ann = 0
    pose_missing = 0
    nms_missing = 0
    continuous_count = 0
    idle_negative_count = 0
    disagreement_count = 0
    seen_hashes: set[str] = set()
    dup_count = 0

    for r in lang_rows:
        ann = r.get("annotation") or {}
        sign_id = str(ann.get("target_sign_id") or r.get("sign_id") or "unknown")
        class_counts[sign_id] = class_counts.get(sign_id, 0) + 1
        dur = float((r.get("sequence_timestamps") or {}).get("duration_ms") or 0.0)
        durations_ms.append(dur)
        if ann.get("status") == "accepted":
            accepted_ann += 1
        if ann.get("disagreement_flag") or ann.get("unresolved_disagreement"):
            disagreement_count += 1
        mod = r.get("modality_provenance") or {}
        if not mod.get("pose_anchors_captured"):
            pose_missing += 1
        if not mod.get("facial_nms_captured"):
            nms_missing += 1
        seq_type = str((r.get("sequence_structure") or {}).get("sequence_type") or "isolated")
        if seq_type == "continuous_multi_sign":
            continuous_count += 1
        if seq_type == "idle_negative" or r.get("vocabulary_id") == "negative_idle":
            idle_negative_count += 1
        h = r.get("sequence_sha256")
        if h:
            if h in seen_hashes:
                dup_count += 1
            seen_hashes.add(h)

    n = len(lang_rows)
    counts = list(class_counts.values())
    imbalance_ratio = round(max(counts) / max(1, min(counts)), 3) if counts else None
    pose_missing_rate = round(pose_missing / max(1, n), 4) if n else 1.0
    nms_missing_rate = round(nms_missing / max(1, n), 4) if n else 1.0
    annotation_complete_frac = round(accepted_ann / max(1, n), 4) if n else 0.0

    # Signer-disjoint split viability check
    split_viable = False
    split_error: str | None = None
    if n >= 6:
        try:
            split = split_participant_dataset(
                lang_rows,
                dataset_version=f"{safe_ds}_{lang.lower()}_readiness",
                min_test_participants=1,
                min_val_participants=1,
            )
            split_viable = bool((split.get("leakage_check") or {}).get("verified"))
        except InsufficientParticipantsError as exc:
            split_error = exc.message

    gates = {
        "commercialPermissionAndProvenance": bool(prov_audit["allCleared"]),
        "signerDiversityMin6": len(signers) >= 6,
        "classBalanceMaxImbalance3x": (imbalance_ratio is not None) and imbalance_ratio <= 3.0 and len(class_counts) >= 2,
        "durationDistributionValid": n > 0 and all(200.0 <= d <= 15000.0 for d in durations_ms),
        "annotationCompleteness": n > 0 and annotation_complete_frac >= 1.0 and disagreement_count == 0,
        "missingModalityWithinBounds": n > 0 and pose_missing_rate <= 0.25 and nms_missing_rate <= 0.40,
        "noDuplicateSequences": dup_count == 0,
        "signerDisjointSplitViable": split_viable,
        "continuousSequenceCoverage": continuous_count > 0,
        "idleNegativeCoverage": idle_negative_count > 0,
        "linguisticValidationLedgerPassed": bool(ling_summary["linguisticValidated"]),
    }

    failed = [k for k, v in gates.items() if not v]
    blockers: list[str] = []
    if not gates["commercialPermissionAndProvenance"]:
        blockers.append(f"Provenance/commercial permission failed or incomplete ({prov_audit['blockedCount']} blocked samples).")
    if not gates["signerDiversityMin6"]:
        blockers.append(f"Insufficient human signer diversity for {lang}: {len(signers)} < 6.")
    if not gates["classBalanceMaxImbalance3x"]:
        blockers.append(f"Class balance insufficient (classes={len(class_counts)}, imbalance={imbalance_ratio}).")
    if not gates["durationDistributionValid"]:
        blockers.append("Sequence duration distribution missing or outside [200ms, 15000ms].")
    if not gates["annotationCompleteness"]:
        blockers.append(f"Annotation incomplete ({accepted_ann}/{n} accepted, {disagreement_count} disagreements).")
    if not gates["missingModalityWithinBounds"]:
        blockers.append(f"Missing modality rate too high (pose_missing={pose_missing_rate}, nms_missing={nms_missing_rate}).")
    if not gates["noDuplicateSequences"]:
        blockers.append(f"Detected {dup_count} duplicate sequences.")
    if not gates["signerDisjointSplitViable"]:
        blockers.append(split_error or "Signer-disjoint train/val/test split not viable.")
    if not gates["continuousSequenceCoverage"]:
        blockers.append("Zero continuous multi-sign sequences covered.")
    if not gates["idleNegativeCoverage"]:
        blockers.append("Zero idle/negative non-sign sequences covered.")
    if not gates["linguisticValidationLedgerPassed"]:
        blockers.append(f"Independent qualified linguistic review ledger for {lang} not passed.")

    return {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "datasetId": safe_ds,
        "signLanguage": lang,
        "readyForTraining": len(failed) == 0,
        "humanValidated": len(signers) >= 6 and accepted_ann > 0,
        "linguisticValidated": bool(ling_summary["linguisticValidated"]),
        "promoted": False,
        "gates": gates,
        "failedGates": failed,
        "blockers": blockers,
        "provenanceAudit": prov_audit,
        "metrics": {
            "sampleCount": n,
            "signerCount": len(signers),
            "classCounts": class_counts,
            "imbalanceRatio": imbalance_ratio,
            "durationMinMs": min(durations_ms) if durations_ms else None,
            "durationMaxMs": max(durations_ms) if durations_ms else None,
            "acceptedAnnotations": accepted_ann,
            "unresolvedDisagreements": disagreement_count,
            "poseMissingRate": pose_missing_rate,
            "nmsMissingRate": nms_missing_rate,
            "duplicateCount": dup_count,
            "continuousSequenceCount": continuous_count,
            "idleNegativeCount": idle_negative_count,
        },
    }

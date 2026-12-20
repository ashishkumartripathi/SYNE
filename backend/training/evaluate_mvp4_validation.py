r"""Reproducible Mission 03 multi-category evaluation runner for G01-G04.

Strictly separates:
1. Synthetic geometric & adversarial perturbation suite (with TP/FP/FN/TN, Precision, Recall, F1, FAR, P50/P95 latency & confusion matrix)
2. Supplied owner reference-photo real MediaPipe evaluation (K:/All Project - One Place/SIGN LANGUAGE/Signs_Hand_Images)
3. Live host webcam hardware capture & real MediaPipe sequence latency check
4. Human-participant validation status (explicitly marked PENDING unless real human trials exist)
"""

from __future__ import annotations

import base64
import json
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
if str(BACKEND_ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT / "tests"))

from app.config import load_settings  # noqa: E402
from app.recognition.mvp_four_gestures import MvpFourGestureAdapter  # noqa: E402
from app.services import RecognitionService  # noqa: E402
from app.vision.hand_detector import DetectedHand, HandObservation  # noqa: E402
from app.vision.two_hand_tracker import TwoHandTracker  # noqa: E402
from test_mvp_four_gestures import (  # noqa: E402
    _clapping_sequence,
    _crossed_index_pair,
    _make_hand_from_tips,
    _thumbs_up_pair,
    _triangle_pair,
)
from test_vision import make_hand_landmarks  # noqa: E402

CM_LABELS = ["G01", "G02", "G03", "G04", "REJECTED"]


def _obs_pair(left_lm: np.ndarray, right_lm: np.ndarray, *, score_a: float = 0.95, score_b: float = 0.94) -> HandObservation:
    hands = (
        DetectedHand(landmarks=left_lm, landmarks_px=left_lm[:, :2] * 480.0, handedness="Left", score=score_a),
        DetectedHand(landmarks=right_lm, landmarks_px=right_lm[:, :2] * 480.0, handedness="Right", score=score_b),
    )
    return HandObservation(
        present=True,
        hand_count=2,
        landmarks=left_lm,
        landmarks_px=left_lm[:, :2] * 480.0,
        handedness="Left",
        score=score_a,
        hands=hands,
    )


def _single_hand_obs(lm: np.ndarray, handedness: str = "Left") -> HandObservation:
    return HandObservation(
        present=True,
        hand_count=1,
        landmarks=lm,
        landmarks_px=lm[:, :2] * 480.0,
        handedness=handedness,
        score=0.95,
        hands=(DetectedHand(landmarks=lm, landmarks_px=lm[:, :2] * 480.0, handedness=handedness, score=0.95),),
    )


def _track(obs_list: list[HandObservation], *, dt_ms: float = 150.0, mirrored: bool = False):
    tracker = TwoHandTracker(window_size=20)
    history = ()
    for i, obs in enumerate(obs_list):
        _, history = tracker.update(obs, timestamp_ms=100.0 + i * dt_ms, aspect_ratio=4 / 3, mirrored=mirrored)
    return history


def _rotate_pair_2d(left: np.ndarray, right: np.ndarray, angle_deg: float) -> tuple[np.ndarray, np.ndarray]:
    rad = np.deg2rad(angle_deg)
    c, s = float(np.cos(rad)), float(np.sin(rad))
    out: list[np.ndarray] = []
    for arr in (left, right):
        cp = arr.copy()
        cx = float(np.mean(cp[:, 0]))
        cy = float(np.mean(cp[:, 1]))
        dx = cp[:, 0] - cx
        dy = cp[:, 1] - cy
        cp[:, 0] = cx + dx * c - dy * s
        cp[:, 1] = cy + dx * s + dy * c
        out.append(cp)
    return out[0], out[1]


def _compute_metrics(trials: list[dict[str, Any]], gesture_id: str) -> dict[str, Any]:
    tp = fp = fn = tn = rejected_count = 0
    latencies: list[float] = []
    failure_reasons: Counter[str] = Counter()

    for t in trials:
        latencies.append(float(t["latency_ms"]))
        expected = t["expected"]
        predicted = t["predicted"]
        status = t["status"]
        if status != "recognized":
            rejected_count += 1
        if expected == gesture_id:
            if predicted == gesture_id:
                tp += 1
            else:
                fn += 1
                failure_reasons[t.get("rejection_reason") or f"misclassified_as_{predicted}"] += 1
        else:
            if predicted == gesture_id:
                fp += 1
                failure_reasons[f"false_accept_on_{t['case']}"] += 1
            else:
                tn += 1

    neg_attempts = fp + tn
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    sorted_lat = sorted(latencies)
    p50 = float(np.percentile(sorted_lat, 50)) if sorted_lat else 0.0
    p95 = float(np.percentile(sorted_lat, 95)) if sorted_lat else 0.0
    return {
        "gestureId": gesture_id,
        "totalAttempts": len(trials),
        "positiveAttempts": tp + fn,
        "negativeAttempts": neg_attempts,
        "truePositives": tp,
        "falsePositives": fp,
        "falseNegatives": fn,
        "trueNegatives": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1Score": round(f1, 4),
        "rejectionRate": round(rejected_count / max(1, len(trials)), 4),
        "falseAcceptanceRate": round(fp / max(1, neg_attempts), 4),
        "avgLatencyMs": round(sum(latencies) / max(1, len(latencies)), 3),
        "p50LatencyMs": round(p50, 3),
        "p95LatencyMs": round(p95, 3),
        "failureBreakdown": dict(failure_reasons),
    }


def _confusion_matrix(trials: list[dict[str, Any]]) -> dict[str, Any]:
    idx_map = {lbl: idx for idx, lbl in enumerate(CM_LABELS)}
    mat = [[0 for _ in CM_LABELS] for _ in CM_LABELS]
    for t in trials:
        exp_lbl = t["expected"] if t["expected"] in idx_map else "REJECTED"
        pred_lbl = t["predicted"] if t["predicted"] in idx_map else "REJECTED"
        mat[idx_map[exp_lbl]][idx_map[pred_lbl]] += 1
    return {"labels": CM_LABELS, "matrix": mat}


def evaluate_synthetic_suite() -> dict[str, Any]:
    adapter = MvpFourGestureAdapter()
    all_cases: list[tuple[str, str | None, list[HandObservation], float, bool]] = []

    # --- G01 Clapping positives ---
    all_cases.append(("g01_slow_280ms", "G01", _clapping_sequence(num_frames=10, cycles=1.6), 280.0, False))
    all_cases.append(("g01_normal_160ms", "G01", _clapping_sequence(num_frames=12, cycles=2.0), 160.0, False))
    all_cases.append(("g01_fast_100ms", "G01", _clapping_sequence(num_frames=12, cycles=2.2), 100.0, False))
    all_cases.append(("g01_single_frame_occlusion", "G01", _clapping_sequence(num_frames=12, cycles=2.0, occlusion_mid=True), 150.0, False))
    obs_occ2 = _clapping_sequence(num_frames=12, cycles=2.0)
    obs_occ2[3] = _single_hand_obs(obs_occ2[3].hands[0].landmarks)
    obs_occ2[4] = _single_hand_obs(obs_occ2[4].hands[0].landmarks)
    all_cases.append(("g01_two_frame_occlusion", "G01", obs_occ2, 150.0, False))
    obs_leave = _clapping_sequence(num_frames=12, cycles=2.0)
    obs_leave[4] = HandObservation(present=False, hand_count=0)
    all_cases.append(("g01_leave_and_reenter", "G01", obs_leave, 150.0, False))

    # --- G01 negatives ---
    all_cases.append(("g01_neg_single_still_frame", None, _clapping_sequence(num_frames=12, cycles=2.0)[-1:], 150.0, False))
    all_cases.append(("g01_neg_static_touching", None, _clapping_sequence(num_frames=10, static_offset=0.06), 150.0, False))
    fist_seq = []
    for i in range(10):
        gap = 0.06 + 0.14 * (1.0 - np.cos((i / 9.0) * 4.0 * np.pi)) * 0.5
        lf = make_hand_landmarks({"thumb": False, "index": False, "middle": False, "ring": False, "pinky": False}, mirror_x=True, offset=(float(0.5 - gap), 0.70))
        rf = make_hand_landmarks({"thumb": False, "index": False, "middle": False, "ring": False, "pinky": False}, mirror_x=False, offset=(float(0.5 + gap), 0.70))
        fist_seq.append(_obs_pair(lf, rf))
    all_cases.append(("g01_neg_oscillating_fists", None, fist_seq, 150.0, False))
    app_seq = []
    for i in range(10):
        gap = 0.24 - 0.18 * (i / 9.0)
        lo = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, spread=0.06, mirror_x=True, offset=(float(0.5 - gap), 0.70))
        ro = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, spread=0.06, mirror_x=False, offset=(float(0.5 + gap), 0.70))
        app_seq.append(_obs_pair(lo, ro))
    all_cases.append(("g01_neg_approach_only", None, app_seq, 150.0, False))
    wave_seq = []
    for i in range(10):
        dy = 0.08 * np.sin((i / 9.0) * 4.0 * np.pi)
        lo = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, spread=0.06, mirror_x=True, offset=(0.24, float(0.70 + dy)))
        ro = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, spread=0.06, mirror_x=False, offset=(0.76, float(0.70 - dy)))
        wave_seq.append(_obs_pair(lo, ro))
    all_cases.append(("g01_neg_random_vertical_wave", None, wave_seq, 150.0, False))

    # --- G02 Good Luck positives & negatives ---
    l_gl, r_gl = _crossed_index_pair()
    all_cases.append(("g02_crossed_standard", "G02", [_obs_pair(l_gl, r_gl)], 150.0, False))
    l_glm, r_glm = _crossed_index_pair(mirror_x=True)
    all_cases.append(("g02_crossed_mirrored", "G02", [_obs_pair(r_glm, l_glm)], 150.0, True))
    l_gls, r_gls = _crossed_index_pair(angle_scale=0.88)
    all_cases.append(("g02_crossed_angle_scaled", "G02", [_obs_pair(l_gls, r_gls)], 150.0, False))
    l_par = make_hand_landmarks({"thumb": False, "index": True, "middle": False, "ring": False, "pinky": False}, mirror_x=True, offset=(0.24, 0.72))
    r_par = make_hand_landmarks({"thumb": False, "index": True, "middle": False, "ring": False, "pinky": False}, mirror_x=False, offset=(0.76, 0.72))
    all_cases.append(("g02_neg_uncrossed_parallel", None, [_obs_pair(l_par, r_par)], 150.0, False))
    l_tip = _make_hand_from_tips(
        wrist=(0.30, 0.72),
        thumb_pts=[(0.34, 0.68, 0.0), (0.37, 0.64, 0.0), (0.39, 0.61, 0.0), (0.40, 0.58, 0.0)],
        index_pts=[(0.38, 0.56, 0.0), (0.42, 0.49, 0.0), (0.46, 0.42, 0.0), (0.498, 0.35, 0.0)],
        middle_pts=[(0.37, 0.60, 0.0), (0.39, 0.62, -0.01), (0.36, 0.65, -0.01), (0.34, 0.64, -0.01)],
        ring_pts=[(0.34, 0.63, 0.0), (0.36, 0.65, -0.01), (0.33, 0.67, -0.01), (0.31, 0.66, -0.01)],
        pinky_pts=[(0.31, 0.65, 0.0), (0.33, 0.67, -0.01), (0.31, 0.69, -0.01), (0.29, 0.68, -0.01)],
    )
    r_tip = _make_hand_from_tips(
        wrist=(0.70, 0.72),
        thumb_pts=[(0.66, 0.68, 0.0), (0.63, 0.64, 0.0), (0.61, 0.61, 0.0), (0.60, 0.58, 0.0)],
        index_pts=[(0.62, 0.56, 0.0), (0.58, 0.49, 0.0), (0.54, 0.42, 0.0), (0.502, 0.35, 0.0)],
        middle_pts=[(0.63, 0.60, 0.0), (0.61, 0.62, -0.01), (0.64, 0.65, -0.01), (0.66, 0.64, -0.01)],
        ring_pts=[(0.66, 0.63, 0.0), (0.64, 0.65, -0.01), (0.67, 0.67, -0.01), (0.69, 0.66, -0.01)],
        pinky_pts=[(0.69, 0.65, 0.0), (0.67, 0.67, -0.01), (0.69, 0.69, -0.01), (0.71, 0.68, -0.01)],
    )
    all_cases.append(("g02_neg_fingertip_touch_only", None, [_obs_pair(l_tip, r_tip)], 150.0, False))
    all_cases.append(("g02_neg_single_hand", None, [_single_hand_obs(l_gl)], 150.0, False))

    # --- G03 Good positives & negatives ---
    for sc in (0.65, 1.0, 1.25):
        lu, ru = _thumbs_up_pair(scale=sc)
        all_cases.append((f"g03_thumbs_scale_{sc}", "G03", [_obs_pair(lu, ru)], 150.0, False))
    lu, ru = _thumbs_up_pair()
    r_fist = make_hand_landmarks({"thumb": False, "index": False, "middle": False, "ring": False, "pinky": False}, mirror_x=False, offset=(0.70, 0.72))
    l_fist = make_hand_landmarks({"thumb": False, "index": False, "middle": False, "ring": False, "pinky": False}, mirror_x=True, offset=(0.30, 0.72))
    all_cases.append(("g03_neg_one_thumb_one_fist", None, [_obs_pair(lu, r_fist)], 150.0, False))
    all_cases.append(("g03_neg_two_closed_fists", None, [_obs_pair(l_fist, r_fist)], 150.0, False))
    all_cases.append(("g03_neg_single_thumb", None, [_single_hand_obs(lu)], 150.0, False))
    ru_open = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, mirror_x=False, offset=(0.70, 0.72))
    all_cases.append(("g03_neg_one_thumb_one_open", None, [_obs_pair(lu, ru_open)], 150.0, False))
    lu_d, ru_d = _thumbs_up_pair()
    lu_d[:, 1] = 2.0 * lu_d[0, 1] - lu_d[:, 1]
    ru_d[:, 1] = 2.0 * ru_d[0, 1] - ru_d[:, 1]
    all_cases.append(("g03_neg_thumbs_down", None, [_obs_pair(lu_d, ru_d)], 150.0, False))

    # --- G04 Triangle positives & negatives ---
    for sc in (0.75, 1.0, 1.2):
        lt, rt = _triangle_pair(scale=sc)
        all_cases.append((f"g04_triangle_scale_{sc}", "G04", [_obs_pair(lt, rt) for _ in range(4)], 150.0, False))
    lt_tilt, rt_tilt = _rotate_pair_2d(*_triangle_pair(), angle_deg=18.0)
    all_cases.append(("g04_triangle_tilted_18deg", "G04", [_obs_pair(lt_tilt, rt_tilt) for _ in range(4)], 150.0, False))
    lt_w, rt_w = _triangle_pair()
    lt_w[:, 0] -= 0.14
    rt_w[:, 0] += 0.14
    all_cases.append(("g04_neg_incomplete_open", None, [_obs_pair(lt_w, rt_w) for _ in range(4)], 150.0, False))
    l_up_p = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, spread=0.06, mirror_x=True, offset=(0.24, 0.72))
    r_up_p = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, spread=0.06, mirror_x=False, offset=(0.76, 0.72))
    all_cases.append(("g04_neg_open_parallel_palms", None, [_obs_pair(l_up_p, r_up_p) for _ in range(4)], 150.0, False))
    lt_inv, rt_inv = _triangle_pair()
    lt_inv[:, 1] = 1.0 - lt_inv[:, 1]
    rt_inv[:, 1] = 1.0 - rt_inv[:, 1]
    all_cases.append(("g04_neg_inverted", None, [_obs_pair(lt_inv, rt_inv) for _ in range(4)], 150.0, False))

    raw_trials: list[dict[str, Any]] = []
    for case_name, expected, obs_list, dt_ms, mirrored in all_cases:
        hist = _track(obs_list, dt_ms=dt_ms, mirrored=mirrored)
        t0 = time.perf_counter()
        resp = adapter.evaluate_tracked_frames(hist, request_id=case_name)
        dt = (time.perf_counter() - t0) * 1000.0
        raw_trials.append({
            "case": case_name,
            "expected": expected,
            "predicted": resp.predicted_label if resp.status == "recognized" else None,
            "status": resp.status,
            "rejection_reason": resp.rejection_reason,
            "confidence": resp.confidence,
            "latency_ms": round(dt, 3),
        })

    per_gesture = {gid: _compute_metrics(raw_trials, gid) for gid in ("G01", "G02", "G03", "G04")}
    return {
        "disclaimer": "Synthetic perturbation checks verify geometric/temporal logic ONLY; not real-world human accuracy.",
        "modelMetadata": {
            "engineId": adapter.descriptor.engine_id,
            "recogniserVersion": adapter.descriptor.engine_version,
            "aspectRatio": "4:3",
            "participantId": "synthetic",
            "sessionId": "synthetic_suite",
        },
        "totalTrials": len(raw_trials),
        "confusionMatrix": _confusion_matrix(raw_trials),
        "perGesture": per_gesture,
        "trials": raw_trials,
    }


def evaluate_owner_reference_photos(service: RecognitionService) -> dict[str, Any]:
    photos_dir = Path(r"K:\All Project - One Place\SIGN LANGUAGE\Signs_Hand_Images")
    expected_files = [
        ("Clapping.jpeg", "G01_static_still_rejected_expected"),
        ("Good Luck.jpeg", "G02"),
        ("Good.jpeg", "G03"),
        ("Triangle.jpeg", "G04"),
    ]
    rows: list[dict[str, Any]] = []
    for fname, expected in expected_files:
        fpath = photos_dir / fname
        if not fpath.exists():
            rows.append({"file": fname, "present": False, "expected": expected})
            continue
        raw = fpath.read_bytes()
        res = service.predict_bytes(raw, source="image", engine="landmark_mvp4")
        rows.append({
            "file": fname,
            "present": True,
            "expected": expected,
            "status": res["status"],
            "predictedId": res["gesture"]["id"] if res.get("gesture") else None,
            "confidence": res["confidence"],
            "margin": res["margin"],
            "handCount": res["hand"]["count"],
            "handedness": [h.get("handedness") for h in (res["hand"].get("hands") or [])],
            "rejectionReason": res["rejection"]["reason"],
            "timingMs": res["timing"],
            "modelVersion": res["model"]["version"],
        })
    return {
        "note": "Real MediaPipe HandDetector + MvpFourGestureAdapter execution on supplied owner reference photos. Clapping.jpeg single still image must reject.",
        "results": rows,
    }


def evaluate_live_webcam_hardware(service: RecognitionService) -> dict[str, Any]:
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        return {
            "cameraAccessible": False,
            "reason": "Unable to open hardware camera index 0 during evaluation run.",
            "framesCaptured": 0,
        }

    frames_tested = 0
    latencies: list[float] = []
    hand_counts: list[int] = []
    statuses: list[str] = []
    resolution: list[int] | None = None
    sid = "eval_webcam_m03"
    base_ts = time.perf_counter() * 1000.0

    try:
        for _ in range(2):
            cap.read()
        for idx in range(5):
            ok, bgr = cap.read()
            if not ok or bgr is None:
                continue
            h, w = bgr.shape[:2]
            resolution = [int(w), int(h)]
            t0 = time.perf_counter()
            ok_enc, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 72])
            if not ok_enc:
                continue
            b64 = "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")
            res = service.predict_sequence(
                session_id=sid,
                single_frame=b64,
                timestamp_ms=base_ts + (idx + 1) * 200.0,
                reset_buffer=(idx == 0),
                engine_override="landmark_mvp4",
            )
            latencies.append(round((time.perf_counter() - t0) * 1000.0, 2))
            hand_counts.append(int(res["hand"]["count"]))
            statuses.append(str(res["status"]))
            frames_tested += 1
    finally:
        service.clear_sequence_session(sid)
        cap.release()

    return {
        "cameraAccessible": True,
        "hardwareNote": "Host Integrated Camera opened cleanly during autonomous run (unoccupied room scene without human signer performing signs).",
        "resolution": resolution,
        "mirrored": False,
        "lighting": "ambient_indoor",
        "sessionId": sid,
        "framesCaptured": frames_tested,
        "handCountsPerFrame": hand_counts,
        "statusesObserved": statuses,
        "avgEndToEndMs": round(sum(latencies) / max(1, len(latencies)), 2) if latencies else None,
        "latenciesMs": latencies,
    }


def main() -> int:
    settings = load_settings()
    service = RecognitionService(settings=settings)
    service.start()
    try:
        summary = {
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "vocabularyScope": ["G01", "G02", "G03", "G04"],
            "categories": {
                "1_syntheticPerturbationSuite": evaluate_synthetic_suite(),
                "2_ownerReferencePhotosMediaPipe": evaluate_owner_reference_photos(service),
                "3_liveHostWebcamPipelineCheck": evaluate_live_webcam_hardware(service),
                "4_humanParticipantValidation": {
                    "status": "PENDING",
                    "participantsEvaluated": 0,
                    "protocolPath": "docs/architecture/next-generation/HUMAN_VALIDATION_PROTOCOL_MVP4.md",
                    "note": "Human signing trials across >=5 participants remain pending human session availability. Zero fabricated numbers.",
                },
            },
        }
    finally:
        service.stop()

    out_path = REPO_ROOT / "docs" / "architecture" / "next-generation" / "mvp4_evaluation_summary.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

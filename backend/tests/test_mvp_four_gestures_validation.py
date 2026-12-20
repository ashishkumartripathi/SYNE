"""Mission 02.1 exhaustive gesture condition validation & dataset capture integrity tests.

Strictly separates synthetic geometric perturbation checks, real MediaPipe photo
execution, and consent-gated human dataset governance checks. Never claims
synthetic pass rates represent real-world multi-participant accuracy.
"""

from __future__ import annotations

import json
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.recognition import (
    G01ClappingRecognizer,
    G02GoodLuckRecognizer,
    G03GoodRecognizer,
    G04TriangleRecognizer,
    MvpFourGestureAdapter,
)
from app.vision.hand_detector import DetectedHand, HandObservation
from app.vision.two_hand_tracker import TwoHandTracker
from test_mvp_four_gestures import (
    _clapping_sequence,
    _crossed_index_pair,
    _make_hand_from_tips,
    _thumbs_up_pair,
    _track_obs_list,
    _triangle_pair,
)
from test_vision import make_hand_landmarks


def _obs_pair(left_lm: np.ndarray, right_lm: np.ndarray, *, score_a: float = 0.95, score_b: float = 0.94) -> HandObservation:
    hands = (
        DetectedHand(landmarks=left_lm, landmarks_px=left_lm[:, :2] * 480.0, handedness="Left", score=score_a, too_small=False),
        DetectedHand(landmarks=right_lm, landmarks_px=right_lm[:, :2] * 480.0, handedness="Right", score=score_b, too_small=False),
    )
    return HandObservation(
        present=True,
        hand_count=2,
        landmarks=left_lm,
        landmarks_px=left_lm[:, :2] * 480.0,
        handedness="Left",
        score=score_a,
        too_small=False,
        hands=hands,
    )


def _track_with_step(obs_list: list[HandObservation], *, dt_ms: float, mirrored: bool = False):
    tracker = TwoHandTracker(window_size=20)
    history = ()
    for idx, obs in enumerate(obs_list):
        _, history = tracker.update(obs, timestamp_ms=100.0 + idx * dt_ms, aspect_ratio=4 / 3, mirrored=mirrored)
    return history


# ---------------------------------------------------------------------------
# Task C — G01 Clapping perturbations
# ---------------------------------------------------------------------------


def test_g01_clapping_speed_occlusion_dropout_and_ambiguous_rejections():
    rec = G01ClappingRecognizer()

    # Slow clapping (~280 ms/step -> ~2.0s for 1.6 cycles), normal (~160 ms), faster (~100 ms)
    for dt in (280.0, 160.0, 100.0):
        obs = _clapping_sequence(num_frames=10 if dt >= 250 else 12, cycles=1.6 if dt >= 250 else 2.2)
        hist = _track_with_step(obs, dt_ms=dt)
        res = rec.score_sequence(hist)
        assert res.matched is True, f"Failed clapping dt={dt}: {res.rejection_reason}"

    # Hands partially overlapping at tight clap minimum (smaller half_gap) & temporary occlusion
    occ_hist = _track_with_step(_clapping_sequence(num_frames=12, cycles=2.0, occlusion_mid=True), dt_ms=150.0)
    assert rec.score_sequence(occ_hist).matched is True

    # Hands leaving briefly then re-entering mid-window (empty frame followed by return)
    obs_leave = _clapping_sequence(num_frames=12, cycles=2.0)
    obs_leave[4] = HandObservation(present=False, hand_count=0)
    leave_hist = _track_with_step(obs_leave, dt_ms=150.0)
    assert rec.score_sequence(leave_hist).matched is True

    # Negative 1: Single still frame must NEVER classify as clapping
    assert rec.score_sequence(occ_hist[-1:]).matched is False
    assert rec.score_sequence(occ_hist[-1:]).rejection_reason == "clapping_requires_temporal_sequence"

    # Negative 2: Static closed fists oscillated together & apart must reject
    fist_obs = []
    for i in range(12):
        half_gap = 0.06 + 0.14 * (1.0 - np.cos((i / 11.0) * 4.0 * np.pi)) * 0.5
        l_fist = make_hand_landmarks({"thumb": False, "index": False, "middle": False, "ring": False, "pinky": False}, mirror_x=True, offset=(float(0.5 - half_gap), 0.70))
        r_fist = make_hand_landmarks({"thumb": False, "index": False, "middle": False, "ring": False, "pinky": False}, mirror_x=False, offset=(float(0.5 + half_gap), 0.70))
        fist_obs.append(_obs_pair(l_fist, r_fist))
    fist_res = rec.score_sequence(_track_with_step(fist_obs, dt_ms=150.0))
    assert fist_res.matched is False
    assert fist_res.rejection_reason in {"clapping_requires_open_palms", "invalid_clapping_hand_posture"}

    # Negative 3: Hands approaching monotonically once without completing/reopening a clap
    approach_obs = []
    for i in range(10):
        half_gap = 0.24 - 0.18 * (i / 9.0)  # strictly approaching 0.48 -> 0.12 apart
        l_open = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, spread=0.06, mirror_x=True, offset=(float(0.5 - half_gap), 0.70))
        r_open = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, spread=0.06, mirror_x=False, offset=(float(0.5 + half_gap), 0.70))
        approach_obs.append(_obs_pair(l_open, r_open))
    approach_res = rec.score_sequence(_track_with_step(approach_obs, dt_ms=150.0))
    assert approach_res.matched is False
    assert approach_res.rejection_reason == "requires_repeated_clap_cycles"


# ---------------------------------------------------------------------------
# Task C — G02 Good Luck perturbations
# ---------------------------------------------------------------------------


def test_g02_good_luck_orientations_arrangements_and_rejections():
    rec = G02GoodLuckRecognizer()

    # Crossed index fingers in standard & L/R mirrored arrangements & slight tilt
    l_ok, r_ok = _crossed_index_pair()
    h_ok = _track_obs_list([_obs_pair(l_ok, r_ok)])
    assert rec.score_pair(h_ok[-1].tracked_hands[0], h_ok[-1].tracked_hands[1]).matched is True

    l_mir, r_mir = _crossed_index_pair(mirror_x=True)
    h_mir = _track_obs_list([_obs_pair(r_mir, l_mir)], mirrored=True)
    assert rec.score_pair(h_mir[-1].tracked_hands[0], h_mir[-1].tracked_hands[1]).matched is True

    # Negative 1: Uncrossed parallel index fingers (well-separated vertical palms, no crossing)
    l_par = make_hand_landmarks({"thumb": False, "index": True, "middle": False, "ring": False, "pinky": False}, mirror_x=True, offset=(0.24, 0.72))
    r_par = make_hand_landmarks({"thumb": False, "index": True, "middle": False, "ring": False, "pinky": False}, mirror_x=False, offset=(0.76, 0.72))
    h_par = _track_obs_list([_obs_pair(l_par, r_par)])
    res_par = rec.score_pair(h_par[-1].tracked_hands[0], h_par[-1].tracked_hands[1])
    assert res_par.matched is False
    assert res_par.rejection_reason is not None

    # Negative 2: Incorrect finger posture (open palms overlapping near wrists/fingers)
    l_open = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, mirror_x=True, offset=(0.45, 0.72))
    r_open = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, mirror_x=False, offset=(0.55, 0.72))
    h_open = _track_obs_list([_obs_pair(l_open, r_open)])
    res_open = rec.score_pair(h_open[-1].tracked_hands[0], h_open[-1].tracked_hands[1])
    assert res_open.matched is False
    assert res_open.rejection_reason == "non_index_fingers_not_curled"

    # Negative 3: Partial occlusion (only 1 hand visible -> MvpFourGestureAdapter rejects)
    h_single = _track_obs_list([
        HandObservation(present=True, hand_count=1, landmarks=l_ok, landmarks_px=l_ok[:, :2] * 480.0, handedness="Left", score=0.95, too_small=False,
                        hands=(DetectedHand(landmarks=l_ok, landmarks_px=l_ok[:, :2] * 480.0, handedness="Left", score=0.95),))
    ])
    assert h_single[-1].valid_two_hands is False
    assert h_single[-1].rejection_reason == "single_hand_only"


# ---------------------------------------------------------------------------
# Task C — G03 Good perturbations
# ---------------------------------------------------------------------------


def test_g03_good_scale_rotations_and_ambiguity_rejections():
    rec = G03GoodRecognizer()

    # Positive near & far distances
    for scale in (0.65, 1.0, 1.25):
        l_up, r_up = _thumbs_up_pair(scale=scale)
        h_up = _track_obs_list([_obs_pair(l_up, r_up)])
        res = rec.score_pair(h_up[-1].tracked_hands[0], h_up[-1].tracked_hands[1])
        assert res.matched is True, f"Failed scale={scale}: {res.rejection_reason}"

    # Negative 1: Closed fists (no extended thumbs)
    l_fist = make_hand_landmarks({"thumb": False, "index": False, "middle": False, "ring": False, "pinky": False}, mirror_x=True, offset=(0.30, 0.72))
    r_fist = make_hand_landmarks({"thumb": False, "index": False, "middle": False, "ring": False, "pinky": False}, mirror_x=False, offset=(0.70, 0.72))
    h_fist = _track_obs_list([_obs_pair(l_fist, r_fist)])
    res_fist = rec.score_pair(h_fist[-1].tracked_hands[0], h_fist[-1].tracked_hands[1])
    assert res_fist.matched is False
    assert res_fist.rejection_reason is not None

    # Negative 2: Only one thumb up + one flat open palm
    l_up, _ = _thumbs_up_pair()
    r_open = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, mirror_x=False, offset=(0.70, 0.72))
    h_mix = _track_obs_list([_obs_pair(l_up, r_open)])
    res_mix = rec.score_pair(h_mix[-1].tracked_hands[0], h_mix[-1].tracked_hands[1])
    assert res_mix.matched is False
    assert res_mix.rejection_reason == "fingers_not_flexed"

    # Negative 3: Rotated thumbs downward (invert Y around wrist)
    l_down, r_down = _thumbs_up_pair()
    l_down[:, 1] = 2.0 * l_down[0, 1] - l_down[:, 1]
    r_down[:, 1] = 2.0 * r_down[0, 1] - r_down[:, 1]
    h_down = _track_obs_list([_obs_pair(l_down, r_down)])
    res_down = rec.score_pair(h_down[-1].tracked_hands[0], h_down[-1].tracked_hands[1])
    assert res_down.matched is False
    assert res_down.rejection_reason == "thumbs_not_pointing_upward"


# ---------------------------------------------------------------------------
# Task C — G04 Triangle perturbations
# ---------------------------------------------------------------------------


def test_g04_triangle_distances_incomplete_shapes_and_rejections():
    rec = G04TriangleRecognizer()

    for scale in (0.75, 1.0, 1.2):
        l_tri, r_tri = _triangle_pair(scale=scale)
        h_tri = _track_with_step([_obs_pair(l_tri, r_tri) for _ in range(4)], dt_ms=150.0)
        res = rec.score_sequence(h_tri)
        assert res.matched is True, f"Failed triangle scale={scale}: {res.rejection_reason}"

    # Negative 1: Incomplete triangle (hands shifted apart so apex/base stay wide open)
    l_wide, r_wide = _triangle_pair()
    l_wide[:, 0] -= 0.14
    r_wide[:, 0] += 0.14
    h_wide = _track_with_step([_obs_pair(l_wide, r_wide) for _ in range(4)], dt_ms=150.0)
    res_wide = rec.score_sequence(h_wide)
    assert res_wide.matched is False
    assert res_wide.rejection_reason == "triangle_apex_or_base_open"

    # Negative 2: Open palms upright parallel well apart (no triangle apex)
    l_up = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, spread=0.06, mirror_x=True, offset=(0.24, 0.72))
    r_up = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, spread=0.06, mirror_x=False, offset=(0.76, 0.72))
    h_par = _track_with_step([_obs_pair(l_up, r_up) for _ in range(4)], dt_ms=150.0)
    res_par = rec.score_sequence(h_par)
    assert res_par.matched is False
    assert res_par.rejection_reason is not None

    # Negative 3: Inverted fingertips (apex below thumbs)
    l_inv, r_inv = _triangle_pair()
    l_inv[:, 1] = 1.0 - l_inv[:, 1]
    r_inv[:, 1] = 1.0 - r_inv[:, 1]
    h_inv = _track_with_step([_obs_pair(l_inv, r_inv) for _ in range(4)], dt_ms=150.0)
    res_inv = rec.score_sequence(h_inv)
    assert res_inv.matched is False
    assert res_inv.rejection_reason is not None


# ---------------------------------------------------------------------------
# Task G — Dataset Capture Integrity (consent, split isolation, dedup, zero raw video)
# ---------------------------------------------------------------------------


def _sample_frames_payload(count: int = 10, *, x_shift: float = 0.0) -> list[dict]:
    l_up, r_up = _thumbs_up_pair()
    frames = []
    for i in range(count):
        l_c = l_up.copy()
        r_c = r_up.copy()
        l_c[:, 0] += x_shift + i * 0.001
        frames.append(
            {
                "timestamp_ms": 1000.0 + i * 160.0,
                "frame_width": 640,
                "frame_height": 480,
                "hands": [
                    {"handedness": "Left", "score": 0.95, "landmarks": l_c.tolist()},
                    {"handedness": "Right", "score": 0.94, "landmarks": r_c.tolist()},
                ],
            }
        )
    return frames


def test_dataset_capture_governance_splits_duplicates_and_no_raw_video(tmp_path):
    data_dir = tmp_path / "data"
    settings = Settings(enable_data_capture=True, data_dir=data_dir)
    app = create_app(settings=settings)

    with TestClient(app) as client:
        # 1. Reject unconsented upload (no consent granted for p_noconsent)
        assert client.post("/api/v1/dataset/participants", json={"participant_id": "p_noconsent", "preferred_hand": "right"}).status_code == 201
        r_sess_fail = client.post(
            "/api/v1/dataset/sessions",
            json={
                "dataset_id": "mvp_four_gestures",
                "session_id": "s_nc",
                "participant_id": "p_noconsent",
                "vocabulary_id": "signary_mvp_4",
                "sign_language": "CUSTOM",
                "consent_purpose": "temporal_training",
            },
        )
        assert r_sess_fail.status_code == 403

        # 2. Enroll participant cleanly & grant consent
        assert client.post("/api/v1/dataset/participants", json={"participant_id": "p_train_01", "preferred_hand": "right"}).status_code == 201
        assert client.post(
            "/api/v1/dataset/consent/grant",
            json={
                "subject_id": "p_train_01",
                "purpose": "temporal_training",
                "consent_version": "1.0",
                "dataset_id": "mvp_four_gestures",
                "consent_granted": True,
            },
        ).status_code == 201

        # 3. Create session with split_role=train
        r_sess = client.post(
            "/api/v1/dataset/sessions",
            json={
                "dataset_id": "mvp_four_gestures",
                "session_id": "s_train_01",
                "participant_id": "p_train_01",
                "vocabulary_id": "signary_mvp_4",
                "sign_language": "CUSTOM",
                "consent_purpose": "temporal_training",
                "recording_metadata": {"split_role": "train", "lighting": "indoor_diffuse", "camera_fps": 5},
            },
        )
        assert r_sess.status_code == 201

        # 4. Enforce split isolation server-side: same participant cannot open a test split session
        r_conflict = client.post(
            "/api/v1/dataset/sessions",
            json={
                "dataset_id": "mvp_four_gestures",
                "session_id": "s_leak_01",
                "participant_id": "p_train_01",
                "vocabulary_id": "signary_mvp_4",
                "sign_language": "CUSTOM",
                "consent_purpose": "temporal_training",
                "recording_metadata": {"split_role": "test"},
            },
        )
        assert r_conflict.status_code == 409
        assert r_conflict.json()["error"]["code"] == "participant_split_conflict"

        # 5. Reject non-vocabulary G05 labels
        r_bad_label = client.post(
            "/api/v1/dataset/temporal/samples",
            json={
                "dataset_id": "mvp_four_gestures",
                "session_id": "s_train_01",
                "participant_id": "p_train_01",
                "sign_id": "G05",
                "vocabulary_id": "signary_mvp_4",
                "sign_language": "CUSTOM",
                "consent_purpose": "temporal_training",
                "two_hands_required": True,
                "frames": _sample_frames_payload(10),
            },
        )
        assert r_bad_label.status_code == 422

        # 6. Accept valid G03 sample & reject exact duplicate submission
        frames = _sample_frames_payload(10)
        r_ok = client.post(
            "/api/v1/dataset/temporal/samples",
            json={
                "dataset_id": "mvp_four_gestures",
                "session_id": "s_train_01",
                "participant_id": "p_train_01",
                "sign_id": "G03",
                "vocabulary_id": "signary_mvp_4",
                "sign_language": "CUSTOM",
                "consent_purpose": "temporal_training",
                "two_hands_required": True,
                "frames": frames,
            },
        )
        assert r_ok.status_code == 201
        sample_id = r_ok.json()["sample"]["sample_id"]

        r_dup = client.post(
            "/api/v1/dataset/temporal/samples",
            json={
                "dataset_id": "mvp_four_gestures",
                "session_id": "s_train_01",
                "participant_id": "p_train_01",
                "sign_id": "G03",
                "vocabulary_id": "signary_mvp_4",
                "sign_language": "CUSTOM",
                "consent_purpose": "temporal_training",
                "two_hands_required": True,
                "frames": frames,
            },
        )
        assert r_dup.status_code in (409, 422)

        # Near-duplicate (microscopic jitter below quantization) triggers 409 conflict
        near_frames = [{**f, "timestamp_ms": f["timestamp_ms"] + 0.01} for f in frames]
        r_near = client.post(
            "/api/v1/dataset/temporal/samples",
            json={
                "dataset_id": "mvp_four_gestures",
                "session_id": "s_train_01",
                "participant_id": "p_train_01",
                "sign_id": "G03",
                "vocabulary_id": "signary_mvp_4",
                "sign_language": "CUSTOM",
                "consent_purpose": "temporal_training",
                "two_hands_required": True,
                "frames": near_frames,
            },
        )
        assert r_near.status_code == 409
        assert r_near.json()["error"]["code"] == "near_duplicate_sequence"

        # 7. Verify landmarks-only persistence (zero raw image/video blobs written to disk)
        seq_file = data_dir / "temporal" / "sequences" / "mvp_four_gestures" / f"{sample_id}.json"
        assert seq_file.exists()
        saved_seq = json.loads(seq_file.read_text(encoding="utf-8"))
        assert "video" not in saved_seq and "image_base64" not in saved_seq
        assert len(saved_seq["frames"]) == 10
        assert all("image" not in f and "video" not in f for f in saved_seq["frames"])
        assert not any(data_dir.rglob("*.mp4")) and not any(data_dir.rglob("*.webm")) and not any(data_dir.rglob("*.jpg"))

        # 8. Verify withdrawal & data deletion removes samples + blocks subsequent upload
        r_withdraw = client.post(
            "/api/v1/dataset/consent/withdraw",
            json={
                "subject_id": "p_train_01",
                "dataset_id": "mvp_four_gestures",
                "reason": "test_withdrawal",
                "delete_existing_data": True,
            },
        )
        assert r_withdraw.status_code == 200
        assert not seq_file.exists()

        r_after_withdraw = client.post(
            "/api/v1/dataset/temporal/samples",
            json={
                "dataset_id": "mvp_four_gestures",
                "session_id": "s_train_01",
                "participant_id": "p_train_01",
                "sign_id": "G03",
                "vocabulary_id": "signary_mvp_4",
                "sign_language": "CUSTOM",
                "consent_purpose": "temporal_training",
                "two_hands_required": True,
                "frames": _sample_frames_payload(10, x_shift=0.05),
            },
        )
        assert r_after_withdraw.status_code in (403, 404)


def test_mission03_recogniser_improvements_and_wrapper_cors():
    adapter = MvpFourGestureAdapter()

    # Slow G01 clapping (~2.5s / 280ms step) recognized end-to-end through adapter
    slow_hist = _track_with_step(_clapping_sequence(num_frames=10, cycles=1.6), dt_ms=280.0)
    slow_resp = adapter.evaluate_tracked_frames(slow_hist, request_id="m03_slow_g01")
    assert slow_resp.status == "recognized"
    assert slow_resp.predicted_label == "G01"

    # G01 random vertical waving (wide apart) rejected
    wave_obs = []
    for i in range(10):
        dy = 0.08 * np.sin((i / 9.0) * 4.0 * np.pi)
        lo = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, spread=0.06, mirror_x=True, offset=(0.24, float(0.70 + dy)))
        ro = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True}, spread=0.06, mirror_x=False, offset=(0.76, float(0.70 - dy)))
        wave_obs.append(_obs_pair(lo, ro))
    assert adapter.evaluate_tracked_frames(_track_with_step(wave_obs, dt_ms=150.0)).status != "recognized"

    # G02 fingertip-only tent without interior shaft crossing rejected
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
    g2_res = G02GoodLuckRecognizer().score_pair(
        *_track_obs_list([_obs_pair(l_tip, r_tip)])[-1].tracked_hands
    )
    assert g2_res.matched is False
    assert g2_res.rejection_reason == "index_fingers_not_crossed"

    # G03 1 thumbs-up + 1 closed fist strictly rejected
    lu, _ = _thumbs_up_pair()
    r_fist = make_hand_landmarks({"thumb": False, "index": False, "middle": False, "ring": False, "pinky": False}, mirror_x=False, offset=(0.70, 0.72))
    g3_res = G03GoodRecognizer().score_pair(*_track_obs_list([_obs_pair(lu, r_fist)])[-1].tracked_hands)
    assert g3_res.matched is False

    # Wrapper origins (Tauri + Capacitor) allowed via explicit non-wildcard CORS
    app = create_app(settings=Settings())
    with TestClient(app) as client:
        for origin in ("http://tauri.localhost", "https://localhost"):
            preflight = client.options(
                "/api/v1/predict/sequence/test_sess",
                headers={"Origin": origin, "Access-Control-Request-Method": "DELETE"},
            )
            assert preflight.status_code == 200
            assert preflight.headers.get("access-control-allow-origin") == origin
            assert "DELETE" in (preflight.headers.get("access-control-allow-methods") or "")


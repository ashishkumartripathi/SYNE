"""End-to-end tests for participant-disjoint temporal training, promotion, two-hand & motion gates."""

from __future__ import annotations

import shutil
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.vision.temporal_classifier import (
    TemporalFoundationRecognizer,
    TemporalSequenceClassifier,
    classify_temporal_category,
)
from app.vision.temporal_features import TemporalFrameSample, extract_window_kinematics
from test_temporal_foundation import _detected, _png_b64
from test_vision import make_hand_landmarks


def _isolated_app_settings(tmp_path: Path) -> Settings:
    src_models = Path(__file__).resolve().parent.parent / "models"
    dst_models = tmp_path / "models"
    if not dst_models.exists():
        shutil.copytree(src_models, dst_models)
    return Settings(
        model_dir=dst_models,
        data_dir=tmp_path / "data",
        enable_data_capture=True,
        operator_token="flagship-op-token",
        static_dir=None,
        log_json=False,
        log_level="CRITICAL",
        inference_workers=1,
    )


def _motion_frames(kind: str, phase: float = 0.0) -> list[dict]:
    frames: list[dict] = []
    for i in range(12):
        ts = 100.0 + i * 50.0
        if kind == "where":
            # Single-hand pointing index oscillating horizontally
            dx = 0.09 * np.sin(i * 0.9 + phase)
            pts_r = make_hand_landmarks(
                {"thumb": False, "index": True, "middle": False, "ring": False, "pinky": False},
                offset=(0.45 + dx, 0.55),
            )
            hands = [{"handedness": "Right", "score": 0.96, "landmarks": pts_r.tolist()}]
        elif kind == "more":
            # Two-hand open/pinched hands moving toward midline
            step = 0.015 * i
            pts_r = make_hand_landmarks(
                {"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True},
                offset=(0.30 + step + phase * 0.1, 0.58),
            )
            pts_l = make_hand_landmarks(
                {"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True},
                offset=(0.72 - step - phase * 0.1, 0.58),
                mirror_x=True,
            )
            hands = [
                {"handedness": "Right", "score": 0.95, "landmarks": pts_r.tolist()},
                {"handedness": "Left", "score": 0.94, "landmarks": pts_l.tolist()},
            ]
        else:  # "bathroom" (static-ish fist/T shake vertically)
            dy = 0.08 * np.cos(i * 1.1 + phase)
            pts_r = make_hand_landmarks(
                {"thumb": True, "index": False, "middle": False, "ring": False, "pinky": False},
                offset=(0.48, 0.55 + dy),
            )
            hands = [{"handedness": "Right", "score": 0.95, "landmarks": pts_r.tolist()}]
        frames.append({"timestamp_ms": ts, "frame_width": 640, "frame_height": 480, "hands": hands})
    return frames


def test_participant_disjoint_temporal_training_promotion_and_runtime_gates(tmp_path: Path):
    app = create_app(_isolated_app_settings(tmp_path))
    headers = {"Authorization": "Bearer flagship-op-token"}
    ds_id = "motion_eval_ds"

    with TestClient(app) as client:
        # 6 independent participants -> ensures clean participant-disjoint train / val / test split
        for p_idx in range(1, 7):
            pid = f"part_{p_idx}"
            r1 = client.post("/api/v1/dataset/participants", json={"participant_id": pid}, headers=headers)
            assert r1.status_code == 201
            r2 = client.post(
                "/api/v1/dataset/consent/grant",
                json={
                    "subject_id": pid,
                    "purpose": "temporal_training",
                    "consent_version": "1.0",
                    "dataset_id": ds_id,
                    "consent_granted": True,
                },
                headers=headers,
            )
            assert r2.status_code == 201

            s_id = f"sess_{p_idx}"
            r3 = client.post(
                "/api/v1/dataset/sessions",
                json={
                    "dataset_id": ds_id,
                    "participant_id": pid,
                    "session_id": s_id,
                    "vocabulary_id": "signary_19_ref",
                    "sign_language": "ASL",
                    "consent_purpose": "temporal_training",
                },
                headers=headers,
            )
            assert r3.status_code == 201, r3.text

            for rep, sign_id in enumerate(("where", "more", "bathroom")):
                res = client.post(
                    "/api/v1/dataset/temporal/samples",
                    json={
                        "dataset_id": ds_id,
                        "session_id": s_id,
                        "participant_id": pid,
                        "sign_id": sign_id,
                        "vocabulary_id": "signary_19_ref",
                        "sign_language": "ASL",
                        "consent_purpose": "temporal_training",
                        "two_hands_required": sign_id == "more",
                        "frames": _motion_frames(sign_id, phase=0.05 * p_idx + 0.01 * rep),
                    },
                    headers=headers,
                )
                assert res.status_code == 201, res.text
                sample_id = res.json()["sample"]["sample_id"]

                for body in (
                    {"target_status": "pending_review"},
                    {"target_status": "annotated", "source": "human", "annotator_id": "ann_1", "dominant_hand": "right"},
                    {"target_status": "independently_verified", "verifier_id": "ver_2"},
                    {"target_status": "accepted", "verifier_id": "ver_2"},
                ):
                    ar = client.post(
                        f"/api/v1/dataset/temporal/{ds_id}/samples/{sample_id}/annotate",
                        json=body,
                        headers=headers,
                    )
                    assert ar.status_code == 200, ar.text

        # Train & auto-promote validated temporal model
        tr = client.post(
            f"/api/v1/dataset/temporal/{ds_id}/train",
            json={
                "min_test_macro_f1": 0.70,
                "min_class_f1": 0.65,
                "auto_promote": True,
                "seed": 42,
            },
            headers=headers,
        )
        assert tr.status_code == 200, tr.text
        body = tr.json()
        assert body["validated"] is True
        assert body["auto_promoted"] is True
        assert body["metrics"]["participant_isolation"]["disjoint"] is True
        assert "confusion_matrix" in body["metrics"]
        assert "per_class" in body["metrics"]
        assert "class_balance" in body["metrics"]
        assert "calibration" in body["metrics"]
        assert "stationary_false_acceptance_rate" in body["metrics"]
        assert body["metrics"]["stationary_false_acceptance_rate"] <= 0.15
        assert "participant_breakdown" in body["metrics"]
        assert body["metrics"]["promotion_gates"]["blocking_reasons"] == []
        assert body["metrics"]["peak_inference_memory_kb"] > 0.0
        assert len(body["metrics"]["artifact_sha256"]) == 64

        # Verify model/info and gestures reflect active validated temporal engine
        mi = client.get("/api/v1/model/info").json()
        assert mi["engines"]["landmark_temporal"]["trained"] is True
        assert mi["engines"]["landmark_temporal"]["validated"] is True
        assert mi["engines"]["landmark_temporal"]["usable"] is True
        assert set(mi["engines"]["landmark_temporal"]["activeClasses"]) == {"bathroom", "more", "where"}

        gv = client.get("/api/v1/gestures?engine=landmark_temporal").json()
        assert gv["scope"]["supportsMotion"] is True
        assert set(gv["activeTemporalClasses"]) == {"bathroom", "more", "where"}

        # Test live predict_sequence two-hand enforcement + insufficient_motion rejection on promoted classifier
        clf = app.state.service._get_temporal_recognizer()
        assert isinstance(clf, TemporalSequenceClassifier)

        # Stationary input with no motion for a motion-required sign -> insufficient_motion or uncertain
        still_samples = [
            TemporalFrameSample(
                timestamp_ms=100.0 + i * 50.0,
                frame_width=640,
                frame_height=480,
                hands=(
                    _detected(
                        make_hand_landmarks(
                            {"thumb": False, "index": True, "middle": False, "ring": False, "pinky": False},
                            offset=(0.5, 0.55),
                        ),
                        "Right",
                    ),
                ),
            )
            for i in range(10)
        ]
        still_win = extract_window_kinematics(still_samples)
        out_still = clf.predict_sequence(still_win, min_confidence=0.20, min_margin=0.0)
        assert out_still.rejected is True
        assert out_still.rejection_reason in {"insufficient_motion", "low_confidence", "ambiguous_margin"}

        # Two-hand enforcement: if clf is asked to classify 'more' when only 1 hand is visible -> rejects cleanly
        one_hand_more = [
            TemporalFrameSample(
                timestamp_ms=100.0 + i * 50.0,
                frame_width=640,
                frame_height=480,
                hands=(
                    _detected(
                        np.array(_motion_frames("more")[i]["hands"][0]["landmarks"], dtype=np.float32),
                        "Right",
                    ),
                ),
            )
            for i in range(10)
        ]
        out_one = clf.predict_sequence(extract_window_kinematics(one_hand_more), min_confidence=0.01, min_margin=0.0)
        if out_one.top_candidates and out_one.top_candidates[0]["id"] == "more":
            assert out_one.rejected is True
            assert out_one.rejection_reason == "missing_second_hand_for_two_hand_sign"

        # Also verify API predict/sequence works cleanly with detector monkeypatch returning 2-hand sequence
        frames_two = _motion_frames("more", phase=0.12)
        idx_holder = {"i": 0}
        b64_img = _png_b64()

        class _SeqDetector:
            def detect(self, _rgb):
                i = min(idx_holder["i"], len(frames_two) - 1)
                idx_holder["i"] += 1
                raw_hands = frames_two[i]["hands"]
                hs = tuple(
                    _detected(np.array(h["landmarks"], dtype=np.float32), handedness=h["handedness"])
                    for h in raw_hands
                )
                return SimpleNamespace(
                    present=True,
                    hand_count=len(hs),
                    hands=hs,
                    handedness=hs[0].handedness,
                    score=0.95,
                    landmarks=hs[0].landmarks,
                    bbox_px=hs[0].bbox_px,
                    too_small=False,
                )

        # Swap detector in service pool temporarily
        eng = app.state.service._pool.acquire()
        orig_det = eng.detector
        eng.detector = _SeqDetector()
        app.state.service._pool.release(eng)
        try:
            seq_resp = client.post(
                "/api/v1/predict/sequence",
                json={"frames": [{"image": b64_img, "timestampMs": 100.0 + i * 50.0} for i in range(10)]},
            )
            assert seq_resp.status_code == 200, seq_resp.text
            sr = seq_resp.json()
            assert sr["model"]["trained"] is True
            assert sr["hand"]["detected"] is True
            assert sr["hand"]["count"] == 2
        finally:
            eng = app.state.service._pool.acquire()
            eng.detector = orig_det
            app.state.service._pool.release(eng)

        # Verify failed promotion gate refuses promotion & retains previous validated active model
        from training.train_temporal import train_temporal_model
        from app.model_registry import ModelRegistry, RegistryError

        fail_body = train_temporal_model(
            settings=app.state.service.settings,
            temporal_store=app.state.service.temporal_dataset_store,
            registry=ModelRegistry(tmp_path / "models").load(),
            dataset_id=ds_id,
            min_test_macro_f1=1.01,
            min_class_f1=1.01,
            auto_promote=True,
            seed=42,
        )
        assert fail_body["validated"] is False
        assert fail_body["auto_promoted"] is False
        assert fail_body["model"]["status"] == "failed_evaluation"
        assert "macro_f1_gate" in fail_body["metrics"]["promotion_gates"]["blocking_reasons"]

        # Verify model artefact integrity tamper check raises RegistryError
        failed_id = fail_body["model"]["id"]
        art_path = tmp_path / "models" / "landmark_temporal" / failed_id / "model.pkl"
        art_path.write_bytes(b"corrupted-temporal-pickle-payload")
        try:
            ModelRegistry(tmp_path / "models", verify_hashes=True).load()
            raise AssertionError("Expected RegistryError on tampered temporal model hash")
        except RegistryError as exc:
            assert "hash mismatch" in str(exc)


def test_temporal_boundaries_and_five_state_prediction_categories():
    # 1. Stationary window -> zero active motion span
    pts_still = make_hand_landmarks(
        {"thumb": False, "index": True, "middle": False, "ring": False, "pinky": False},
        offset=(0.50, 0.65),
    )
    still_samples = [
        TemporalFrameSample(
            timestamp_ms=100.0 + i * 50.0,
            frame_width=640,
            frame_height=480,
            hands=(_detected(pts_still, "Right"),),
        )
        for i in range(10)
    ]
    still_win = extract_window_kinematics(still_samples)
    still_summary = still_win.summary()
    assert still_summary["boundaries"]["hasMotionSpan"] is False
    assert still_summary["boundaries"]["onsetFrameIndex"] is None
    assert still_summary["boundaries"]["activeFrameCount"] == 0

    # 2. Moving window -> clear onset, peak, and offset frame indices
    moving_samples = []
    for i in range(10):
        offset_x = 0.50 if i < 2 or i >= 8 else 0.50 + 0.06 * np.sin((i - 2) * 0.9)
        moving_samples.append(
            TemporalFrameSample(
                timestamp_ms=100.0 + i * 50.0,
                frame_width=640,
                frame_height=480,
                hands=(_detected(make_hand_landmarks({"thumb": False, "index": True, "middle": False, "ring": False, "pinky": False}, offset=(float(offset_x), 0.65)), "Right"),),
            )
        )
    moving_win = extract_window_kinematics(moving_samples)
    b = moving_win.summary()["boundaries"]
    assert b["hasMotionSpan"] is True
    assert b["onsetFrameIndex"] is not None
    assert b["peakFrameIndex"] is not None
    assert b["offsetFrameIndex"] is not None
    assert b["onsetFrameIndex"] <= b["peakFrameIndex"] <= b["offsetFrameIndex"]
    assert b["activeDurationMs"] > 0.0

    # 3. Foundation recognizer separates incomplete_sequence vs motion_awaiting_validation
    foundation = TemporalFoundationRecognizer()
    short_out = foundation.predict_sequence(extract_window_kinematics(moving_samples[:4]))
    assert short_out.prediction_category == "incomplete_sequence"
    full_out = foundation.predict_sequence(moving_win)
    assert full_out.prediction_category == "motion_awaiting_validation"

    # 4. Experimental vs unrecognized vs verified category mapping
    assert (
        classify_temporal_category(
            status="recognized",
            rejection_reason=None,
            trained=True,
            validated=False,
        )
        == "experimental_model_output"
    )
    assert (
        classify_temporal_category(
            status="recognized",
            rejection_reason=None,
            trained=True,
            validated=True,
        )
        == "motion_verified"
    )
    assert (
        classify_temporal_category(
            status="unknown",
            rejection_reason="low_confidence",
            trained=True,
            validated=False,
        )
        == "unrecognized"
    )

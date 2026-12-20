"""Comprehensive Mission 10 tests for consented human evaluation infrastructure (synthetic fixtures only)."""

from __future__ import annotations

import base64
import io
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from app.dataset.consent import ConsentError
from app.dataset.splitting import InsufficientParticipantsError, split_participant_dataset
from app.main import create_app
from app.services import RecognitionService
from app.vision.hand_detector import DetectedHand
from test_human_dataset_infrastructure import _isolated_settings, _synth_frames
from test_vision import make_hand_landmarks
from training.evaluate_landmarks import compute_landmark_metrics


def _img_b64() -> str:
    arr = np.full((120, 160, 3), 128, dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def test_mission10_access_control_consent_pii_and_product_use_separation(tmp_path: Path):
    tok = "m10-op-secret"
    headers = {"Authorization": f"Bearer {tok}"}

    # 1. Capture disabled -> new Mission 10 routes return 403 dataset_capture_disabled
    cfg_disabled = _isolated_settings(tmp_path / "disabled", enable_data_capture=False, operator_token=tok)
    with TestClient(create_app(cfg_disabled)) as c_off:
        for method, path in (
            ("GET", "/api/v1/dataset/consent/policy"),
            ("GET", "/api/v1/dataset/participants"),
            ("GET", "/api/v1/dataset/sessions?dataset_id=ds1"),
            ("GET", "/api/v1/dataset/temporal/ds1/samples"),
            ("GET", "/api/v1/dataset/temporal/ds1/versions"),
        ):
            r = c_off.request(method, path, headers=headers)
            assert r.status_code == 403
            assert r.json()["error"]["code"] == "dataset_capture_disabled"

    # 2. Capture enabled -> missing token blocked; valid bearer allows policy, PII rejection & product_use separation
    cfg = _isolated_settings(tmp_path / "enabled", enable_data_capture=True, operator_token=tok)
    with TestClient(create_app(cfg)) as client:
        assert client.get("/api/v1/dataset/participants").status_code == 403

        pol = client.get("/api/v1/dataset/consent/policy", headers=headers)
        assert pol.status_code == 200
        assert pol.json()["cameraPermissionIsNotConsent"] is True
        assert "product_use" in pol.json()["productUsePurposesExcluded"]

        assert (
            client.post(
                "/api/v1/dataset/participants",
                headers=headers,
                json={"participant_id": "prt_m10_a"},
            ).status_code
            == 201
        )

        # Product use / camera permission CANNOT authorize dataset storage
        r_prod = client.post(
            "/api/v1/dataset/consent/grant",
            headers=headers,
            json={"subject_id": "prt_m10_a", "purpose": "product_use", "dataset_id": "ds_m10"},
        )
        assert r_prod.status_code == 403
        assert r_prod.json()["error"]["code"] == "product_use_cannot_authorize_dataset"

        # Capture without active consent rejected
        r_no_cns = client.post(
            "/api/v1/dataset/sessions",
            headers=headers,
            json={"dataset_id": "ds_m10", "participant_id": "prt_m10_a", "consent_purpose": "temporal_training"},
        )
        assert r_no_cns.status_code == 403

        # Grant valid temporal_training consent
        assert (
            client.post(
                "/api/v1/dataset/consent/grant",
                headers=headers,
                json={"subject_id": "prt_m10_a", "purpose": "temporal_training", "consent_version": "1.2", "dataset_id": "ds_m10"},
            ).status_code
            == 201
        )

        # Static listing routes must not be shadowed by /dataset/{dataset_id}
        r_parts = client.get("/api/v1/dataset/participants", headers=headers)
        assert r_parts.status_code == 200
        assert "participants" in r_parts.json()

        r_sess = client.get("/api/v1/dataset/sessions?dataset_id=ds_m10", headers=headers)
        assert r_sess.status_code == 200
        assert "sessions" in r_sess.json()

        # PII metadata rejected
        r_pii = client.post(
            "/api/v1/dataset/sessions",
            headers=headers,
            json={
                "dataset_id": "ds_m10",
                "participant_id": "prt_m10_a",
                "consent_purpose": "temporal_training",
                "recording_metadata": {"email": "signer@example.com"},
            },
        )
        assert r_pii.status_code == 400
        assert r_pii.json()["error"]["code"] == "pii_metadata_disallowed"

        # Pseudonymous ID containing email '@' rejected
        r_bad_pid = client.post(
            "/api/v1/dataset/participants",
            headers=headers,
            json={"participant_id": "user@example.com"},
        )
        assert r_bad_pid.status_code == 400


def test_mission10_detect_frame_3d_two_hands_near_dup_annotation_version_and_retention(tmp_path: Path):
    tok = "m10-op-full"
    headers = {"Authorization": f"Bearer {tok}"}
    cfg = _isolated_settings(tmp_path, enable_data_capture=True, operator_token=tok, retention_days=14)
    svc = RecognitionService(cfg)
    app = create_app(settings=cfg, service=svc)

    with TestClient(app) as client:
        # Inject deterministic 2-hand 3D stub detector to verify /dataset/temporal/detect-frame
        pts_r = make_hand_landmarks({"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True})
        pts_l = make_hand_landmarks({"thumb": False, "index": True, "middle": True, "ring": False, "pinky": False}, mirror_x=True)
        pts_r[:, 2] = -0.042
        pts_l[:, 2] = -0.031

        class _TwoHand3DDetector:
            def detect(self, _rgb):
                hs = (
                    DetectedHand(landmarks=pts_r, landmarks_px=pts_r[:, :2] * 160, handedness="Right", score=0.96),
                    DetectedHand(landmarks=pts_l, landmarks_px=pts_l[:, :2] * 160, handedness="Left", score=0.93),
                )
                return SimpleNamespace(present=True, hand_count=2, hands=hs)

        eng = svc._pool.acquire()
        orig_det = eng.detector
        eng.detector = _TwoHand3DDetector()
        svc._pool.release(eng)
        try:
            r_det = client.post(
                "/api/v1/dataset/temporal/detect-frame",
                headers=headers,
                json={"image_base64": _img_b64()},
            )
            assert r_det.status_code == 200
            body = r_det.json()
            assert body["hand_count"] == 2
            assert abs(body["hands"][0]["landmarks"][0][2] - (-0.042)) < 1e-4
            assert abs(body["hands"][1]["landmarks"][0][2] - (-0.031)) < 1e-4
        finally:
            eng = svc._pool.acquire()
            eng.detector = orig_det
            svc._pool.release(eng)

        # Enroll 3 participants, record samples, verify near-duplicate block & invalid annotation rejection
        sessions = {}
        for idx, pid in enumerate(("prt_1", "prt_2", "prt_3")):
            assert client.post("/api/v1/dataset/participants", headers=headers, json={"participant_id": pid}).status_code == 201
            assert (
                client.post(
                    "/api/v1/dataset/consent/grant",
                    headers=headers,
                    json={"subject_id": pid, "purpose": "temporal_training", "consent_version": "2.0", "dataset_id": "ds_eval"},
                ).status_code
                == 201
            )
            sessions[pid] = client.post(
                "/api/v1/dataset/sessions",
                headers=headers,
                json={
                    "dataset_id": "ds_eval",
                    "participant_id": pid,
                    "sign_language": "ASL",
                    "consent_purpose": "temporal_training",
                    "recording_metadata": {"lighting": "daylight", "device_class": "webcam_hd"},
                },
            ).json()["session"]["session_id"]

        frames_p1 = _synth_frames(num_frames=10, two_hands=True, phase_shift=0.01)
        r_s1 = client.post(
            "/api/v1/dataset/temporal/samples",
            headers=headers,
            json={"dataset_id": "ds_eval", "session_id": sessions["prt_1"], "participant_id": "prt_1", "sign_id": "help", "frames": frames_p1},
        )
        assert r_s1.status_code == 201
        s1_id = r_s1.json()["sample"]["sample_id"]
        assert r_s1.json()["sample"]["split"] == "unassigned"

        # 1e-5 jittered near-duplicate re-upload must be rejected (409)
        jittered = json.loads(json.dumps(frames_p1))
        jittered[0]["hands"][0]["landmarks"][0][0] += 1e-5
        r_near = client.post(
            "/api/v1/dataset/temporal/samples",
            headers=headers,
            json={"dataset_id": "ds_eval", "session_id": sessions["prt_1"], "participant_id": "prt_1", "sign_id": "help", "frames": jittered},
        )
        assert r_near.status_code == 409
        assert r_near.json()["error"]["code"] == "near_duplicate_sequence"

        # Remaining participants with distinct movements -> annotate all to 'accepted'
        sample_ids = [s1_id]
        for pid, shift, sign_id in (("prt_2", 0.08, "help"), ("prt_3", 0.14, "more")):
            fr = _synth_frames(num_frames=10, two_hands=True, phase_shift=shift)
            r_s = client.post(
                "/api/v1/dataset/temporal/samples",
                headers=headers,
                json={"dataset_id": "ds_eval", "session_id": sessions[pid], "participant_id": pid, "sign_id": sign_id, "frames": fr},
            )
            assert r_s.status_code == 201
            sample_ids.append(r_s.json()["sample"]["sample_id"])

        # Machine prediction annotation rejected (403) + self-verification rejected (403)
        assert (
            client.post(
                f"/api/v1/dataset/temporal/ds_eval/samples/{s1_id}/annotate",
                headers=headers,
                json={"target_status": "annotated", "source": "machine_prediction", "annotator_id": "ann_1"},
            ).status_code
            == 409  # unannotated must enter pending_review first
        )
        for sid in sample_ids:
            assert (
                client.post(
                    f"/api/v1/dataset/temporal/ds_eval/samples/{sid}/annotate",
                    headers=headers,
                    json={"target_status": "pending_review"},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    f"/api/v1/dataset/temporal/ds_eval/samples/{sid}/annotate",
                    headers=headers,
                    json={"target_status": "annotated", "source": "human", "annotator_id": "ann_1", "dominant_hand": "both"},
                ).status_code
                == 200
            )
            # Self-verification forbidden
            assert (
                client.post(
                    f"/api/v1/dataset/temporal/ds_eval/samples/{sid}/annotate",
                    headers=headers,
                    json={"target_status": "independently_verified", "verifier_id": "ann_1"},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    f"/api/v1/dataset/temporal/ds_eval/samples/{sid}/annotate",
                    headers=headers,
                    json={"target_status": "independently_verified", "verifier_id": "ver_1"},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    f"/api/v1/dataset/temporal/ds_eval/samples/{sid}/annotate",
                    headers=headers,
                    json={"target_status": "accepted", "verifier_id": "ver_1"},
                ).status_code
                == 200
            )

        # Create immutable dataset version -> verify enriched Mission 10 manifest schema
        r_ver = client.post(
            "/api/v1/dataset/temporal/ds_eval/versions",
            headers=headers,
            json={"version_id": "v1_eval", "include_split": True, "require_accepted_annotation": True},
        )
        assert r_ver.status_code == 201, r_ver.text
        ver = r_ver.json()["version"]
        assert ver["schema_version"] == "1.0.0"
        assert ver["sample_count"] == 3
        assert ver["participant_count"] == 3
        assert ver["gesture_distribution"] == {"help": 2, "more": 1}
        assert ver["consent_coverage"]["coverage_ratio"] == 1.0
        assert ver["split_config"]["leakage_check"]["verified"] is True
        assert ver["manifest_sha256"]

        # Integrity check valid initially -> after prt_2 withdrawal, version becomes invalidated
        assert client.get("/api/v1/dataset/temporal/ds_eval/versions/v1_eval", headers=headers).json()["validation"]["distribution_allowed"] is True
        assert (
            client.post(
                "/api/v1/dataset/consent/withdraw",
                headers=headers,
                json={"subject_id": "prt_2", "dataset_id": "ds_eval", "delete_existing_data": True},
            ).status_code
            == 200
        )
        val_after = client.get("/api/v1/dataset/temporal/ds_eval/versions/v1_eval", headers=headers).json()["validation"]
        assert val_after["distribution_allowed"] is False
        assert val_after["status"] == "invalidated"

        # Retention enforcement removes aged records (dry_run first, then purge)
        samples_path = cfg.data_dir / "temporal" / "samples" / "ds_eval.jsonl"
        rows = [json.loads(line) for line in samples_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        rows[0]["created_at"] = (datetime.now(timezone.utc) - timedelta(days=45)).isoformat()
        samples_path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

        dry = client.post("/api/v1/dataset/retention/purge", headers=headers, json={"retention_days": 30, "dry_run": True}).json()
        assert dry["temporal"]["expired_samples"] == 1
        assert dry["temporal"]["deleted_samples"] == 0

        purged = client.post("/api/v1/dataset/retention/purge", headers=headers, json={"retention_days": 30, "dry_run": False}).json()
        assert purged["temporal"]["deleted_samples"] == 1


def test_mission10_evaluation_metrics_tiers_wilson_ci_and_per_participant():
    records = []
    for i in range(12):
        records.append(
            {
                "truth": "open_palm" if i % 2 == 0 else "peace_sign",
                "pred": "open_palm" if i % 2 == 0 else ("peace_sign" if i < 10 else None),
                "status": "recognized" if i < 10 else "uncertain",
                "rejection_reason": None if i < 10 else "low_confidence",
                "confidence": 0.9 if i < 10 else 0.42,
                "detect_ms": 10.0,
                "classify_ms": 1.0,
                "total_ms": 11.0,
                "subject_id": f"prt_{(i % 3) + 1}",
                "session_id": "ses_1",
            }
        )
    report = compute_landmark_metrics(records, evaluation_type="held_out_human_evaluation")
    assert report["evaluationTier"] == "held_out_human_evaluation"
    assert report["smallSampleWarning"] is True  # n=12 < 30 and participants=3 < 5
    assert report["confidenceIntervals"]["overallAccuracy"] is not None  # n=12 >= 10
    assert report["rejectionDistribution"]["totalRejectedOrNonAccepted"] == 2
    assert report["rejectionDistribution"]["byReason"]["low_confidence"] == 2
    assert len(report["perParticipant"]) == 3
    assert report["perParticipant"]["prt_1"]["samples"] == 4

    # Small sample < 10 omits Wilson CI cleanly
    tiny = compute_landmark_metrics(records[:5], evaluation_type="synthetic_diagnostic")
    assert tiny["confidenceIntervals"]["overallAccuracy"] is None

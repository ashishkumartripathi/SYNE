"""Mission 09 verification suite: 8-clause consent, withdrawal propagation, continuous & negative-class workflows, ASL/ISL isolation, boundary evaluation, and holistic fallback."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.dataset.consent import ConsentError
from app.dataset.provenance import ProvenanceStore
from app.dataset.temporal_store import HumanTemporalDatasetStore
from app.main import create_app
from app.recognition.linguistic_validation import LinguisticValidationLedger
from app.vision.holistic_detector import HolisticLandmarkExtractor
from test_vision import make_hand_landmarks
from training.evaluate_human_temporal import evaluate_and_train_human_temporal


def _app_settings(tmp_path: Path) -> Settings:
    src_models = Path(__file__).resolve().parent.parent / "models"
    dst_models = tmp_path / "models"
    if not dst_models.exists():
        shutil.copytree(src_models, dst_models)
    docs_dir = Path(__file__).resolve().parent.parent.parent / "docs"
    return Settings(
        model_dir=dst_models,
        data_dir=tmp_path / "data",
        docs_dir=docs_dir if docs_dir.is_dir() else None,
        enable_data_capture=True,
        operator_token="mission09-operator-secret",
        static_dir=None,
        log_json=False,
        log_level="CRITICAL",
        inference_workers=1,
    )


def _full_8_clauses(*, demo_usage: bool = False) -> dict[str, bool]:
    return {
        "recording_permission": True,
        "storage_and_processing": True,
        "commercial_model_training": True,
        "feature_extraction_and_landmarks": True,
        "research_and_evaluation": True,
        "withdrawal_procedure": True,
        "retention_and_deletion": True,
        "demonstration_usage": demo_usage,
    }


def _synthetic_frames(
    *,
    frame_count: int = 16,
    dx_step: float = 0.012,
    dy_step: float = 0.0,
    pause_mid: bool = False,
    seed_offset: float = 0.0,
) -> list[dict[str, Any]]:
    frames: list[dict[str, Any]] = []
    for i in range(frame_count):
        if pause_mid and 6 <= i <= 9:
            hands: list[dict[str, Any]] = []
        else:
            pts = make_hand_landmarks(
                {"index": True, "middle": True, "ring": False, "pinky": False},
                thumb_up=True,
                offset=(0.35 + seed_offset + dx_step * i, 0.62 + dy_step * i),
                angle_deg=(i * 2.0) + (seed_offset * 40.0),
            )
            pts[:, 0] = np.clip(pts[:, 0], 0.04, 0.96)
            pts[:, 1] = np.clip(pts[:, 1], 0.04, 0.96)
            hands = [
                {
                    "handedness": "Right",
                    "score": 0.94,
                    "landmarks": [[round(float(x), 5), round(float(y), 5), round(float(z), 5)] for x, y, z in pts],
                }
            ]
        frames.append(
            {
                "timestamp_ms": float(i * 90),
                "frame_width": 640,
                "frame_height": 480,
                "hands": hands,
                "pose": {
                    "shoulder_center": [0.5, 0.44],
                    "shoulder_width": 0.25,
                    "chin": [0.5, 0.29],
                    "chest": [0.5, 0.58],
                    "forehead": [0.5, 0.18],
                    "confidence": 0.9,
                },
                "non_manual": {
                    "brow_raise": 0.15,
                    "head_nod_vel": 0.03,
                    "head_shake_vel": 0.0,
                    "mouth_open": 0.05,
                    "confidence": 0.88,
                },
            }
        )
    return frames


def test_mission09_8clause_consent_and_withdrawal_cascade_api(tmp_path: Path) -> None:
    app = create_app(_app_settings(tmp_path))
    with TestClient(app) as client:
        headers = {"Authorization": "Bearer mission09-operator-secret"}

        # Disclosure exposes 8 required consent clauses & separates demo permission
        pol = client.get("/api/v1/dataset/consent/policy", headers=headers)
        assert pol.status_code == 200
        body = pol.json()
        assert body["noPreselectedConsent"] is True
        assert body["demonstrationPermissionSeparate"] is True
        assert len(body["requiredConsentClauses"]) == 8

        # Enroll pseudonymous participant
        assert client.post(
            "/api/v1/dataset/participants",
            headers=headers,
            json={"participant_id": "m09_signer_01", "preferred_hand": "right", "signer_proficiency": "native"},
        ).status_code == 201

        # Incomplete clauses rejected fail-closed
        bad_clauses = _full_8_clauses(demo_usage=False)
        bad_clauses["withdrawal_procedure"] = False
        r_bad = client.post(
            "/api/v1/dataset/consent/grant",
            headers=headers,
            json={
                "subject_id": "m09_signer_01",
                "purpose": "commercial_model_training",
                "dataset_id": "m09_asl_cohort",
                "consent_granted": True,
                "consent_clauses": bad_clauses,
                "require_all_clauses": True,
            },
        )
        assert r_bad.status_code == 403

        # Grant with all mandatory clauses & optional demonstration_usage=False
        r_ok = client.post(
            "/api/v1/dataset/consent/grant",
            headers=headers,
            json={
                "subject_id": "m09_signer_01",
                "purpose": "temporal_training",
                "dataset_id": "m09_asl_cohort",
                "consent_granted": True,
                "consent_clauses": _full_8_clauses(demo_usage=False),
                "require_all_clauses": True,
            },
        )
        assert r_ok.status_code == 201
        assert r_ok.json()["consent"]["consent_clauses"]["demonstration_usage"] is False

        # Register provenance & record sample link, then withdraw via API
        p_store = ProvenanceStore(app.state.settings.data_dir)
        p_store.register_source(
            source_id="m09_asl_src",
            dataset_name="M09 Synthetic Engineering Fixture",
            source_type="synthetic_ci_fixture",
            source_url="https://syne.local/m09",
            sign_language="ASL",
            dataset_scope="mixed",
            license_type="SyntheticFixture",
            licence_classification="COMMERCIAL_APPROVED",
            commercial_permission=True,
            model_weight_rights="commercial_weights_allowed",
            derivative_rights="fixture",
            consent_reference="M09-FIXTURE",
        )
        p_store.record_sample_provenance(
            source_id="m09_asl_src",
            sample_id="smp_wdr_1",
            signer_id="m09_signer_01",
            sign_language="ASL",
            feature_contract_id="syne.holistic_48d",
            feature_contract_version="1.1.0",
        )
        assert p_store.verify_training_provenance(["smp_wdr_1"])["allCleared"] is True

        # Withdraw consent -> deletes samples & cascades into ProvenanceStore immediately
        w_res = client.post(
            "/api/v1/dataset/consent/withdraw",
            headers=headers,
            json={
                "subject_id": "m09_signer_01",
                "reason": "participant_revoked",
                "delete_existing_data": True,
            },
        )
        assert w_res.status_code == 200
        assert w_res.json()["provenance_withdrawal"]["signer_id"] == "m09_signer_01"
        assert p_store.verify_training_provenance(["smp_wdr_1"])["allCleared"] is False

        # Hidden Mission 09 docs stay 404 on public /docs routes
        assert client.get("/docs/mission09/MISSION_09_FINAL_REPORT.md").status_code == 404


def test_mission09_continuous_negative_classes_and_boundary_eval_with_synthetic_fixture(tmp_path: Path) -> None:
    """Tests continuous boundaries, negative idle classes & promotion blocking cleanly using SYNTHETIC fixtures."""
    settings = _app_settings(tmp_path)
    t_store = HumanTemporalDatasetStore(settings)

    # 6 synthetic participants across ASL: isolated + continuous_multi_sign + rest_pose/non_sign_transition negative classes
    for idx in range(1, 7):
        pid = f"syn_m09_asl_{idx:02d}"
        t_store.consent.enroll_participant(participant_id=pid, preferred_hand="right", signer_proficiency="fluent", language_experience="ASL")
        t_store.consent.grant_consent(
            subject_id=pid,
            purpose="temporal_training",
            dataset_id="m09_cont_asl",
            consent_granted=True,
            consent_clauses=_full_8_clauses(demo_usage=False),
            require_all_clauses=True,
        )
        ses = t_store.create_session(dataset_id="m09_cont_asl", participant_id=pid, vocabulary_id="signary_19_ref", sign_language="ASL")

        specs = [
            ("hello", "signary_19_ref", "continuous_multi_sign", [{"label": "hello", "start_frame": 0, "end_frame": 5}, {"label": "hello", "start_frame": 10, "end_frame": 15}], True, 0.015, 0.005 * idx),
            ("thank_you", "signary_19_ref", "isolated", None, False, 0.008, 0.02 + 0.005 * idx),
            ("rest_pose", "negative_idle", "idle_negative", None, False, 0.0002, 0.05 + 0.005 * idx),
        ]
        for sign_id, vocab, seq_type, segs, pause_mid, dx, off in specs:
            fr = _synthetic_frames(frame_count=16, dx_step=dx, pause_mid=pause_mid, seed_offset=off)
            smp = t_store.add_temporal_sample(
                dataset_id="m09_cont_asl",
                session_id=ses["session_id"],
                participant_id=pid,
                sign_id=sign_id,
                vocabulary_id=vocab,
                sign_language="ASL",
                frames=fr,
                sequence_type=seq_type,
                segments=segs,
                pause_spans_ms=[{"start_ms": 540, "end_ms": 810}] if pause_mid else None,
            )
            t_store.annotate_sample(dataset_id="m09_cont_asl", sample_id=smp["sample_id"], target_status="pending_review", source="human", annotator_id="ann_01")
            t_store.annotate_sample(dataset_id="m09_cont_asl", sample_id=smp["sample_id"], target_status="annotated", source="human", annotator_id="ann_01", target_sign_id=sign_id, gloss_sequence=[sign_id.upper()], english_translation=f"Synthetic {sign_id}")
            t_store.annotate_sample(dataset_id="m09_cont_asl", sample_id=smp["sample_id"], target_status="independently_verified", source="human", verifier_id="ver_01", target_sign_id=sign_id)
            t_store.annotate_sample(dataset_id="m09_cont_asl", sample_id=smp["sample_id"], target_status="accepted", source="human", verifier_id="ver_01", target_sign_id=sign_id)

    # Without qualified linguistic reviews, promotion MUST be blocked
    rep = evaluate_and_train_human_temporal(
        settings=settings,
        dataset_id="m09_cont_asl",
        sign_language="ASL",
        output_dir=tmp_path / "m09_eval_out",
        register_and_promote=True,
    )
    assert rep["status"] == "evaluated"
    assert rep["linguisticValidated"] is False
    assert rep["promoted"] is False
    assert rep["splitSummary"]["leakageCheck"]["verified"] is True
    assert "landmark_core_baseline" in rep["models"]
    assert "hands_only_24x38d_extratrees" in rep["models"]
    assert "multimodal_sequence_extratrees_24x48d" in rep["models"]
    assert rep["continuousSigningEvaluation"]["evaluated"] is True
    assert rep["continuousSigningEvaluation"]["boundaryPrecision"] is not None
    assert rep["continuousSigningEvaluation"]["boundaryRecall"] is not None

    # Confirm ISL dataset stays strictly empty / isolated from ASL cohort
    isl_rep = evaluate_and_train_human_temporal(
        settings=settings,
        dataset_id="m09_cont_asl",
        sign_language="ISL",
        output_dir=tmp_path / "m09_eval_out",
    )
    assert isl_rep["status"] == "blocked_no_human_data"
    assert isl_rep["promoted"] is False
    _ = LinguisticValidationLedger


def test_mission09_holistic_graceful_fallback_without_pose_face_assets(tmp_path: Path) -> None:
    empty_models = tmp_path / "no_pose_face"
    empty_models.mkdir(parents=True)
    ext = HolisticLandmarkExtractor(empty_models)
    try:
        rgb = np.zeros((120, 160, 3), dtype=np.uint8)
        res_seq = ext.detect_rgb(rgb, timestamp_ms=10.0, parallel=False)
        res_par = ext.detect_rgb(rgb, timestamp_ms=20.0, parallel=True)
        assert res_seq.pose is None
        assert res_seq.non_manual is None
        assert res_seq.pose_model_loaded is False
        assert res_seq.face_model_loaded is False
        assert res_par.pose is None
        assert res_par.non_manual is None
    finally:
        ext.close()

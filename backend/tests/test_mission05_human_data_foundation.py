"""Mission 05 unit & integration tests for human dataset acquisition, QC, audit & evaluation."""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.dataset.acquisition import evaluate_dataset_licensing_gate, list_candidate_datasets
from app.dataset.quality import (
    QualityError,
    validate_sequence_structure,
    validate_video_container,
)
from app.dataset.store import DatasetError
from app.dataset.temporal_store import HumanTemporalDatasetStore
from app.main import create_app
from app.recognition.linguistic_validation import (
    LINGUISTIC_AXES,
    LinguisticValidationError,
    LinguisticValidationLedger,
)
from app.vision.hand_detector import DetectedHand
from app.vision.multimodal_sequence import (
    MultimodalFrameSample,
    NonManualSignalObservation,
    PoseAnchorObservation,
    extract_multimodal_sequence_tensor,
)
from test_vision import make_hand_landmarks
from training.evaluate_human_temporal import evaluate_and_train_human_temporal
from training.train_multimodal_sequence import check_human_training_readiness


def _app_settings(tmp_path: Path) -> Settings:
    src_models = Path(__file__).resolve().parent.parent / "models"
    dst_models = tmp_path / "models"
    if not dst_models.exists():
        shutil.copytree(src_models, dst_models)
    return Settings(
        model_dir=dst_models,
        data_dir=tmp_path / "data",
        enable_data_capture=True,
        operator_token="mission05-token",
        static_dir=None,
        log_json=False,
        log_level="CRITICAL",
        inference_workers=1,
    )


def _frames_payload(
    *,
    kind: str,
    dx_scale: float = 0.08,
    include_pose: bool = False,
    include_nms: bool = False,
    nms_brow: float = 0.0,
) -> list[dict]:
    frames: list[dict] = []
    for i in range(12):
        ts = 100.0 + i * 65.0
        if kind == "wave":
            offset_x = 0.45 + dx_scale * np.sin(i * 0.9)
            offset_y = 0.48
            pts = make_hand_landmarks(
                {"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True},
                offset=(offset_x, offset_y),
            )
            hands = [{"handedness": "Right", "score": 0.95, "landmarks": pts.tolist()}]
        elif kind == "where":
            offset_x = 0.52 + dx_scale * np.cos(i * 0.85)
            offset_y = 0.40
            pts = make_hand_landmarks(
                {"thumb": False, "index": True, "middle": False, "ring": False, "pinky": False},
                offset=(offset_x, offset_y),
            )
            hands = [{"handedness": "Right", "score": 0.94, "landmarks": pts.tolist()}]
        else:  # stationary_idle negative (vary resting hand offset slightly per participant)
            pts = make_hand_landmarks(
                {"thumb": False, "index": False, "middle": False, "ring": False, "pinky": False},
                offset=(0.45 + dx_scale, 0.70 + dx_scale * 0.25),
            )
            hands = [{"handedness": "Right", "score": 0.92, "landmarks": pts.tolist()}]
        item: dict = {"timestamp_ms": ts, "frame_width": 640, "frame_height": 480, "hands": hands}
        if include_pose:
            item["pose"] = {
                "shoulder_center": [0.50, 0.56],
                "shoulder_width": 0.34,
                "chin": [0.50, 0.32],
                "chest": [0.50, 0.60],
                "confidence": 0.91,
            }
        if include_nms:
            item["non_manual"] = {
                "brow_raise": nms_brow,
                "head_nod_vel": 0.05,
                "head_shake_vel": 0.04,
                "mouth_open": 0.1,
                "confidence": 0.90,
            }
        frames.append(item)
    return frames


def test_acquisition_catalog_blocks_non_commercial_datasets_for_product_use():
    asl = list_candidate_datasets(sign_language="ASL")
    isl = list_candidate_datasets(sign_language="ISL")
    assert any(d["dataset_key"] == "popsign_asl_v1" for d in asl)
    assert any(d["dataset_key"] == "include_isl" for d in isl)

    for key in ("wlasl", "ms_asl", "how2sign", "asl_citizen", "chicagofswild", "openasl", "cislr_isl", "isign_isl", "isl_csltr"):
        gate = evaluate_dataset_licensing_gate(key, purpose="product_training")
        assert gate["allowed"] is False
        assert gate["reason"] == "commercial_use_prohibited_by_license"

    popsign_gate = evaluate_dataset_licensing_gate("popsign_asl_v1", purpose="product_training")
    assert popsign_gate["allowed"] is True
    assert popsign_gate["requiresAttribution"] is True
    assert popsign_gate["hasContinuousSentences"] is False

    # INCLUDE allows CC-BY-4.0 commercially, but must fail closed when signer IDs are absent
    include_gate = evaluate_dataset_licensing_gate("include_isl", purpose="product_training")
    assert include_gate["allowed"] is False
    assert include_gate["reason"] == "missing_signer_id_provenance"


def test_dropout_safe_multimodal_resampling_does_not_drag_missing_hand_to_origin():
    raw_hand = make_hand_landmarks(
        {"thumb": True, "index": True, "middle": True, "ring": True, "pinky": True},
        offset=(0.55, 0.50),
    )
    samples: list[MultimodalFrameSample] = []
    for i in range(10):
        # Drop hand cleanly at frame 4 while valid hand holds around (0.55, 0.50)
        hands = () if i == 4 else (
            DetectedHand(
                landmarks=raw_hand,
                landmarks_px=raw_hand[:, :2] * np.array([640.0, 480.0], dtype=np.float32),
                handedness="Right",
                score=0.95,
            ),
        )
        samples.append(
            MultimodalFrameSample(
                timestamp_ms=i * 60.0,
                frame_width=640,
                frame_height=480,
                hands=hands,
                pose=PoseAnchorObservation(shoulder_center=(0.20, 0.55), shoulder_width=0.30, confidence=0.9),
                non_manual=None,
            )
        )
    bundle = extract_multimodal_sequence_tensor(samples, target_len=24)
    active = bundle.tensor[:, 0] > 0.5
    assert bool(np.any(~active)), "Expected dropped frame gap to stay discrete (presence == 0.0)"
    # Observed active frames stay anchored well away from (0, 0) without interpolation sag
    assert float(np.min(bundle.tensor[active, 1])) > 1.5
    assert bundle.modality_audit["poseAnchorsGenuinelyCaptured"] is True
    assert bundle.modality_audit["nonManualSignalsGenuinelyCaptured"] is False


def test_corrupt_video_and_sequence_boundaries_validation():
    with pytest.raises(QualityError) as empty_exc:
        validate_video_container(b"")
    assert empty_exc.value.code == "corrupt_or_empty_video"

    with pytest.raises(QualityError) as bad_hdr:
        validate_video_container(b"NOT_A_VALID_VIDEO_HEADER_" * 3)
    assert bad_hdr.value.code == "corrupt_video_container"

    mp4_valid = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 48
    assert validate_video_container(mp4_valid)["container"] == "mp4_mov"

    struct = validate_sequence_structure(
        frame_count=20,
        sequence_type="continuous_multi_sign",
        segments=[
            {"sign_id": "hello", "start_frame": 0, "end_frame": 8, "is_repetition": False},
            {"sign_id": "hello", "start_frame": 11, "end_frame": 19, "is_repetition": True, "pause_before_ms": 200.0},
        ],
        pause_spans_ms=[{"start_ms": 500.0, "end_ms": 700.0}],
        transition_spans=[{"from_sign": "hello", "to_sign": "hello", "start_frame": 9, "end_frame": 10}],
        two_hand_interaction="none",
        posture_spatial_tags=["neutral_space"],
    )
    assert len(struct["segments"]) == 2
    assert struct["segments"][1]["is_repetition"] is True


def test_disagreement_blocking_qc_report_and_human_eval_fails_closed(tmp_path: Path):
    settings = _app_settings(tmp_path)
    empty_eval = evaluate_and_train_human_temporal(
        settings=settings,
        dataset_id="nonexistent_asl",
        sign_language="ASL",
        output_dir=tmp_path / "out_empty",
    )
    assert empty_eval["status"] == "blocked_no_human_data"
    assert empty_eval["humanValidated"] is False
    assert empty_eval["promoted"] is False

    readiness_empty = check_human_training_readiness(
        data_dir=settings.data_dir,
        dataset_id="nonexistent_asl",
        sign_language="ASL",
    )
    assert readiness_empty["ready"] is False
    assert readiness_empty["reason"] == "no_consented_human_temporal_dataset"

    app = create_app(settings)
    headers = {"Authorization": "Bearer mission05-token"}
    with TestClient(app) as client:
        cat_resp = client.get("/api/v1/dataset/acquisition-catalog?sign_language=ASL", headers=headers)
        assert cat_resp.status_code == 200
        assert len(cat_resp.json()["datasets"]) >= 5

    store = HumanTemporalDatasetStore(settings)
    store.consent.enroll_participant(participant_id="p_disagree_01")
    store.consent.grant_consent(
        subject_id="p_disagree_01",
        purpose="temporal_training",
        consent_version="1.0",
        dataset_id="asl_disagree_ds",
    )
    store.create_session(
        dataset_id="asl_disagree_ds",
        participant_id="p_disagree_01",
        session_id="ses_disagree",
        sign_language="ASL",
        vocabulary_id="custom",
    )
    rec = store.add_temporal_sample(
        dataset_id="asl_disagree_ds",
        session_id="ses_disagree",
        participant_id="p_disagree_01",
        sign_id="hello",
        vocabulary_id="custom",
        sign_language="ASL",
        frames=_frames_payload(kind="wave", include_pose=True, include_nms=True, nms_brow=0.6),
    )
    assert rec["modality_provenance"]["pose_anchors_captured"] is True
    assert rec["modality_provenance"]["facial_nms_captured"] is True

    store.annotate_sample(
        dataset_id="asl_disagree_ds",
        sample_id=rec["sample_id"],
        target_status="pending_review",
        annotator_id="ann_1",
    )
    store.annotate_sample(
        dataset_id="asl_disagree_ds",
        sample_id=rec["sample_id"],
        target_status="annotated",
        annotator_id="ann_1",
        target_sign_id="hello",
    )
    # Verifier submits conflicting sign label -> auto-disputed & blocked from accepted
    disputed = store.annotate_sample(
        dataset_id="asl_disagree_ds",
        sample_id=rec["sample_id"],
        target_status="independently_verified",
        verifier_id="ver_2",
        target_sign_id="goodbye",
    )
    assert disputed["annotation"]["status"] == "pending_review"
    assert disputed["annotation"]["disagreement_flag"] is True

    with pytest.raises(DatasetError) as acc_err:
        store.annotate_sample(
            dataset_id="asl_disagree_ds",
            sample_id=rec["sample_id"],
            target_status="accepted",
            verifier_id="ver_2",
        )
    assert acc_err.value.code == "annotation_disagreement"

    qc = store.compute_qc_report("asl_disagree_ds")
    assert qc["annotation_disagreement_count"] == 1
    assert any("unresolved_annotation_disagreements" in b for b in qc["promotion_blockers"])
    assert check_human_training_readiness(
        data_dir=settings.data_dir,
        dataset_id="asl_disagree_ds",
        sign_language="ASL",
    )["ready"] is False


def test_human_temporal_evaluation_pipeline_with_negative_idle_and_unseen_signers(tmp_path: Path):
    settings = _app_settings(tmp_path)
    store = HumanTemporalDatasetStore(settings)
    ds_id = "asl_human_sim_ds"

    # Build 6 distinct pseudonymous participants with wave, where, and stationary_idle classes
    for idx in range(1, 7):
        pid = f"hum_p_{idx:02d}"
        store.consent.enroll_participant(participant_id=pid)
        store.consent.grant_consent(
            subject_id=pid,
            purpose="temporal_training",
            consent_version="1.0",
            dataset_id=ds_id,
        )
        sid = f"ses_{idx:02d}"
        store.create_session(
            dataset_id=ds_id,
            participant_id=pid,
            session_id=sid,
            vocabulary_id="custom",
            sign_language="ASL",
            recording_metadata={"lighting": "indoor_even" if idx % 2 == 0 else "daylight"},
        )
        for cls_name, kind, seq_t, vocab in (
            ("hello_wave", "wave", "isolated", "custom"),
            ("where_point", "where", "continuous_multi_sign", "custom"),
            ("stationary_idle", "idle", "idle_negative", "negative_idle"),
        ):
            rec = store.add_temporal_sample(
                dataset_id=ds_id,
                session_id=sid,
                participant_id=pid,
                sign_id=cls_name,
                vocabulary_id=vocab,
                sign_language="ASL",
                sequence_type=seq_t,
                segments=[{"sign_id": cls_name, "start_frame": 0, "end_frame": 11}] if seq_t == "continuous_multi_sign" else None,
                frames=_frames_payload(
                    kind=kind,
                    dx_scale=0.07 + idx * 0.004,
                    include_pose=True,
                    include_nms=True,
                ),
            )
            store.annotate_sample(dataset_id=ds_id, sample_id=rec["sample_id"], target_status="pending_review", annotator_id="ann_a")
            store.annotate_sample(dataset_id=ds_id, sample_id=rec["sample_id"], target_status="annotated", annotator_id="ann_a")
            store.annotate_sample(dataset_id=ds_id, sample_id=rec["sample_id"], target_status="independently_verified", verifier_id="ver_b")
            store.annotate_sample(dataset_id=ds_id, sample_id=rec["sample_id"], target_status="accepted", verifier_id="ver_b")

    report = evaluate_and_train_human_temporal(
        settings=settings,
        dataset_id=ds_id,
        sign_language="ASL",
        output_dir=tmp_path / "eval_out",
        seed=42,
        register_and_promote=True,
    )
    assert report["status"] == "evaluated"
    assert report["splitSummary"]["leakageCheck"]["verified"] is True
    assert report["linguisticValidated"] is False
    assert report["promoted"] is False  # blocked until qualified linguistic reviewers validate ASL!
    assert "negativeClassFalseAcceptRate" in report["models"][report["selectedModel"]]
    assert report["continuousSigningEvaluation"]["evaluated"] is True


def test_linguistic_validation_ledger_requires_qualified_signers_per_language(tmp_path: Path):
    ledger = LinguisticValidationLedger(tmp_path / "data")
    summary_empty = ledger.summarize_language_validation("ISL")
    assert summary_empty["linguisticValidated"] is False
    assert "no_qualified_human_linguistic_review_conducted" in summary_empty["blockers"]

    axes = {axis: {"score": 5, "passed": True, "note": "Verified"} for axis in LINGUISTIC_AXES}
    with pytest.raises(LinguisticValidationError) as exc:
        ledger.submit_review(
            review_id="rev_01",
            sign_language="ASL",
            reviewer_id="eng_01",
            qualification_tier="software_engineer",
            specimen_id="spec_01",
            raw_gloss_tokens=["HELLO", "HOW_YOU"],
            translated_sentence="Hello, how are you?",
            axis_scores=axes,
        )
    assert exc.value.code == "unqualified_linguistic_reviewer"

    saved = ledger.submit_review(
        review_id="rev_02",
        sign_language="ASL",
        reviewer_id="linguist_01",
        qualification_tier="deaf_native_signer",
        specimen_id="spec_01",
        raw_gloss_tokens=["TOMORROW", "ME", "WORK", "GO"],
        translated_sentence="Tomorrow I will go to work.",
        axis_scores=axes,
    )
    assert saved["overallPassed"] is True
    assert ledger.summarize_language_validation("ISL")["reviewCount"] == 0

"""Mission 07 unit & integration tests: commercial licensing, provenance, streaming video ingestion, linguistic separation, readiness gates, and privacy."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.dataset.acquisition import (
    LICENCE_CLASSIFICATIONS,
    evaluate_dataset_licensing_gate,
    list_candidate_datasets,
)
from app.dataset.provenance import ProvenanceStore
from app.dataset.store import DatasetError
from app.dataset.temporal_store import HumanTemporalDatasetStore
from app.dataset.video_ingestion import (
    IngestionConfig,
    VideoIngestionError,
    VideoIngestionPipeline,
)
from app.main import create_app
from app.recognition.linguistic_validation import LinguisticValidationLedger
from app.vision.hand_detector import DetectedHand, HandObservation
from app.vision.holistic_detector import HolisticExtractionResult
from test_vision import make_hand_landmarks
from training.evaluate_human_temporal import assess_training_readiness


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
        operator_token="mission07-operator-secret",
        static_dir=None,
        log_json=False,
        log_level="CRITICAL",
        inference_workers=1,
    )


def _write_synthetic_mp4(
    path: Path,
    *,
    frame_count: int = 16,
    width: int = 160,
    height: int = 120,
    fps: float = 20.0,
    seed_val: int = 0,
) -> Path:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (width, height))
    assert writer.isOpened(), "OpenCV mp4v VideoWriter failed to open"
    try:
        for idx in range(frame_count):
            frame = np.zeros((height, width, 3), dtype=np.uint8)
            cx = 30 + (idx * 4 + seed_val * 7) % 100
            cy = 40 + (seed_val * 5) % 50
            color = (220, int((130 + seed_val * 13) % 255), int((90 + seed_val * 19) % 255))
            cv2.circle(frame, (cx, cy), 18, color, -1)
            writer.write(frame)
    finally:
        writer.release()
    assert path.is_file() and path.stat().st_size > 200
    return path


class _DeterministicHandDetector:
    def __init__(
        self,
        *,
        fail_on_call: int | None = None,
        empty_frames: set[int] | None = None,
        shift_x: float = 0.0,
        shift_y: float = 0.0,
        angle_deg: float = 0.0,
        spread: float = 0.08,
    ) -> None:
        self.calls = 0
        self.fail_on_call = fail_on_call
        self.empty_frames = empty_frames or set()
        self.shift_x = shift_x
        self.shift_y = shift_y
        self.angle_deg = angle_deg
        self.spread = spread

    def detect(self, rgb: np.ndarray) -> HandObservation:
        idx = self.calls
        self.calls += 1
        if self.fail_on_call is not None and idx == self.fail_on_call:
            raise RuntimeError("injected detector failure")
        if idx in self.empty_frames:
            return HandObservation(present=False, hand_count=0, hands=())
        pts = make_hand_landmarks(
            {"index": True, "middle": True, "ring": False, "pinky": False},
            thumb_up=True,
            spread=self.spread,
            angle_deg=self.angle_deg + (idx * 2.5),
            offset=(0.38 + self.shift_x + (0.006 * idx), 0.65 + self.shift_y - (0.004 * idx)),
        ).copy()
        pts[:, 0] = np.clip(pts[:, 0], 0.02, 0.98)
        pts[:, 1] = np.clip(pts[:, 1], 0.02, 0.98)
        h, w = rgb.shape[:2]
        px = np.column_stack([pts[:, 0] * w, pts[:, 1] * h]).astype(np.float32)
        hand = DetectedHand(landmarks=pts, landmarks_px=px, handedness="Right", score=0.96)
        return HandObservation(present=True, hand_count=1, landmarks=pts, landmarks_px=px, handedness="Right", score=0.96, hands=(hand,))


class _DeterministicHolisticExtractor:
    def detect_rgb(self, rgb: np.ndarray, *, timestamp_ms: float | None = None, session_key: str = "default") -> HolisticExtractionResult:
        _ = (rgb, timestamp_ms, session_key)
        return HolisticExtractionResult(
            pose={
                "shoulder_center": [0.5, 0.42],
                "shoulder_width": 0.24,
                "chin": [0.5, 0.28],
                "chest": [0.5, 0.56],
                "forehead": [0.5, 0.16],
                "confidence": 0.91,
            },
            non_manual={
                "brow_raise": 0.18,
                "head_nod_vel": 0.02,
                "head_shake_vel": 0.01,
                "mouth_open": 0.08,
                "confidence": 0.89,
            },
            pose_latency_ms=1.2,
            face_latency_ms=1.1,
            pose_model_loaded=True,
            face_model_loaded=True,
        )


def _enroll_and_start_session(
    t_store: HumanTemporalDatasetStore,
    *,
    dataset_id: str,
    participant_id: str,
    sign_language: str = "ASL",
    vocabulary_id: str = "signary_19_ref",
) -> str:
    t_store.consent.enroll_participant(
        participant_id=participant_id,
        preferred_hand="right",
        signer_proficiency="fluent",
        language_experience=sign_language,
    )
    t_store.consent.grant_consent(
        subject_id=participant_id,
        purpose="temporal_training",
        dataset_id=dataset_id,
        consent_granted=True,
    )
    ses = t_store.create_session(
        dataset_id=dataset_id,
        participant_id=participant_id,
        vocabulary_id=vocabulary_id,
        sign_language=sign_language,
    )
    return ses["session_id"]


def _register_approved_source(p_store: ProvenanceStore, source_id: str = "syne_first_party_asl", sign_language: str = "ASL") -> None:
    p_store.register_source(
        source_id=source_id,
        dataset_name=f"SYNE Internal Consented Cohort ({sign_language})",
        source_type="first_party_consent",
        source_url="https://syne.local/cohorts/internal",
        sign_language=sign_language,
        dataset_scope="mixed",
        license_type="SYNE First-Party Commercial Consent v1",
        licence_classification="COMMERCIAL_APPROVED",
        commercial_permission=True,
        model_weight_rights="commercial_weights_allowed",
        derivative_rights="full_commercial_rights",
        attribution_required=False,
        consent_reference="CONSENT-COHORT-2026-01",
        acquisition_date="2026-12-08",
    )


# ---------------------------------------------------------------------------
# 1. Licence & Provenance Policy Tests
# ---------------------------------------------------------------------------


def test_catalog_exposes_all_seven_classifications_and_blocks_noncommercial_sources() -> None:
    assert len(LICENCE_CLASSIFICATIONS) == 7
    catalog = {row["dataset_key"]: row for row in list_candidate_datasets()}
    assert catalog["popsign_asl_v1"]["commercial_classification"] == "COMMERCIAL_CONDITIONAL"
    assert catalog["include_isl"]["commercial_classification"] == "PROVENANCE_INSUFFICIENT"
    assert catalog["how2sign"]["commercial_classification"] == "NON_COMMERCIAL"
    assert catalog["asllvd"]["commercial_classification"] == "RESEARCH_ONLY"
    assert catalog["fdmse_isl"]["commercial_classification"] == "RESTRICTED_ACCESS"
    assert catalog["youtube_sl_25"]["commercial_classification"] == "LICENCE_UNCLEAR"
    assert catalog["islrtc_dictionary"]["commercial_classification"] == "LICENCE_UNCLEAR"

    for blocked_key in ("wlasl", "ms_asl", "how2sign", "asl_citizen", "asllvd", "youtube_sl_25", "fdmse_isl", "cislr_isl", "isign_isl", "isl_csltr", "islrtc_dictionary", "unknown_xyz"):
        gate = evaluate_dataset_licensing_gate(blocked_key, purpose="commercial_training")
        assert gate["allowed"] is False, f"{blocked_key} must fail closed"

    # INCLUDE stays blocked without verified signer_id column
    inc_gate = evaluate_dataset_licensing_gate("include_isl", purpose="product_training")
    assert inc_gate["allowed"] is False
    assert inc_gate["reason"] == "missing_signer_id_provenance"

    # PopSign conditional gate passes when attribution metadata inspected
    pop_gate = evaluate_dataset_licensing_gate("popsign_asl_v1", purpose="product_training")
    assert pop_gate["allowed"] is True
    assert pop_gate["requiresAttribution"] is True
    assert pop_gate["hasContinuousSentences"] is False


def test_provenance_engine_six_gates_and_withdrawal_cascade(tmp_path: Path) -> None:
    p_store = ProvenanceStore(tmp_path)

    # Unregistered fails closed
    d0 = p_store.evaluate_admission("unregistered_ds", signer_id="signer_01")
    assert d0["allowed"] is False
    assert "source_registered" in d0["failedChecks"]

    # Research-only blocked
    p_store.register_source(
        source_id="research_only_ds",
        dataset_name="Research Pack",
        source_type="licensed_partner",
        source_url="https://example.org/research",
        sign_language="ISL",
        license_type="Academic-Only",
        licence_classification="RESEARCH_ONLY",
        commercial_permission=False,
        model_weight_rights="prohibited_commercial",
        derivative_rights="research_only",
        consent_reference="ACAD-1",
    )
    d1 = p_store.evaluate_admission("research_only_ds", signer_id="signer_01")
    assert d1["allowed"] is False
    assert "licence_classification" in d1["failedChecks"]

    # Conditional attribution missing acknowledgement fails, passes with ack
    p_store.register_source(
        source_id="ccby_asl_cohort",
        dataset_name="PopSign Subset",
        source_type="public_commercial_conditional",
        source_url="https://signdata.cc.gatech.edu/",
        sign_language="ASL",
        license_type="CC-BY-4.0",
        licence_classification="COMMERCIAL_CONDITIONAL",
        commercial_permission=True,
        model_weight_rights="commercial_weights_allowed_with_attribution",
        derivative_rights="cc-by-4.0",
        attribution_required=True,
        attribution_text="Georgia Tech PopSign ASL v1.0 (CC-BY-4.0)",
        consent_reference="GT-IRB-2023",
    )
    d2 = p_store.evaluate_admission("ccby_asl_cohort", signer_id="signer_01", attribution_acknowledged=False)
    assert d2["allowed"] is False
    assert "attribution_acknowledged" in d2["failedChecks"]

    d3 = p_store.evaluate_admission("ccby_asl_cohort", signer_id="signer_01", attribution_acknowledged=True)
    assert d3["allowed"] is True

    rec = p_store.record_sample_provenance(
        source_id="ccby_asl_cohort",
        sample_id="smp_01",
        signer_id="signer_01",
        sign_language="ASL",
        feature_contract_id="syne.holistic_48d",
        feature_contract_version="1.1.0",
        attribution_acknowledged=True,
    )
    assert rec.status == "active"
    audit_ok = p_store.verify_training_provenance(["smp_01"])
    assert audit_ok["allCleared"] is True
    assert "Georgia Tech PopSign ASL v1.0 (CC-BY-4.0)" in audit_ok["requiredAttributions"]

    # Participant withdrawal cascades immediately
    p_store.withdraw_participant("signer_01", reason="participant_erasure")
    audit_after_pw = p_store.verify_training_provenance(["smp_01"])
    assert audit_after_pw["allCleared"] is False
    assert audit_after_pw["blockedSamples"][0]["reason"] == "participant_withdrawn"

    # Source withdrawal cascades immediately
    p_store.withdraw_source("ccby_asl_cohort", reason="license_revoked")
    assert p_store.evaluate_admission("ccby_asl_cohort", signer_id="signer_02", attribution_acknowledged=True)["allowed"] is False


def test_provenance_rejects_pii_and_emails(tmp_path: Path) -> None:
    p_store = ProvenanceStore(tmp_path)
    with pytest.raises(ValueError):
        p_store.register_source(
            source_id="pii_bad_src",
            dataset_name="Cohort by jane.doe@example.com",
            source_type="first_party_consent",
            source_url="https://syne.local/p",
            sign_language="ASL",
            license_type="FirstParty",
            licence_classification="COMMERCIAL_APPROVED",
            commercial_permission=True,
            model_weight_rights="commercial_weights_allowed",
            derivative_rights="full",
        )


# ---------------------------------------------------------------------------
# 2. Streaming Video Ingestion Tests
# ---------------------------------------------------------------------------


def test_video_ingestion_streaming_resumable_and_missing_frames_preserved(tmp_path: Path) -> None:
    settings = _app_settings(tmp_path)
    t_store = HumanTemporalDatasetStore(settings)
    p_store = ProvenanceStore(settings.data_dir)
    _register_approved_source(p_store, "syne_asl_video_src", "ASL")
    session_id = _enroll_and_start_session(t_store, dataset_id="asl_vid_ds", participant_id="p_asl_01", sign_language="ASL")

    mp4 = _write_synthetic_mp4(tmp_path / "hello_asl.mp4", frame_count=16)
    detector = _DeterministicHandDetector(empty_frames={3, 10})
    pipeline = VideoIngestionPipeline(
        temporal_store=t_store,
        provenance_store=p_store,
        hand_detector=detector,  # type: ignore[arg-type]
        holistic_extractor=_DeterministicHolisticExtractor(),  # type: ignore[arg-type]
    )

    res1 = pipeline.ingest_video_file(
        video_path=mp4,
        dataset_id="asl_vid_ds",
        source_id="syne_asl_video_src",
        signer_id="p_asl_01",
        session_id=session_id,
        sign_id="hello",
        sign_language="ASL",
        auto_proposed_label="hello",
        machine_confidence=0.84,
        config=IngestionConfig(batch_size=4, prefer_gpu=False, resume=True),
    )
    assert res1.status == "ingested"
    assert res1.frames_decoded == 16
    assert res1.frames_sampled == 16
    assert res1.valid_hand_frames == 14  # Frames 3 and 10 had zero detected hands — preserved honestly
    assert res1.pose_frames == 16
    assert res1.nms_frames == 16
    assert res1.execution_mode == "cpu_explicit"
    assert res1.annotation_status == "unannotated"

    saved = t_store.get_sample("asl_vid_ds", res1.sample_id, include_frames=True)  # type: ignore[arg-type]
    assert saved["annotation"]["status"] == "unannotated"
    assert saved["annotation"]["auto_proposed_label"] == "hello"
    assert saved["annotation"]["human_reviewed_label"] is None
    assert saved["sequence"]["frames"][3]["hands"] == []
    assert mp4.exists()

    # Resumable re-run skips duplicate work cleanly
    res2 = pipeline.ingest_video_file(
        video_path=mp4,
        dataset_id="asl_vid_ds",
        source_id="syne_asl_video_src",
        signer_id="p_asl_01",
        session_id=session_id,
        sign_id="hello",
        sign_language="ASL",
        config=IngestionConfig(batch_size=4, prefer_gpu=False, resume=True),
    )
    assert res2.status == "skipped_already_processed"
    assert res2.sample_id == res1.sample_id

    # resume=False rejects duplicate video SHA-256
    with pytest.raises(VideoIngestionError) as dup_exc:
        pipeline.ingest_video_file(
            video_path=mp4,
            dataset_id="asl_vid_ds",
            source_id="syne_asl_video_src",
            signer_id="p_asl_01",
            session_id=session_id,
            sign_id="hello",
            sign_language="ASL",
            config=IngestionConfig(batch_size=4, resume=False),
        )
    assert dup_exc.value.code == "duplicate_video_content"


def test_video_ingestion_failure_modes_and_optional_cleanup(tmp_path: Path) -> None:
    settings = _app_settings(tmp_path)
    t_store = HumanTemporalDatasetStore(settings)
    p_store = ProvenanceStore(settings.data_dir)
    _register_approved_source(p_store, "syne_asl_err_src", "ASL")
    session_id = _enroll_and_start_session(t_store, dataset_id="asl_err_ds", participant_id="p_err_01", sign_language="ASL")

    pipeline = VideoIngestionPipeline(
        temporal_store=t_store,
        provenance_store=p_store,
        hand_detector=_DeterministicHandDetector(),  # type: ignore[arg-type]
        holistic_extractor=_DeterministicHolisticExtractor(),  # type: ignore[arg-type]
    )

    # Unsupported extension
    bad_ext = tmp_path / "clip.txt"
    bad_ext.write_text("not video" * 30, encoding="utf-8")
    with pytest.raises(VideoIngestionError) as e_ext:
        pipeline.ingest_video_file(
            video_path=bad_ext,
            dataset_id="asl_err_ds",
            source_id="syne_asl_err_src",
            signer_id="p_err_01",
            session_id=session_id,
            sign_id="hello",
            sign_language="ASL",
        )
    assert e_ext.value.code == "invalid_video_format"

    # Corrupt container
    corrupt_mp4 = tmp_path / "corrupt.mp4"
    corrupt_mp4.write_bytes(b"\x00\x01corruptbytes" * 40)
    with pytest.raises(VideoIngestionError) as e_cor:
        pipeline.ingest_video_file(
            video_path=corrupt_mp4,
            dataset_id="asl_err_ds",
            source_id="syne_asl_err_src",
            signer_id="p_err_01",
            session_id=session_id,
            sign_id="hello",
            sign_language="ASL",
        )
    assert e_cor.value.code == "corrupt_video_container"

    # Language separation mismatch (ISL sample under ASL source)
    real_mp4 = _write_synthetic_mp4(tmp_path / "cleanup.mp4", frame_count=12)
    with pytest.raises(VideoIngestionError) as e_lang:
        pipeline.ingest_video_file(
            video_path=real_mp4,
            dataset_id="asl_err_ds",
            source_id="syne_asl_err_src",
            signer_id="p_err_01",
            session_id=session_id,
            sign_id="hello",
            sign_language="ISL",
        )
    assert e_lang.value.code == "sign_language_mismatch"

    # Feature contract mismatch
    with pytest.raises(VideoIngestionError) as e_fc:
        pipeline.ingest_video_file(
            video_path=real_mp4,
            dataset_id="asl_err_ds",
            source_id="syne_asl_err_src",
            signer_id="p_err_01",
            session_id=session_id,
            sign_id="hello",
            sign_language="ASL",
            config=IngestionConfig(feature_contract_id="syne.invalid_contract"),
        )
    assert e_fc.value.code == "feature_contract_mismatch"

    # Extraction runtime failure leaves zero leaked samples
    failing_pipe = VideoIngestionPipeline(
        temporal_store=t_store,
        provenance_store=p_store,
        hand_detector=_DeterministicHandDetector(fail_on_call=2),  # type: ignore[arg-type]
        holistic_extractor=_DeterministicHolisticExtractor(),  # type: ignore[arg-type]
    )
    with pytest.raises(VideoIngestionError) as e_det:
        failing_pipe.ingest_video_file(
            video_path=real_mp4,
            dataset_id="asl_err_ds",
            source_id="syne_asl_err_src",
            signer_id="p_err_01",
            session_id=session_id,
            sign_id="hello",
            sign_language="ASL",
        )
    assert e_det.value.code == "landmark_extraction_failed"
    assert t_store.load_samples("asl_err_ds") == []

    # Clean success with raw video deletion after verified extraction
    res_del = pipeline.ingest_video_file(
        video_path=real_mp4,
        dataset_id="asl_err_ds",
        source_id="syne_asl_err_src",
        signer_id="p_err_01",
        session_id=session_id,
        sign_id="hello",
        sign_language="ASL",
        config=IngestionConfig(delete_raw_video_after_extraction=True),
    )
    assert res_del.raw_video_deleted is True
    assert not real_mp4.exists()


# ---------------------------------------------------------------------------
# 3. Linguistic Separation, Disagreement & Training Readiness Gates
# ---------------------------------------------------------------------------


def test_linguistic_annotation_separation_and_training_readiness_all_11_gates(tmp_path: Path) -> None:
    settings = _app_settings(tmp_path)
    t_store = HumanTemporalDatasetStore(settings)
    p_store = ProvenanceStore(settings.data_dir)
    _register_approved_source(p_store, "syne_ready_asl", "ASL")

    # Empty dataset readiness fails closed
    empty_r = assess_training_readiness(settings=settings, dataset_id="missing_ds", sign_language="ASL")
    assert empty_r["readyForTraining"] is False
    assert empty_r["humanValidated"] is False
    assert empty_r["linguisticValidated"] is False
    assert empty_r["promoted"] is False

    # Enroll 6 distinct consented signers and ingest distinct classes + continuous + idle_negative
    pipeline = VideoIngestionPipeline(
        temporal_store=t_store,
        provenance_store=p_store,
        hand_detector=_DeterministicHandDetector(),  # type: ignore[arg-type]
        holistic_extractor=_DeterministicHolisticExtractor(),  # type: ignore[arg-type]
    )

    sample_meta: list[tuple[str, str, str]] = []
    # 6 signers across hello, thank_you, yes, plus continuous_multi_sign & negative_idle
    classes_plan = [
        ("hello", "signary_19_ref", "isolated"),
        ("thank_you", "signary_19_ref", "continuous_multi_sign"),
        ("stationary_idle", "negative_idle", "idle_negative"),
    ]
    for s_idx in range(1, 7):
        pid = f"asl_signer_{s_idx:02d}"
        ses_id = _enroll_and_start_session(t_store, dataset_id="asl_cohort_01", participant_id=pid, sign_language="ASL")
        for c_idx, (sign_id, vocab_id, seq_type) in enumerate(classes_plan):
            # Unique video geometry and per-signer/class trajectory so hashes remain unique
            vid = tmp_path / f"v_{s_idx}_{c_idx}.mp4"
            _write_synthetic_mp4(vid, frame_count=12 + ((s_idx + c_idx) % 4), seed_val=s_idx * 10 + c_idx)
            pipeline.hand_detector = _DeterministicHandDetector(
                shift_x=0.015 * s_idx,
                shift_y=0.02 * c_idx,
                angle_deg=(c_idx * 18.0) + (s_idx * 4.0),
                spread=0.06 + (0.015 * c_idx),
            )  # type: ignore[assignment]
            res = pipeline.ingest_video_file(
                video_path=vid,
                dataset_id="asl_cohort_01",
                source_id="syne_ready_asl",
                signer_id=pid,
                session_id=ses_id,
                sign_id=sign_id,
                sign_language="ASL",
                vocabulary_id=vocab_id,
                sequence_type=seq_type,
                config=IngestionConfig(batch_size=4),
            )
            sample_meta.append((res.sample_id or "", sign_id, vocab_id))

    # Before annotations are completed, training readiness must fail
    r_pre = assess_training_readiness(settings=settings, dataset_id="asl_cohort_01", sign_language="ASL")
    assert r_pre["readyForTraining"] is False
    assert "annotationCompleteness" in r_pre["failedGates"]
    assert "linguisticValidationLedgerPassed" in r_pre["failedGates"]

    # Reject conflating punctuated English sentence into gloss_sequence
    s0, c0, _ = sample_meta[0]
    t_store.annotate_sample(
        dataset_id="asl_cohort_01",
        sample_id=s0,
        target_status="pending_review",
        source="human",
        annotator_id="ann_01",
    )
    with pytest.raises(DatasetError) as e_conflate:
        t_store.annotate_sample(
            dataset_id="asl_cohort_01",
            sample_id=s0,
            target_status="annotated",
            source="human",
            annotator_id="ann_01",
            target_sign_id=c0,
            gloss_sequence=["Hello,", "how", "are", "you?"],
            english_translation="Hello, how are you?",
        )
    assert e_conflate.value.code == "gloss_translation_conflated"

    # Annotate all 18 samples through human -> verifier -> accepted using qualified native signer tier
    for idx, (sid, sign_id, _) in enumerate(sample_meta):
        if idx > 0:
            t_store.annotate_sample(
                dataset_id="asl_cohort_01",
                sample_id=sid,
                target_status="pending_review",
                source="human",
                annotator_id="ann_01",
            )
        t_store.annotate_sample(
            dataset_id="asl_cohort_01",
            sample_id=sid,
            target_status="annotated",
            source="human",
            annotator_id="ann_01",
            target_sign_id=sign_id,
            gloss_sequence=[sign_id.upper()],
            english_translation=f"Translated phrase for {sign_id}",
            qualified_reviewer_tier="deaf_native_signer",
        )
        t_store.annotate_sample(
            dataset_id="asl_cohort_01",
            sample_id=sid,
            target_status="independently_verified",
            source="human",
            verifier_id="ver_01",
            target_sign_id=sign_id,
            qualified_reviewer_tier="deaf_native_signer",
        )
        accepted_row = t_store.annotate_sample(
            dataset_id="asl_cohort_01",
            sample_id=sid,
            target_status="accepted",
            source="human",
            verifier_id="ver_01",
            target_sign_id=sign_id,
            qualified_reviewer_tier="deaf_native_signer",
        )
        assert accepted_row["annotation"]["qualified_linguistic_approval"] is True

    # Submit qualified linguistic validation reviews for ASL across >=2 reviewers and >=10 specimens
    ledger = LinguisticValidationLedger(settings.data_dir)
    for r_idx, (sid, sign_id, _) in enumerate(sample_meta[:10]):
        ledger.submit_review(
            review_id=f"ling_asl_{r_idx + 1:02d}",
            sign_language="ASL",
            reviewer_id=f"deaf_reviewer_{(r_idx % 2) + 1:02d}",
            qualification_tier="deaf_native_signer",
            specimen_id=sid,
            raw_gloss_tokens=[sign_id.upper()],
            translated_sentence=f"Natural phrase for {sign_id}",
            axis_scores={
                "signMeaningAccuracy": {"score": 5, "passed": True, "note": "Accurate handshape and location"},
                "languageSpecificGrammar": {"score": 5, "passed": True, "note": "Proper ASL structure"},
                "sentenceStructure": {"score": 5, "passed": True, "note": "Clear boundaries"},
                "spatialRelationships": {"score": 5, "passed": True, "note": "Signed in neutral space"},
                "nonManualLinguisticSignals": {"score": 5, "passed": True, "note": "Facial grammar verified"},
                "contextDependentInterpretation": {"score": 5, "passed": True, "note": "Unambiguous"},
            },
        )

    r_pass = assess_training_readiness(settings=settings, dataset_id="asl_cohort_01", sign_language="ASL")
    assert r_pass["failedGates"] == []
    assert r_pass["readyForTraining"] is True
    assert r_pass["failedGates"] == []
    assert r_pass["gates"]["signerDisjointSplitViable"] is True
    assert r_pass["gates"]["commercialPermissionAndProvenance"] is True
    assert r_pass["promoted"] is False


# ---------------------------------------------------------------------------
# 4. API Auth, Privacy & Internal Documentation Confidentiality Tests
# ---------------------------------------------------------------------------


def test_api_operator_gates_and_internal_docs_confidentiality(tmp_path: Path) -> None:
    app = create_app(_app_settings(tmp_path))
    with TestClient(app) as client:
        # Internal docs under docs/mission07 and docs/product must never leak via /docs
        for hidden_path in (
            "/docs/mission07/MISSION_07_FINAL_REPORT.md",
            "/docs/mission07/COMMERCIAL_DATASET_CATALOG.md",
            "/docs/product/ENVISION_OF_SYNE.md",
        ):
            r = client.get(hidden_path)
            assert r.status_code == 404, f"{hidden_path} must not be publicly served"

        # Operator endpoints refuse unauthenticated bearer access when token configured
        unauth = client.post("/api/v1/dataset/provenance/evaluate", json={"source_id": "x"})
        assert unauth.status_code == 403

        headers = {"Authorization": "Bearer mission07-operator-secret"}
        reg = client.post(
            "/api/v1/dataset/sources/register",
            headers=headers,
            json={
                "source_id": "api_asl_cohort",
                "dataset_name": "API ASL Cohort",
                "source_type": "first_party_consent",
                "source_url": "https://syne.local/api-asl",
                "sign_language": "ASL",
                "dataset_scope": "isolated",
                "license_type": "SYNE Commercial Consent v1",
                "licence_classification": "COMMERCIAL_APPROVED",
                "commercial_permission": True,
                "model_weight_rights": "commercial_weights_allowed",
                "derivative_rights": "full_commercial_rights",
                "consent_reference": "IRB-API-1",
            },
        )
        assert reg.status_code == 200
        assert reg.json()["source_id"] == "api_asl_cohort"

        eval_res = client.post(
            "/api/v1/dataset/provenance/evaluate",
            headers=headers,
            json={"source_id": "api_asl_cohort", "signer_id": "s01"},
        )
        assert eval_res.status_code == 200
        assert eval_res.json()["allowed"] is True

        readiness = client.get(
            "/api/v1/dataset/temporal/nonexistent_ds/training-readiness?sign_language=ISL",
            headers=headers,
        )
        assert readiness.status_code == 200
        assert readiness.json()["readyForTraining"] is False
        assert readiness.json()["signLanguage"] == "ISL"


def test_api_ingest_video_withdraw_and_disagreement_blocking(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = create_app(_app_settings(tmp_path))
    monkeypatch.setattr(
        VideoIngestionPipeline,
        "__init__",
        _patched_pipeline_init,
        raising=False,
    )
    with TestClient(app) as client:
        headers = {"Authorization": "Bearer mission07-operator-secret"}
        assert client.post(
            "/api/v1/dataset/sources/register",
            headers=headers,
            json={
                "source_id": "api_withdraw_src",
                "dataset_name": "API Withdraw Cohort",
                "source_type": "first_party_consent",
                "source_url": "https://syne.local/api-w",
                "sign_language": "ASL",
                "dataset_scope": "isolated",
                "license_type": "SYNE Commercial Consent v1",
                "licence_classification": "COMMERCIAL_APPROVED",
                "commercial_permission": True,
                "model_weight_rights": "commercial_weights_allowed",
                "derivative_rights": "full_commercial_rights",
                "consent_reference": "IRB-W-1",
            },
        ).status_code == 200

        t_store = app.state.service.temporal_dataset_store
        ses_id = _enroll_and_start_session(
            t_store,
            dataset_id="api_vid_ds",
            participant_id="p_api_01",
            sign_language="ASL",
        )
        vid = _write_synthetic_mp4(tmp_path / "api_clip.mp4", frame_count=12, seed_val=99)

        ing = client.post(
            "/api/v1/dataset/temporal/ingest-video",
            headers=headers,
            json={
                "video_path": str(vid),
                "dataset_id": "api_vid_ds",
                "source_id": "api_withdraw_src",
                "signer_id": "p_api_01",
                "session_id": ses_id,
                "sign_id": "hello",
                "sign_language": "ASL",
                "batch_size": 4,
                "prefer_gpu": False,
            },
        )
        assert ing.status_code == 200
        body = ing.json()
        assert body["status"] == "ingested"
        sample_id = body["sample_id"]

        # Disagreement between annotator and verifier must block acceptance until resolved
        assert client.post(
            f"/api/v1/dataset/temporal/api_vid_ds/samples/{sample_id}/annotate",
            headers=headers,
            json={"target_status": "pending_review", "source": "human", "annotator_id": "ann_a"},
        ).status_code == 200
        assert client.post(
            f"/api/v1/dataset/temporal/api_vid_ds/samples/{sample_id}/annotate",
            headers=headers,
            json={"target_status": "annotated", "source": "human", "annotator_id": "ann_a", "target_sign_id": "hello"},
        ).status_code == 200
        disputed = client.post(
            f"/api/v1/dataset/temporal/api_vid_ds/samples/{sample_id}/annotate",
            headers=headers,
            json={"target_status": "independently_verified", "source": "human", "verifier_id": "ver_b", "target_sign_id": "yes"},
        )
        assert disputed.status_code == 200
        assert disputed.json()["sample"]["annotation"]["unresolved_disagreement"] is True

        blocked_acc = client.post(
            f"/api/v1/dataset/temporal/api_vid_ds/samples/{sample_id}/annotate",
            headers=headers,
            json={"target_status": "accepted", "source": "human", "verifier_id": "ver_b"},
        )
        assert blocked_acc.status_code == 409

        # Withdrawing source immediately blocks further ingestion
        assert client.post(
            "/api/v1/dataset/sources/api_withdraw_src/withdraw",
            headers=headers,
            json={"reason": "rights_revoked"},
        ).status_code == 200
        vid2 = _write_synthetic_mp4(tmp_path / "api_clip2.mp4", frame_count=12, seed_val=105)
        blocked_ing = client.post(
            "/api/v1/dataset/temporal/ingest-video",
            headers=headers,
            json={
                "video_path": str(vid2),
                "dataset_id": "api_vid_ds",
                "source_id": "api_withdraw_src",
                "signer_id": "p_api_01",
                "session_id": ses_id,
                "sign_id": "hello",
                "sign_language": "ASL",
            },
        )
        assert blocked_ing.status_code == 403


def _patched_pipeline_init(
    self: Any,
    *,
    temporal_store: HumanTemporalDatasetStore,
    provenance_store: ProvenanceStore,
    hand_detector: Any = None,
    holistic_extractor: Any = None,
) -> None:
    self.temporal_store = temporal_store
    self.provenance_store = provenance_store
    self.settings = temporal_store.settings
    self.hand_detector = hand_detector or _DeterministicHandDetector()
    self.holistic_extractor = holistic_extractor or _DeterministicHolisticExtractor()
    self.checkpoint_dir = (self.settings.data_dir / "ingestion_state").resolve()
    self.checkpoint_dir.mkdir(parents=True, exist_ok=True)

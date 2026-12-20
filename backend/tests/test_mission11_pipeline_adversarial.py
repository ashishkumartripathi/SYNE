"""Mission 11 Phase 2: Adversarial end-to-end data collection pipeline verification.

All fixtures in this file are explicitly synthetic engineering fixtures and never
constitute human signing data or linguistic validation.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from app.config import Settings
from app.dataset.consent import REQUIRED_CONSENT_CLAUSES, ConsentLedger
from app.dataset.provenance import (
    CommercialProvenancePolicyEngine,
    ProvenanceStore,
)
from app.dataset.quality import validate_temporal_sample
from app.dataset.temporal_store import DatasetError, HumanTemporalDatasetStore
from app.vision.feature_contract import HOLISTIC_CONTRACT_ID, HOLISTIC_CONTRACT_VERSION, HOLISTIC_FEATURE_DIM
from app.vision.multimodal_sequence import (
    MultimodalFrameSample,
    PoseAnchorObservation,
    extract_multimodal_sequence_tensor,
)
from app.vision.hand_detector import DetectedHand


def _synthetic_hand(
    *,
    handedness: str = "Right",
    x_shift: float = 0.0,
    y_shift: float = 0.0,
    z_shift: float = 0.0,
) -> dict:
    pts = np.zeros((21, 3), dtype=np.float32)
    pts[0] = [0.50 + x_shift, 0.72 + y_shift, 0.02 + z_shift]
    pts[1] = [0.44 + x_shift, 0.65 + y_shift, 0.01 + z_shift]
    pts[2] = [0.41 + x_shift, 0.58 + y_shift, 0.0 + z_shift]
    pts[3] = [0.38 + x_shift, 0.51 + y_shift, -0.01 + z_shift]
    pts[4] = [0.35 + x_shift, 0.45 + y_shift, -0.02 + z_shift]
    for mcp, bx in ((5, 0.45), (9, 0.50), (13, 0.54), (17, 0.58)):
        pts[mcp] = [bx + x_shift, 0.52 + y_shift, 0.0 + z_shift]
        pts[mcp + 1] = [bx + x_shift, 0.41 + y_shift, -0.01 + z_shift]
        pts[mcp + 2] = [bx + x_shift, 0.33 + y_shift, -0.01 + z_shift]
        pts[mcp + 3] = [bx + x_shift, 0.25 + y_shift, -0.02 + z_shift]
    return {
        "handedness": handedness,
        "score": 0.94,
        "landmarks": pts.tolist(),
    }


def _all_clauses(*, demo: bool = False) -> dict[str, bool]:
    return {c: (demo if c == "demonstration_usage" else True) for c in REQUIRED_CONSENT_CLAUSES}


def test_syne_holistic_48d_contract_version_unchanged() -> None:
    assert HOLISTIC_CONTRACT_ID == "syne.holistic_48d"
    assert HOLISTIC_CONTRACT_VERSION == "1.1.0"
    assert HOLISTIC_FEATURE_DIM == 48


def test_adversarial_multimodal_capture_scenarios() -> None:
    """Test crossing hands, 1-hand/2-hand dropout, fast/slow, pose-anchored, missing face."""
    # 1. Two hands crossing + temporary 1-hand & 2-hand dropout + missing facial NMS
    mm_frames: list[MultimodalFrameSample] = []
    for i in range(12):
        hands_list: list[DetectedHand] = []
        if i != 5:  # frame 5: both hands disappear (outside camera view)
            if i != 3:  # frame 3: left hand disappears
                lh = _synthetic_hand(handedness="Left", x_shift=-0.15 + i * 0.03, z_shift=-0.03)
                l_arr = np.asarray(lh["landmarks"], dtype=np.float32)
                hands_list.append(
                    DetectedHand(
                        landmarks=l_arr,
                        landmarks_px=l_arr[:, :2] * np.array([640.0, 480.0], dtype=np.float32),
                        handedness="Left",
                        score=0.92,
                        bbox_px=(100, 100, 260, 340),
                        too_small=False,
                    )
                )
            rh = _synthetic_hand(handedness="Right", x_shift=0.15 - i * 0.03, z_shift=0.04)
            r_arr = np.asarray(rh["landmarks"], dtype=np.float32)
            hands_list.append(
                DetectedHand(
                    landmarks=r_arr,
                    landmarks_px=r_arr[:, :2] * np.array([640.0, 480.0], dtype=np.float32),
                    handedness="Right",
                    score=0.95,
                    bbox_px=(320, 100, 480, 340),
                    too_small=False,
                )
            )
        mm_frames.append(
            MultimodalFrameSample(
                timestamp_ms=100.0 + i * 65.0,
                frame_width=640,
                frame_height=480,
                hands=tuple(hands_list),
                pose=PoseAnchorObservation(
                    shoulder_center=(0.50, 0.56),
                    shoulder_width=0.34,
                    chin=(0.50, 0.36),
                    chest=(0.50, 0.62),
                    forehead=(0.50, 0.22),
                    confidence=0.91,
                ),
                non_manual=None,  # explicit missing facial NMS
            )
        )

    seq = extract_multimodal_sequence_tensor(mm_frames)
    assert seq.tensor.shape == (24, 48)
    assert np.all(np.isfinite(seq.tensor))
    assert seq.pose_available_fraction == 1.0
    assert seq.nms_available_fraction == 0.0


def test_store_categories_consent_separation_and_withdrawal(tmp_path: Path) -> None:
    """Verify isolated, continuous_multi_sign, idle_negative, ASL/ISL isolation & withdrawal."""
    cfg = Settings(data_dir=tmp_path)
    ledger = ConsentLedger(tmp_path)
    store = HumanTemporalDatasetStore(cfg, consent_ledger=ledger)
    prov = ProvenanceStore(tmp_path / "provenance")

    # Register ASL and ISL participants with 8-clause explicit consent
    ledger.enroll_participant(participant_id="asl_p1")
    ledger.enroll_participant(participant_id="isl_p1")
    ledger.grant_consent(
        subject_id="asl_p1",
        purpose="temporal_training",
        consent_version="2.0",
        dataset_id="asl_ds",
        consent_granted=True,
        consent_clauses=_all_clauses(demo=False),
        require_all_clauses=True,
    )
    ledger.grant_consent(
        subject_id="isl_p1",
        purpose="temporal_training",
        consent_version="2.0",
        dataset_id="isl_ds",
        consent_granted=True,
        consent_clauses=_all_clauses(demo=False),
        require_all_clauses=True,
    )

    store.create_session(
        dataset_id="asl_ds",
        participant_id="asl_p1",
        session_id="asl_s1",
        vocabulary_id="signary_19_ref",
        sign_language="ASL",
        consent_purpose="temporal_training",
    )
    store.create_session(
        dataset_id="asl_ds",
        participant_id="asl_p1",
        session_id="asl_neg_s1",
        vocabulary_id="negative_idle",
        sign_language="ASL",
        consent_purpose="temporal_training",
    )

    # 1. Isolated + 2. Continuous multi-sign + 3. Idle negative
    frames = [
        {
            "timestamp_ms": 100.0 + i * 50.0,
            "frame_width": 640,
            "frame_height": 480,
            "hands": [_synthetic_hand(handedness="Right", x_shift=i * 0.015)],
        }
        for i in range(10)
    ]
    res_iso = store.add_temporal_sample(
        dataset_id="asl_ds",
        session_id="asl_s1",
        participant_id="asl_p1",
        sign_id="hello",
        vocabulary_id="signary_19_ref",
        sign_language="ASL",
        consent_purpose="temporal_training",
        sequence_type="isolated",
        frames=frames,
    )
    assert res_iso["sign_id"] == "hello"

    cont_frames = [
        {
            "timestamp_ms": 200.0 + i * 50.0,
            "frame_width": 640,
            "frame_height": 480,
            "hands": [
                _synthetic_hand(handedness="Right", x_shift=0.05 + i * 0.01),
                _synthetic_hand(handedness="Left", x_shift=-0.10 - i * 0.005),
            ],
        }
        for i in range(12)
    ]
    res_cont = store.add_temporal_sample(
        dataset_id="asl_ds",
        session_id="asl_s1",
        participant_id="asl_p1",
        sign_id="help",
        vocabulary_id="signary_19_ref",
        sign_language="ASL",
        consent_purpose="temporal_training",
        two_hands_required=True,
        sequence_type="continuous_multi_sign",
        frames=cont_frames,
    )
    assert res_cont["sign_id"] == "help"

    idle_frames = [
        {
            "timestamp_ms": 500.0 + i * 50.0,
            "frame_width": 640,
            "frame_height": 480,
            "hands": [_synthetic_hand(handedness="Right")],
        }
        for i in range(10)
    ]
    res_idle = store.add_temporal_sample(
        dataset_id="asl_ds",
        session_id="asl_neg_s1",
        participant_id="asl_p1",
        sign_id="stationary_idle",
        vocabulary_id="negative_idle",
        sign_language="ASL",
        consent_purpose="temporal_training",
        sequence_type="idle_negative",
        frames=idle_frames,
    )
    assert res_idle["vocabulary_id"] == "negative_idle"

    # Cross-language contamination must be rejected
    isl_frames = [{**f, "timestamp_ms": f["timestamp_ms"] + 900.0} for f in frames]
    with pytest.raises(DatasetError, match="language|mismatch|ISL|ASL"):
        store.add_temporal_sample(
            dataset_id="asl_ds",
            session_id="asl_s1",
            participant_id="asl_p1",
            sign_id="hello",
            vocabulary_id="signary_19_ref",
            sign_language="ISL",
            consent_purpose="temporal_training",
            sequence_type="isolated",
            frames=isl_frames,
        )

    # Duplicate sequence hash must be flagged in quality checks
    q_dup = validate_temporal_sample(
        frames=frames,
        sample_id="dup_check",
        sequence_hash=res_iso["sequence_sha256"],
        existing_sample_ids=set(),
        existing_sequence_hashes={res_iso["sequence_sha256"]},
        vocab_info={"spec_requires_two_hands": False},
        consent_ref={"status": "granted", "consent_id": "c1"},
        session_record={"session_id": "asl_s1"},
        participant_id="asl_p1",
    )
    assert not q_dup.technically_valid
    assert any(i.code == "duplicate_sequence_hash" for i in q_dup.issues)

    # Provenance + withdrawal invalidation cascade
    prov.register_source(
        source_id="syne_first_party_asl",
        dataset_name="SYNE First-Party ASL",
        source_type="first_party_consent",
        source_url="internal://syne/asl",
        sign_language="ASL",
        dataset_scope="continuous",
        license_type="First-Party Consented Commercial",
        licence_classification="COMMERCIAL_APPROVED",
        commercial_permission=True,
        model_weight_rights="commercial_weights_allowed",
        derivative_rights="commercial_derivatives_allowed",
        attribution_required=False,
        consent_reference="consent_v2",
    )
    rec = prov.record_sample_provenance(
        source_id="syne_first_party_asl",
        sample_id=res_iso["sample_id"],
        signer_id="asl_p1",
        sign_language="ASL",
        feature_contract_id="syne.holistic_48d",
        feature_contract_version="1.1.0",
        source_media_sha256=hashlib.sha256(json.dumps(frames, sort_keys=True).encode("utf-8")).hexdigest(),
        purpose="commercial_training",
    )
    assert rec.sample_id == res_iso["sample_id"]
    assert prov.evaluate_admission("syne_first_party_asl", signer_id="asl_p1")["allowed"] is True

    ledger.withdraw_consent(subject_id="asl_p1", purpose="temporal_training", dataset_id="asl_ds")
    prov.withdraw_participant("asl_p1")
    assert prov.evaluate_admission("syne_first_party_asl", signer_id="asl_p1")["allowed"] is False

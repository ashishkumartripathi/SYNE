"""Mission 04 unit & integration tests for multimodal sequences, ASL/ISL translation & benchmark trainer."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from app.recognition.linguistic_translator import (
    LinguisticSentenceTranslator,
    SignedTokenEvent,
    normalize_sequence_events,
)
from app.vision.hand_detector import DetectedHand
from app.vision.multimodal_sequence import (
    DEFAULT_SEQUENCE_LENGTH,
    MULTIMODAL_FRAME_DIM,
    MultimodalFrameSample,
    MultimodalNeuralSequenceClassifier,
    NonManualSignalObservation,
    PoseAnchorObservation,
    extract_multimodal_sequence_tensor,
    segment_continuous_signing,
)
from training.train_multimodal_sequence import (
    _generate_signer_sequence,
    check_human_training_readiness,
)


def _sample_hand(*, wrist_x: float = 0.5, wrist_y: float = 0.5, handedness: str = "Right", spread: float = 1.0) -> DetectedHand:
    s = 0.14
    pts = np.zeros((21, 3), dtype=np.float32)
    pts[0] = [0.0, 0.0, 0.0]
    pts[1:5] = [[-0.03, -0.02, 0.0], [-0.06, -0.05, 0.0], [-0.09, -0.08, 0.0], [-0.11, -0.10, 0.0]]
    for fi, fx in enumerate([-0.04, -0.01, 0.02, 0.045]):
        b = 5 + fi * 4
        dx = fx * spread
        pts[b] = [dx * 0.8, -0.08, 0.0]
        pts[b + 1] = [dx * 0.9, -0.12, 0.0]
        pts[b + 2] = [dx * 0.95, -0.16, 0.0]
        pts[b + 3] = [dx, -0.20, 0.0]
    pts[:, 0] += wrist_x
    pts[:, 1] += wrist_y
    px = pts[:, :2] * np.array([640.0, 480.0], dtype=np.float32)
    return DetectedHand(
        landmarks=pts,
        landmarks_px=px,
        handedness=handedness,
        score=0.95,
        bbox_px=(200, 120, 420, 360),
        too_small=False,
    )


def test_multimodal_tensor_encodes_pose_and_non_manual_flags():
    rng = np.random.default_rng(7)
    frames = _generate_signer_sequence(
        label="question_what",
        participant_id="syn_test_01",
        signer_scale=1.0,
        signer_speed=1.0,
        rng=rng,
        n_frames=18,
    )
    bundle = extract_multimodal_sequence_tensor(frames, target_len=24)
    assert bundle.tensor.shape == (24, MULTIMODAL_FRAME_DIM)
    assert bundle.valid_mask.shape == (24,)
    assert bundle.pose_available_fraction == pytest.approx(1.0)
    assert bundle.nms_available_fraction == pytest.approx(1.0)
    assert bundle.nms_summary["questionCue"] is True
    assert bundle.two_hand_frames >= 12


def test_multimodal_tensor_reports_absent_pose_and_nms_honestly():
    frames = [
        MultimodalFrameSample(
            timestamp_ms=100.0 + i * 50.0,
            frame_width=640,
            frame_height=480,
            hands=(_sample_hand(wrist_x=0.5 + i * 0.01),),
            pose=None,
            non_manual=None,
        )
        for i in range(10)
    ]
    bundle = extract_multimodal_sequence_tensor(frames, target_len=16)
    assert bundle.pose_available_fraction == 0.0
    assert bundle.nms_available_fraction == 0.0
    assert bundle.nms_summary["available"] is False


def test_continuous_segmentation_splits_pauses_and_separates_dynamic_vs_static():
    rng = np.random.default_rng(11)
    seg1 = _generate_signer_sequence(
        label="hello_wave",
        participant_id="syn_seg",
        signer_scale=1.0,
        signer_speed=1.0,
        rng=rng,
        n_frames=14,
        start_ts=0.0,
    )
    t_after_seg1 = seg1[-1].timestamp_ms
    # Pause >= 600ms, then static hold lasting ~1650ms (stationary pose)
    static_frames = [
        MultimodalFrameSample(
            timestamp_ms=t_after_seg1 + 650.0 + i * 165.0,
            frame_width=640,
            frame_height=480,
            hands=(_sample_hand(wrist_x=0.52, wrist_y=0.52),),
            pose=PoseAnchorObservation(shoulder_center=(0.5, 0.56), shoulder_width=0.32),
            non_manual=NonManualSignalObservation(confidence=0.9),
        )
        for i in range(11)
    ]
    stream = list(seg1) + static_frames
    segments = segment_continuous_signing(stream, pause_gap_ms=420.0, static_dwell_min_ms=1500.0)
    assert len(segments) == 2
    assert segments[0].segment_kind == "dynamic_motion"
    assert segments[0].requires_dwell is False
    assert segments[1].segment_kind == "static_hold"
    assert segments[1].requires_dwell is True
    assert segments[1].duration_ms >= 1500.0


def test_asl_and_isl_translation_pathways_stay_distinct_and_confirm_gated():
    # ASL pathway: Topic/Time-first + WH-final + introduction
    asl = LinguisticSentenceTranslator(language="ASL")
    asl.add_event(
        SignedTokenEvent(
            token_id="t1", gloss="TODAY", display_text="TODAY", kind="word",
            origin="dynamic_motion", confidence=0.9, timestamp_ms=100.0, language="ASL",
        )
    )
    asl.add_event(
        SignedTokenEvent(
            token_id="t2", gloss="NAME", display_text="NAME", kind="word",
            origin="dynamic_motion", confidence=0.9, timestamp_ms=500.0, language="ASL",
        )
    )
    asl.add_event(
        SignedTokenEvent(
            token_id="t3", gloss="ME", display_text="ME", kind="word",
            origin="static_dwell", confidence=0.92, timestamp_ms=900.0, language="ASL",
        )
    )
    res_asl = asl.add_event(
        SignedTokenEvent(
            token_id="t4", gloss="ALEX", display_text="Alex", kind="word",
            origin="static_dwell", confidence=0.95, timestamp_ms=1200.0, language="ASL",
        )
    )
    assert res_asl.layer5_sentence_draft == "Today, my name is Alex."
    assert res_asl.attribution == "structured_linguistic_draft"
    assert res_asl.requires_human_confirmation is True
    assert res_asl.linguistic_validated is False

    # ISL pathway: SOV reordering (I WATER WANT -> I want water.)
    isl = LinguisticSentenceTranslator(language="ISL")
    isl.add_event(
        SignedTokenEvent(
            token_id="i1", gloss="I", display_text="I", kind="word",
            origin="static_dwell", confidence=0.91, timestamp_ms=100.0, language="ISL",
        )
    )
    isl.add_event(
        SignedTokenEvent(
            token_id="i2", gloss="WATER", display_text="water", kind="word",
            origin="dynamic_motion", confidence=0.90, timestamp_ms=500.0, language="ISL",
        )
    )
    res_isl = isl.add_event(
        SignedTokenEvent(
            token_id="i3", gloss="WANT", display_text="want", kind="word",
            origin="dynamic_motion", confidence=0.92, timestamp_ms=900.0, language="ISL",
        )
    )
    assert res_isl.layer5_sentence_draft == "I want water."


def test_uncertain_tokens_never_convert_and_corrections_undo():
    events = [
        SignedTokenEvent(
            token_id="e1", gloss="H", display_text="H", kind="letter",
            origin="static_dwell", confidence=0.9, timestamp_ms=100.0, language="ASL",
        ),
        SignedTokenEvent(
            token_id="e2", gloss="I", display_text="I", kind="letter",
            origin="static_dwell", confidence=0.9, timestamp_ms=250.0, language="ASL",
        ),
        SignedTokenEvent(
            token_id="e3", gloss="AMBIGUOUS", display_text="MAYBE", kind="word",
            origin="dynamic_motion", confidence=0.41, timestamp_ms=400.0, language="ASL", uncertain=True,
        ),
        SignedTokenEvent(
            token_id="e4", gloss="I", display_text="I", kind="letter",
            origin="static_dwell", confidence=0.9, timestamp_ms=550.0, language="ASL",
        ),
        SignedTokenEvent(
            token_id="e5", gloss="undo", display_text="", kind="control",
            origin="dynamic_motion", confidence=0.95, timestamp_ms=700.0, language="ASL",
        ),
    ]
    resolved, clauses, has_uncertain = normalize_sequence_events(events)
    assert has_uncertain is True
    assert len(resolved) == 2
    assert clauses[0][0].display_text == "HI"


def test_human_training_readiness_refuses_empty_corpus(tmp_path: Path):
    status_asl = check_human_training_readiness(
        data_dir=tmp_path, dataset_id="asl_cohort_v1", sign_language="ASL"
    )
    assert status_asl["ready"] is False
    assert status_asl["reason"] == "no_consented_human_temporal_dataset"
    assert status_asl["participantCount"] == 0


def test_neural_sequence_classifier_rejects_noisy_stationary_hands():
    rng = np.random.default_rng(19)
    # Overconfident closed-world dummy logits that would otherwise predict class 0 with ~1.0 confidence
    clf = MultimodalNeuralSequenceClassifier(
        classes=["hello_wave", "thank_you"],
        mean=np.zeros((MULTIMODAL_FRAME_DIM,), dtype=np.float32),
        std=np.ones((MULTIMODAL_FRAME_DIM,), dtype=np.float32),
        predict_logits_fn=lambda x: np.tile(np.array([[10.0, -5.0]], dtype=np.float32), (x.shape[0], 1)),
        window_size=DEFAULT_SEQUENCE_LENGTH,
        min_motion_speed=0.45,
        validated=False,
    )
    stationary_noisy = [
        MultimodalFrameSample(
            timestamp_ms=i * 60.0,
            frame_width=640,
            frame_height=480,
            hands=(
                _sample_hand(
                    wrist_x=0.50 + float(rng.normal(0.0, 0.002)),
                    wrist_y=0.50 + float(rng.normal(0.0, 0.002)),
                ),
            ),
        )
        for i in range(14)
    ]
    out = clf.predict_sequence_samples(stationary_noisy)
    assert out.rejected is True
    assert out.status == "uncertain"
    assert out.rejection_reason == "insufficient_motion"

"""Configurable temporal dataset quality validation, vocabulary checks, and annotation state machine."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..vocabulary import CORE_LANDMARK_MAP, MVP_FOUR_MAP, REFERENCE_VOCABULARY_19

QUALITY_CHECK_VERSION = "1.1.0"
ANNOTATION_PROTOCOL_VERSION = "1.1.0"

ALLOWED_SIGN_LANGUAGES = frozenset({"ASL", "ISL", "BSL", "AUSLAN", "LSF", "CUSTOM", "OTHER"})
ALLOWED_VOCABULARIES = frozenset({"signary_19_ref", "core_12", "signary_mvp_4", "negative_idle", "custom"})
NEGATIVE_IDLE_CLASSES = frozenset({"stationary_idle", "rest_pose", "non_sign_transition"})
SEQUENCE_TYPES = frozenset({"isolated", "continuous_multi_sign", "idle_negative"})
TWO_HAND_INTERACTIONS = frozenset({"none", "symmetric", "asymmetric", "alternating"})
SPATIAL_ZONES = frozenset({"neutral_space", "chin", "chest", "forehead", "shoulder", "two_hand_center"})

ANNOTATION_STATES = frozenset(
    {
        "unannotated",
        "pending_review",
        "annotated",
        "independently_verified",
        "accepted",
        "rejected",
    }
)

VALID_ANNOTATION_TRANSITIONS: dict[str, frozenset[str]] = {
    "unannotated": frozenset({"pending_review", "rejected"}),
    "pending_review": frozenset({"annotated", "rejected"}),
    "annotated": frozenset({"independently_verified", "pending_review", "rejected"}),
    "independently_verified": frozenset({"accepted", "annotated", "rejected"}),
    "accepted": frozenset(),  # Immutable once accepted; new sample/version required for changes
    "rejected": frozenset(),
}

_REFERENCE_19_MAP = {spec.id: spec for spec in REFERENCE_VOCABULARY_19}
_SAFE_SLUG = re.compile(r"^[a-zA-Z0-9_.-]{1,64}$")


class QualityError(ValueError):
    """Raised when structural, quality, vocabulary, or annotation invariants fail."""

    def __init__(self, code: str, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class QualityConfig:
    """Configurable thresholds for human temporal sign sequence validation."""

    min_frames: int = 8
    max_frames: int = 300
    min_duration_ms: float = 200.0
    max_duration_ms: float = 15000.0
    max_gap_ms: float = 900.0
    min_valid_hand_fraction: float = 0.60
    require_two_hands: bool = False
    min_two_hand_fraction: float = 0.40
    quality_check_version: str = QUALITY_CHECK_VERSION


@dataclass(slots=True)
class QualityIssue:
    code: str
    severity: str  # "error" | "review" | "warning"
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "severity": self.severity, "message": self.message}


@dataclass(slots=True)
class QualityResult:
    status: str  # "accepted" | "rejected" | "needs_review"
    technically_valid: bool
    linguistically_verified: bool
    quality_check_version: str
    issues: list[QualityIssue] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "technically_valid": self.technically_valid,
            "linguistically_verified": self.linguistically_verified,
            "quality_note": (
                "Technical quality checks validate frame structure, timestamps, and landmark dimensions only; "
                "linguistic correctness requires qualified human signer annotation and independent verification."
            ),
            "quality_check_version": self.quality_check_version,
            "issues": [i.to_dict() for i in self.issues],
            "metrics": dict(self.metrics),
        }


def validate_vocabulary_reference(
    *,
    vocabulary_id: str,
    sign_id: str,
    sign_language: str,
) -> dict[str, Any]:
    """Validate sign language designation and vocabulary reference without conflating ASL & ISL."""
    lang = (sign_language or "").strip().upper()
    if lang not in ALLOWED_SIGN_LANGUAGES:
        raise QualityError(
            "invalid_sign_language",
            f"Unsupported sign_language {sign_language!r}. Specify explicit designation from {sorted(ALLOWED_SIGN_LANGUAGES)} (never conflate ASL and ISL).",
            status_code=422,
        )
    if vocabulary_id not in ALLOWED_VOCABULARIES:
        raise QualityError(
            "invalid_vocabulary_reference",
            f"Unsupported vocabulary_id {vocabulary_id!r}. Allowed: {sorted(ALLOWED_VOCABULARIES)}.",
            status_code=422,
        )
    if not isinstance(sign_id, str) or not _SAFE_SLUG.match(sign_id):
        raise QualityError(
            "invalid_vocabulary_reference",
            "sign_id must match [a-zA-Z0-9_.-] (1..64 chars).",
            status_code=422,
        )

    if vocabulary_id == "signary_19_ref":
        spec = _REFERENCE_19_MAP.get(sign_id)
        if spec is None:
            raise QualityError(
                "invalid_vocabulary_reference",
                f"sign_id {sign_id!r} is not in reference vocabulary 'signary_19_ref'.",
                status_code=422,
            )
        return {
            "vocabulary_id": vocabulary_id,
            "sign_id": sign_id,
            "sign_language": lang,
            "vocabulary_validated": False,  # Candidate reference vocabulary is NOT signer-validated
            "spec_requires_two_hands": spec.requires_two_hands,
            "spec_requires_temporal": spec.requires_temporal,
            "spec_requires_orientation": spec.requires_palm_orientation,
            "spec_requires_body_context": spec.requires_body_context,
        }

    if vocabulary_id == "core_12":
        if sign_id not in CORE_LANDMARK_MAP:
            raise QualityError(
                "invalid_vocabulary_reference",
                f"sign_id {sign_id!r} is not in baseline vocabulary 'core_12'.",
                status_code=422,
            )
        return {
            "vocabulary_id": vocabulary_id,
            "sign_id": sign_id,
            "sign_language": lang,
            "vocabulary_validated": False,
            "spec_requires_two_hands": False,
            "spec_requires_temporal": False,
            "spec_requires_orientation": False,
            "spec_requires_body_context": False,
        }

    if vocabulary_id == "signary_mvp_4":
        mvp_spec = MVP_FOUR_MAP.get(sign_id)
        if mvp_spec is None:
            raise QualityError(
                "invalid_vocabulary_reference",
                f"sign_id {sign_id!r} is not in MVP 4-gesture vocabulary 'signary_mvp_4' (allowed: G01..G04).",
                status_code=422,
            )
        return {
            "vocabulary_id": vocabulary_id,
            "sign_id": sign_id,
            "sign_language": lang,
            "vocabulary_validated": False,
            "spec_requires_two_hands": True,
            "spec_requires_temporal": mvp_spec.temporal_required,
            "spec_requires_orientation": True,
            "spec_requires_body_context": False,
        }

    if vocabulary_id == "negative_idle":
        if sign_id not in NEGATIVE_IDLE_CLASSES:
            raise QualityError(
                "invalid_vocabulary_reference",
                f"sign_id {sign_id!r} is not in negative_idle classes {sorted(NEGATIVE_IDLE_CLASSES)}.",
                status_code=422,
            )
        return {
            "vocabulary_id": vocabulary_id,
            "sign_id": sign_id,
            "sign_language": lang,
            "vocabulary_validated": False,
            "spec_requires_two_hands": False,
            "spec_requires_temporal": True,
            "spec_requires_orientation": False,
            "spec_requires_body_context": False,
            "is_negative_idle": True,
        }

    return {
        "vocabulary_id": "custom",
        "sign_id": sign_id,
        "sign_language": lang,
        "vocabulary_validated": False,
        "spec_requires_two_hands": False,
        "spec_requires_temporal": True,
        "spec_requires_orientation": False,
        "spec_requires_body_context": False,
    }


def validate_video_container(
    video_bytes: bytes | None = None,
    *,
    file_path: Path | None = None,
    min_bytes: int = 32,
) -> dict[str, Any]:
    """Verify raw human video container readability & magic header before feature extraction."""
    header: bytes
    size_bytes: int
    if file_path is not None:
        if not file_path.exists() or not file_path.is_file():
            raise QualityError("corrupt_or_missing_video", f"Video file not found: {file_path.name}", status_code=422)
        size_bytes = file_path.stat().st_size
        if size_bytes < min_bytes:
            raise QualityError(
                "corrupt_or_empty_video",
                f"Video container {file_path.name} is empty or truncated ({size_bytes} bytes).",
                status_code=422,
            )
        with open(file_path, "rb") as f:
            header = f.read(64)
    elif video_bytes is not None:
        size_bytes = len(video_bytes)
        if size_bytes < min_bytes:
            raise QualityError(
                "corrupt_or_empty_video",
                f"Video payload is empty or truncated ({size_bytes} bytes).",
                status_code=422,
            )
        header = video_bytes[:64]
    else:
        raise QualityError("corrupt_or_missing_video", "No video path or bytes supplied.", status_code=422)

    container = None
    if len(header) >= 12 and header[4:8] == b"ftyp":
        container = "mp4_mov"
    elif header.startswith(b"\x1a\x45\xdf\xa3"):
        container = "webm_mkv"
    elif len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"AVI ":
        container = "avi"

    if container is None:
        raise QualityError(
            "corrupt_video_container",
            "Unrecognized or corrupt video container header (expected valid MP4/MOV, WebM/MKV, or AVI).",
            status_code=422,
        )
    return {"valid": True, "container": container, "size_bytes": size_bytes}


def validate_sequence_structure(
    *,
    frame_count: int,
    sequence_type: str = "isolated",
    segments: list[dict[str, Any]] | None = None,
    pause_spans_ms: list[dict[str, Any]] | None = None,
    transition_spans: list[dict[str, Any]] | None = None,
    two_hand_interaction: str | None = None,
    posture_spatial_tags: list[str] | None = None,
) -> dict[str, Any]:
    """Validate Mission 05 continuous boundaries, transitions, pauses, and spatial metadata."""
    seq_t = (sequence_type or "isolated").strip().lower()
    if seq_t not in SEQUENCE_TYPES:
        raise QualityError(
            "invalid_sequence_type",
            f"sequence_type {sequence_type!r} must be one of {sorted(SEQUENCE_TYPES)}.",
            status_code=422,
        )

    interaction = (two_hand_interaction or "none").strip().lower()
    if interaction not in TWO_HAND_INTERACTIONS:
        raise QualityError(
            "invalid_two_hand_interaction",
            f"two_hand_interaction {two_hand_interaction!r} must be one of {sorted(TWO_HAND_INTERACTIONS)}.",
            status_code=422,
        )

    clean_tags: list[str] = []
    for raw_tag in posture_spatial_tags or []:
        t = str(raw_tag).strip().lower()
        if t not in SPATIAL_ZONES:
            raise QualityError(
                "invalid_spatial_zone",
                f"Spatial tag {raw_tag!r} must be one of {sorted(SPATIAL_ZONES)}.",
                status_code=422,
            )
        if t not in clean_tags:
            clean_tags.append(t)

    norm_segments: list[dict[str, Any]] = []
    prev_end = -1
    for idx, seg in enumerate(segments or []):
        try:
            sf = int(seg["start_frame"])
            ef = int(seg["end_frame"])
        except (KeyError, TypeError, ValueError) as exc:
            raise QualityError("invalid_segment_span", f"Segment {idx} requires integer start_frame/end_frame.", 422) from exc
        if sf < 0 or ef >= frame_count or sf > ef:
            raise QualityError(
                "invalid_segment_span",
                f"Segment {idx} frame span [{sf}, {ef}] out of bounds for frame_count={frame_count}.",
                status_code=422,
            )
        if sf <= prev_end:
            raise QualityError(
                "overlapping_segment_span",
                f"Segment {idx} start_frame={sf} overlaps prior segment ending at {prev_end}.",
                status_code=422,
            )
        prev_end = ef
        norm_segments.append(
            {
                "sign_id": str(seg.get("sign_id") or "unknown")[:64],
                "start_frame": sf,
                "end_frame": ef,
                "is_repetition": bool(seg.get("is_repetition", False)),
                "pause_before_ms": round(max(0.0, float(seg.get("pause_before_ms", 0.0))), 2),
                "transition_before_ms": round(max(0.0, float(seg.get("transition_before_ms", 0.0))), 2),
            }
        )

    norm_pauses: list[dict[str, float]] = []
    for idx, p in enumerate(pause_spans_ms or []):
        try:
            s_ms = float(p["start_ms"])
            e_ms = float(p["end_ms"])
        except (KeyError, TypeError, ValueError) as exc:
            raise QualityError("invalid_pause_span", f"Pause {idx} requires numeric start_ms/end_ms.", 422) from exc
        if s_ms < 0.0 or e_ms <= s_ms:
            raise QualityError("invalid_pause_span", f"Pause {idx} span [{s_ms}, {e_ms}] invalid.", 422)
        norm_pauses.append({"start_ms": round(s_ms, 2), "end_ms": round(e_ms, 2)})

    norm_transitions: list[dict[str, Any]] = []
    for idx, tr in enumerate(transition_spans or []):
        try:
            sf = int(tr["start_frame"])
            ef = int(tr["end_frame"])
        except (KeyError, TypeError, ValueError) as exc:
            raise QualityError("invalid_transition_span", f"Transition {idx} requires integer start_frame/end_frame.", 422) from exc
        if sf < 0 or ef >= frame_count or sf > ef:
            raise QualityError("invalid_transition_span", f"Transition {idx} frame span [{sf}, {ef}] invalid.", 422)
        norm_transitions.append(
            {
                "from_sign": str(tr.get("from_sign") or "")[:64],
                "to_sign": str(tr.get("to_sign") or "")[:64],
                "start_frame": sf,
                "end_frame": ef,
            }
        )

    return {
        "sequence_type": seq_t,
        "segments": norm_segments,
        "pause_spans_ms": norm_pauses,
        "transition_spans": norm_transitions,
        "two_hand_interaction": interaction,
        "posture_spatial_tags": clean_tags,
    }


def detect_annotation_disagreement(
    *,
    annotator_sign_id: str | None,
    verifier_sign_id: str | None,
    annotator_span: tuple[int, int],
    verifier_span: tuple[int, int],
    boundary_tolerance_frames: int = 4,
) -> dict[str, Any]:
    """Compare independent human annotator and verifier labels/spans cleanly."""
    label_mismatch = bool(annotator_sign_id and verifier_sign_id and annotator_sign_id != verifier_sign_id)
    start_diff = abs(int(annotator_span[0]) - int(verifier_span[0]))
    end_diff = abs(int(annotator_span[1]) - int(verifier_span[1]))
    boundary_mismatch = (start_diff > boundary_tolerance_frames) or (end_diff > boundary_tolerance_frames)
    disagreed = label_mismatch or boundary_mismatch
    reasons: list[str] = []
    if label_mismatch:
        reasons.append(f"label_mismatch ({annotator_sign_id} != {verifier_sign_id})")
    if boundary_mismatch:
        reasons.append(f"boundary_shift (start_diff={start_diff}, end_diff={end_diff} > {boundary_tolerance_frames})")
    return {
        "disagreed": disagreed,
        "label_mismatch": label_mismatch,
        "boundary_mismatch": boundary_mismatch,
        "reasons": reasons,
    }


def validate_landmark_points(points: Any, *, frame_idx: int, hand_idx: int) -> None:
    """Validate that landmarks are an exact (21, 3) grid of finite coordinates."""
    if not isinstance(points, (list, tuple)) or len(points) != 21:
        raise QualityError(
            "invalid_landmark_dimensions",
            f"Frame {frame_idx} hand {hand_idx}: expected 21 landmarks, got {len(points) if isinstance(points, (list, tuple)) else type(points).__name__}.",
            status_code=422,
        )
    for lm_idx, pt in enumerate(points):
        if not isinstance(pt, (list, tuple)) or len(pt) != 3:
            raise QualityError(
                "invalid_landmark_dimensions",
                f"Frame {frame_idx} hand {hand_idx} landmark {lm_idx}: expected (x, y, z) tuple of length 3.",
                status_code=422,
            )
        for coord in pt:
            val = float(coord)
            if not math.isfinite(val):
                raise QualityError(
                    "non_finite_coordinates",
                    f"Frame {frame_idx} hand {hand_idx} landmark {lm_idx}: non-finite coordinate detected.",
                    status_code=422,
                )


def validate_temporal_sample(
    *,
    frames: list[dict[str, Any]],
    sample_id: str,
    sequence_hash: str,
    existing_sample_ids: set[str],
    existing_sequence_hashes: set[str],
    vocab_info: dict[str, Any],
    consent_ref: dict[str, Any] | None,
    session_record: dict[str, Any] | None,
    participant_id: str,
    config: QualityConfig | None = None,
    two_hands_required: bool | None = None,
    allow_duplicate_sequence: bool = False,
) -> QualityResult:
    """Run all configured technical & relational quality checks on a temporal sequence sample."""
    cfg = config or QualityConfig()
    issues: list[QualityIssue] = []

    if sample_id in existing_sample_ids:
        issues.append(
            QualityIssue("duplicate_sample_id", "error", f"Sample ID '{sample_id}' already exists.")
        )
    if not allow_duplicate_sequence and sequence_hash in existing_sequence_hashes:
        issues.append(
            QualityIssue(
                "duplicate_sequence_hash",
                "error",
                "Identical temporal sequence hash already exists in this dataset.",
            )
        )
    if not consent_ref or not consent_ref.get("consent_id"):
        issues.append(
            QualityIssue(
                "missing_consent_reference",
                "error",
                "Sample lacks a verified active consent reference.",
            )
        )
    if session_record is None or session_record.get("participant_id") != participant_id:
        issues.append(
            QualityIssue(
                "invalid_participant_session",
                "error",
                "Session does not exist or belongs to a different participant.",
            )
        )

    if not frames:
        issues.append(QualityIssue("empty_sequence", "error", "Temporal sequence contains 0 frames."))
        return QualityResult(
            status="rejected",
            technically_valid=False,
            linguistically_verified=False,
            quality_check_version=cfg.quality_check_version,
            issues=issues,
            metrics={"frame_count": 0},
        )

    frame_count = len(frames)
    if frame_count < cfg.min_frames:
        issues.append(
            QualityIssue(
                "insufficient_frames",
                "error",
                f"Sequence has {frame_count} frames (< min_frames={cfg.min_frames}).",
            )
        )
    if frame_count > cfg.max_frames:
        issues.append(
            QualityIssue(
                "excessive_frames",
                "error",
                f"Sequence has {frame_count} frames (> max_frames={cfg.max_frames}).",
            )
        )

    timestamps: list[float] = []
    valid_hand_frames = 0
    two_hand_frames = 0
    no_hand_frames = 0

    for idx, frame in enumerate(frames):
        ts_raw = frame.get("timestamp_ms")
        try:
            ts = float(ts_raw)
        except (TypeError, ValueError):
            issues.append(
                QualityIssue("non_monotonic_timestamps", "error", f"Frame {idx} has invalid timestamp {ts_raw!r}.")
            )
            continue
        if not math.isfinite(ts) or ts < 0.0:
            issues.append(
                QualityIssue("non_finite_coordinates", "error", f"Frame {idx} timestamp is negative or non-finite.")
            )
        elif timestamps and ts <= timestamps[-1]:
            issues.append(
                QualityIssue(
                    "non_monotonic_timestamps",
                    "error",
                    f"Timestamps are non-monotonic at frame {idx} ({ts} <= {timestamps[-1]}).",
                )
            )
        timestamps.append(ts)

        hands = frame.get("hands", ())
        if not isinstance(hands, (list, tuple)):
            issues.append(
                QualityIssue("invalid_landmark_dimensions", "error", f"Frame {idx} 'hands' must be a sequence.")
            )
            continue
        if len(hands) == 0:
            no_hand_frames += 1
        else:
            valid_hands_in_frame = 0
            for h_idx, h in enumerate(hands):
                try:
                    validate_landmark_points(h.get("landmarks"), frame_idx=idx, hand_idx=h_idx)
                    valid_hands_in_frame += 1
                except QualityError as exc:
                    issues.append(QualityIssue(exc.code, "error", exc.message))
            if valid_hands_in_frame > 0:
                valid_hand_frames += 1
            if valid_hands_in_frame >= 2:
                two_hand_frames += 1

    duration_ms = (timestamps[-1] - timestamps[0]) if len(timestamps) >= 2 else 0.0
    step_gaps = [timestamps[i] - timestamps[i - 1] for i in range(1, len(timestamps))]
    max_gap_ms = max(step_gaps) if step_gaps else 0.0

    if len(timestamps) >= 2 and duration_ms < cfg.min_duration_ms:
        issues.append(
            QualityIssue(
                "duration_too_short",
                "error",
                f"Sequence duration {duration_ms:.1f}ms < min_duration_ms={cfg.min_duration_ms}.",
            )
        )
    if duration_ms > cfg.max_duration_ms:
        issues.append(
            QualityIssue(
                "duration_too_long",
                "error",
                f"Sequence duration {duration_ms:.1f}ms > max_duration_ms={cfg.max_duration_ms}.",
            )
        )
    if max_gap_ms > cfg.max_gap_ms:
        issues.append(
            QualityIssue(
                "excessive_frame_gap",
                "error",
                f"Inter-frame gap {max_gap_ms:.1f}ms exceeds max_gap_ms={cfg.max_gap_ms}.",
            )
        )

    valid_hand_fraction = valid_hand_frames / max(1, frame_count)
    two_hand_fraction = two_hand_frames / max(1, frame_count)

    if valid_hand_frames == 0:
        issues.append(
            QualityIssue("no_hand_landmarks", "error", "Sequence contains zero frames with valid hand landmarks.")
        )
    elif valid_hand_fraction < cfg.min_valid_hand_fraction:
        issues.append(
            QualityIssue(
                "excessive_no_hand_dropout",
                "review",
                f"Valid hand fraction {valid_hand_fraction:.2f} < threshold {cfg.min_valid_hand_fraction:.2f}.",
            )
        )

    needs_two_hands = (
        two_hands_required
        if two_hands_required is not None
        else bool(cfg.require_two_hands or vocab_info.get("spec_requires_two_hands"))
    )
    if needs_two_hands and two_hand_fraction < cfg.min_two_hand_fraction:
        issues.append(
            QualityIssue(
                "incomplete_two_hand_sequence",
                "review",
                f"Two-hand sign candidate shows two hands in {two_hand_fraction:.2f} of frames (< {cfg.min_two_hand_fraction:.2f}).",
            )
        )

    has_error = any(i.severity == "error" for i in issues)
    has_review = any(i.severity == "review" for i in issues)

    if has_error:
        status = "rejected"
    elif has_review:
        status = "needs_review"
    else:
        status = "accepted"

    return QualityResult(
        status=status,
        technically_valid=not has_error,
        linguistically_verified=False,
        quality_check_version=cfg.quality_check_version,
        issues=issues,
        metrics={
            "frame_count": frame_count,
            "valid_hand_frames": valid_hand_frames,
            "no_hand_frames": no_hand_frames,
            "two_hand_frames": two_hand_frames,
            "valid_hand_fraction": round(valid_hand_fraction, 4),
            "two_hand_fraction": round(two_hand_fraction, 4),
            "duration_ms": round(duration_ms, 2),
            "max_gap_ms": round(max_gap_ms, 2),
        },
    )


def validate_annotation_transition(
    *,
    current_status: str,
    target_status: str,
    source: str,
    annotator_id: str | None,
    verifier_id: str | None,
    current_annotator_id: str | None,
    rejection_reason: str | None,
) -> None:
    """Enforce strict human-verified annotation lifecycle without auto-promoting model outputs."""
    if target_status not in ANNOTATION_STATES:
        raise QualityError(
            "invalid_annotation_state",
            f"Unsupported annotation status {target_status!r}. Allowed: {sorted(ANNOTATION_STATES)}.",
            status_code=400,
        )

    allowed_next = VALID_ANNOTATION_TRANSITIONS.get(current_status, frozenset())
    if target_status not in allowed_next:
        raise QualityError(
            "invalid_annotation_transition",
            f"Illegal annotation transition '{current_status}' -> '{target_status}'. Allowed next: {sorted(allowed_next)}.",
            status_code=409,
        )

    src_lower = (source or "human").strip().lower()
    if src_lower in {"machine", "machine_prediction", "model", "auto", "heuristic"} and target_status in {
        "annotated",
        "independently_verified",
        "accepted",
    }:
        raise QualityError(
            "machine_prediction_cannot_become_truth",
            "Machine-generated predictions must never automatically transition to human ground-truth states.",
            status_code=403,
        )

    if target_status == "rejected":
        if not (rejection_reason or "").strip():
            raise QualityError(
                "missing_rejection_reason",
                "Rejected samples must provide a non-empty rejection_reason.",
                status_code=400,
            )
        return

    if target_status in {"annotated", "independently_verified", "accepted"}:
        if not annotator_id and not current_annotator_id:
            raise QualityError(
                "missing_annotator_id",
                "A pseudonymous human annotator_id is required.",
                status_code=400,
            )

    if target_status in {"independently_verified", "accepted"}:
        eff_annotator = current_annotator_id or annotator_id
        if not verifier_id:
            raise QualityError(
                "missing_verifier_id",
                "Independent human verifier_id is required before marking a sample independently_verified or accepted.",
                status_code=400,
            )
        if verifier_id == eff_annotator:
            raise QualityError(
                "self_verification_forbidden",
                "Independent verification requires a verifier_id distinct from annotator_id.",
                status_code=403,
            )

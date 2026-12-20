"""Versioned temporal gesture recognizer interface and fail-closed implementations."""

from __future__ import annotations

import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from .temporal_features import TemporalWindowFeatures


INCOMPLETE_SEQUENCE_REASONS = frozenset(
    {
        "no_hand_detected",
        "insufficient_temporal_window",
        "interrupted_hand_dropout",
        "insufficient_motion",
        "missing_second_hand_for_two_hand_sign",
    }
)


def classify_temporal_category(
    *,
    status: str,
    rejection_reason: str | None,
    trained: bool,
    validated: bool,
) -> str:
    """Map temporal output and provenance into explicit non-misleading categories."""
    if rejection_reason in INCOMPLETE_SEQUENCE_REASONS or status == "no_hand":
        return "incomplete_sequence"
    if rejection_reason == "temporal_model_untrained":
        return "motion_awaiting_validation"
    if status == "recognized":
        return "motion_verified" if (trained and validated) else "experimental_model_output"
    return "unrecognized"


@dataclass(frozen=True, slots=True)
class TemporalClassificationOutput:
    """Structured temporal decision output preserving explicit rejection states."""

    gesture_id: str | None
    status: str  # "recognized" | "uncertain" | "unknown" | "no_hand"
    confidence: float
    margin: float
    top_candidates: list[dict[str, Any]]
    rejected: bool
    rejection_reason: str | None
    window_stats: dict[str, Any]
    requires_two_hands: bool = False
    prediction_category: str = "unrecognized"


class TemporalRecognizer(Protocol):
    """Contract every versioned temporal classifier must implement."""

    engine_id: str
    version: str
    window_size: int
    trained: bool
    validated: bool

    def predict_sequence(
        self,
        window: TemporalWindowFeatures,
        *,
        min_confidence: float | None = None,
        min_margin: float | None = None,
    ) -> TemporalClassificationOutput: ...


class TemporalFoundationRecognizer:
    """Honest, fail-closed foundation recognizer before human dynamic data exists.

    Runs full window validation (dropout checks, minimum frame sufficiency,
    no-hand detection, kinematics) and explicitly refuses to fabricate dynamic
    sign predictions until a human-validated temporal model is trained.
    """

    engine_id = "signary-temporal-foundation-v1"
    version = "0.1.0"
    trained = False
    validated = False

    def __init__(
        self,
        *,
        window_size: int = 20,
        min_frames: int = 8,
        min_valid_hand_fraction: float = 0.60,
    ) -> None:
        self.window_size = window_size
        self.min_frames = min_frames
        self.min_valid_hand_fraction = min_valid_hand_fraction

    def predict_sequence(
        self,
        window: TemporalWindowFeatures,
        *,
        min_confidence: float | None = None,
        min_margin: float | None = None,
    ) -> TemporalClassificationOutput:
        stats = window.summary()
        if window.valid_hand_frames == 0:
            return TemporalClassificationOutput(
                gesture_id=None,
                status="no_hand",
                confidence=0.0,
                margin=0.0,
                top_candidates=[],
                rejected=True,
                rejection_reason="no_hand_detected",
                window_stats=stats,
                prediction_category="incomplete_sequence",
            )

        if window.frame_count < self.min_frames:
            return TemporalClassificationOutput(
                gesture_id=None,
                status="uncertain",
                confidence=0.0,
                margin=0.0,
                top_candidates=[],
                rejected=True,
                rejection_reason="insufficient_temporal_window",
                window_stats=stats,
                prediction_category="incomplete_sequence",
            )

        if window.valid_hand_fraction < self.min_valid_hand_fraction:
            return TemporalClassificationOutput(
                gesture_id=None,
                status="uncertain",
                confidence=0.0,
                margin=0.0,
                top_candidates=[],
                rejected=True,
                rejection_reason="interrupted_hand_dropout",
                window_stats=stats,
                prediction_category="incomplete_sequence",
            )

        return TemporalClassificationOutput(
            gesture_id=None,
            status="unknown",
            confidence=0.0,
            margin=0.0,
            top_candidates=[],
            rejected=True,
            rejection_reason="temporal_model_untrained",
            window_stats=stats,
            prediction_category="motion_awaiting_validation",
        )


class TemporalSequenceClassifier:
    """Trained temporal sklearn-compatible sequence classifier with two-hand fail-closed gates."""

    def __init__(
        self,
        *,
        pipeline: Any,
        classes: list[str],
        engine_id: str = "signary-temporal-ml-v1",
        version: str = "1.0.0",
        window_size: int = 20,
        min_frames: int = 8,
        min_valid_hand_fraction: float = 0.60,
        min_confidence: float = 0.65,
        min_margin: float = 0.15,
        two_hand_classes: frozenset[str] = frozenset(),
        motion_classes: frozenset[str] = frozenset(),
        min_motion_speed: float = 0.0,
        validated: bool = True,
    ) -> None:
        self._pipeline = pipeline
        self._classes = list(classes)
        self.engine_id = engine_id
        self.version = version
        self.window_size = window_size
        self.min_frames = min_frames
        self.min_valid_hand_fraction = min_valid_hand_fraction
        self.min_confidence = min_confidence
        self.min_margin = min_margin
        self.two_hand_classes = two_hand_classes
        self.motion_classes = motion_classes
        self.min_motion_speed = min_motion_speed
        self.trained = True
        self.validated = validated

    @classmethod
    def from_artifact(
        cls,
        artifact_path: Path,
        *,
        engine_id: str,
        version: str,
        validated: bool = True,
    ) -> "TemporalSequenceClassifier":
        with open(artifact_path, "rb") as f:
            payload = pickle.load(f)
        return cls(
            pipeline=payload["pipeline"],
            classes=list(payload["classes"]),
            engine_id=engine_id,
            version=version,
            min_confidence=float(payload.get("min_confidence", 0.65)),
            min_margin=float(payload.get("min_margin", 0.15)),
            two_hand_classes=frozenset(payload.get("two_hand_classes") or ()),
            motion_classes=frozenset(payload.get("motion_classes") or ()),
            min_motion_speed=float(payload.get("min_motion_speed", 0.03)),
            validated=validated,
        )

    def predict_sequence(
        self,
        window: TemporalWindowFeatures,
        *,
        min_confidence: float | None = None,
        min_margin: float | None = None,
    ) -> TemporalClassificationOutput:
        stats = window.summary()
        conf_gate = self.min_confidence if min_confidence is None else min_confidence
        margin_gate = self.min_margin if min_margin is None else min_margin

        if window.valid_hand_frames == 0:
            return TemporalClassificationOutput(
                gesture_id=None,
                status="no_hand",
                confidence=0.0,
                margin=0.0,
                top_candidates=[],
                rejected=True,
                rejection_reason="no_hand_detected",
                window_stats=stats,
                prediction_category="incomplete_sequence",
            )

        if window.frame_count < self.min_frames:
            return TemporalClassificationOutput(
                gesture_id=None,
                status="uncertain",
                confidence=0.0,
                margin=0.0,
                top_candidates=[],
                rejected=True,
                rejection_reason="insufficient_temporal_window",
                window_stats=stats,
                prediction_category="incomplete_sequence",
            )

        if window.valid_hand_fraction < self.min_valid_hand_fraction:
            return TemporalClassificationOutput(
                gesture_id=None,
                status="uncertain",
                confidence=0.0,
                margin=0.0,
                top_candidates=[],
                rejected=True,
                rejection_reason="interrupted_hand_dropout",
                window_stats=stats,
                prediction_category="incomplete_sequence",
            )

        probs = np.asarray(
            self._pipeline.predict_proba(window.feature_vector.reshape(1, -1))[0],
            dtype=np.float64,
        )
        order = np.argsort(probs)[::-1]
        top_idx = int(order[0])
        top_label = self._classes[top_idx]
        top_prob = float(probs[top_idx])
        second_prob = float(probs[order[1]]) if len(order) > 1 else 0.0
        margin = float(top_prob - second_prob)

        candidates = [
            {
                "id": self._classes[int(idx)],
                "label": self._classes[int(idx)],
                "confidence": round(float(probs[int(idx)]), 4),
            }
            for idx in order[:4]
        ]

        if top_label in self.two_hand_classes and window.two_hand_fraction < 0.50:
            return TemporalClassificationOutput(
                gesture_id=None,
                status="uncertain",
                confidence=round(top_prob, 4),
                margin=round(margin, 4),
                top_candidates=candidates,
                rejected=True,
                rejection_reason="missing_second_hand_for_two_hand_sign",
                requires_two_hands=True,
                window_stats=stats,
                prediction_category="incomplete_sequence",
            )

        if (
            self.min_motion_speed > 0.0
            and top_label in self.motion_classes
            and window.primary_speed_rms < self.min_motion_speed
            and float(np.hypot(*window.primary_net_displacement)) < 0.04
        ):
            return TemporalClassificationOutput(
                gesture_id=None,
                status="uncertain",
                confidence=round(top_prob, 4),
                margin=round(margin, 4),
                top_candidates=candidates,
                rejected=True,
                rejection_reason="insufficient_motion",
                requires_two_hands=top_label in self.two_hand_classes,
                window_stats=stats,
                prediction_category="incomplete_sequence",
            )

        if top_prob < conf_gate:
            return TemporalClassificationOutput(
                gesture_id=None,
                status="unknown" if top_prob < 0.35 else "uncertain",
                confidence=round(top_prob, 4),
                margin=round(margin, 4),
                top_candidates=candidates,
                rejected=True,
                rejection_reason="low_confidence",
                window_stats=stats,
                prediction_category="unrecognized",
            )

        if len(order) > 1 and margin < margin_gate:
            return TemporalClassificationOutput(
                gesture_id=None,
                status="uncertain",
                confidence=round(top_prob, 4),
                margin=round(margin, 4),
                top_candidates=candidates,
                rejected=True,
                rejection_reason="ambiguous_margin",
                window_stats=stats,
                prediction_category="unrecognized",
            )

        return TemporalClassificationOutput(
            gesture_id=top_label,
            status="recognized",
            confidence=round(top_prob, 4),
            margin=round(margin, 4),
            top_candidates=candidates,
            rejected=False,
            rejection_reason=None,
            requires_two_hands=top_label in self.two_hand_classes,
            window_stats=stats,
            prediction_category=classify_temporal_category(
                status="recognized",
                rejection_reason=None,
                trained=self.trained,
                validated=self.validated,
            ),
        )

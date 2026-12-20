"""Versioned recognition request/response contracts.

This module is intentionally framework-independent (zero FastAPI imports) so
desktop, browser, ONNX, Android, and Python server runtimes share one stable,
strictly validated data contract.
"""

from __future__ import annotations

import math
from typing import Final, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CONTRACT_VERSION: Final[str] = "2.0.0"
SUPPORTED_CONTRACT_VERSIONS: Final[frozenset[str]] = frozenset({CONTRACT_VERSION})

FEATURE_SCHEMA_ID: Final[str] = "signary.hand_landmarks.v1"
SUPPORTED_FEATURE_SCHEMAS: Final[frozenset[str]] = frozenset({FEATURE_SCHEMA_ID})

RAW_LANDMARK_POINTS: Final[int] = 21
RAW_LANDMARK_DIMS: Final[int] = 3
NORMALIZED_FEATURE_DIM: Final[int] = 79

RuntimeId = Literal[
    "python_server",
    "typescript_browser",
    "onnx_runtime",
    "android_local",
]
InputType = Literal["no_hand", "raw_landmarks", "normalized_features", "sequence"]
RecognitionStatus = Literal["no_hand", "unknown", "uncertain", "recognized"]
Handedness = Literal["Right", "Left"]


class ContractValidationError(ValueError):
    """Structured error raised on invalid recognition contracts or routing."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


def _validate_finite_float(value: float, field_name: str) -> float:
    fval = float(value)
    if not math.isfinite(fval):
        raise ContractValidationError(
            "non_finite_input",
            f"Field '{field_name}' contains non-finite value ({value!r}).",
        )
    return fval


class HandMetadataContract(BaseModel):
    """Explicit metadata describing the detected hand observation."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    present: bool = True
    handedness: Handedness
    aspect_ratio: float = Field(default=1.0, alias="aspectRatio")
    too_small: bool = Field(default=False, alias="tooSmall")
    hand_count: int = Field(default=1, ge=0, alias="handCount")
    detection_score: float = Field(default=1.0, alias="detectionScore")

    @field_validator("aspect_ratio")
    @classmethod
    def _check_aspect_ratio(cls, value: float) -> float:
        fval = _validate_finite_float(value, "handMetadata.aspectRatio")
        if fval <= 0.0:
            raise ContractValidationError(
                "invalid_hand_metadata",
                "Field 'handMetadata.aspectRatio' must be positive.",
            )
        return fval

    @field_validator("detection_score")
    @classmethod
    def _check_detection_score(cls, value: float) -> float:
        fval = _validate_finite_float(value, "handMetadata.detectionScore")
        if fval < 0.0 or fval > 1.0:
            raise ContractValidationError(
                "invalid_hand_metadata",
                "Field 'handMetadata.detectionScore' must be within [0.0, 1.0].",
            )
        return fval


class ScoreSemantics(BaseModel):
    """Documents the statistical meaning (or non-calibrated nature) of scores."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["uncalibrated_heuristic_softmax"] = "uncalibrated_heuristic_softmax"
    calibrated: bool = False
    ood_anchor_logit: float = Field(default=0.55, alias="oodAnchorLogit")
    description: str = (
        "Uncalibrated heuristic softmax over deterministic geometric rule logits "
        "with a fixed OOD anchor (0.55). Scores are heuristic confidence surrogates, "
        "not calibrated posterior probabilities."
    )


class AlternativeCandidateContract(BaseModel):
    """Top runner-up class candidate returned alongside the decision."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    gesture_id: str = Field(alias="gestureId")
    label: str
    display: str
    kind: str
    meaning: str
    score: float


class EngineModelSummary(BaseModel):
    """Public summary describing the model or rule set behind a response."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    id: str
    version: str
    engine: str
    engine_type: str = Field(alias="engineType")
    usable: bool
    trained: bool
    calibrated: bool


def _validate_landmark_grid(landmarks: list[list[float]], field_name: str) -> list[list[float]]:
    if len(landmarks) != RAW_LANDMARK_POINTS:
        raise ContractValidationError(
            "invalid_input_dimensions",
            f"{field_name} must contain exactly {RAW_LANDMARK_POINTS} landmarks, got {len(landmarks)}.",
        )
    sanitized: list[list[float]] = []
    for idx, pt in enumerate(landmarks):
        if len(pt) != RAW_LANDMARK_DIMS:
            raise ContractValidationError(
                "invalid_input_dimensions",
                f"{field_name}[{idx}] must have {RAW_LANDMARK_DIMS} coordinates, got {len(pt)}.",
            )
        sanitized.append(
            [
                _validate_finite_float(pt[0], f"{field_name}[{idx}][0]"),
                _validate_finite_float(pt[1], f"{field_name}[{idx}][1]"),
                _validate_finite_float(pt[2], f"{field_name}[{idx}][2]"),
            ]
        )
    return sanitized


class SequenceHandContract(BaseModel):
    """One hand observation inside a contract sequence frame."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    raw_landmarks: list[list[float]] = Field(alias="rawLandmarks")
    handedness: Handedness
    detection_score: float = Field(default=1.0, alias="detectionScore")
    too_small: bool = Field(default=False, alias="tooSmall")

    @field_validator("detection_score")
    @classmethod
    def _check_score(cls, value: float) -> float:
        fval = _validate_finite_float(value, "sequenceFrames.hands.detectionScore")
        if fval < 0.0 or fval > 1.0:
            raise ContractValidationError(
                "invalid_hand_metadata",
                "detectionScore must be within [0.0, 1.0].",
            )
        return fval

    @field_validator("raw_landmarks")
    @classmethod
    def _check_grid(cls, value: list[list[float]]) -> list[list[float]]:
        return _validate_landmark_grid(value, "sequenceFrames.hands.rawLandmarks")


class SequenceObservationContract(BaseModel):
    """One chronological frame containing 0..2 detected hands."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    timestamp_ms: float = Field(alias="timestampMs")
    aspect_ratio: float = Field(default=1.0, alias="aspectRatio")
    mirrored: bool = False
    hands: list[SequenceHandContract] = Field(default_factory=list, max_length=2)

    @field_validator("timestamp_ms")
    @classmethod
    def _check_ts(cls, value: float) -> float:
        fval = _validate_finite_float(value, "sequenceFrames.timestampMs")
        if fval < 0.0:
            raise ContractValidationError("invalid_request", "timestampMs must be >= 0.")
        return fval

    @field_validator("aspect_ratio")
    @classmethod
    def _check_ar(cls, value: float) -> float:
        fval = _validate_finite_float(value, "sequenceFrames.aspectRatio")
        if fval <= 0.0:
            raise ContractValidationError("invalid_hand_metadata", "aspectRatio must be > 0.")
        return fval


class RecognitionRequestContract(BaseModel):
    """Strict versioned recognition input contract."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    request_id: str = Field(default_factory=lambda: uuid4().hex, alias="requestId")
    contract_version: str = Field(default=CONTRACT_VERSION, alias="contractVersion")
    input_type: InputType = Field(alias="inputType")
    feature_schema_id: str = Field(default=FEATURE_SCHEMA_ID, alias="featureSchemaId")
    raw_landmarks: list[list[float]] | None = Field(default=None, alias="rawLandmarks")
    normalized_features: list[float] | None = Field(default=None, alias="normalizedFeatures")
    hand_metadata: HandMetadataContract | None = Field(default=None, alias="handMetadata")
    secondary_landmarks: list[list[float]] | None = Field(default=None, alias="secondaryLandmarks")
    secondary_hand_metadata: HandMetadataContract | None = Field(
        default=None, alias="secondaryHandMetadata"
    )
    sequence_frames: list[SequenceObservationContract] | None = Field(
        default=None, alias="sequenceFrames"
    )
    mirrored: bool = False
    requested_engine: str = Field(default="landmark_core", alias="requestedEngine")
    requested_model_id: str | None = Field(default=None, alias="requestedModelId")
    confidence_threshold: float | None = Field(default=None, alias="confidenceThreshold")
    margin_threshold: float | None = Field(default=None, alias="marginThreshold")
    runtime_id: RuntimeId = Field(default="python_server", alias="runtimeId")

    @field_validator("contract_version")
    @classmethod
    def _check_contract_version(cls, value: str) -> str:
        if value not in SUPPORTED_CONTRACT_VERSIONS:
            raise ContractValidationError(
                "invalid_contract_version",
                f"Unsupported contractVersion '{value}'. Supported: {sorted(SUPPORTED_CONTRACT_VERSIONS)}.",
            )
        return value

    @field_validator("feature_schema_id")
    @classmethod
    def _check_feature_schema(cls, value: str) -> str:
        if value not in SUPPORTED_FEATURE_SCHEMAS:
            raise ContractValidationError(
                "incompatible_feature_schema",
                f"Incompatible featureSchemaId '{value}'. Expected '{FEATURE_SCHEMA_ID}'.",
            )
        return value

    @field_validator("requested_engine")
    @classmethod
    def _check_engine_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ContractValidationError(
                "unsupported_engine",
                "Field 'requestedEngine' must be a non-empty engine identifier.",
            )
        return cleaned

    @field_validator("confidence_threshold", "margin_threshold")
    @classmethod
    def _check_optional_thresholds(cls, value: float | None) -> float | None:
        if value is None:
            return None
        fval = _validate_finite_float(value, "threshold")
        if fval < 0.0 or fval > 1.0:
            raise ContractValidationError(
                "invalid_request",
                "Decision thresholds must lie within [0.0, 1.0].",
            )
        return fval

    @model_validator(mode="after")
    def _validate_payload_consistency(self) -> "RecognitionRequestContract":
        if self.input_type == "no_hand":
            if (
                self.raw_landmarks is not None
                or self.normalized_features is not None
                or self.secondary_landmarks is not None
                or self.sequence_frames is not None
            ):
                raise ContractValidationError(
                    "invalid_request",
                    "inputType='no_hand' must not supply rawLandmarks, secondaryLandmarks, sequenceFrames, or normalizedFeatures.",
                )
            if self.hand_metadata is not None and self.hand_metadata.present:
                raise ContractValidationError(
                    "invalid_request",
                    "inputType='no_hand' requires handMetadata.present=False when provided.",
                )
            return self

        if self.input_type == "sequence":
            if not self.sequence_frames:
                raise ContractValidationError(
                    "invalid_input_dimensions",
                    "sequenceFrames must be non-empty when inputType='sequence'.",
                )
            last_ts = -1.0
            for idx, frame in enumerate(self.sequence_frames):
                if frame.timestamp_ms <= last_ts and idx > 0:
                    raise ContractValidationError(
                        "invalid_request",
                        f"sequenceFrames timestamps must be strictly increasing (index {idx}).",
                    )
                last_ts = frame.timestamp_ms
            return self

        if self.hand_metadata is None:
            raise ContractValidationError(
                "missing_hand_metadata",
                f"handMetadata is required for inputType='{self.input_type}'.",
            )
        if not self.hand_metadata.present:
            raise ContractValidationError(
                "invalid_hand_metadata",
                f"handMetadata.present must be True for inputType='{self.input_type}'.",
            )

        if self.input_type == "raw_landmarks":
            if self.normalized_features is not None:
                raise ContractValidationError(
                    "invalid_request",
                    "Provide only rawLandmarks when inputType='raw_landmarks'.",
                )
            if self.raw_landmarks is None:
                raise ContractValidationError(
                    "invalid_input_dimensions",
                    "rawLandmarks is required when inputType='raw_landmarks'.",
                )
            self.raw_landmarks = _validate_landmark_grid(self.raw_landmarks, "rawLandmarks")
            if self.secondary_landmarks is not None:
                self.secondary_landmarks = _validate_landmark_grid(
                    self.secondary_landmarks, "secondaryLandmarks"
                )
            return self

        # input_type == "normalized_features"
        if self.raw_landmarks is not None:
            raise ContractValidationError(
                "invalid_request",
                "Provide only normalizedFeatures when inputType='normalized_features'.",
            )
        if self.normalized_features is None:
            raise ContractValidationError(
                "invalid_input_dimensions",
                "normalizedFeatures is required when inputType='normalized_features'.",
            )
        if len(self.normalized_features) != NORMALIZED_FEATURE_DIM:
            raise ContractValidationError(
                "invalid_input_dimensions",
                f"normalizedFeatures must have length {NORMALIZED_FEATURE_DIM}, got {len(self.normalized_features)}.",
            )
        self.normalized_features = [
            _validate_finite_float(v, f"normalizedFeatures[{idx}]")
            for idx, v in enumerate(self.normalized_features)
        ]
        return self


class RecognitionResponseContract(BaseModel):
    """Strict versioned recognition output contract."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    request_id: str = Field(alias="requestId")
    contract_version: str = Field(default=CONTRACT_VERSION, alias="contractVersion")
    predicted_label: str | None = Field(default=None, alias="predictedLabel")
    gesture_label: str | None = Field(default=None, alias="gestureLabel")
    display_label: str | None = Field(default=None, alias="displayLabel")
    kind: str | None = None
    meaning: str | None = None
    limitations: str | None = None
    score: float
    confidence: float
    score_semantics: ScoreSemantics = Field(default_factory=ScoreSemantics, alias="scoreSemantics")
    margin: float
    status: RecognitionStatus
    rejection_reason: str | None = Field(default=None, alias="rejectionReason")
    alternatives: list[AlternativeCandidateContract] = Field(default_factory=list)
    engine_id: str = Field(alias="engineId")
    engine_version: str = Field(alias="engineVersion")
    runtime_id: RuntimeId = Field(alias="runtimeId")
    feature_schema_id: str = Field(alias="featureSchemaId")
    warnings: list[str] = Field(default_factory=list)
    requires_human_confirmation: Literal[True] = Field(
        default=True,
        alias="requiresHumanConfirmation",
    )
    model_info: EngineModelSummary = Field(alias="modelInfo")

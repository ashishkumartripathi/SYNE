"""Adapters connecting RecognitionEngineInterface to landmark_core and API v1.

Zero FastAPI imports are allowed in this module.
"""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np

from app.recognition.contract import (
    CONTRACT_VERSION,
    FEATURE_SCHEMA_ID,
    NORMALIZED_FEATURE_DIM,
    AlternativeCandidateContract,
    ContractValidationError,
    EngineModelSummary,
    HandMetadataContract,
    RecognitionRequestContract,
    RecognitionResponseContract,
    RuntimeId,
    ScoreSemantics,
)
from app.recognition.interface import EngineDescriptor, RecognitionEngineInterface
from app.vision.landmark_classifier import LandmarkCoreClassifier
from app.vision.landmark_features import (
    LandmarkValidationError,
    NormalizedHandFeatures,
    extract_landmark_features,
)
from app.vocabulary import CORE_LANDMARK_MAP, CORE_LANDMARK_VOCABULARY

_UNCALIBRATED_WARNING = (
    "landmark_core scores come from uncalibrated deterministic geometric rules "
    "with a fixed OOD residual anchor (0.55); human confirmation is required."
)


def features_from_normalized_vector(
    vector: Sequence[float],
    metadata: HandMetadataContract,
) -> NormalizedHandFeatures:
    """Reconstruct NormalizedHandFeatures from the canonical 79-dim feature vector."""
    if len(vector) != NORMALIZED_FEATURE_DIM:
        raise ContractValidationError(
            "invalid_input_dimensions",
            f"Expected {NORMALIZED_FEATURE_DIM} normalized features, got {len(vector)}.",
        )
    arr = np.asarray(vector, dtype=np.float32)
    canonical = arr[:63].reshape((21, 3))
    ext = arr[63:68]
    straight = arr[68:73]
    return NormalizedHandFeatures(
        raw_landmarks=canonical.copy(),
        canonical_coords=canonical,
        palm_size=1.0,
        handedness=metadata.handedness,
        bbox_norm=(0.0, 0.0, 1.0, 1.0),
        bbox_area=1.0,
        edge_clipped=False,
        tilt_cos=float(arr[78]),
        tilt_sin=0.0,
        finger_extension={
            "thumb": float(ext[0]),
            "index": float(ext[1]),
            "middle": float(ext[2]),
            "ring": float(ext[3]),
            "pinky": float(ext[4]),
        },
        finger_straightness={
            "thumb": float(straight[0]),
            "index": float(straight[1]),
            "middle": float(straight[2]),
            "ring": float(straight[3]),
            "pinky": float(straight[4]),
        },
        thumb_vertical_score=float(arr[73]),
        thumb_out_ratio=float(arr[74]),
        thumb_index_pinch_ratio=float(arr[75]),
        index_middle_sep_ratio=float(arr[76]),
        finger_spread_ratio=float(arr[77]),
        feature_vector=arr,
    )


class LandmarkCoreAdapter(RecognitionEngineInterface):
    """RecognitionEngineInterface adapter wrapping LandmarkCoreClassifier."""

    def __init__(
        self,
        classifier: LandmarkCoreClassifier | None = None,
        *,
        engine_id: str = "signary-landmark_core",
        engine_version: str = "1.0.0",
        runtime_id: RuntimeId = "python_server",
    ) -> None:
        self._classifier = classifier or LandmarkCoreClassifier()
        self._engine_id = engine_id
        self._engine_version = engine_version
        self._runtime_id = runtime_id
        self._descriptor = EngineDescriptor(
            engineId=engine_id,
            engineVersion=engine_version,
            engineFamily="landmark_core",
            engineType="deterministic_geometric_rules",
            runtimeId=runtime_id,
            supportedSchemas=(FEATURE_SCHEMA_ID,),
            supportedContractVersions=(CONTRACT_VERSION,),
            supportedInputTypes=("no_hand", "raw_landmarks", "normalized_features"),
            trained=False,
            calibrated=False,
            usable=True,
            vocabularySize=len(CORE_LANDMARK_VOCABULARY),
            requiresHumanConfirmation=True,
        )

    @property
    def descriptor(self) -> EngineDescriptor:
        return self._descriptor

    @property
    def classifier(self) -> LandmarkCoreClassifier:
        return self._classifier

    def supports_schema(
        self,
        feature_schema_id: str,
        contract_version: str = CONTRACT_VERSION,
    ) -> bool:
        return (
            feature_schema_id in self._descriptor.supported_schemas
            and contract_version in self._descriptor.supported_contract_versions
        )

    def validate_request(self, request: RecognitionRequestContract) -> None:
        if request.runtime_id != self._descriptor.runtime_id:
            raise ContractValidationError(
                "unsupported_runtime",
                f"LandmarkCoreAdapter only executes on runtime '{self._descriptor.runtime_id}', "
                f"got '{request.runtime_id}'.",
            )
        if (
            request.requested_model_id is not None
            and request.requested_model_id != self._descriptor.engine_id
        ):
            raise ContractValidationError(
                "unsupported_engine",
                f"LandmarkCoreAdapter hosts '{self._descriptor.engine_id}', "
                f"not '{request.requested_model_id}'.",
            )
        if not self.supports_schema(request.feature_schema_id, request.contract_version):
            raise ContractValidationError(
                "incompatible_feature_schema",
                f"LandmarkCoreAdapter does not support schema '{request.feature_schema_id}' "
                f"with contractVersion '{request.contract_version}'.",
            )
        if request.input_type not in self._descriptor.supported_input_types:
            raise ContractValidationError(
                "invalid_request",
                f"Unsupported inputType '{request.input_type}' for landmark_core.",
            )

    def _model_summary(self) -> EngineModelSummary:
        return EngineModelSummary(
            id=self._engine_id,
            version=self._engine_version,
            engine="landmark_core",
            engineType="deterministic_geometric_rules",
            usable=True,
            trained=False,
            calibrated=False,
        )

    def predict(self, request: RecognitionRequestContract) -> RecognitionResponseContract:
        self.validate_request(request)
        model_summary = self._model_summary()
        warnings = [_UNCALIBRATED_WARNING]

        if request.input_type == "no_hand":
            return RecognitionResponseContract(
                requestId=request.request_id,
                contractVersion=request.contract_version,
                predictedLabel=None,
                gestureLabel=None,
                displayLabel=None,
                kind=None,
                meaning=None,
                limitations=None,
                score=0.0,
                confidence=0.0,
                scoreSemantics=ScoreSemantics(),
                margin=0.0,
                status="no_hand",
                rejectionReason="no_hand_detected",
                alternatives=[],
                engineId=self._engine_id,
                engineVersion=self._engine_version,
                runtimeId=request.runtime_id,
                featureSchemaId=request.feature_schema_id,
                warnings=warnings,
                requiresHumanConfirmation=True,
                modelInfo=model_summary,
            )

        assert request.hand_metadata is not None
        meta = request.hand_metadata

        if request.input_type == "raw_landmarks":
            assert request.raw_landmarks is not None
            try:
                feats = extract_landmark_features(
                    np.asarray(request.raw_landmarks, dtype=np.float32),
                    handedness=meta.handedness,
                    aspect_ratio=meta.aspect_ratio,
                )
            except LandmarkValidationError as exc:
                return RecognitionResponseContract(
                    requestId=request.request_id,
                    contractVersion=request.contract_version,
                    predictedLabel=None,
                    gestureLabel=None,
                    displayLabel=None,
                    kind=None,
                    meaning=None,
                    limitations=None,
                    score=0.0,
                    confidence=0.0,
                    scoreSemantics=ScoreSemantics(),
                    margin=0.0,
                    status="unknown",
                    rejectionReason=str(exc),
                    alternatives=[],
                    engineId=self._engine_id,
                    engineVersion=self._engine_version,
                    runtimeId=request.runtime_id,
                    featureSchemaId=request.feature_schema_id,
                    warnings=warnings + [f"landmark_validation_rejected:{exc}"],
                    requiresHumanConfirmation=True,
                    modelInfo=model_summary,
                )
        else:
            assert request.normalized_features is not None
            feats = features_from_normalized_vector(request.normalized_features, meta)

        cls_out = self._classifier.predict(
            feats,
            min_confidence=request.confidence_threshold,
            min_margin=request.margin_threshold,
        )

        alternatives = []
        for candidate in cls_out.top_candidates:
            gid = candidate["gesture_id"]
            core_g = CORE_LANDMARK_MAP.get(gid)
            alternatives.append(
                AlternativeCandidateContract(
                    gestureId=gid,
                    label=core_g.label if core_g else gid,
                    display=core_g.display if core_g else gid,
                    kind=core_g.kind if core_g else "word",
                    meaning=core_g.meaning if core_g else gid,
                    score=round(float(candidate["probability"]), 4),
                )
            )

        if meta.too_small:
            status = "unknown"
            predicted_label = None
            gesture_label = None
            display_label = None
            kind = None
            meaning = None
            limitations = None
            rejection_reason = "hand_too_small"
        elif cls_out.rejected or not cls_out.gesture_id:
            status = (
                "unknown"
                if cls_out.rejection_reason == "unsupported_or_low_confidence"
                and cls_out.confidence < 0.35
                else "uncertain"
            )
            predicted_label = None
            gesture_label = None
            display_label = None
            kind = None
            meaning = None
            limitations = None
            rejection_reason = cls_out.rejection_reason or "low_confidence"
        else:
            status = "recognized"
            core_g = CORE_LANDMARK_MAP.get(cls_out.gesture_id)
            predicted_label = cls_out.gesture_id
            gesture_label = core_g.label if core_g else cls_out.gesture_id
            display_label = core_g.display if core_g else cls_out.gesture_id
            kind = core_g.kind if core_g else "word"
            meaning = core_g.meaning if core_g else cls_out.gesture_id
            limitations = (
                core_g.limitations
                if core_g
                else "Deterministic geometric rule gesture."
            )
            rejection_reason = None

        rounded_score = round(float(cls_out.confidence), 4)
        rounded_margin = round(float(cls_out.margin), 4)

        return RecognitionResponseContract(
            requestId=request.request_id,
            contractVersion=request.contract_version,
            predictedLabel=predicted_label,
            gestureLabel=gesture_label,
            displayLabel=display_label,
            kind=kind,
            meaning=meaning,
            limitations=limitations,
            score=rounded_score,
            confidence=rounded_score,
            scoreSemantics=ScoreSemantics(),
            margin=rounded_margin,
            status=status,
            rejectionReason=rejection_reason,
            alternatives=alternatives,
            engineId=self._engine_id,
            engineVersion=self._engine_version,
            runtimeId=request.runtime_id,
            featureSchemaId=request.feature_schema_id,
            warnings=warnings,
            requiresHumanConfirmation=True,
            modelInfo=model_summary,
        )


def contract_response_to_legacy_v1(
    response: RecognitionResponseContract,
    *,
    hand_public: dict[str, Any],
    frame_width: int,
    frame_height: int,
    detect_ms: float,
    classify_ms: float,
    total_ms: float,
    source: str,
    window_stats: dict[str, Any] | None = None,
    prediction_category: str | None = None,
) -> dict[str, Any]:
    """Convert a versioned RecognitionResponseContract into the legacy /api/v1 dict."""
    gesture_payload: dict[str, Any] | None = None
    if response.status == "recognized" and response.predicted_label is not None:
        core_g = CORE_LANDMARK_MAP.get(response.predicted_label)
        gesture_payload = {
            "id": response.predicted_label,
            "label": (
                response.gesture_label
                or (core_g.label if core_g else response.predicted_label)
            ),
            "display": (
                response.display_label
                or (core_g.display if core_g else response.predicted_label)
            ),
            "kind": response.kind or (core_g.kind if core_g else "word"),
            "meaning": response.meaning or (core_g.meaning if core_g else response.predicted_label),
            "limitations": (
                response.limitations
                or (core_g.limitations if core_g else "Deterministic geometric rule gesture.")
            ),
        }

    alternatives_payload = [
        {
            "id": alt.gesture_id,
            "label": alt.label,
            "display": alt.display,
            "kind": alt.kind,
            "meaning": alt.meaning,
            "confidence": alt.score,
        }
        for alt in response.alternatives
    ]

    payload: dict[str, Any] = {
        "status": response.status,
        "gesture": gesture_payload,
        "confidence": response.confidence,
        "margin": response.margin,
        "rejection": {
            "reason": response.rejection_reason,
            "confidenceAccepted": response.status == "recognized",
        },
        "alternatives": alternatives_payload,
        "hand": hand_public,
        "frame": {"width": frame_width, "height": frame_height},
        "timing": {
            "detect": round(detect_ms, 2),
            "classify": round(classify_ms, 2),
            "total": round(total_ms, 2),
        },
        "source": source,
        "model": response.model_info.model_dump(by_alias=True),
    }
    if window_stats is not None:
        payload["windowStats"] = window_stats
    if prediction_category is not None:
        payload["predictionCategory"] = prediction_category
    return payload

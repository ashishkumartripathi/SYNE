"""Service layer: owns the model registry, engine pool, landmark classifiers, and dataset store."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any

import numpy as np

from .config import Settings
from .dataset.store import DatasetStore
from .dataset.temporal_store import HumanTemporalDatasetStore
from .dataset.versioning import DatasetVersionManager
from .errors import (
    ImageDecodeError,
    InferenceBusy,
    InferenceFailed,
    InvalidRequest,
    ModelUnavailable,
    PayloadTooLarge,
)
from .logging_setup import get_logger
from .model_registry import ModelEntry, ModelRegistry, RegistryError
from .privacy_audit import SecurityAuditLog
from .recognition import (
    CONTRACT_VERSION,
    ContractValidationError,
    EngineDescriptor,
    HandMetadataContract,
    LandmarkCoreAdapter,
    MvpFourGestureAdapter,
    RecognitionEngineRegistry,
    RecognitionRequestContract,
    RecognitionResponseContract,
    RuntimeAdapterDescriptor,
    contract_response_to_legacy_v1,
)
from .vision.cnn import ClassifierUnavailable, CnnClassifier
from .vision.hand_detector import HandDetector, HandObservation
from .vision.imageops import decode_base64_image, decode_rgb
from .vision.landmark_classifier import LandmarkCoreClassifier, LandmarkMLClassifier
from .vision.landmark_features import LandmarkValidationError, extract_landmark_features
from .vision.pipeline import EnginePool, RecognitionEngine, crop_hand
from .vision.temporal_buffer import SessionBufferStore, TemporalBufferConfig
from .vision.temporal_classifier import (
    TemporalFoundationRecognizer,
    TemporalRecognizer,
    TemporalSequenceClassifier,
)
from .vision.temporal_features import (
    TemporalFrameSample,
    TemporalSequenceError,
    extract_window_kinematics,
)
from .vision.two_hand_tracker import (
    TwoHandSequenceSessionStore,
    TwoHandTracker,
)
from .vocabulary import (
    CORE_LANDMARK_MAP,
    MOTION_LETTERS,
    REFERENCE_VOCABULARY_19,
    capability_registry,
    public_core_vocabulary,
    public_mvp4_vocabulary,
    public_vocabulary,
    reference_vocabulary_summary,
)

_REF_VOCAB_MAP = {spec.id: spec for spec in REFERENCE_VOCABULARY_19}

log = get_logger(__name__)

SUPPORTED_ENGINES = ("landmark_core", "landmark_ml", "landmark_mvp4", "asl_cnn")


@dataclass(slots=True)
class ServiceStatus:
    registry: str = "unknown"
    classifier: str = "unknown"
    detector: str = "unknown"
    engines: int = 0

    @property
    def healthy(self) -> bool:
        return self.registry == "ok" and self.detector == "ok" and self.engines > 0


class RecognitionService:
    """Process-wide recognition service orchestrating landmark and CNN pipelines."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.status = ServiceStatus()
        self._pool: EnginePool | None = None
        self._registry: ModelRegistry | None = None
        self._model: ModelEntry | None = None
        self._cnn_entry: ModelEntry | None = None
        self._landmark_core = LandmarkCoreClassifier()
        self._mvp4_adapter = MvpFourGestureAdapter()
        self._engine_registry = RecognitionEngineRegistry()
        self._engine_registry.register_engine(
            LandmarkCoreAdapter(classifier=self._landmark_core),
            aliases=("landmark_core",),
        )
        self._engine_registry.register_engine(
            self._mvp4_adapter,
            aliases=("landmark_mvp4",),
        )
        self._landmark_ml: LandmarkMLClassifier | None = None
        self._active_ml_id: str | None = None
        self._temporal_buffers = SessionBufferStore(
            config=TemporalBufferConfig(window_size=20, min_frames=8)
        )
        self._mvp4_trackers = TwoHandSequenceSessionStore(window_size=20)
        self._temporal_recognizer: TemporalRecognizer = TemporalFoundationRecognizer(
            window_size=20, min_frames=8
        )
        self._trained_temporal_recognizer: TemporalSequenceClassifier | None = None
        self._active_temporal_id: str | None = None
        self._dataset_store: DatasetStore | None = None
        self._temporal_dataset_store = HumanTemporalDatasetStore(settings)
        self._dataset_versions = DatasetVersionManager(
            settings.data_dir,
            self._temporal_dataset_store,
            self._temporal_dataset_store.consent,
        )
        self.audit_log = SecurityAuditLog(settings.data_dir)
        self._lock = threading.Lock()
        self.started_at = time.time()
        self.startup_error: str | None = None

    def start(self) -> None:
        """Load registry -> CNN (for diagnostic availability) -> detector pool. Never raises."""
        started = time.perf_counter()
        try:
            registry = ModelRegistry(self.settings.model_dir).load()
            self._registry = registry
            self.status.registry = "ok"
            entry = (
                registry.get(self.settings.model_id)
                if self.settings.model_id
                else registry.active()
            )
            self._model = entry
            core_entry = registry.active_for_family("landmark_core")
            if core_entry is not None:
                self._engine_registry.register_engine(
                    LandmarkCoreAdapter(
                        classifier=self._landmark_core,
                        engine_id=core_entry.id,
                        engine_version=core_entry.version,
                    ),
                    aliases=("landmark_core",),
                )
            try:
                self._cnn_entry = registry.get("signary-cnn-v1")
            except RegistryError:
                self._cnn_entry = entry if entry.keras_path else None
        except (RegistryError, OSError) as exc:
            self.startup_error = f"registry: {exc}"
            self.status.registry = "failed"
            log.error("model registry failed to load", exc_info=True)
            return

        cnn_classifier: CnnClassifier | None = None
        if self._cnn_entry and self._cnn_entry.keras_path:
            try:
                cnn_classifier = CnnClassifier(
                    model_path=self._cnn_entry.keras_path,
                    labels=self._cnn_entry.labels,
                    prefer_tflite=self.settings.prefer_tflite,
                    tflite_path=self._cnn_entry.tflite_path,
                    backend=self.settings.inference_backend,
                )
                self.status.classifier = "ok"
            except ClassifierUnavailable as exc:
                self.status.classifier = "degraded"
                log.warning("cnn diagnostic classifier unavailable", extra={"reason": str(exc)})
        else:
            self.status.classifier = "ok"

        try:
            detectors = [
                HandDetector(
                    model_path=self.settings.hand_model_path,
                    detection_confidence=self.settings.hand_detection_confidence,
                    tracking_confidence=self.settings.hand_tracking_confidence,
                    max_hands=self.settings.max_hands,
                )
                for _ in range(self.settings.inference_workers)
            ]
            # Keep EnginePool compatibility when CNN is available; otherwise wrap detectors directly.
            if cnn_classifier is not None and self._cnn_entry is not None:
                engines = [
                    RecognitionEngine(
                        settings=self.settings,
                        model=self._cnn_entry,
                        detector=det,
                        classifier=cnn_classifier,
                    )
                    for det in detectors
                ]
            else:
                class _DummyCnn:
                    def predict_proba(self, _rgb: np.ndarray) -> np.ndarray:
                        raise ClassifierUnavailable("No CNN artefact loaded.")

                engines = [
                    RecognitionEngine(
                        settings=self.settings,
                        model=entry,
                        detector=det,
                        classifier=_DummyCnn(),  # type: ignore[arg-type]
                    )
                    for det in detectors
                ]

            self._pool = EnginePool(engines, timeout=self.settings.inference_queue_timeout)
            self._dataset_store = DatasetStore(self.settings, detectors[0])
            self.status.detector = "ok"
            self.status.engines = len(engines)
        except Exception as exc:  # noqa: BLE001
            self.startup_error = f"detector: {exc}"
            self.status.detector = "failed"
            log.error("hand detector failed to initialise", exc_info=True)
            return

        log.info(
            "recognition service ready",
            extra={
                "modelId": entry.id,
                "modelVersion": entry.version,
                "defaultEngine": self.settings.default_engine,
                "engines": len(engines),
                "startupSeconds": round(time.perf_counter() - started, 2),
            },
        )

    def stop(self) -> None:
        if self._pool is not None:
            self._pool.close()
            self._pool = None

    @property
    def model(self) -> ModelEntry:
        if self._model is None:
            raise ModelUnavailable("No model is loaded.")
        return self._model

    @property
    def cnn_model(self) -> ModelEntry | None:
        return self._cnn_entry

    @property
    def registry(self) -> ModelRegistry:
        if self._registry is None:
            raise ModelUnavailable("Model registry is unavailable.")
        return self._registry

    @property
    def dataset_store(self) -> DatasetStore:
        if self._dataset_store is None:
            raise ModelUnavailable("Dataset store is unavailable until detector initializes.")
        return self._dataset_store

    @property
    def temporal_dataset_store(self) -> HumanTemporalDatasetStore:
        return self._temporal_dataset_store

    @property
    def dataset_versions(self) -> DatasetVersionManager:
        return self._dataset_versions

    def refresh_registry(self) -> None:
        with self._lock:
            if self._registry is not None:
                self._registry.load()
                self._model = self._registry.active()
            self._landmark_ml = None
            self._active_ml_id = None
            self._trained_temporal_recognizer = None
            self._active_temporal_id = None
            self._active_ml_id = None

    def _get_landmark_ml(self) -> LandmarkMLClassifier | None:
        if self._registry is None:
            return None
        entry = self._registry.active_for_family("landmark_ml")
        if entry is None or entry.artifact_path is None:
            return None
        if self._landmark_ml is None or self._active_ml_id != entry.id:
            self._landmark_ml = LandmarkMLClassifier(artifact_path=entry.artifact_path)
            self._active_ml_id = entry.id
        return self._landmark_ml

    def _get_temporal_recognizer(self) -> TemporalRecognizer:
        if self._registry is not None:
            entry = self._registry.active_for_family("landmark_temporal")
            if entry is not None and entry.artifact_path is not None and entry.usable and entry.validated:
                if (
                    self._trained_temporal_recognizer is None
                    or self._active_temporal_id != entry.id
                ):
                    self._trained_temporal_recognizer = TemporalSequenceClassifier.from_artifact(
                        entry.artifact_path,
                        engine_id=entry.id,
                        version=entry.version,
                        validated=entry.validated,
                    )
                    self._active_temporal_id = entry.id
                return self._trained_temporal_recognizer
        return self._temporal_recognizer

    def _require_pool(self) -> EnginePool:
        if not self.status.healthy or self._pool is None:
            raise ModelUnavailable("Recognition engine is not ready on this instance.")
        return self._pool

    def _run_landmark(
        self,
        engine_name: str,
        engine: RecognitionEngine,
        rgb: np.ndarray,
        *,
        source: str,
        include_preview: bool,
        confidence_threshold: float | None,
        margin_threshold: float | None,
        mirrored: bool = False,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        height, width = rgb.shape[:2]

        t0 = time.perf_counter()
        obs: HandObservation = engine.detector.detect(rgb)
        detect_ms = (time.perf_counter() - t0) * 1000.0

        if engine_name == "landmark_mvp4":
            if not obs.present or obs.landmarks is None:
                contract_req = RecognitionRequestContract(
                    inputType="no_hand",
                    requestedEngine="landmark_mvp4",
                    confidenceThreshold=confidence_threshold,
                    marginThreshold=margin_threshold,
                )
                contract_resp = self.predict_contract(contract_req)
                total_ms = (time.perf_counter() - started) * 1000.0
                return contract_response_to_legacy_v1(
                    contract_resp,
                    hand_public=obs.as_public(width, height),
                    frame_width=width,
                    frame_height=height,
                    detect_ms=detect_ms,
                    classify_ms=0.0,
                    total_ms=total_ms,
                    source=source,
                )

            t1 = time.perf_counter()
            aspect_ratio = width / max(1, height)
            hands_seq = obs.hands if obs.hands else ()
            primary = hands_seq[0] if hands_seq else None
            secondary = hands_seq[1] if len(hands_seq) > 1 else None
            p_landmarks = primary.landmarks if primary is not None else obs.landmarks
            p_handedness = (
                primary.handedness if primary is not None else obs.handedness
            )
            p_score = primary.score if primary is not None else obs.score
            p_too_small = primary.too_small if primary is not None else obs.too_small

            try:
                hand_meta = HandMetadataContract(
                    present=True,
                    handedness="Left" if p_handedness == "Left" else "Right",
                    aspectRatio=aspect_ratio,
                    tooSmall=bool(p_too_small),
                    handCount=max(1, len(hands_seq)),
                    detectionScore=max(0.0, min(1.0, float(p_score))),
                )
                sec_meta = (
                    HandMetadataContract(
                        present=True,
                        handedness="Left" if secondary.handedness == "Left" else "Right",
                        aspectRatio=aspect_ratio,
                        tooSmall=bool(secondary.too_small),
                        handCount=len(hands_seq),
                        detectionScore=max(0.0, min(1.0, float(secondary.score))),
                    )
                    if secondary is not None
                    else None
                )
                contract_req = RecognitionRequestContract(
                    inputType="raw_landmarks",
                    rawLandmarks=np.asarray(p_landmarks, dtype=np.float32).tolist(),
                    handMetadata=hand_meta,
                    secondaryLandmarks=(
                        np.asarray(secondary.landmarks, dtype=np.float32).tolist()
                        if secondary is not None
                        else None
                    ),
                    secondaryHandMetadata=sec_meta,
                    mirrored=mirrored,
                    requestedEngine="landmark_mvp4",
                    confidenceThreshold=confidence_threshold,
                    marginThreshold=margin_threshold,
                )
                contract_resp = self.predict_contract(contract_req)
            except (ContractValidationError, ValueError) as exc:
                total_ms = (time.perf_counter() - started) * 1000.0
                reason = exc.message if isinstance(exc, ContractValidationError) else str(exc)
                return {
                    "status": "unknown",
                    "gesture": None,
                    "confidence": 0.0,
                    "margin": 0.0,
                    "rejection": {"reason": reason, "confidenceAccepted": False},
                    "alternatives": [],
                    "hand": obs.as_public(width, height),
                    "frame": {"width": width, "height": height},
                    "timing": {"detect": round(detect_ms, 2), "classify": 0.0, "total": round(total_ms, 2)},
                    "source": source,
                    "model": {
                        "id": "signary-landmark_mvp4",
                        "version": "1.0.0",
                        "engine": "landmark_mvp4",
                        "engineType": "two_hand_geometric_and_temporal_rules",
                        "usable": True,
                        "trained": False,
                        "calibrated": False,
                    },
                }

            classify_ms = (time.perf_counter() - t1) * 1000.0
            total_ms = (time.perf_counter() - started) * 1000.0
            payload = contract_response_to_legacy_v1(
                contract_resp,
                hand_public=obs.as_public(width, height),
                frame_width=width,
                frame_height=height,
                detect_ms=detect_ms,
                classify_ms=classify_ms,
                total_ms=total_ms,
                source=source,
            )
            if include_preview:
                import base64
                from .vision.imageops import encode_png

                crop = crop_hand(rgb, obs, padding=self.settings.crop_padding)
                payload["debugPreview"] = (
                    "data:image/png;base64," + base64.b64encode(encode_png(crop)).decode("ascii")
                )
            return payload

        if engine_name == "landmark_core":
            if not obs.present or obs.landmarks is None:
                contract_req = RecognitionRequestContract(
                    inputType="no_hand",
                    requestedEngine="landmark_core",
                    confidenceThreshold=confidence_threshold,
                    marginThreshold=margin_threshold,
                )
                contract_resp = self.predict_contract(contract_req)
                total_ms = (time.perf_counter() - started) * 1000.0
                return contract_response_to_legacy_v1(
                    contract_resp,
                    hand_public=obs.as_public(width, height),
                    frame_width=width,
                    frame_height=height,
                    detect_ms=detect_ms,
                    classify_ms=0.0,
                    total_ms=total_ms,
                    source=source,
                )

            t1 = time.perf_counter()
            aspect_ratio = width / max(1, height)
            handedness = "Left" if obs.handedness == "Left" else "Right"
            try:
                hand_meta = HandMetadataContract(
                    present=True,
                    handedness=handedness,
                    aspectRatio=aspect_ratio,
                    tooSmall=bool(obs.too_small),
                    handCount=int(obs.hand_count),
                    detectionScore=max(0.0, min(1.0, float(obs.score))),
                )
                contract_req = RecognitionRequestContract(
                    inputType="raw_landmarks",
                    rawLandmarks=np.asarray(obs.landmarks, dtype=np.float32).tolist(),
                    handMetadata=hand_meta,
                    requestedEngine="landmark_core",
                    confidenceThreshold=confidence_threshold,
                    marginThreshold=margin_threshold,
                )
                contract_resp = self.predict_contract(contract_req)
            except (ContractValidationError, ValueError) as exc:
                total_ms = (time.perf_counter() - started) * 1000.0
                reason = exc.message if isinstance(exc, ContractValidationError) else str(exc)
                return {
                    "status": "unknown",
                    "gesture": None,
                    "confidence": 0.0,
                    "margin": 0.0,
                    "rejection": {"reason": reason, "confidenceAccepted": False},
                    "alternatives": [],
                    "hand": obs.as_public(width, height),
                    "frame": {"width": width, "height": height},
                    "timing": {"detect": round(detect_ms, 2), "classify": 0.0, "total": round(total_ms, 2)},
                    "source": source,
                    "model": {"id": "signary-landmark_core", "version": "1.0.0", "engine": "landmark_core", "usable": True},
                }

            classify_ms = (time.perf_counter() - t1) * 1000.0
            total_ms = (time.perf_counter() - started) * 1000.0
            payload = contract_response_to_legacy_v1(
                contract_resp,
                hand_public=obs.as_public(width, height),
                frame_width=width,
                frame_height=height,
                detect_ms=detect_ms,
                classify_ms=classify_ms,
                total_ms=total_ms,
                source=source,
            )
            if include_preview:
                import base64
                from .vision.imageops import encode_png

                crop = crop_hand(rgb, obs, padding=self.settings.crop_padding)
                payload["debugPreview"] = (
                    "data:image/png;base64," + base64.b64encode(encode_png(crop)).decode("ascii")
                )
            return payload

        if not obs.present or obs.landmarks is None:
            total_ms = (time.perf_counter() - started) * 1000.0
            model_entry = self._registry.active_for_family(engine_name) if self._registry else self._model
            model_id = model_entry.id if model_entry else f"signary-{engine_name}"
            model_ver = model_entry.version if model_entry else "1.0.0"
            return {
                "status": "no_hand",
                "gesture": None,
                "confidence": 0.0,
                "margin": 0.0,
                "rejection": {"reason": "no_hand_detected", "confidenceAccepted": False},
                "alternatives": [],
                "hand": obs.as_public(width, height),
                "frame": {"width": width, "height": height},
                "timing": {"detect": round(detect_ms, 2), "classify": 0.0, "total": round(total_ms, 2)},
                "source": source,
                "model": {
                    "id": model_id,
                    "version": model_ver,
                    "engine": engine_name,
                    "engineType": (
                        "deterministic_geometric_rules"
                        if engine_name == "landmark_core"
                        else "sklearn_landmark_classifier"
                    ),
                    "usable": True,
                    "trained": engine_name != "landmark_core",
                    "calibrated": False,
                },
            }

        t1 = time.perf_counter()
        aspect_ratio = width / max(1, height)
        try:
            feats = extract_landmark_features(
                obs.landmarks,
                handedness=obs.handedness or "Right",
                aspect_ratio=aspect_ratio,
            )
        except LandmarkValidationError as exc:
            total_ms = (time.perf_counter() - started) * 1000.0
            return {
                "status": "unknown",
                "gesture": None,
                "confidence": 0.0,
                "margin": 0.0,
                "rejection": {"reason": str(exc), "confidenceAccepted": False},
                "alternatives": [],
                "hand": obs.as_public(width, height),
                "frame": {"width": width, "height": height},
                "timing": {"detect": round(detect_ms, 2), "classify": 0.0, "total": round(total_ms, 2)},
                "source": source,
                "model": {"id": f"signary-{engine_name}", "version": "1.0.0", "engine": engine_name, "usable": True},
            }

        if engine_name == "landmark_ml":
            ml_clf = self._get_landmark_ml()
            if ml_clf is None or not ml_clf.is_available:
                raise ModelUnavailable(
                    "No trained landmark_ml model is currently promoted in registry.json."
                )
            cls_out = ml_clf.predict(
                feats,
                min_confidence=confidence_threshold,
                min_margin=margin_threshold,
            )
            model_entry = self._registry.active_for_family("landmark_ml") if self._registry else None
        else:
            cls_out = self._landmark_core.predict(
                feats,
                min_confidence=confidence_threshold,
                min_margin=margin_threshold,
            )
            model_entry = self._registry.active_for_family("landmark_core") if self._registry else self._model

        classify_ms = (time.perf_counter() - t1) * 1000.0
        total_ms = (time.perf_counter() - started) * 1000.0

        alternatives = []
        for c in cls_out.top_candidates:
            gid = c["gesture_id"]
            core_g = CORE_LANDMARK_MAP.get(gid)
            alternatives.append(
                {
                    "id": gid,
                    "label": core_g.label if core_g else gid,
                    "display": core_g.display if core_g else gid,
                    "kind": core_g.kind if core_g else "word",
                    "meaning": core_g.meaning if core_g else gid,
                    "confidence": round(float(c["probability"]), 4),
                }
            )

        if obs.too_small:
            status = "unknown"
            gesture_payload = None
            reason = "hand_too_small"
        elif cls_out.rejected or not cls_out.gesture_id:
            status = (
                "unknown"
                if cls_out.rejection_reason == "unsupported_or_low_confidence" and cls_out.confidence < 0.35
                else "uncertain"
            )
            gesture_payload = None
            reason = cls_out.rejection_reason or "low_confidence"
        else:
            status = "recognized"
            reason = None
            core_g = CORE_LANDMARK_MAP.get(cls_out.gesture_id)
            gesture_payload = {
                "id": cls_out.gesture_id,
                "label": core_g.label if core_g else cls_out.gesture_id,
                "display": core_g.display if core_g else cls_out.gesture_id,
                "kind": core_g.kind if core_g else "word",
                "meaning": core_g.meaning if core_g else cls_out.gesture_id,
                "limitations": (
                    core_g.limitations
                    if core_g
                    else "Locally trained landmark ML class."
                ),
            }

        payload: dict[str, Any] = {
            "status": status,
            "gesture": gesture_payload,
            "confidence": round(float(cls_out.confidence), 4),
            "margin": round(float(cls_out.margin), 4),
            "rejection": {"reason": reason, "confidenceAccepted": status == "recognized"},
            "alternatives": alternatives,
            "hand": obs.as_public(width, height),
            "frame": {"width": width, "height": height},
            "timing": {
                "detect": round(detect_ms, 2),
                "classify": round(classify_ms, 2),
                "total": round(total_ms, 2),
            },
            "source": source,
            "model": {
                "id": model_entry.id if model_entry else f"signary-{engine_name}",
                "version": model_entry.version if model_entry else "1.0.0",
                "engine": engine_name,
                "engineType": (
                    "deterministic_geometric_rules"
                    if engine_name == "landmark_core"
                    else "sklearn_landmark_classifier"
                ),
                "usable": True,
                "trained": engine_name != "landmark_core",
                "calibrated": False,
            },
        }
        if include_preview:
            import base64
            from .vision.imageops import encode_png

            crop = crop_hand(rgb, obs, padding=self.settings.crop_padding)
            payload["debugPreview"] = (
                "data:image/png;base64," + base64.b64encode(encode_png(crop)).decode("ascii")
            )
        return payload

    def _run(
        self,
        rgb: np.ndarray,
        *,
        source: str,
        include_preview: bool = False,
        confidence_threshold: float | None = None,
        margin_threshold: float | None = None,
        engine_override: str | None = None,
        mirrored: bool = False,
    ) -> dict[str, Any]:
        selected_engine = engine_override or self.settings.default_engine
        if selected_engine not in SUPPORTED_ENGINES:
            raise InvalidRequest(
                f"Unsupported engine {selected_engine!r}. Choose from {SUPPORTED_ENGINES}."
            )

        pool = self._require_pool()
        engine = pool.acquire()
        if engine is None:
            raise InferenceBusy()
        try:
            if selected_engine in ("landmark_core", "landmark_ml", "landmark_mvp4"):
                payload = self._run_landmark(
                    selected_engine,
                    engine,
                    rgb,
                    source=source,
                    include_preview=include_preview,
                    confidence_threshold=confidence_threshold,
                    margin_threshold=margin_threshold,
                    mirrored=mirrored,
                )
            else:
                if self._cnn_entry is None:
                    raise ModelUnavailable("CNN diagnostic model is not loaded.")
                result = engine.recognize(
                    rgb,
                    source=source,
                    include_preview=include_preview,
                    confidence_threshold=confidence_threshold,
                    margin_threshold=margin_threshold,
                )
                payload = result.as_public(self._cnn_entry)
                payload["model"]["engine"] = "asl_cnn"
                payload["model"]["engineType"] = self._cnn_entry.engine_type
                payload["model"]["usable"] = self._cnn_entry.usable
                payload["model"]["status"] = self._cnn_entry.status
                if not self._cnn_entry.usable:
                    payload["modelWarning"] = (
                        "signary-cnn-v1 failed external evaluation (3.85% top-1 accuracy, chance-level) and is marked unusable."
                    )
                if result.debug_preview_png is not None:
                    import base64

                    payload["debugPreview"] = (
                        "data:image/png;base64,"
                        + base64.b64encode(result.debug_preview_png).decode("ascii")
                    )
        except (ModelUnavailable, InvalidRequest):
            raise
        except Exception as exc:  # noqa: BLE001
            log.exception("inference failed")
            raise InferenceFailed(internal=str(exc)) from exc
        finally:
            pool.release(engine)

        if "predictionCategory" not in payload:
            if payload.get("status") == "recognized":
                payload["predictionCategory"] = (
                    "static_verified"
                    if selected_engine == "landmark_core"
                    else "experimental_model_output"
                )
            else:
                payload["predictionCategory"] = "unrecognized"

        log.info(
            "prediction",
            extra={
                "status": payload["status"],
                "engine": selected_engine,
                "label": (payload["gesture"] or {}).get("label"),
                "confidence": payload["confidence"],
                "source": source,
                "totalMs": payload["timing"]["total"],
            },
        )
        return payload

    def predict_bytes(
        self,
        data: bytes,
        *,
        source: str = "image",
        include_preview: bool = False,
        confidence_threshold: float | None = None,
        margin_threshold: float | None = None,
        engine: str | None = None,
        mirrored: bool = False,
    ) -> dict[str, Any]:
        limit = self.settings.max_frame_bytes if source == "frame" else self.settings.max_upload_bytes
        if len(data) > limit:
            raise PayloadTooLarge(limit)
        if not data:
            raise ImageDecodeError("Empty image payload.")
        rgb, _mime = decode_rgb(
            data,
            max_pixels=self.settings.max_image_pixels,
            allowed_mime=self.settings.allowed_mime_types,
        )
        return self._run(
            rgb,
            source=source,
            include_preview=include_preview,
            confidence_threshold=confidence_threshold,
            margin_threshold=margin_threshold,
            engine_override=engine,
            mirrored=mirrored,
        )

    def predict_base64(
        self,
        payload: str,
        *,
        source: str = "frame",
        include_preview: bool = False,
        confidence_threshold: float | None = None,
        margin_threshold: float | None = None,
        engine: str | None = None,
        mirrored: bool = False,
    ) -> dict[str, Any]:
        if not isinstance(payload, str) or not payload.strip():
            raise InvalidRequest("Field 'image' is required.")
        data = decode_base64_image(payload, max_chars=self.settings.max_base64_chars)
        limit = self.settings.max_frame_bytes if source == "frame" else self.settings.max_upload_bytes
        if len(data) > limit:
            raise PayloadTooLarge(limit)
        return self.predict_bytes(
            data,
            source=source,
            include_preview=include_preview,
            confidence_threshold=confidence_threshold,
            margin_threshold=margin_threshold,
            engine=engine,
            mirrored=mirrored,
        )

    def predict_sequence(
        self,
        *,
        frames: list[tuple[str, float]] | None = None,
        session_id: str | None = None,
        single_frame: str | None = None,
        timestamp_ms: float | None = None,
        window_size: int | None = None,
        reset_buffer: bool = False,
        confidence_threshold: float | None = None,
        margin_threshold: float | None = None,
        engine_override: str | None = None,
        mirrored: bool = False,
    ) -> dict[str, Any]:
        """Run multi-hand detection and temporal window inference without altering static defaults."""
        if engine_override not in (None, "landmark_temporal", "landmark_mvp4"):
            raise InvalidRequest(
                f"Unsupported temporal engine {engine_override!r}. Expected 'landmark_temporal' or 'landmark_mvp4'."
            )
        if not frames and not (session_id and single_frame is not None and timestamp_ms is not None):
            raise InvalidRequest(
                "Provide either 'frames' (list of {image, timestampMs}) or 'sessionId' + 'frame' + 'timestampMs'."
            )

        pool = self._require_pool()
        engine = pool.acquire()
        if engine is None:
            raise InferenceBusy()

        started = time.perf_counter()
        detect_ms_total = 0.0
        obs_by_idx: list[HandObservation] = []
        frame_dims: list[tuple[int, int]] = []
        timestamps_used: list[float] = []
        try:
            def _detect_one(b64: str, ts_ms: float) -> TemporalFrameSample:
                nonlocal detect_ms_total
                raw_bytes = decode_base64_image(b64, max_chars=self.settings.max_base64_chars)
                if len(raw_bytes) > self.settings.max_frame_bytes:
                    raise PayloadTooLarge(self.settings.max_frame_bytes)
                rgb, _mime = decode_rgb(
                    raw_bytes,
                    max_pixels=self.settings.max_image_pixels,
                    allowed_mime=self.settings.allowed_mime_types,
                )
                h, w = rgb.shape[:2]
                t0 = time.perf_counter()
                obs = engine.detector.detect(rgb)
                detect_ms_total += (time.perf_counter() - t0) * 1000.0
                obs_by_idx.append(obs)
                frame_dims.append((w, h))
                timestamps_used.append(float(ts_ms))
                return TemporalFrameSample(
                    timestamp_ms=float(ts_ms),
                    frame_width=w,
                    frame_height=h,
                    hands=obs.hands,
                )

            if engine_override == "landmark_mvp4":
                try:
                    if frames:
                        tracker = TwoHandTracker(window_size=window_size or 20)
                        for b64, ts in frames:
                            _detect_one(b64, ts)
                            cur_obs = obs_by_idx[-1]
                            cur_w, cur_h = frame_dims[-1]
                            _, tracked_history = tracker.update(
                                cur_obs,
                                timestamp_ms=float(ts),
                                aspect_ratio=cur_w / max(1, cur_h),
                                mirrored=mirrored,
                            )
                    else:
                        assert session_id is not None and single_frame is not None and timestamp_ms is not None
                        _detect_one(single_frame, timestamp_ms)
                        cur_obs = obs_by_idx[-1]
                        cur_w, cur_h = frame_dims[-1]
                        _, tracked_history = self._mvp4_trackers.update(
                            session_id,
                            cur_obs,
                            timestamp_ms=float(timestamp_ms),
                            aspect_ratio=cur_w / max(1, cur_h),
                            mirrored=mirrored,
                            reset=reset_buffer,
                        )
                except TemporalSequenceError as exc:
                    raise InvalidRequest(str(exc)) from exc
            else:
                if frames:
                    window_samples = tuple(_detect_one(b64, ts) for b64, ts in frames)
                else:
                    assert session_id is not None and single_frame is not None and timestamp_ms is not None
                    if reset_buffer:
                        self._temporal_buffers.clear_session(session_id)
                    sample = _detect_one(single_frame, timestamp_ms)
                    window_samples = self._temporal_buffers.append(
                        session_id,
                        sample,
                        window_size=window_size,
                    )
        finally:
            pool.release(engine)

        if engine_override == "landmark_mvp4":
            t_cls0 = time.perf_counter()
            contract_resp = self._mvp4_adapter.evaluate_tracked_frames(
                tracked_history,
                confidence_threshold=confidence_threshold,
                margin_threshold=margin_threshold,
            )
            classify_ms = (time.perf_counter() - t_cls0) * 1000.0
            total_ms = (time.perf_counter() - started) * 1000.0
            latest_obs = obs_by_idx[-1]
            latest_w, latest_h = frame_dims[-1]
            frame_count = len(tracked_history)
            valid_hands_frames = sum(1 for tf in tracked_history if tf.raw_hand_count > 0)
            two_hand_frames = sum(1 for tf in tracked_history if tf.valid_two_hands)
            dur_ms = (
                tracked_history[-1].timestamp_ms - tracked_history[0].timestamp_ms
                if frame_count >= 2
                else 0.0
            )
            window_stats = {
                "frameCount": frame_count,
                "validHandFrames": valid_hands_frames,
                "twoHandFrames": two_hand_frames,
                "validHandFraction": round(valid_hands_frames / max(1, frame_count), 3),
                "twoHandFraction": round(two_hand_frames / max(1, frame_count), 3),
                "durationMs": round(dur_ms, 1),
                "motionMagnitude": 0.0,
                "primarySpeedRms": 0.0,
                "boundaries": {
                    "onsetFrameIndex": 0 if two_hand_frames > 0 else None,
                    "peakFrameIndex": (frame_count // 2) if two_hand_frames >= 2 else None,
                    "offsetFrameIndex": (frame_count - 1) if two_hand_frames >= 2 else None,
                    "activeFrameCount": two_hand_frames,
                    "activeDurationMs": round(dur_ms, 1),
                    "hasMotionSpan": frame_count >= 6 and two_hand_frames >= 6,
                },
            }
            pred_cat = (
                "motion_verified"
                if (contract_resp.status == "recognized" and contract_resp.predicted_label == "G01")
                else ("static_verified" if contract_resp.status == "recognized" else "unrecognized")
            )
            return contract_response_to_legacy_v1(
                contract_resp,
                hand_public=latest_obs.as_public(latest_w, latest_h),
                frame_width=latest_w,
                frame_height=latest_h,
                detect_ms=detect_ms_total,
                classify_ms=classify_ms,
                total_ms=total_ms,
                source="sequence",
                window_stats=window_stats,
                prediction_category=pred_cat,
            )

        temporal_rec = self._get_temporal_recognizer()
        t_cls0 = time.perf_counter()
        try:
            kinematics = extract_window_kinematics(window_samples)
            out = temporal_rec.predict_sequence(
                kinematics,
                min_confidence=confidence_threshold,
                min_margin=margin_threshold,
            )
        except TemporalSequenceError as exc:
            raise InvalidRequest(str(exc)) from exc
        classify_ms = (time.perf_counter() - t_cls0) * 1000.0
        total_ms = (time.perf_counter() - started) * 1000.0

        latest_sample = window_samples[-1]
        latest_hands = latest_sample.hands
        primary_hand = latest_hands[0] if latest_hands else None
        hand_public: dict[str, Any] = {
            "detected": len(latest_hands) > 0,
            "count": len(latest_hands),
            "handedness": primary_hand.handedness if primary_hand else None,
            "score": round(primary_hand.score, 4) if primary_hand else 0.0,
            "bbox": (
                primary_hand.as_public(latest_sample.frame_width, latest_sample.frame_height)["bbox"]
                if primary_hand
                else None
            ),
            "tooSmall": primary_hand.too_small if primary_hand else False,
            "landmarks": (
                primary_hand.as_public(latest_sample.frame_width, latest_sample.frame_height)["landmarks"]
                if primary_hand
                else None
            ),
            "hands": [
                h.as_public(latest_sample.frame_width, latest_sample.frame_height)
                for h in latest_hands
            ],
        }

        gesture_payload = None
        if out.gesture_id is not None and out.status == "recognized":
            core_spec = CORE_LANDMARK_MAP.get(out.gesture_id)
            ref_spec = _REF_VOCAB_MAP.get(out.gesture_id)
            display_text = (
                core_spec.display
                if core_spec
                else (ref_spec.target_label if ref_spec else out.gesture_id.upper())
            )
            gesture_payload = {
                "id": out.gesture_id,
                "label": core_spec.label if core_spec else out.gesture_id,
                "display": display_text,
                "kind": core_spec.kind if core_spec else "word",
                "meaning": core_spec.meaning if core_spec else display_text,
            }

        payload: dict[str, Any] = {
            "status": out.status,
            "predictionCategory": out.prediction_category,
            "gesture": gesture_payload,
            "confidence": round(out.confidence, 4),
            "margin": round(out.margin, 4),
            "rejection": {"reason": out.rejection_reason, "confidenceAccepted": out.status == "recognized"},
            "alternatives": out.top_candidates,
            "hand": hand_public,
            "windowStats": out.window_stats,
            "frame": {"width": latest_sample.frame_width, "height": latest_sample.frame_height},
            "timing": {
                "detect": round(detect_ms_total, 2),
                "classify": round(classify_ms, 2),
                "total": round(total_ms, 2),
            },
            "source": "sequence",
            "model": {
                "id": temporal_rec.engine_id,
                "version": temporal_rec.version,
                "engine": "landmark_temporal",
                "engineType": "temporal_sequence_classifier",
                "usable": temporal_rec.trained and temporal_rec.validated,
                "trained": temporal_rec.trained,
                "calibrated": False,
                "status": "validated" if temporal_rec.validated else "experimental_uncalibrated",
            },
        }
        if not temporal_rec.trained:
            payload["modelWarning"] = (
                "signary-temporal-foundation-v1 is an untrained temporal foundation scaffold; dynamic signs require consented human evaluation before enabling predictions."
            )
        return payload

    def clear_sequence_session(self, session_id: str) -> None:
        self._temporal_buffers.clear_session(session_id)
        self._mvp4_trackers.clear_session(session_id)

    def health(self) -> dict[str, Any]:
        meta = None
        if self._model is not None:
            meta = {
                "id": self._model.id,
                "version": self._model.version,
                "loaded": self.status.detector == "ok",
                "usable": self._model.usable,
                "engineType": self._model.engine_type,
            }
        status = (
            "ok"
            if self.status.healthy
            else ("starting" if self._pool is None and not self.startup_error else "degraded")
        )
        return {
            "status": status,
            "version": self.settings.version,
            "uptimeSeconds": round(time.time() - self.started_at, 1),
            "checks": {
                "registry": self.status.registry,
                "classifier": self.status.classifier,
                "detector": self.status.detector,
            },
            "defaultEngine": self.settings.default_engine,
            "model": meta,
            "engines": self.status.engines,
        }

    def recognition_engines(self) -> list[EngineDescriptor]:
        """List registered recognition engine descriptors."""
        return self._engine_registry.list_engines()

    def runtime_descriptors(self) -> list[RuntimeAdapterDescriptor]:
        """List active and planned runtime compatibility descriptors."""
        return self._engine_registry.list_runtimes()

    def predict_contract(self, request: RecognitionRequestContract) -> RecognitionResponseContract:
        """Execute framework-independent versioned recognition via engine registry."""
        return self._engine_registry.predict(request)

    def get_vocabulary(self, engine: str | None = None, settings: Settings | None = None) -> dict[str, Any]:
        """Return documented vocabulary and capability scope for an engine."""
        cfg = settings or self.settings
        if engine == "landmark_temporal":
            ref_summary = reference_vocabulary_summary()
            active_entry = (
                self._registry.active_for_family("landmark_temporal")
                if self._registry
                else None
            )
            promoted_classes = set(active_entry.labels) if (active_entry and active_entry.validated) else set()
            items = []
            for t in ref_summary["targets"]:
                gid = t["id"]
                supported_now = gid in promoted_classes or t["verdict"] == "feasible_static"
                items.append(
                    {
                        "id": gid,
                        "label": t["targetLabel"],
                        "display": t["targetLabel"],
                        "kind": "word",
                        "meaning": t["targetLabel"],
                        "handConfiguration": t["notes"],
                        "limitations": (
                            "Body/face context required beyond Hands Landmarker."
                            if t["requirements"]["bodyContext"]
                            else "Requires participant-validated sequence model."
                        ),
                        "modelSupport": {
                            "supported": supported_now,
                            "rawClasses": [gid] if gid in promoted_classes else [],
                            "trainSamples": None,
                            "trainSamplesKnown": False,
                        },
                        "tags": [
                            "dynamic" if t["requirements"]["temporal"] else "static",
                            "two_hand" if t["requirements"]["twoHands"] else "single_hand",
                            t["verdict"],
                        ],
                    }
                )
            return {
                "schemaVersion": 2,
                "engine": "landmark_temporal",
                "engineType": "temporal_sequence_classifier",
                "scope": {
                    "summary": "Sliding-window (16-24 frame) dual-hand sequence pipeline with explicit fail-closed gates.",
                    "isFullLanguageTranslation": False,
                    "supportsMotion": bool(active_entry and active_entry.validated and active_entry.usable),
                    "supportsGrammar": False,
                    "supportsFacialExpression": False,
                    "trained": bool(active_entry and active_entry.trained),
                    "calibrated": bool(active_entry and getattr(active_entry, "calibrated", False) and active_entry.validated),
                    "notes": "Promotes dynamic classes only after participant-disjoint evaluation passes F1 gates.",
                },
                "counts": {
                    "words": len(items),
                    "controls": 0,
                    "total": len(items),
                },
                "activeTemporalClasses": sorted(promoted_classes),
                "gestures": items,
                "referenceVocabulary19": ref_summary,
                "capabilityRegistry": capability_registry(
                    set(active_entry.labels) if (active_entry and active_entry.trained) else set(),
                    validated_temporal=bool(active_entry and active_entry.validated),
                ),
            }

        if engine == "landmark_core":
            core_items = public_core_vocabulary()
            active_temporal = (
                self._registry.active_for_family("landmark_temporal")
                if self._registry
                else None
            )
            return {
                "schemaVersion": 2,
                "engine": "landmark_core",
                "engineType": "deterministic_geometric_rules",
                "scope": {
                    "summary": "Deterministic geometric recognition of 12 static hand gestures over 21 MediaPipe landmarks.",
                    "isFullLanguageTranslation": False,
                    "supportsMotion": False,
                    "supportsGrammar": False,
                    "supportsFacialExpression": False,
                    "trained": False,
                    "calibrated": False,
                    "notes": "Uses anatomical joint-angle and ratio rules, not a trained ML classifier.",
                },
                "counts": {
                    "words": sum(1 for g in core_items if g["kind"] == "word"),
                    "controls": sum(1 for g in core_items if g["kind"] == "control"),
                    "total": len(core_items),
                },
                "gestures": core_items,
                "referenceVocabulary19": reference_vocabulary_summary(),
                "capabilityRegistry": capability_registry(
                    set(active_temporal.labels) if (active_temporal and active_temporal.trained) else set(),
                    validated_temporal=bool(active_temporal and active_temporal.validated),
                ),
            }

        if engine == "landmark_mvp4":
            mvp_items = public_mvp4_vocabulary()
            return {
                "schemaVersion": 2,
                "engine": "landmark_mvp4",
                "engineType": "two_hand_geometric_and_temporal_rules",
                "scope": {
                    "summary": (
                        "Four custom owner-defined two-hand gestures (G01 Clapping, G02 Good Luck, G03 Good, G04 Triangle). "
                        "Clapping uses multi-frame temporal cycles; G02-G04 use two-hand landmarks and pose geometry."
                    ),
                    "isFullLanguageTranslation": False,
                    "supportsMotion": True,
                    "supportsGrammar": False,
                    "supportsFacialExpression": False,
                    "trained": False,
                    "calibrated": False,
                    "notes": (
                        "Custom prototype gesture set (G01-G04). These labels are not validated ASL/ISL signs and "
                        "remain pending consented human-participant validation."
                    ),
                },
                "counts": {
                    "words": len(mvp_items),
                    "controls": 0,
                    "total": len(mvp_items),
                },
                "gestures": mvp_items,
            }

        if engine == "landmark_ml":
            core_items = public_core_vocabulary()
            ml_entry = (
                self._registry.active_for_family("landmark_ml")
                if self._registry
                else None
            )
            ml_calibrated = bool(
                ml_entry and getattr(ml_entry, "calibrated", False) and getattr(ml_entry, "validated", False)
            )
            return {
                "schemaVersion": 2,
                "engine": "landmark_ml",
                "engineType": "sklearn_landmark_classifier",
                "scope": {
                    "summary": "Scikit-learn landmark classifier over 79-dim normalized MediaPipe hand features.",
                    "isFullLanguageTranslation": False,
                    "supportsMotion": False,
                    "supportsGrammar": False,
                    "supportsFacialExpression": False,
                    "trained": bool(ml_entry and ml_entry.trained),
                    "calibrated": ml_calibrated,
                    "notes": "Available only when a trained landmark_ml artifact is promoted in registry.json.",
                },
                "counts": {
                    "words": sum(1 for g in core_items if g["kind"] == "word"),
                    "controls": sum(1 for g in core_items if g["kind"] == "control"),
                    "total": len(core_items),
                },
                "gestures": core_items,
                "referenceVocabulary19": reference_vocabulary_summary(),
                "capabilityRegistry": capability_registry(set(), validated_temporal=False),
            }

        if engine not in (None, "asl_cnn"):
            raise InvalidRequest(
                "Query parameter 'engine' must be 'landmark_core', 'landmark_ml', 'landmark_mvp4', 'landmark_temporal', or 'asl_cnn'."
            )

        try:
            cnn_model = self.cnn_model or self.model
            mapping = getattr(cnn_model, "mapping", {})
        except Exception:
            mapping = {}
        items = public_vocabulary(mapping)
        letters = [g for g in items if g["kind"] == "letter"]
        core_items = public_core_vocabulary()
        return {
            "schemaVersion": 2,
            "activeEngine": getattr(cfg, "default_engine", "landmark_core"),
            "scope": {
                "summary": (
                    "Static handshape and fingerspelling recognition over closed, documented vocabularies. "
                    "The active landmark_core engine handles 12 deterministic static gestures; the inherited "
                    "29-class ASL CNN (signary-cnn-v1) failed external evaluation (3.85% top-1) and is marked unusable."
                ),
                "isFullLanguageTranslation": False,
                "supportsMotion": False,
                "supportsGrammar": False,
                "supportsFacialExpression": False,
                "notes": (
                    "Signary recognises static handshapes only. ASL grammar, non-manual "
                    "markers, spatial reference and motion are outside its scope."
                ),
            },
            "counts": {
                "letters": len(letters),
                "controls": len(items) - len(letters),
                "total": len(items),
            },
            "coreCount": len(core_items),
            "motionLetters": sorted(MOTION_LETTERS),
            "gestures": items,
            "coreGestures": core_items,
        }

    def get_model_info(self, settings: Settings | None = None) -> dict[str, Any]:
        """Return active model metadata, decision policy, and engine contract status."""
        cfg = settings or self.settings
        cnn_entry = self.cnn_model
        t_entry = self._registry.active_for_family("landmark_temporal") if self._registry else None
        t_rec = self._get_temporal_recognizer()
        core_desc = self._engine_registry.resolve_engine("landmark_core").descriptor
        default_engine = getattr(cfg, "default_engine", "landmark_core")
        return {
            "model": self.model.public_info(),
            "defaultEngine": default_engine,
            "engines": {
                "landmark_core": {
                    "available": self.status.detector == "ok",
                    "engineType": core_desc.engine_type,
                    "trained": core_desc.trained,
                    "calibrated": core_desc.calibrated,
                    "usable": core_desc.usable,
                    "vocabularySize": core_desc.vocabulary_size,
                },
                "landmark_mvp4": {
                    "available": self.status.detector == "ok",
                    "engineType": self._mvp4_adapter.descriptor.engine_type,
                    "trained": False,
                    "calibrated": False,
                    "usable": True,
                    "vocabularySize": self._mvp4_adapter.descriptor.vocabulary_size,
                },
                "landmark_ml": (
                    lambda ml_entry: {
                        "available": ml_entry is not None,
                        "engineType": "sklearn_landmark_classifier",
                        "trained": bool(ml_entry.trained) if ml_entry is not None else False,
                        "calibrated": bool(
                            ml_entry is not None
                            and getattr(ml_entry, "calibrated", False)
                            and getattr(ml_entry, "validated", False)
                        ),
                        "usable": bool(ml_entry.usable) if ml_entry is not None else False,
                    }
                )(self._registry.active_for_family("landmark_ml") if self._registry else None),
                "landmark_temporal": {
                    "available": True,
                    "id": t_rec.engine_id if t_rec is not None else "signary-temporal-foundation-v1",
                    "version": t_rec.version if t_rec is not None else "0.1.0",
                    "engineType": "temporal_sequence_classifier",
                    "trained": bool(t_rec.trained) if t_rec is not None else False,
                    "calibrated": bool(
                        t_entry is not None
                        and getattr(t_entry, "calibrated", False)
                        and t_entry.validated
                    ),
                    "validated": bool(t_rec.validated) if t_rec is not None else False,
                    "usable": bool(t_rec.trained and t_rec.validated) if t_rec is not None else False,
                    "status": (
                        "active"
                        if (t_entry is not None and t_entry.usable and t_entry.validated)
                        else "experimental_uncalibrated"
                    ),
                    "activeClasses": list(t_entry.labels) if (t_entry is not None and t_entry.validated) else [],
                    "windowSizeTarget": [16, 24],
                },
                "asl_cnn": (
                    cnn_entry.public_info()
                    if cnn_entry is not None
                    else {"id": "signary-cnn-v1", "status": "unavailable", "usable": False}
                ),
            },
            "decisionPolicy": {
                "confidenceThreshold": (
                    self._landmark_core.min_confidence
                    if default_engine == "landmark_core"
                    else cfg.confidence_threshold
                ),
                "marginThreshold": (
                    self._landmark_core.min_margin
                    if default_engine == "landmark_core"
                    else cfg.margin_threshold
                ),
                "handDetectionConfidence": cfg.hand_detection_confidence,
                "cropPadding": cfg.crop_padding,
                "minHandFraction": cfg.min_hand_fraction,
            },
            "runtime": {
                "engines": self.status.engines,
                "registry": self.status.registry,
                "classifier": self.status.classifier,
                "detector": self.status.detector,
                "startupError": self.startup_error,
            },
            "recognitionContract": {
                "contractVersion": CONTRACT_VERSION,
                "engines": [e.model_dump(by_alias=True) for e in self.recognition_engines()],
                "runtimes": [r.model_dump(by_alias=True) for r in self.runtime_descriptors()],
            },
        }

"""Operator-gated dataset collection, training, and model administration routes."""

from __future__ import annotations

import hmac
import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from .dataset.acquisition import evaluate_dataset_licensing_gate, list_candidate_datasets
from .dataset.consent import ConsentError, ConsentLedger, consent_policy_disclosure
from .dataset.evaluation_prep import build_evaluation_readiness_manifest
from .dataset.provenance import ProvenanceStore
from .dataset.splitting import InsufficientParticipantsError, split_participant_dataset
from .dataset.store import DatasetError, validate_safe_identifier
from .dataset.temporal_store import HumanTemporalDatasetStore
from .dataset.versioning import DatasetVersionManager
from .dataset.video_ingestion import IngestionConfig, VideoIngestionError, VideoIngestionPipeline
from .errors import ApiError, ConflictError, Forbidden, InvalidRequest
from .model_registry import RegistryError
from .privacy_audit import SecurityAuditLog
from .vision.imageops import decode_base64_image, decode_rgb
from training.evaluate_human_temporal import assess_training_readiness
from training.train_landmark import train_landmark_model
from training.train_temporal import train_temporal_model

router = APIRouter()
logger = logging.getLogger(__name__)

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost", "testclient"})


def _get_audit(request: Request) -> SecurityAuditLog:
    service = getattr(request.app.state, "service", None)
    audit = getattr(service, "audit_log", None)
    if audit is None:
        audit = SecurityAuditLog(request.app.state.settings.data_dir)
    return audit


def _get_temporal_store(request: Request) -> HumanTemporalDatasetStore:
    service = getattr(request.app.state, "service", None)
    store = getattr(service, "temporal_dataset_store", None)
    if store is None:
        store = getattr(request.app.state, "_fallback_temporal_store", None)
        if store is None:
            static_store = getattr(service, "dataset_store", None) if service else None
            ledger = static_store.consent if static_store is not None else ConsentLedger(request.app.state.settings.data_dir)
            store = HumanTemporalDatasetStore(request.app.state.settings, consent_ledger=ledger)
            request.app.state._fallback_temporal_store = store
    return store


def _get_version_manager(request: Request) -> DatasetVersionManager:
    service = getattr(request.app.state, "service", None)
    vm = getattr(service, "dataset_versions", None)
    if vm is None:
        t_store = _get_temporal_store(request)
        vm = DatasetVersionManager(request.app.state.settings.data_dir, t_store, t_store.consent)
    return vm


def require_operator_access(request: Request) -> None:
    """Enforce dataset capture enablement + loopback or operator token boundary."""
    settings = request.app.state.settings
    client_host = request.client.host if request.client else ""
    path = request.url.path

    if not settings.enable_data_capture:
        # Emit stdout-only warning without creating data_dir on disk when capture is disabled.
        logger.warning(
            "operator_access_denied_disabled",
            extra={"path": path, "method": request.method, "clientHost": client_host},
        )
        raise Forbidden(
            code="dataset_capture_disabled",
            message="Dataset collection and model administration endpoints are disabled (SIGNARY_ENABLE_DATA_CAPTURE=false).",
        )

    audit = _get_audit(request)

    configured_token = (settings.operator_token or "").strip()

    if configured_token:
        auth = request.headers.get("authorization", "")
        scheme, _, token = auth.partition(" ")
        if scheme.lower() != "bearer" or not hmac.compare_digest(token.strip(), configured_token):
            audit.record(
                event_type="operator_auth",
                outcome="denied_invalid_token",
                actor="unauthenticated",
                client_host=client_host,
                details={"path": path, "method": request.method},
            )
            raise Forbidden(
                code="operator_auth_required",
                message="Valid operator bearer token is required for dataset and model administration.",
                internal=f"rejected host={client_host}",
            )
        audit.record(
            event_type="operator_auth",
            outcome="granted_token",
            actor="operator_token",
            client_host=client_host,
            details={"path": path, "method": request.method},
        )
        return

    # Prevent reverse-proxy loopback spoofing when SIGNARY_OPERATOR_TOKEN is unset
    if request.headers.get("x-forwarded-for") or request.headers.get("forwarded"):
        audit.record(
            event_type="operator_auth",
            outcome="denied_forwarded_without_token",
            actor="unauthenticated",
            client_host=client_host,
            details={"path": path, "method": request.method},
        )
        raise Forbidden(
            code="operator_auth_required",
            message="Proxied requests to dataset and model administration require SIGNARY_OPERATOR_TOKEN.",
            internal=f"rejected forwarded host={client_host}",
        )

    if client_host not in _LOOPBACK_HOSTS:
        audit.record(
            event_type="operator_auth",
            outcome="denied_remote_host",
            actor="unauthenticated",
            client_host=client_host,
            details={"path": path, "method": request.method},
        )
        raise Forbidden(
            code="operator_auth_required",
            message="Non-local access to dataset and model administration requires SIGNARY_OPERATOR_TOKEN.",
            internal=f"rejected remote host={client_host}",
        )

    audit.record(
        event_type="operator_auth",
        outcome="granted_loopback",
        actor="loopback_operator",
        client_host=client_host,
        details={"path": path, "method": request.method},
    )


class SampleCaptureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(default="local_custom", min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=64)
    subject_id: str = Field(default="local_user", min_length=1, max_length=64)
    session_id: str = Field(default="session_1", min_length=1, max_length=64)
    consent_granted: bool = False
    consent_purpose: str = Field(default="landmark_training", min_length=1, max_length=64)
    consent_version: str = Field(default="1.0", min_length=1, max_length=64)
    allow_reconsent: bool = False
    allow_duplicates: bool = False
    lighting: str | None = Field(default=None, max_length=64)
    background: str | None = Field(default=None, max_length=64)
    distance_tag: str | None = Field(default=None, max_length=64)
    image_base64: str = Field(min_length=32)


class ConsentWithdrawRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_id: str = Field(min_length=1, max_length=64)
    dataset_id: str | None = Field(default=None, max_length=64)
    purpose: str | None = Field(default=None, max_length=64)
    reason: str = Field(default="participant_request", min_length=1, max_length=128)
    delete_existing_data: bool = True
    delete_participant_profile: bool = False


class ParticipantEnrollRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    participant_id: str = Field(min_length=1, max_length=64)
    preferred_hand: str = Field(default="unknown", max_length=16)
    signer_proficiency: str = Field(default="unknown", max_length=32)
    language_experience: str = Field(default="unknown", max_length=64)
    protocol_version: str = Field(default="1.0", max_length=32)


class ConsentGrantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_id: str = Field(min_length=1, max_length=64)
    purpose: str = Field(min_length=1, max_length=64)
    consent_version: str = Field(default="1.0", min_length=1, max_length=64)
    dataset_id: str = Field(default="*", min_length=1, max_length=64)
    consent_granted: bool = True
    allow_reconsent: bool = False
    consent_clauses: dict[str, bool] | None = None
    require_all_clauses: bool = False


class SessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(min_length=1, max_length=64)
    participant_id: str = Field(min_length=1, max_length=64)
    vocabulary_id: str = Field(default="signary_19_ref", max_length=64)
    sign_language: str = Field(default="ASL", max_length=16)
    language_variety: str | None = Field(default=None, max_length=64)
    consent_purpose: str = Field(default="temporal_training", max_length=64)
    protocol_version: str = Field(default="1.0.0", max_length=32)
    recording_metadata: dict[str, Any] | None = None
    session_id: str | None = Field(default=None, max_length=64)


class SessionCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(min_length=1, max_length=64)
    status: str = Field(default="completed", max_length=16)


class TemporalSampleCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(min_length=1, max_length=64)
    session_id: str = Field(min_length=1, max_length=64)
    participant_id: str = Field(min_length=1, max_length=64)
    sign_id: str = Field(min_length=1, max_length=64)
    vocabulary_id: str = Field(default="signary_19_ref", max_length=64)
    sign_language: str = Field(default="ASL", max_length=16)
    language_variety: str | None = Field(default=None, max_length=64)
    consent_purpose: str = Field(default="temporal_training", max_length=64)
    capture_protocol_version: str = Field(default="1.0.0", max_length=32)
    sample_id: str | None = Field(default=None, max_length=64)
    two_hands_required: bool | None = None
    allow_duplicate_sequence: bool = False
    recording_metadata: dict[str, Any] | None = None
    sequence_type: str = Field(default="isolated", max_length=32)
    segments: list[dict[str, Any]] | None = None
    pause_spans_ms: list[dict[str, Any]] | None = None
    transition_spans: list[dict[str, Any]] | None = None
    is_repetition: bool = False
    two_hand_interaction: str | None = Field(default=None, max_length=32)
    posture_spatial_tags: list[str] | None = None
    frames: list[dict[str, Any]] = Field(default_factory=list)


class SampleAnnotateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_status: str = Field(min_length=1, max_length=32)
    source: str = Field(default="human", max_length=32)
    annotator_id: str | None = Field(default=None, max_length=64)
    verifier_id: str | None = Field(default=None, max_length=64)
    target_sign_id: str | None = Field(default=None, max_length=64)
    sign_language: str | None = Field(default=None, max_length=16)
    language_variety: str | None = Field(default=None, max_length=64)
    dominant_hand: str | None = Field(default=None, max_length=16)
    handedness_mode: str | None = Field(default=None, max_length=16)
    movement_required: bool | None = None
    orientation_required: bool | None = None
    facial_body_context_required: bool | None = None
    start_frame: int | None = None
    end_frame: int | None = None
    rejection_reason: str | None = Field(default=None, max_length=256)
    annotation_protocol_version: str = Field(default="1.1.0", max_length=32)
    resolve_disagreement: bool = False
    disagreement_note: str | None = Field(default=None, max_length=160)
    gloss_sequence: list[str] | None = None
    english_translation: str | None = Field(default=None, max_length=512)
    linguistic_notes: str | None = Field(default=None, max_length=512)
    qualified_reviewer_tier: str | None = Field(default=None, max_length=32)


class ParticipantSplitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_version: str = Field(default="working", max_length=64)
    train_ratio: float = Field(default=0.70, gt=0.0, lt=1.0)
    val_ratio: float = Field(default=0.15, ge=0.0, lt=1.0)
    test_ratio: float = Field(default=0.15, ge=0.0, lt=1.0)
    include_val: bool = True
    include_test: bool = True
    seed: int = 42
    require_accepted_annotation: bool = True
    allow_diagnostic_only: bool = False


class DatasetVersionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str = Field(min_length=1, max_length=64)
    parent_version_id: str | None = Field(default=None, max_length=64)
    require_accepted_annotation: bool = True
    include_split: bool = False
    split_seed: int = 42
    train_ratio: float = Field(default=0.70, gt=0.0, lt=1.0)
    val_ratio: float = Field(default=0.15, ge=0.0, lt=1.0)
    test_ratio: float = Field(default=0.15, ge=0.0, lt=1.0)


class RetentionPurgeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retention_days: int | None = Field(default=None, ge=1, le=3650)
    dataset_id: str | None = Field(default=None, max_length=64)
    dry_run: bool = False


class TrainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_test_f1: float = Field(default=0.70, ge=0.1, le=1.0)
    auto_promote: bool = False


class RollbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_family: str = Field(default="landmark_ml", min_length=1, max_length=64)


@router.get("/models", tags=["models"], summary="Inspect model registry and evaluation status")
def list_models(request: Request) -> dict[str, Any]:
    service = request.app.state.service
    return service.registry.as_public_manifest()


@router.get(
    "/dataset",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="List local datasets (operator-gated)",
)
def list_datasets(request: Request) -> dict[str, Any]:
    store = request.app.state.service.dataset_store
    datasets = store.list_datasets()
    _get_audit(request).record(
        event_type="dataset_accessed",
        outcome="listed",
        client_host=request.client.host if request.client else None,
        details={"dataset_count": len(datasets)},
    )
    return {"datasets": datasets}


@router.post(
    "/dataset/samples",
    status_code=201,
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Capture a consent-gated, hand-validated sample locally",
)
def add_dataset_sample(payload: SampleCaptureRequest, request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    store = request.app.state.service.dataset_store

    if not payload.consent_granted:
        _get_audit(request).record(
            event_type="dataset_capture",
            outcome="denied_missing_consent",
            client_host=request.client.host if request.client else None,
            details={"dataset_id": payload.dataset_id, "subject_id": payload.subject_id},
        )
        raise Forbidden(
            code="consent_required",
            message="Explicit user consent (consent_granted=true) is required before saving any sample locally.",
        )

    raw_bytes = decode_base64_image(payload.image_base64, max_chars=settings.max_base64_chars)
    rgb, _mime = decode_rgb(
        raw_bytes,
        max_pixels=settings.max_image_pixels,
        allowed_mime=settings.allowed_mime_types,
    )

    try:
        saved = store.add_sample(
            dataset_id=payload.dataset_id,
            label=payload.label,
            rgb=rgb,
            consent_granted=payload.consent_granted,
            subject_id=payload.subject_id,
            session_id=payload.session_id,
            allow_duplicates=payload.allow_duplicates,
            lighting=payload.lighting,
            background=payload.background,
            distance_tag=payload.distance_tag,
            consent_purpose=payload.consent_purpose,
            consent_version=payload.consent_version,
            allow_reconsent=payload.allow_reconsent,
        )
        _get_audit(request).record(
            event_type="dataset_capture",
            outcome="saved",
            client_host=request.client.host if request.client else None,
            details={
                "dataset_id": saved["dataset_id"],
                "sample_id": saved["sample_id"],
                "subject_id": payload.subject_id,
                "consent_id": saved.get("consent_id"),
                "consent_purpose": saved.get("consent_purpose"),
            },
        )
        return {"saved": saved}
    except (DatasetError, ConsentError) as exc:
        _get_audit(request).record(
            event_type="dataset_capture",
            outcome=f"rejected_{exc.code}",
            client_host=request.client.host if request.client else None,
            details={"dataset_id": payload.dataset_id, "subject_id": payload.subject_id, "code": exc.code},
        )
        if exc.status_code == 409:
            raise ConflictError(code=exc.code, message=exc.message) from exc
        raise ApiError(exc.status_code, exc.code, exc.message) from exc


@router.get(
    "/dataset/consent/policy",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Inspect structured consent, privacy, and retention disclosure",
)
def get_consent_policy(request: Request) -> dict[str, Any]:
    return consent_policy_disclosure(request.app.state.settings.dataset_retention_days)


@router.get(
    "/dataset/consent/{subject_id}",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Inspect current consent status for a participant",
)
def get_subject_consent(
    subject_id: str,
    request: Request,
    dataset_id: str | None = Query(default=None),
) -> dict[str, Any]:
    store = request.app.state.service.dataset_store
    try:
        safe_subject = validate_safe_identifier(subject_id, "subject_id")
        safe_ds = validate_safe_identifier(dataset_id, "dataset_id") if dataset_id else None
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    return store.consent.get_subject_status(safe_subject, dataset_id=safe_ds)


@router.post(
    "/dataset/consent/withdraw",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Withdraw consent for a participant and optionally delete stored samples",
)
def withdraw_consent(payload: ConsentWithdrawRequest, request: Request) -> dict[str, Any]:
    store = request.app.state.service.dataset_store
    t_store = _get_temporal_store(request)
    try:
        safe_subject = validate_safe_identifier(payload.subject_id, "subject_id")
        safe_ds = validate_safe_identifier(payload.dataset_id, "dataset_id") if payload.dataset_id else None
        event = store.consent.withdraw_consent(
            subject_id=safe_subject,
            dataset_id=safe_ds,
            purpose=payload.purpose,
            reason=payload.reason,
        )
        deletion = (
            store.delete_subject_data(safe_subject, dataset_id=safe_ds)
            if payload.delete_existing_data
            else None
        )
        temporal_deletion = (
            t_store.delete_participant_data(safe_subject, dataset_id=safe_ds)
            if payload.delete_existing_data
            else None
        )
        profile_deleted = (
            store.consent.delete_participant_record(safe_subject)
            if payload.delete_participant_profile
            else False
        )
        provenance_withdrawal = ProvenanceStore(request.app.state.settings.data_dir).withdraw_participant(
            safe_subject,
            reason=payload.reason,
        )
    except (DatasetError, ConsentError) as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc

    _get_audit(request).record(
        event_type="consent_withdrawn",
        outcome="withdrawn",
        client_host=request.client.host if request.client else None,
        details={
            "subject_id": safe_subject,
            "dataset_id": safe_ds or "*",
            "purpose": payload.purpose or "*",
            "consent_id": event["consent_id"],
            "deleted_samples": (deletion["deleted_samples"] if deletion else 0)
            + (temporal_deletion["deleted_samples"] if temporal_deletion else 0),
        },
    )
    return {
        "withdrawal": event,
        "deletion": deletion,
        "temporal_deletion": temporal_deletion,
        "profile_deleted": profile_deleted,
        "provenance_withdrawal": provenance_withdrawal,
    }


@router.delete(
    "/dataset/{dataset_id}/samples/{sample_id}",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Delete a single dataset sample and its image + manifest landmarks",
)
def delete_dataset_sample(dataset_id: str, sample_id: str, request: Request) -> dict[str, Any]:
    store = request.app.state.service.dataset_store
    try:
        res = store.delete_sample(dataset_id, sample_id)
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    _get_audit(request).record(
        event_type="dataset_sample_deleted",
        outcome="deleted",
        client_host=request.client.host if request.client else None,
        details=res,
    )
    return {"deleted": res}


@router.delete(
    "/dataset/subjects/{subject_id}",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Delete all stored images, temporal sequences, and derived landmarks for one participant",
)
def delete_subject_samples(
    subject_id: str,
    request: Request,
    dataset_id: str | None = Query(default=None),
    delete_profile: bool = Query(default=False),
) -> dict[str, Any]:
    store = request.app.state.service.dataset_store
    t_store = _get_temporal_store(request)
    try:
        res = store.delete_subject_data(subject_id, dataset_id=dataset_id)
        t_res = t_store.delete_participant_data(subject_id, dataset_id=dataset_id)
        profile_deleted = store.consent.delete_participant_record(subject_id) if delete_profile else False
    except (DatasetError, ConsentError) as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    merged = {
        **res,
        "temporal_deleted": t_res,
        "profile_deleted": profile_deleted,
    }
    _get_audit(request).record(
        event_type="dataset_subject_deleted",
        outcome="deleted",
        client_host=request.client.host if request.client else None,
        details={
            "subject_id": subject_id,
            "static_deleted": res["deleted_samples"],
            "temporal_deleted": t_res["deleted_samples"],
            "profile_deleted": profile_deleted,
        },
    )
    return {"deleted": merged}


@router.post(
    "/dataset/retention/purge",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Enforce retention policy by deleting expired dataset samples",
)
def purge_retention(payload: RetentionPurgeRequest, request: Request) -> dict[str, Any]:
    store = request.app.state.service.dataset_store
    t_store = _get_temporal_store(request)
    try:
        res = store.purge_expired_samples(
            retention_days=payload.retention_days,
            dataset_id=payload.dataset_id,
            dry_run=payload.dry_run,
        )
        t_res = t_store.purge_expired_samples(
            retention_days=payload.retention_days,
            dataset_id=payload.dataset_id,
            dry_run=payload.dry_run,
        )
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    out = {**res, "temporal": t_res}
    _get_audit(request).record(
        event_type="dataset_retention_purged",
        outcome="dry_run" if payload.dry_run else "purged",
        client_host=request.client.host if request.client else None,
        details={
            "retention_days": res["retention_days"],
            "static_deleted": res["deleted_samples"],
            "temporal_deleted": t_res["deleted_samples"],
        },
    )
    return out


@router.get(
    "/audit/events",
    tags=["audit"],
    dependencies=[Depends(require_operator_access)],
    summary="Inspect sanitized security audit records and hash-chain integrity",
)
def list_audit_events(
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    audit = _get_audit(request)
    valid, total = audit.verify_chain()
    return {
        "chainIntact": valid,
        "totalEvents": total,
        "events": audit.read_events(limit=limit),
    }


@router.post(
    "/dataset/{dataset_id}/train",
    status_code=201,
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Train and evaluate a landmark ML model on a local dataset",
)
def train_dataset(dataset_id: str, payload: TrainRequest, request: Request) -> dict[str, Any]:
    service = request.app.state.service
    settings = request.app.state.settings
    try:
        service.dataset_store.get_dataset_summary(dataset_id)
        outcome = train_landmark_model(
            settings=settings,
            store=service.dataset_store,
            registry=service.registry,
            dataset_id=dataset_id,
            min_test_f1=payload.min_test_f1,
            auto_promote=payload.auto_promote,
        )
        if outcome.get("auto_promoted"):
            service.refresh_registry()
        _get_audit(request).record(
            event_type="model_trained",
            outcome="validated" if outcome.get("validated") else "rejected_gate",
            client_host=request.client.host if request.client else None,
            details={
                "dataset_id": dataset_id,
                "model_id": outcome["model"]["id"],
                "auto_promoted": outcome.get("auto_promoted"),
            },
        )
        return outcome
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    except (ValueError, RegistryError) as exc:
        raise InvalidRequest(str(exc)) from exc


@router.post(
    "/models/{model_id}/promote",
    tags=["models"],
    dependencies=[Depends(require_operator_access)],
    summary="Promote a validated model version (refuses unusable/failed models)",
)
def promote_model(model_id: str, request: Request) -> dict[str, Any]:
    service = request.app.state.service
    try:
        promoted = service.registry.promote(model_id)
        service.refresh_registry()
    except RegistryError as exc:
        raise InvalidRequest(str(exc)) from exc
    _get_audit(request).record(
        event_type="model_promoted",
        outcome="promoted",
        client_host=request.client.host if request.client else None,
        details={"model_id": promoted.id, "model_family": promoted.model_family},
    )
    return {"promoted": promoted.public_info()}


@router.post(
    "/models/rollback",
    tags=["models"],
    dependencies=[Depends(require_operator_access)],
    summary="Roll back a model family to its prior validated version",
)
def rollback_model(payload: RollbackRequest, request: Request) -> dict[str, Any]:
    service = request.app.state.service
    try:
        rolled = service.registry.rollback(payload.model_family)
        service.refresh_registry()
    except RegistryError as exc:
        raise InvalidRequest(str(exc)) from exc
    _get_audit(request).record(
        event_type="model_rolled_back",
        outcome="rolled_back",
        client_host=request.client.host if request.client else None,
        details={"model_family": payload.model_family, "active_model": rolled.id},
    )
    return {"active": rolled.public_info()}


# ---------------------------------------------------------------------------
# Mission 07 — Human Dataset Infrastructure (Operator-Gated)
# ---------------------------------------------------------------------------
@router.get(
    "/dataset/participants",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="List enrolled pseudonymous participants and consent state (zero PII)",
)
def list_participants(request: Request, dataset_id: str | None = Query(default=None)) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        safe_ds = validate_safe_identifier(dataset_id, "dataset_id") if dataset_id else None
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    return {"participants": t_store.consent.list_participants_with_consent(dataset_id=safe_ds)}


@router.post(
    "/dataset/participants",
    status_code=201,
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Enroll a pseudonymous participant without collecting identity documents",
)
def enroll_participant(payload: ParticipantEnrollRequest, request: Request) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        record = t_store.consent.enroll_participant(
            participant_id=payload.participant_id,
            preferred_hand=payload.preferred_hand,
            signer_proficiency=payload.signer_proficiency,
            language_experience=payload.language_experience,
            protocol_version=payload.protocol_version,
        )
    except ConsentError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc

    _get_audit(request).record(
        event_type="participant_enrolled",
        outcome="enrolled",
        client_host=request.client.host if request.client else None,
        details={"participant_id": record["participant_id"], "protocol_version": record["protocol_version"]},
    )
    return {"participant": record}


@router.get(
    "/dataset/participants/{participant_id}",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Inspect pseudonymous participant profile and purpose consent status",
)
def get_participant(participant_id: str, request: Request, dataset_id: str | None = Query(default=None)) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        profile = t_store.consent.get_participant(participant_id)
    except ConsentError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    if profile is None:
        raise ApiError(404, "participant_not_found", f"Participant '{participant_id}' is not enrolled.")
    consent_status = t_store.consent.get_subject_status(participant_id, dataset_id=dataset_id)
    return {"participant": profile, "consent": consent_status}


@router.post(
    "/dataset/consent/grant",
    status_code=201,
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Grant explicit purpose-specific versioned consent for an enrolled participant",
)
def grant_purpose_consent(payload: ConsentGrantRequest, request: Request) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        event = t_store.consent.grant_consent(
            subject_id=payload.subject_id,
            purpose=payload.purpose,
            consent_version=payload.consent_version,
            dataset_id=payload.dataset_id,
            consent_granted=payload.consent_granted,
            allow_reconsent=payload.allow_reconsent,
            require_enrolled=True,
            consent_clauses=payload.consent_clauses,
            require_all_clauses=payload.require_all_clauses,
        )
    except ConsentError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc

    _get_audit(request).record(
        event_type="consent_granted",
        outcome="granted",
        client_host=request.client.host if request.client else None,
        details={
            "subject_id": payload.subject_id,
            "purpose": event["purpose"],
            "consent_version": event["consent_version"],
            "consent_id": event["consent_id"],
        },
    )
    return {"consent": event}


@router.post(
    "/dataset/sessions",
    status_code=201,
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Create a consent-verified temporal recording session",
)
def create_recording_session(payload: SessionCreateRequest, request: Request) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        session = t_store.create_session(
            dataset_id=payload.dataset_id,
            participant_id=payload.participant_id,
            vocabulary_id=payload.vocabulary_id,
            sign_language=payload.sign_language,
            language_variety=payload.language_variety,
            consent_purpose=payload.consent_purpose,
            protocol_version=payload.protocol_version,
            recording_metadata=payload.recording_metadata,
            session_id=payload.session_id,
        )
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc

    _get_audit(request).record(
        event_type="recording_session_created",
        outcome="created",
        client_host=request.client.host if request.client else None,
        details={
            "dataset_id": session["dataset_id"],
            "session_id": session["session_id"],
            "participant_id": session["participant_id"],
            "sign_language": session["sign_language"],
            "consent_id": session["consent_id"],
        },
    )
    return {"session": session}


@router.post(
    "/dataset/sessions/{session_id}/complete",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Complete or abort a recording session and lock its quality summary",
)
def complete_recording_session(session_id: str, payload: SessionCompleteRequest, request: Request) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        session = t_store.complete_session(
            dataset_id=payload.dataset_id,
            session_id=session_id,
            status=payload.status,
        )
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc

    _get_audit(request).record(
        event_type="recording_session_completed",
        outcome=session["status"],
        client_host=request.client.host if request.client else None,
        details={
            "dataset_id": session["dataset_id"],
            "session_id": session["session_id"],
            "sample_count": session["sample_count"],
        },
    )
    return {"session": session}


@router.get(
    "/dataset/sessions",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="List recording sessions for a dataset",
)
def list_recording_sessions(
    request: Request,
    dataset_id: str = Query(min_length=1, max_length=64),
) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        sessions = t_store.list_sessions(dataset_id)
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    return {"dataset_id": dataset_id, "sessions": sessions}


@router.get(
    "/dataset/sessions/{session_id}",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Inspect a recording session",
)
def get_recording_session(
    session_id: str,
    request: Request,
    dataset_id: str = Query(min_length=1, max_length=64),
) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        session = t_store.get_session(dataset_id, session_id)
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    if session is None:
        raise ApiError(404, "session_not_found", f"Session '{session_id}' not found in '{dataset_id}'.")
    return {"session": session}


@router.post(
    "/dataset/temporal/samples",
    status_code=201,
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Record a consent-verified, quality-validated multi-hand temporal sample",
)
def add_temporal_sample(payload: TemporalSampleCreateRequest, request: Request) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        record = t_store.add_temporal_sample(
            dataset_id=payload.dataset_id,
            session_id=payload.session_id,
            participant_id=payload.participant_id,
            sign_id=payload.sign_id,
            frames=payload.frames,
            vocabulary_id=payload.vocabulary_id,
            sign_language=payload.sign_language,
            language_variety=payload.language_variety,
            consent_purpose=payload.consent_purpose,
            capture_protocol_version=payload.capture_protocol_version,
            sample_id=payload.sample_id,
            two_hands_required=payload.two_hands_required,
            allow_duplicate_sequence=payload.allow_duplicate_sequence,
            recording_metadata=payload.recording_metadata,
            sequence_type=payload.sequence_type,
            segments=payload.segments,
            pause_spans_ms=payload.pause_spans_ms,
            transition_spans=payload.transition_spans,
            is_repetition=payload.is_repetition,
            two_hand_interaction=payload.two_hand_interaction,
            posture_spatial_tags=payload.posture_spatial_tags,
        )
    except DatasetError as exc:
        _get_audit(request).record(
            event_type="temporal_sample_capture",
            outcome=f"rejected_{exc.code}",
            client_host=request.client.host if request.client else None,
            details={"dataset_id": payload.dataset_id, "participant_id": payload.participant_id, "code": exc.code},
        )
        raise ApiError(exc.status_code, exc.code, exc.message) from exc

    _get_audit(request).record(
        event_type="temporal_sample_capture",
        outcome="saved",
        client_host=request.client.host if request.client else None,
        details={
            "dataset_id": record["dataset_id"],
            "sample_id": record["sample_id"],
            "participant_id": record["participant_id"],
            "consent_id": record["consent_id"],
            "quality_status": record["quality"]["status"],
        },
    )
    return {"sample": record}


class TemporalDetectFrameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image_base64: str = Field(min_length=32)
    timestamp_ms: float | None = None
    session_id: str | None = None
    include_holistic: bool = True


def _get_holistic_extractor(request: Request):
    from .vision.holistic_detector import HolisticLandmarkExtractor

    ext = getattr(request.app.state, "_holistic_extractor", None)
    if ext is None:
        ext = HolisticLandmarkExtractor(request.app.state.settings.model_dir)
        request.app.state._holistic_extractor = ext
    return ext


@router.post(
    "/dataset/temporal/detect-frame",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Extract multi-hand 3D landmarks plus upper-body pose and facial NMS for Dataset Studio",
)
def detect_temporal_frame(payload: TemporalDetectFrameRequest, request: Request) -> dict[str, Any]:
    import time

    settings = request.app.state.settings
    service = request.app.state.service
    raw_bytes = decode_base64_image(payload.image_base64, max_chars=settings.max_base64_chars)
    rgb, _mime = decode_rgb(
        raw_bytes,
        max_pixels=settings.max_image_pixels,
        allowed_mime=settings.allowed_mime_types,
    )
    h, w = rgb.shape[:2]
    pool = service._require_pool()
    engine = pool.acquire()
    if engine is None:
        from .errors import InferenceBusy

        raise InferenceBusy()
    t_h0 = time.perf_counter()
    try:
        obs = engine.detector.detect(rgb)
    finally:
        pool.release(engine)
    hands_ms = (time.perf_counter() - t_h0) * 1000.0

    pose_payload = None
    nms_payload = None
    pose_ms = 0.0
    face_ms = 0.0
    if payload.include_holistic:
        extractor = _get_holistic_extractor(request)
        hol_res = extractor.detect_rgb(
            rgb,
            timestamp_ms=payload.timestamp_ms,
            session_key=payload.session_id or "default",
        )
        pose_payload = hol_res.pose
        nms_payload = hol_res.non_manual
        pose_ms = hol_res.pose_latency_ms
        face_ms = hol_res.face_latency_ms

    return {
        "frame_width": w,
        "frame_height": h,
        "detected": obs.present,
        "hand_count": obs.hand_count,
        "hands": [
            {
                "handedness": hand.handedness or "Right",
                "score": round(float(hand.score), 4),
                "landmarks": [[round(float(c), 6) for c in pt] for pt in hand.landmarks.tolist()],
            }
            for hand in obs.hands
        ],
        "pose": pose_payload,
        "non_manual": nms_payload,
        "modality_audit": {
            "handsObserved": obs.present,
            "poseObserved": pose_payload is not None,
            "faceObserved": nms_payload is not None,
            "handsLatencyMs": round(hands_ms, 2),
            "poseLatencyMs": pose_ms,
            "faceLatencyMs": face_ms,
            "combinedLatencyMs": round(hands_ms + pose_ms + face_ms, 2),
        },
    }


@router.get(
    "/dataset/temporal/{dataset_id}/samples",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="List temporal sequence metadata and annotation state for a dataset",
)
def list_temporal_samples(
    dataset_id: str,
    request: Request,
    annotation_status: str | None = Query(default=None),
    sign_id: str | None = Query(default=None),
) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        rows = t_store.list_samples(dataset_id, annotation_status=annotation_status, sign_id=sign_id)
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    return {"dataset_id": dataset_id, "samples": rows}


@router.get(
    "/dataset/temporal/{dataset_id}/versions",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="List immutable dataset versions created for a temporal dataset",
)
def list_temporal_dataset_versions(dataset_id: str, request: Request) -> dict[str, Any]:
    vm = _get_version_manager(request)
    try:
        versions = vm.list_versions(dataset_id)
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    return {"dataset_id": dataset_id, "versions": versions}


@router.get(
    "/dataset/temporal/{dataset_id}/samples/{sample_id}",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Inspect a temporal sample record",
)
def get_temporal_sample(
    dataset_id: str,
    sample_id: str,
    request: Request,
    include_frames: bool = Query(default=False),
) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        sample = t_store.get_sample(dataset_id, sample_id, include_frames=include_frames)
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    return {"sample": sample}


@router.delete(
    "/dataset/temporal/{dataset_id}/samples/{sample_id}",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Delete a temporal sample and its multi-hand landmark sequence payload",
)
def delete_temporal_sample(dataset_id: str, sample_id: str, request: Request) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        res = t_store.delete_sample(dataset_id, sample_id)
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    _get_audit(request).record(
        event_type="temporal_sample_deleted",
        outcome="deleted",
        client_host=request.client.host if request.client else None,
        details=res,
    )
    return {"deleted": res}


@router.post(
    "/dataset/temporal/{dataset_id}/samples/{sample_id}/annotate",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Advance human annotation and independent ground-truth verification workflow",
)
def annotate_temporal_sample(
    dataset_id: str,
    sample_id: str,
    payload: SampleAnnotateRequest,
    request: Request,
) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        updated = t_store.annotate_sample(
            dataset_id=dataset_id,
            sample_id=sample_id,
            target_status=payload.target_status,
            source=payload.source,
            annotator_id=payload.annotator_id,
            verifier_id=payload.verifier_id,
            target_sign_id=payload.target_sign_id,
            sign_language=payload.sign_language,
            language_variety=payload.language_variety,
            dominant_hand=payload.dominant_hand,
            handedness_mode=payload.handedness_mode,
            movement_required=payload.movement_required,
            orientation_required=payload.orientation_required,
            facial_body_context_required=payload.facial_body_context_required,
            start_frame=payload.start_frame,
            end_frame=payload.end_frame,
            rejection_reason=payload.rejection_reason,
            annotation_protocol_version=payload.annotation_protocol_version,
            resolve_disagreement=payload.resolve_disagreement,
            disagreement_note=payload.disagreement_note,
            gloss_sequence=payload.gloss_sequence,
            english_translation=payload.english_translation,
            linguistic_notes=payload.linguistic_notes,
            qualified_reviewer_tier=payload.qualified_reviewer_tier,
        )
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc

    _get_audit(request).record(
        event_type="temporal_sample_annotated",
        outcome=updated["annotation"]["status"],
        client_host=request.client.host if request.client else None,
        details={
            "dataset_id": dataset_id,
            "sample_id": sample_id,
            "annotation_status": updated["annotation"]["status"],
        },
    )
    return {"sample": updated}


@router.get(
    "/dataset/acquisition-catalog",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Inspect audited public ASL and ISL datasets with license and provenance gates",
)
def get_acquisition_catalog(
    sign_language: str | None = Query(default=None),
    purpose: str = Query(default="product_training"),
) -> dict[str, Any]:
    candidates = list_candidate_datasets(sign_language=sign_language)
    gates = [evaluate_dataset_licensing_gate(c["dataset_key"], purpose=purpose) for c in candidates]
    return {"signLanguage": sign_language, "purpose": purpose, "datasets": candidates, "licensingGates": gates}


@router.get(
    "/dataset/temporal/{dataset_id}/qc",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Inspect temporal dataset quality-control, imbalance, modality & disagreement audit",
)
def get_temporal_qc_report(dataset_id: str, request: Request) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        report = t_store.compute_qc_report(dataset_id)
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    return {"qc": report}


@router.post(
    "/dataset/temporal/{dataset_id}/split",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Generate reproducible participant-independent split & leakage audit report",
)
def split_temporal_dataset(
    dataset_id: str,
    payload: ParticipantSplitRequest,
    request: Request,
) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    try:
        safe_ds = validate_safe_identifier(dataset_id, "dataset_id")
        all_samples = t_store.load_samples(safe_ds)
        filtered = [
            s
            for s in all_samples
            if s.get("quality", {}).get("status") != "rejected"
            and s.get("annotation", {}).get("status") != "rejected"
            and (not payload.require_accepted_annotation or s.get("annotation", {}).get("status") == "accepted")
        ]
        result = split_participant_dataset(
            filtered,
            dataset_version=payload.dataset_version,
            train_ratio=payload.train_ratio,
            val_ratio=payload.val_ratio,
            test_ratio=payload.test_ratio,
            seed=payload.seed,
            include_val=payload.include_val,
            include_test=payload.include_test,
            allow_diagnostic_only=payload.allow_diagnostic_only,
        )
    except InsufficientParticipantsError as exc:
        raise ApiError(422, "insufficient_participants", exc.diagnostics["reason"]) from exc
    except (DatasetError, ValueError) as exc:
        raise InvalidRequest(str(exc)) from exc

    sanitized = {k: v for k, v in result.items() if k != "splits"}
    _get_audit(request).record(
        event_type="temporal_dataset_split",
        outcome=sanitized["status"],
        client_host=request.client.host if request.client else None,
        details={"dataset_id": safe_ds, "test_split_created": sanitized["test_split_created"]},
    )
    return {"split": sanitized}


@router.post(
    "/dataset/temporal/{dataset_id}/versions",
    status_code=201,
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Create an immutable dataset version manifest with integrity hashes",
)
def create_temporal_dataset_version(
    dataset_id: str,
    payload: DatasetVersionCreateRequest,
    request: Request,
) -> dict[str, Any]:
    vm = _get_version_manager(request)
    try:
        manifest = vm.create_version(
            dataset_id=dataset_id,
            version_id=payload.version_id,
            parent_version_id=payload.parent_version_id,
            require_accepted_annotation=payload.require_accepted_annotation,
            include_split=payload.include_split,
            split_seed=payload.split_seed,
            train_ratio=payload.train_ratio,
            val_ratio=payload.val_ratio,
            test_ratio=payload.test_ratio,
        )
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc

    _get_audit(request).record(
        event_type="dataset_version_created",
        outcome="created",
        client_host=request.client.host if request.client else None,
        details={
            "dataset_id": dataset_id,
            "version_id": manifest["version_id"],
            "sample_count": manifest["sample_count"],
        },
    )
    return {"version": manifest}


@router.get(
    "/dataset/temporal/{dataset_id}/versions/{version_id}",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Inspect immutable dataset version and verify consent/deletion validity",
)
def get_temporal_dataset_version(dataset_id: str, version_id: str, request: Request) -> dict[str, Any]:
    vm = _get_version_manager(request)
    try:
        return vm.get_version_and_validate(dataset_id, version_id)
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc


class TemporalTrainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_test_macro_f1: float = Field(default=0.75, ge=0.3, le=0.99)
    min_class_f1: float = Field(default=0.70, ge=0.2, le=0.99)
    auto_promote: bool = Field(default=False)
    seed: int = Field(default=42, ge=0, le=1000000)


@router.post(
    "/dataset/temporal/{dataset_id}/train",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Train & evaluate a participant-disjoint temporal sequence classifier",
)
def train_temporal_dataset(
    dataset_id: str,
    payload: TemporalTrainRequest,
    request: Request,
) -> dict[str, Any]:
    service = getattr(request.app.state, "service", None)
    registry = getattr(service, "_registry", None) if service else None
    if registry is None:
        raise ApiError(503, "registry_unavailable", "Model registry is not initialized.")

    t_store = _get_temporal_store(request)
    try:
        res = train_temporal_model(
            settings=request.app.state.settings,
            temporal_store=t_store,
            registry=registry,
            dataset_id=dataset_id,
            min_test_macro_f1=payload.min_test_macro_f1,
            min_class_f1=payload.min_class_f1,
            auto_promote=payload.auto_promote,
            seed=payload.seed,
        )
    except (DatasetError, RegistryError, ValueError) as exc:
        if isinstance(exc, DatasetError):
            raise ApiError(exc.status_code, exc.code, exc.message) from exc
        raise InvalidRequest(str(exc)) from exc

    if res.get("auto_promoted") and hasattr(service, "refresh_registry"):
        service.refresh_registry()
    elif hasattr(service, "_trained_temporal_recognizer"):
        service._trained_temporal_recognizer = None
        service._active_temporal_id = None

    _get_audit(request).record(
        event_type="temporal_model_trained",
        outcome="validated" if res["validated"] else "failed_validation",
        client_host=request.client.host if request.client else None,
        details={
            "dataset_id": dataset_id,
            "model_id": res["model"]["id"],
            "macro_f1": res["metrics"].get("macro_f1"),
            "auto_promoted": res["auto_promoted"],
        },
    )
    return res


@router.get(
    "/dataset/temporal/{dataset_id}/evaluation-ready",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Prepare Mission 08 evaluation readiness manifest without model training",
)
def get_evaluation_readiness(
    dataset_id: str,
    request: Request,
    version_id: str | None = Query(default=None),
) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    vm = _get_version_manager(request)
    try:
        return build_evaluation_readiness_manifest(
            temporal_store=t_store,
            version_manager=vm,
            dataset_id=dataset_id,
            version_id=version_id,
        )
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc


class SourceRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(min_length=3, max_length=64)
    dataset_name: str = Field(min_length=2, max_length=128)
    source_type: str = Field(min_length=3, max_length=64)
    source_url: str = Field(min_length=1, max_length=256)
    sign_language: str = Field(min_length=2, max_length=8)
    dataset_scope: str = Field(default="isolated", max_length=16)
    license_type: str = Field(min_length=2, max_length=128)
    licence_classification: str = Field(min_length=4, max_length=64)
    commercial_permission: bool
    model_weight_rights: str = Field(min_length=4, max_length=64)
    derivative_rights: str = Field(min_length=4, max_length=128)
    attribution_required: bool = False
    attribution_text: str | None = Field(default=None, max_length=512)
    consent_reference: str | None = Field(default=None, max_length=128)
    acquisition_date: str | None = Field(default=None, max_length=32)
    processing_pipeline_version: str = Field(default="mission07.v1", max_length=64)
    notes: str = Field(default="", max_length=512)


class ProvenanceEvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(min_length=3, max_length=64)
    signer_id: str | None = Field(default=None, max_length=64)
    purpose: str = Field(default="commercial_training", max_length=64)
    attribution_acknowledged: bool = False


class SourceWithdrawRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="rights_withdrawn", min_length=2, max_length=128)


class VideoIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    video_path: str = Field(min_length=4, max_length=512)
    dataset_id: str = Field(min_length=1, max_length=64)
    source_id: str = Field(min_length=3, max_length=64)
    signer_id: str = Field(min_length=1, max_length=64)
    session_id: str = Field(min_length=1, max_length=64)
    sign_id: str = Field(min_length=1, max_length=64)
    sign_language: str = Field(min_length=2, max_length=8)
    vocabulary_id: str = Field(default="signary_19_ref", max_length=64)
    auto_proposed_label: str | None = Field(default=None, max_length=64)
    machine_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    attribution_acknowledged: bool = False
    batch_size: int = Field(default=16, ge=1, le=64)
    target_fps: float | None = Field(default=None, gt=0.5, le=120.0)
    max_frames: int = Field(default=300, ge=8, le=1200)
    min_frames: int = Field(default=8, ge=4, le=120)
    prefer_gpu: bool = True
    delete_raw_video_after_extraction: bool = False
    resume: bool = True


@router.post(
    "/dataset/sources/register",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Register a dataset source with explicit commercial licence and provenance metadata",
)
def register_provenance_source(payload: SourceRegisterRequest, request: Request) -> dict[str, Any]:
    store = ProvenanceStore(request.app.state.settings.data_dir)
    try:
        reg = store.register_source(**payload.model_dump())
    except ValueError as exc:
        raise InvalidRequest(str(exc)) from exc
    return reg.to_dict()


@router.get(
    "/dataset/sources",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="List registered dataset sources and provenance status",
)
def list_provenance_sources(request: Request) -> dict[str, Any]:
    store = ProvenanceStore(request.app.state.settings.data_dir)
    items = [src.to_dict() for src in store.list_sources().values()]
    return {"sources": items, "count": len(items)}


@router.post(
    "/dataset/sources/{source_id}/withdraw",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Withdraw or revoke commercial rights for a registered source",
)
def withdraw_provenance_source(
    source_id: str,
    payload: SourceWithdrawRequest,
    request: Request,
) -> dict[str, Any]:
    store = ProvenanceStore(request.app.state.settings.data_dir)
    try:
        updated = store.withdraw_source(source_id, reason=payload.reason)
    except KeyError as exc:
        raise ApiError(404, "source_not_found", str(exc)) from exc
    return updated.to_dict()


@router.post(
    "/dataset/provenance/evaluate",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Evaluate all 6 commercial provenance admission gates fail-closed",
)
def evaluate_provenance_admission(payload: ProvenanceEvaluateRequest, request: Request) -> dict[str, Any]:
    store = ProvenanceStore(request.app.state.settings.data_dir)
    return store.evaluate_admission(
        payload.source_id,
        signer_id=payload.signer_id,
        purpose=payload.purpose,
        attribution_acknowledged=payload.attribution_acknowledged,
    )


@router.post(
    "/dataset/temporal/ingest-video",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Stream a cleared local video through holistic extraction into SYNE temporal storage",
)
def ingest_temporal_video(payload: VideoIngestRequest, request: Request) -> dict[str, Any]:
    t_store = _get_temporal_store(request)
    p_store = ProvenanceStore(request.app.state.settings.data_dir)
    pipeline = VideoIngestionPipeline(temporal_store=t_store, provenance_store=p_store)
    cfg = IngestionConfig(
        batch_size=payload.batch_size,
        target_fps=payload.target_fps,
        max_frames=payload.max_frames,
        min_frames=payload.min_frames,
        prefer_gpu=payload.prefer_gpu,
        delete_raw_video_after_extraction=payload.delete_raw_video_after_extraction,
        resume=payload.resume,
    )
    try:
        res = pipeline.ingest_video_file(
            video_path=Path(payload.video_path),
            dataset_id=payload.dataset_id,
            source_id=payload.source_id,
            signer_id=payload.signer_id,
            session_id=payload.session_id,
            sign_id=payload.sign_id,
            sign_language=payload.sign_language,
            vocabulary_id=payload.vocabulary_id,
            auto_proposed_label=payload.auto_proposed_label,
            machine_confidence=payload.machine_confidence,
            attribution_acknowledged=payload.attribution_acknowledged,
            config=cfg,
        )
    except VideoIngestionError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    except PermissionError as exc:
        raise Forbidden(code="provenance_denied", message=str(exc)) from exc
    return res.to_dict()


@router.get(
    "/dataset/temporal/{dataset_id}/training-readiness",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Assess all 11 Mission 07 commercial training readiness gates for ASL or ISL",
)
def get_temporal_training_readiness(
    dataset_id: str,
    request: Request,
    sign_language: str = Query(default="ASL"),
) -> dict[str, Any]:
    try:
        return assess_training_readiness(
            settings=request.app.state.settings,
            dataset_id=dataset_id,
            sign_language=sign_language,
        )
    except (DatasetError, ValueError) as exc:
        if isinstance(exc, DatasetError):
            raise ApiError(exc.status_code, exc.code, exc.message) from exc
        raise InvalidRequest(str(exc)) from exc


# Registered after static /dataset/participants and /dataset/sessions routes
# so FastAPI does not shadow those endpoints with {dataset_id}.
@router.get(
    "/dataset/{dataset_id}",
    tags=["dataset"],
    dependencies=[Depends(require_operator_access)],
    summary="Get dataset summary (operator-gated)",
)
def get_dataset(dataset_id: str, request: Request) -> dict[str, Any]:
    store = request.app.state.service.dataset_store
    try:
        summary = store.get_dataset_summary(dataset_id)
    except DatasetError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    _get_audit(request).record(
        event_type="dataset_accessed",
        outcome="summary_read",
        client_host=request.client.host if request.client else None,
        details={"dataset_id": dataset_id, "total_samples": summary.get("total_samples", 0)},
    )
    return summary

"""Fail-closed commercial data provenance, attribution ledger & withdrawal governance for SYNE."""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.dataset.acquisition import (
    COMMERCIAL_ELIGIBLE_CLASSIFICATIONS,
    LICENCE_CLASSIFICATIONS,
)

PROVENANCE_POLICY_VERSION = "syne.commercial_provenance.v1"

VALID_SOURCE_TYPES: tuple[str, ...] = (
    "first_party_consent",
    "licensed_partner",
    "public_commercial_conditional",
    "synthetic_ci_fixture",
)

VALID_SIGN_LANGUAGES: frozenset[str] = frozenset({"ASL", "ISL"})

VALID_MODEL_WEIGHT_RIGHTS: frozenset[str] = frozenset({
    "commercial_weights_allowed",
    "commercial_weights_allowed_with_attribution",
    "prohibited_commercial",
    "unclear",
})

# Keys strictly prohibited anywhere in persisted provenance metadata to protect signer privacy.
_FORBIDDEN_PII_KEYS: frozenset[str] = frozenset({
    "name",
    "full_name",
    "email",
    "phone",
    "phone_number",
    "address",
    "dob",
    "date_of_birth",
    "ssn",
    "aadhaar",
    "raw_video_path",
    "raw_video_url",
    "face_embedding",
})

_SOURCE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_.\-]{2,63}$")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sanitize_text_no_email(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip()
    if "@" in cleaned and re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", cleaned):
        raise ValueError("Provenance metadata must not contain personal email addresses.")
    return cleaned


def _reject_pii_dict(payload: dict[str, Any] | None) -> dict[str, Any]:
    if not payload:
        return {}
    out: dict[str, Any] = {}
    for k, v in payload.items():
        if str(k).lower() in _FORBIDDEN_PII_KEYS:
            raise ValueError(f"Forbidden PII field {k!r} cannot be stored in SYNE provenance ledger.")
        if isinstance(v, str):
            out[k] = _sanitize_text_no_email(v)
        else:
            out[k] = v
    return out


@dataclass(frozen=True, slots=True)
class SourceRegistration:
    """Authoritative legal and provenance profile for a registered dataset/cohort source."""

    source_id: str
    dataset_name: str
    source_type: str
    source_url: str
    sign_language: str
    dataset_scope: str  # "isolated" | "continuous" | "mixed"
    license_type: str
    licence_classification: str
    commercial_permission: bool
    model_weight_rights: str
    derivative_rights: str
    attribution_required: bool
    attribution_text: str | None
    consent_reference: str | None
    acquisition_date: str
    processing_pipeline_version: str
    withdrawn: bool = False
    restricted: bool = False
    restriction_reason: str | None = None
    registered_at_utc: str = ""
    updated_at_utc: str = ""
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ProvenanceRecord:
    """Immutable provenance record linking an extracted temporal sequence to its cleared source."""

    provenance_id: str
    source_id: str
    sample_id: str
    signer_id: str
    sign_language: str
    dataset_scope: str
    acquisition_date: str
    processing_pipeline_version: str
    feature_contract_id: str
    feature_contract_version: str
    attribution_acknowledged: bool
    attribution_text: str | None
    source_media_sha256: str | None
    created_at_utc: str
    status: str = "active"  # "active" | "withdrawn" | "restricted"
    status_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class CommercialProvenancePolicyEngine:
    """Enforces SYNE's fail-closed 6-gate commercial dataset & provenance admission policy."""

    @staticmethod
    def evaluate_source_admission(
        source: SourceRegistration | None,
        *,
        signer_id: str | None = None,
        purpose: str = "commercial_training",
        attribution_acknowledged: bool = False,
        participant_withdrawn: bool = False,
    ) -> dict[str, Any]:
        """Run all 6 mandatory commercial safety checks. Never interprets silence as permission."""
        failed_checks: list[str] = []
        reasons: list[str] = []

        # Gate 1: Registered source exists
        if source is None:
            return {
                "allowed": False,
                "policyVersion": PROVENANCE_POLICY_VERSION,
                "failedChecks": ["source_registered"],
                "reasons": ["unregistered_dataset_source"],
                "licenceClassification": "LICENCE_UNCLEAR",
                "message": "Dataset source is not registered in SYNE commercial provenance ledger.",
            }

        # Gate 2: Explicit commercial permission + cleared licence category + model weight rights
        if source.licence_classification not in COMMERCIAL_ELIGIBLE_CLASSIFICATIONS:
            failed_checks.append("licence_classification")
            reasons.append(f"classification_blocked:{source.licence_classification}")

        is_commercial = purpose in {
            "commercial_training",
            "product_training",
            "product_distribution",
            "landmark_extraction",
            "evaluation",
        }
        if is_commercial and not source.commercial_permission:
            failed_checks.append("commercial_permission")
            reasons.append("commercial_use_prohibited")

        if is_commercial and source.model_weight_rights not in {
            "commercial_weights_allowed",
            "commercial_weights_allowed_with_attribution",
        }:
            failed_checks.append("model_weight_rights")
            reasons.append(f"model_weight_rights_insufficient:{source.model_weight_rights}")

        # Gate 3: Provenance completeness
        missing_fields: list[str] = []
        if not source.dataset_name.strip():
            missing_fields.append("dataset_name")
        if source.sign_language not in VALID_SIGN_LANGUAGES:
            missing_fields.append("sign_language")
        if not source.acquisition_date.strip():
            missing_fields.append("acquisition_date")
        if not source.processing_pipeline_version.strip():
            missing_fields.append("processing_pipeline_version")
        if not (source.consent_reference or source.source_url):
            missing_fields.append("consent_reference_or_source_url")
        if signer_id is not None and not str(signer_id).strip():
            missing_fields.append("signer_id")
        if missing_fields:
            failed_checks.append("provenance_completeness")
            reasons.append(f"incomplete_provenance:{','.join(missing_fields)}")

        # Gate 4: Processing rights for source type
        if source.source_type not in VALID_SOURCE_TYPES:
            failed_checks.append("processing_rights")
            reasons.append(f"unsupported_source_type:{source.source_type}")

        # Gate 5: Attribution requirements satisfied
        if source.attribution_required:
            if not (source.attribution_text and source.attribution_text.strip()):
                failed_checks.append("attribution_text_present")
                reasons.append("missing_mandatory_attribution_text")
            elif not attribution_acknowledged:
                failed_checks.append("attribution_acknowledged")
                reasons.append("attribution_requirement_not_acknowledged")

        # Gate 6: Not withdrawn or restricted (source-level OR participant-level)
        if source.withdrawn or participant_withdrawn:
            failed_checks.append("not_withdrawn")
            reasons.append("source_or_participant_withdrawn")
        if source.restricted:
            failed_checks.append("not_restricted")
            reasons.append("source_restricted")

        allowed = len(failed_checks) == 0
        return {
            "allowed": allowed,
            "sourceId": source.source_id,
            "policyVersion": PROVENANCE_POLICY_VERSION,
            "licenceClassification": source.licence_classification,
            "failedChecks": failed_checks,
            "reasons": reasons,
            "requiresAttribution": source.attribution_required,
            "attributionText": source.attribution_text,
            "message": (
                f"Source {source.source_id} cleared under {source.licence_classification}."
                if allowed
                else f"Source {source.source_id} blocked by commercial provenance policy: {', '.join(reasons)}"
            ),
        }


class ProvenanceStore:
    """Append-only JSONL persistence for dataset sources, sample provenance & consent withdrawals."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root) / "provenance"
        self.root.mkdir(parents=True, exist_ok=True)
        self.sources_path = self.root / "sources.jsonl"
        self.records_path = self.root / "records.jsonl"
        self.withdrawals_path = self.root / "participant_withdrawals.jsonl"
        self.audit_path = self.root / "audit_log.jsonl"

    @staticmethod
    def _append_jsonl(path: Path, row: dict[str, Any]) -> None:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    @staticmethod
    def _read_jsonl(path: Path) -> list[dict[str, Any]]:
        if not path.is_file():
            return []
        rows: list[dict[str, Any]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
        return rows

    def _log_audit(self, event: str, payload: dict[str, Any]) -> None:
        safe = _reject_pii_dict(payload)
        self._append_jsonl(
            self.audit_path,
            {
                "event": event,
                "timestampUtc": _utc_now_iso(),
                "policyVersion": PROVENANCE_POLICY_VERSION,
                **safe,
            },
        )

    def register_source(
        self,
        *,
        source_id: str,
        dataset_name: str,
        source_type: str,
        source_url: str,
        sign_language: str,
        dataset_scope: str = "isolated",
        license_type: str,
        licence_classification: str,
        commercial_permission: bool,
        model_weight_rights: str,
        derivative_rights: str,
        attribution_required: bool = False,
        attribution_text: str | None = None,
        consent_reference: str | None = None,
        acquisition_date: str | None = None,
        processing_pipeline_version: str = "mission07.v1",
        notes: str = "",
    ) -> SourceRegistration:
        sid = source_id.strip().lower()
        if not _SOURCE_ID_RE.match(sid):
            raise ValueError(
                f"Invalid source_id {source_id!r}: must match ^[a-z0-9][a-z0-9_.\\-]{{2,63}}$"
            )
        lang = sign_language.strip().upper()
        if lang not in VALID_SIGN_LANGUAGES:
            raise ValueError(f"sign_language must be one of {sorted(VALID_SIGN_LANGUAGES)}, got {sign_language!r}")
        if licence_classification not in LICENCE_CLASSIFICATIONS:
            raise ValueError(
                f"licence_classification must be one of {LICENCE_CLASSIFICATIONS}, got {licence_classification!r}"
            )
        if source_type not in VALID_SOURCE_TYPES:
            raise ValueError(f"source_type must be one of {VALID_SOURCE_TYPES}, got {source_type!r}")
        if dataset_scope not in {"isolated", "continuous", "mixed"}:
            raise ValueError(f"dataset_scope must be 'isolated', 'continuous', or 'mixed', got {dataset_scope!r}")

        now = _utc_now_iso()
        acq_date = (acquisition_date or now[:10]).strip()
        reg = SourceRegistration(
            source_id=sid,
            dataset_name=_sanitize_text_no_email(dataset_name) or "",
            source_type=source_type,
            source_url=source_url.strip(),
            sign_language=lang,
            dataset_scope=dataset_scope,
            license_type=license_type.strip(),
            licence_classification=licence_classification,
            commercial_permission=bool(commercial_permission),
            model_weight_rights=model_weight_rights.strip(),
            derivative_rights=derivative_rights.strip(),
            attribution_required=bool(attribution_required),
            attribution_text=_sanitize_text_no_email(attribution_text),
            consent_reference=_sanitize_text_no_email(consent_reference),
            acquisition_date=acq_date,
            processing_pipeline_version=processing_pipeline_version.strip(),
            withdrawn=False,
            restricted=False,
            restriction_reason=None,
            registered_at_utc=now,
            updated_at_utc=now,
            notes=_sanitize_text_no_email(notes) or "",
        )
        self._append_jsonl(self.sources_path, reg.to_dict())
        self._log_audit(
            "source_registered",
            {
                "sourceId": sid,
                "signLanguage": lang,
                "licenceClassification": licence_classification,
                "commercialPermission": bool(commercial_permission),
            },
        )
        return reg

    def list_sources(self) -> dict[str, SourceRegistration]:
        latest: dict[str, SourceRegistration] = {}
        for row in self._read_jsonl(self.sources_path):
            latest[row["source_id"]] = SourceRegistration(**row)
        return latest

    def get_source(self, source_id: str) -> SourceRegistration | None:
        return self.list_sources().get(source_id.strip().lower())

    def withdraw_source(self, source_id: str, *, reason: str = "rights_withdrawn") -> SourceRegistration:
        src = self.get_source(source_id)
        if src is None:
            raise KeyError(f"Unknown source_id: {source_id!r}")
        updated = SourceRegistration(
            **{
                **src.to_dict(),
                "withdrawn": True,
                "restriction_reason": _sanitize_text_no_email(reason),
                "updated_at_utc": _utc_now_iso(),
            }
        )
        self._append_jsonl(self.sources_path, updated.to_dict())
        self._log_audit("source_withdrawn", {"sourceId": src.source_id, "reason": reason})
        return updated

    def restrict_source(self, source_id: str, *, reason: str = "compliance_review") -> SourceRegistration:
        src = self.get_source(source_id)
        if src is None:
            raise KeyError(f"Unknown source_id: {source_id!r}")
        updated = SourceRegistration(
            **{
                **src.to_dict(),
                "restricted": True,
                "restriction_reason": _sanitize_text_no_email(reason),
                "updated_at_utc": _utc_now_iso(),
            }
        )
        self._append_jsonl(self.sources_path, updated.to_dict())
        self._log_audit("source_restricted", {"sourceId": src.source_id, "reason": reason})
        return updated

    def withdraw_participant(self, signer_id: str, *, reason: str = "participant_withdrawal") -> dict[str, Any]:
        sid = signer_id.strip()
        if not sid:
            raise ValueError("signer_id is required")
        event = {
            "signer_id": sid,
            "reason": _sanitize_text_no_email(reason) or "participant_withdrawal",
            "withdrawn_at_utc": _utc_now_iso(),
        }
        self._append_jsonl(self.withdrawals_path, event)
        self._log_audit("participant_withdrawn", {"signerId": sid, "reason": event["reason"]})
        return event

    def withdrawn_signer_ids(self) -> set[str]:
        return {str(row["signer_id"]) for row in self._read_jsonl(self.withdrawals_path)}

    def evaluate_admission(
        self,
        source_id: str,
        *,
        signer_id: str | None = None,
        purpose: str = "commercial_training",
        attribution_acknowledged: bool = False,
    ) -> dict[str, Any]:
        src = self.get_source(source_id)
        withdrawn_signers = self.withdrawn_signer_ids()
        participant_withdrawn = bool(signer_id and signer_id.strip() in withdrawn_signers)
        decision = CommercialProvenancePolicyEngine.evaluate_source_admission(
            src,
            signer_id=signer_id,
            purpose=purpose,
            attribution_acknowledged=attribution_acknowledged,
            participant_withdrawn=participant_withdrawn,
        )
        self._log_audit(
            "admission_evaluated",
            {
                "sourceId": source_id,
                "allowed": decision["allowed"],
                "reasons": ",".join(decision["reasons"]),
            },
        )
        return decision

    def record_sample_provenance(
        self,
        *,
        source_id: str,
        sample_id: str,
        signer_id: str,
        sign_language: str,
        feature_contract_id: str,
        feature_contract_version: str,
        attribution_acknowledged: bool = False,
        source_media_sha256: str | None = None,
        purpose: str = "commercial_training",
    ) -> ProvenanceRecord:
        decision = self.evaluate_admission(
            source_id,
            signer_id=signer_id,
            purpose=purpose,
            attribution_acknowledged=attribution_acknowledged,
        )
        if not decision["allowed"]:
            raise PermissionError(decision["message"])

        src = self.get_source(source_id)
        assert src is not None
        lang = sign_language.strip().upper()
        if lang != src.sign_language:
            raise ValueError(
                f"Language separation violation: sample sign_language={lang!r} does not match registered source={src.sign_language!r}."
            )

        rec = ProvenanceRecord(
            provenance_id=f"prov_{uuid.uuid4().hex[:12]}",
            source_id=src.source_id,
            sample_id=sample_id.strip(),
            signer_id=signer_id.strip(),
            sign_language=lang,
            dataset_scope=src.dataset_scope,
            acquisition_date=src.acquisition_date,
            processing_pipeline_version=src.processing_pipeline_version,
            feature_contract_id=feature_contract_id,
            feature_contract_version=feature_contract_version,
            attribution_acknowledged=bool(attribution_acknowledged),
            attribution_text=src.attribution_text if src.attribution_required else None,
            source_media_sha256=source_media_sha256,
            created_at_utc=_utc_now_iso(),
            status="active",
        )
        self._append_jsonl(self.records_path, rec.to_dict())
        return rec

    def list_records(self) -> list[ProvenanceRecord]:
        sources = self.list_sources()
        withdrawn_signers = self.withdrawn_signer_ids()
        out: list[ProvenanceRecord] = []
        for row in self._read_jsonl(self.records_path):
            rec = ProvenanceRecord(**row)
            src = sources.get(rec.source_id)
            effective_status = rec.status
            reason = rec.status_reason
            if rec.signer_id in withdrawn_signers:
                effective_status = "withdrawn"
                reason = "participant_withdrawn"
            elif src is None or src.withdrawn:
                effective_status = "withdrawn"
                reason = "source_withdrawn"
            elif src.restricted:
                effective_status = "restricted"
                reason = src.restriction_reason or "source_restricted"
            if effective_status != rec.status:
                rec = ProvenanceRecord(**{**rec.to_dict(), "status": effective_status, "status_reason": reason})
            out.append(rec)
        return out

    def verify_training_provenance(self, sample_ids: list[str] | set[str]) -> dict[str, Any]:
        """Fail-closed training gate: verifies every sample has active cleared commercial provenance."""
        records_by_sample = {rec.sample_id: rec for rec in self.list_records()}
        sources = self.list_sources()
        blocked: list[dict[str, str]] = []
        cleared: list[str] = []
        attributions: list[str] = []

        for sid in sorted(set(sample_ids)):
            rec = records_by_sample.get(sid)
            if rec is None:
                blocked.append({"sampleId": sid, "reason": "missing_provenance_record"})
                continue
            if rec.status != "active":
                blocked.append({"sampleId": sid, "reason": rec.status_reason or rec.status})
                continue
            src = sources.get(rec.source_id)
            decision = CommercialProvenancePolicyEngine.evaluate_source_admission(
                src,
                signer_id=rec.signer_id,
                purpose="commercial_training",
                attribution_acknowledged=rec.attribution_acknowledged,
            )
            if not decision["allowed"]:
                blocked.append({"sampleId": sid, "reason": ",".join(decision["reasons"])})
                continue
            cleared.append(sid)
            if rec.attribution_text and rec.attribution_text not in attributions:
                attributions.append(rec.attribution_text)

        return {
            "allCleared": len(blocked) == 0 and len(cleared) > 0,
            "totalChecked": len(set(sample_ids)),
            "clearedCount": len(cleared),
            "blockedCount": len(blocked),
            "blockedSamples": blocked,
            "requiredAttributions": attributions,
            "checkedAtUnix": round(time.time(), 3),
        }

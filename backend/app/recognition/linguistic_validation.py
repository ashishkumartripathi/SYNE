"""Independent ASL & ISL linguistic validation rubric and fail-closed review ledger."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..dataset.consent import ConsentError, validate_no_pii_metadata, validate_pseudonymous_id

LINGUISTIC_AXES = (
    "signMeaningAccuracy",
    "languageSpecificGrammar",
    "sentenceStructure",
    "spatialRelationships",
    "nonManualLinguisticSignals",
    "contextDependentInterpretation",
)

QUALIFIED_REVIEWER_TIERS = frozenset(
    {
        "deaf_native_signer",
        "certified_interpreter",
        "sign_linguist",
    }
)
SUPPORTED_LANGUAGES = frozenset({"ASL", "ISL"})


class LinguisticValidationError(ValueError):
    """Raised when linguistic review inputs violate qualification or language separation rules."""

    def __init__(self, code: str, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class AxisAssessment:
    """Expert rubric rating across one linguistic dimension."""

    score: int  # 1 (unacceptable) .. 5 (fluent & linguistically accurate)
    passed: bool
    note: str = ""


@dataclass(frozen=True, slots=True)
class LinguisticReviewRecord:
    """Single independent linguistic review specimen (kept strictly separated per ASL or ISL)."""

    review_id: str
    sign_language: str
    reviewer_id: str
    qualification_tier: str
    specimen_id: str
    raw_gloss_tokens: tuple[str, ...]
    translated_sentence: str
    axes: dict[str, AxisAssessment]
    overall_passed: bool
    reviewed_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "reviewId": self.review_id,
            "signLanguage": self.sign_language,
            "reviewerId": self.reviewer_id,
            "qualificationTier": self.qualification_tier,
            "specimenId": self.specimen_id,
            "rawGlossTokens": list(self.raw_gloss_tokens),
            "translatedSentence": self.translated_sentence,
            "axes": {k: asdict(v) for k, v in self.axes.items()},
            "overallPassed": self.overall_passed,
            "reviewedAt": self.reviewed_at,
        }


class LinguisticValidationLedger:
    """Stores independent ASL & ISL linguistic validation reviews and gates release readiness."""

    def __init__(self, data_dir: Path) -> None:
        self.root = (Path(data_dir) / "linguistic_validation").resolve()

    def _ledger_path(self, sign_language: str) -> Path:
        lang = (sign_language or "").strip().upper()
        if lang not in SUPPORTED_LANGUAGES:
            raise LinguisticValidationError(
                "invalid_sign_language",
                f"Linguistic validation supports strictly separated 'ASL' or 'ISL' (got {sign_language!r}).",
                status_code=422,
            )
        return (self.root / f"{lang.lower()}_reviews.jsonl").resolve()

    def submit_review(
        self,
        *,
        review_id: str,
        sign_language: str,
        reviewer_id: str,
        qualification_tier: str,
        specimen_id: str,
        raw_gloss_tokens: list[str] | tuple[str, ...],
        translated_sentence: str,
        axis_scores: dict[str, dict[str, Any]],
        reviewer_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Record a non-PII qualified reviewer evaluation for one ASL or ISL specimen."""
        lang = (sign_language or "").strip().upper()
        path = self._ledger_path(lang)
        try:
            safe_reviewer = validate_pseudonymous_id(reviewer_id, "reviewer_id")
            safe_specimen = validate_pseudonymous_id(specimen_id, "specimen_id")
            safe_review = validate_pseudonymous_id(review_id, "review_id")
            validate_no_pii_metadata(reviewer_metadata)
        except ConsentError as exc:
            raise LinguisticValidationError(exc.code, exc.message, status_code=exc.status_code) from exc

        tier = (qualification_tier or "").strip().lower()
        if tier not in QUALIFIED_REVIEWER_TIERS:
            raise LinguisticValidationError(
                "unqualified_linguistic_reviewer",
                (
                    f"Reviewer tier {qualification_tier!r} cannot certify sign-language meaning/grammar. "
                    f"Allowed qualified tiers: {sorted(QUALIFIED_REVIEWER_TIERS)}."
                ),
                status_code=403,
            )

        parsed_axes: dict[str, AxisAssessment] = {}
        for axis in LINGUISTIC_AXES:
            entry = axis_scores.get(axis)
            if not isinstance(entry, dict) or "score" not in entry or "passed" not in entry:
                raise LinguisticValidationError(
                    "incomplete_linguistic_rubric",
                    f"Missing required linguistic axis {axis!r} (expected score 1..5 and boolean passed).",
                    status_code=422,
                )
            score = int(entry["score"])
            if score < 1 or score > 5:
                raise LinguisticValidationError(
                    "invalid_linguistic_score",
                    f"Axis {axis!r} score must be integer in [1, 5], got {score}.",
                    status_code=422,
                )
            passed = bool(entry["passed"]) and score >= 4
            parsed_axes[axis] = AxisAssessment(
                score=score,
                passed=passed,
                note=str(entry.get("note", ""))[:200],
            )

        overall_passed = all(a.passed for a in parsed_axes.values())
        record = LinguisticReviewRecord(
            review_id=safe_review,
            sign_language=lang,
            reviewer_id=safe_reviewer,
            qualification_tier=tier,
            specimen_id=safe_specimen,
            raw_gloss_tokens=tuple(str(t)[:64] for t in raw_gloss_tokens),
            translated_sentence=str(translated_sentence)[:256],
            axes=parsed_axes,
            overall_passed=overall_passed,
        ).to_dict()

        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
        return record

    def load_reviews(self, sign_language: str) -> list[dict[str, Any]]:
        path = self._ledger_path(sign_language)
        if not path.exists():
            return []
        rows: list[dict[str, Any]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s:
                rows.append(json.loads(s))
        return rows

    def summarize_language_validation(
        self,
        sign_language: str,
        *,
        min_qualified_reviewers: int = 2,
        min_specimens: int = 10,
    ) -> dict[str, Any]:
        """Summarize ASL or ISL linguistic certification status, failing closed when absent."""
        lang = (sign_language or "").strip().upper()
        reviews = self.load_reviews(lang)
        reviewers = {r["reviewerId"] for r in reviews}
        specimens = {r["specimenId"] for r in reviews}
        passed_count = sum(1 for r in reviews if r.get("overallPassed"))

        by_specimen: dict[str, list[dict[str, Any]]] = {}
        for r in reviews:
            by_specimen.setdefault(r["specimenId"], []).append(r)

        disputed_specimens = [
            sid
            for sid, items in by_specimen.items()
            if len({bool(it.get("overallPassed")) for it in items}) > 1
        ]

        blockers: list[str] = []
        if not reviews:
            blockers.append("no_qualified_human_linguistic_review_conducted")
        if len(reviewers) < min_qualified_reviewers:
            blockers.append(f"insufficient_qualified_reviewers ({len(reviewers)} < {min_qualified_reviewers})")
        if len(specimens) < min_specimens:
            blockers.append(f"insufficient_reviewed_specimens ({len(specimens)} < {min_specimens})")
        if disputed_specimens:
            blockers.append(f"unresolved_linguistic_disagreements ({len(disputed_specimens)})")
        if reviews and (passed_count / len(reviews)) < 0.85:
            blockers.append("linguistic_pass_rate_below_threshold")

        validated = len(blockers) == 0
        return {
            "signLanguage": lang,
            "linguisticValidated": validated,
            "status": "validated" if validated else "experimental_unvalidated",
            "reviewCount": len(reviews),
            "qualifiedReviewerCount": len(reviewers),
            "specimenCount": len(specimens),
            "passRate": round(passed_count / len(reviews), 4) if reviews else 0.0,
            "disputedSpecimens": sorted(disputed_specimens),
            "axesEvaluated": list(LINGUISTIC_AXES),
            "blockers": blockers,
        }

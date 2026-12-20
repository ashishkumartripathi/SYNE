# ADR-004: Strict Separation of Personal Models & Reviewed Published Models

- **Status:** `Proposed` *(Draft recommendation — awaiting owner approval)*

## 1. Context
Currently, [`backend/app/model_registry.py`](../../../backend/app/model_registry.py) and [`backend/app/dataset_routes.py`](../../../backend/app/dataset_routes.py) manage one global `registry.json` (`activeByEngine`) and a flat `SIGNARY_DATA_DIR` store behind a single operator token, with zero user accounts or publication review workflow.

## 2. Problem
Users creating personalized custom gestures need immediate private training over their own sessions (`< 6` signers), whereas public catalog models shared across the community require independent multi-signer validation (`>= 6` signers), licensing verification, and human moderator approval. Mixing these weakens trust and creates cross-user leakage risks.

## 3. Options Considered
1. **Unified single registry with `is_public: bool` toggle controlled by creator:** Dangerous — allows unvalidated 1-person overfitted models or poisoned datasets directly into public catalogs.
2. **Two separate platforms:** Unnecessary code duplication.
3. **Strict Dual-Tier Ownership & Promotion State Machine:** Separate `PersonalCollection / PersonalModel` (`owner_user_id` scoped, `scope = "personal_signer_only"`, never listed publicly) from `ModelSubmission / PublishedCatalog` (`draft -> submitted_for_review -> under_review -> approved_published | rejected | revoked`), enforcing `reviewer_id != owner_id` and mandatory re-evaluation on isolated workers.

## 4. Recommended Decision
Adopt **Option 3 (Strict Dual-Tier Ownership & Promotion Governance)**.

## 5. Consequences
- Positive: Empowers individuals cleanly while guaranteeing every public catalog model holds verified independent evaluation cards and license provenance.
- Negative: Requires persistent user identity, RBAC roles (`user`, `reviewer`, `admin`), and moderation UI (`M4` & `M5`).

## 6. Security Implications
- Closes IDOR access vectors cleanly (`owner_user_id` DB predicates); blocks self-publication (`RBAC` + `reviewer != owner`); blocks forged client metrics (worker recalculates test metrics from sealed splits).

## 7. Dependencies
- Relational metadata store (`M0`/`M4`), isolated `TrainingWorker` (`M4`), `ADR-005` signing (`M5`).

## 8. Verification Criteria
- Automated cross-tenant IDOR deny suite (`403/404`), self-approval rejection (`403`), and clean public catalog exclusion of personal models (`Gates G6 & G7`).

# ADR-006: Multi-Tenant Dataset Consent, Ownership & Retention Governance

- **Status:** `Proposed` *(Draft recommendation — awaiting owner approval)*

## 1. Context
[`backend/app/dataset/consent.py`](../../../backend/app/dataset/consent.py) and [`temporal_store.py`](../../../backend/app/dataset/temporal_store.py) enforce strong single-node safeguards: separating `product_use` from training consent, blocking PII fields/emails, cascading consent withdrawal to sample deletion, and version invalidation (`DatasetVersionManager`), all stored unencrypted under local `SIGNARY_DATA_DIR`.

## 2. Problem
Moving to user accounts, personal gesture collections, optional research sharing, offline capture, and hosted syncing requires preserving those consent/privacy guarantees cleanly per user owner without leaking raw PII or retaining stale offline copies after consent withdrawal.

## 3. Options Considered
1. **Store custom user captures globally without distinct consent binding:** Violates Signary's existing consent boundary (`ConsentError`).
2. **Require full raw webcam video uploads by default:** Increases bandwidth, storage, biometric privacy risk, and host compliance exposure.
3. **Landmark-First Tenant-Isolated Governance Extending `ConsentLedger`:** Add `owner_user_id` + `consent_scope` (`private_personal_training` vs. `research_shared`), store normalized landmarks + non-PII environmental metadata by default (keeping raw camera pixels strictly ephemeral unless opted into consented evaluation), encrypt stored client vaults cleanly, and enforce server-authoritative consent withdrawal cascades across offline sync cursors.

## 4. Recommended Decision
Adopt **Option 3 (Landmark-First Tenant-Isolated Consent & Retention Governance)** inheriting directly from `ConsentLedger` and `SecurityAuditLog`.

## 5. Consequences
- Positive: Protects participant anonymity cleanly across hosted/offline modes; enforces user ownership (`owner_user_id`) alongside existing PII blocking & withdrawal cascades.
- Negative: Raw image fallback diagnostics require explicit opt-in consent & tighter retention auto-purge (`dataset_retention_days`).

## 6. Security Implications
- Fixes POSIX-only `chmod(0o600)` gaps on Windows/Android via OS Keystore/DPAPI-wrapped local encryption; enforces IDOR isolation on every `/dataset/*` and `/studio/*` route.

## 7. Dependencies
- User auth & DB (`M4`), `ADR-010` (Sync withdrawal tombstones), `SecurityAuditLog`.

## 8. Verification Criteria
- Preserves all existing Mission 06/07/10 consent-withdrawal & PII tests plus new multi-tenant cross-user deny & offline tombstone deletion suites (`Gate G6` & `G8`).

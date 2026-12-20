# ADR-010: Offline Synchronisation & Authority-First Conflict Resolution

- **Status:** `Proposed` *(Draft recommendation — awaiting owner approval)*

## 1. Context
Signary currently lacks client offline persistence beyond `localStorage` (`signary.presenter.v1`) and performs zero multi-device state syncing. Moving to Windows, Android, and Web clients with personal custom gesture capture, language-pack preferences, and downloadable community models creates multi-device reconnect states.

## 2. Problem
When users capture personal gesture samples offline on Device A, update profile settings or withdraw research consent on Device B, or have a downloaded public model revoked due to quality/security defects while offline, naive last-write-wins sync would lose consent withdrawals or leave unsafe revoked models active.

## 3. Options Considered
1. **Complex peer-to-peer CRDT graph across raw media blobs:** Over-engineered for Signary's modest metadata + append-only landmark sample workload.
2. **Naive client timestamp overwrite (`latest wins everything`):** Dangerous if an older timestamped consent grant or offline capture overwrites a newer consent withdrawal or model revocation.
3. **Hybrid Authority-Aware Delta Sync (`Outbox + Server Cursor Pull`):** Clients record idempotent mutating operations with client UUIDs (`client_op_id`), base version tokens, and timestamps into an encrypted `OfflineOutbox`:
   - **Append-Only Landmark Samples:** Merged cleanly by unique `sample_id` deduplicated on sequence hash.
   - **Safety & Governance Overrides *(Server Monotonically Authoritative)*:** Server **Consent Withdrawals** (`consent_withdrawn` tombstones) and **Model/Pack Revocations** always win — rejecting/purging conflicting offline samples and automatically disabling/quarantining revoked client models on reconnect.
   - **Mutable User Preferences / Collection Labels:** Version-checked LWW with user-visible conflict notices if both devices diverged cleanly.

## 4. Recommended Decision
Adopt **Option 3 (Idempotent Delta Outbox + Monotonic Authority Overrides)** executed lazily on online reconnect and explicit sync actions.

## 5. Consequences
- Positive: Predictable recovery from offline sessions, safe handling of duplicate network retries (`client_op_id`), and ethical guarantee that consent revocations & model bans enforce reliably across devices.
- Negative: Requires server `sync_operations` / `sync_cursors` tables (`M6`) and client encrypted storage migration (`M8`).

## 6. Security Implications
- Server validates `owner_user_id` strictly against JWT identity on every pushed outbox batch (rejects forged `owner_user_id` inside offline payloads cleanly) and refuses expired tokens until user re-authenticates.

## 7. Dependencies
- User auth & DB (`M4`), `ADR-005` (Revocation lists), `ADR-006` (Consent tombstones), `M6`.

## 8. Verification Criteria
- Integration suite tests offline queue replay under dropped connections (idempotent retries), conflicting device edits, and server consent-withdrawal/revocation tombstone enforcement (`Gate G8`).

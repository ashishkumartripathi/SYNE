# SIGNARY — MISSION 02.1 HUMAN VALIDATION PROTOCOL (`G01`–`G04`)

**Status:** `READY / PENDING HUMAN PARTICIPANT EXECUTION`  
**Scope Lock:** Custom prototype gestures `G01` (`Clapping`), `G02` (`Good Luck`), `G03` (`Good`), `G04` (`Triangle`) under dataset `mvp_four_gestures` (`signary_mvp_4` / `CUSTOM`). Not a validated regional sign language (e.g., ISL or ASL).

---

## 1. Pilot Cohort & Partition Isolation

- **Minimum Pilot Size:** `>= 5` consenting adult participants (`mvp_p01` .. `mvp_p05+`), pseudonymous IDs only (zero names, emails, or faces saved in dataset records).
- **Mandatory Partition Isolation:**
  - Each participant is permanently assigned to **one** split role (`train`, `val`, or `test`) for `mvp_four_gestures` (e.g., `mvp_p01`–`mvp_p02` training/calibration, `mvp_p03` validation, `mvp_p04`–`mvp_p05` held-out test).
  - Enforced server-side by `HumanTemporalDatasetStore` (`409 participant_split_conflict`) and verified by `split_participant_dataset` (`0` shared participants, `0` shared `sequence_sha256` hashes).

---

## 2. Explicit Consent & Media Separation Rules

1. **Camera Permission ≠ Dataset Consent:** Opening the webcam for live Recognition Studio use (`product_use`) never grants data collection permission.
2. **Pre-Session Enrollment & Versioned Consent:** Before any recording begins, the operator records explicit participant enrollment (`/api/v1/dataset/participants`) and purpose-specific versioned consent (`purpose="temporal_training"`, `consent_version="1.0"`, `/api/v1/dataset/consent/grant`).
3. **Landmark-Only Server Storage:** Only 21-point 3D hand landmarks, handedness labels, confidence scores, and monotonic frame timestamps are persisted to `backend/data/temporal/sequences/mvp_four_gestures/*.json`.
4. **Raw Video Separation:** Live video frames remain strictly in local browser/RAM memory during inference. If an operator ever records local raw reference video externally for offline debugging, raw media must remain strictly separate from landmark-only dataset directories and under explicit separate consent.
5. **Withdrawal & Erasure:** Participants may click **Withdraw & delete** (`POST /api/v1/dataset/consent/withdraw`) at any time to block new uploads and permanently unlink stored sequences and session records.

---

## 3. Per-Attempt Structured Trial Record

For every independent live attempt, record all of the following fields without fabricating missing values:

| Field | Format / Allowed Values | Source |
|---|---|---|
| `participant_id` | Pseudonymous slug (`[a-zA-Z0-9_-]`), e.g. `mvp_p01` | Operator / Studio Capture Panel |
| `split_role` | `train` \| `val` \| `test` | Locked per participant |
| `session_id` | Unique session identifier (`mvp_sess_<n>`) | Capture session |
| `gesture_id` | `G01` \| `G02` \| `G03` \| `G04` (plus explicit `NEGATIVE_*` control trials) | Trial script |
| `attempt_index` | Integer `1..N` independent attempts per condition | Trial log |
| `camera_conditions` | Lighting (`bright_front`, `indoor_diffuse`, `low_light`), distance (`near`, `arm_length`, `far`), device label, measured FPS, capture resolution | Live Diagnostics Panel + capture tags |
| `preferred_hand` | `unknown` \| `right` \| `left` \| `ambidextrous` | Voluntary only (`unknown` if declined) |
| `outcome` | `TP` (true positive) \| `FP` (false positive) \| `FN` (false negative / missed) \| `REJECTED_AMBIGUOUS` (explicit rejection status) | Live Diagnostics Panel |
| `predicted_id` | Predicted ID (`G01`–`G04`) or `null` | Backend prediction response |
| `rejection_reason` | Raw backend reason code (e.g., `single_hand_only`, `clapping_requires_open_palms`) or `null` | Backend response |
| `latency_ms` | Client round-trip + server `timing.total` (`ms`) | Live Diagnostics Panel |
| `confirmation_action` | `confirmed_spoken` \| `rejected_by_user` \| `retry` \| `none` | ConfirmationCard |

---

## 4. Standardized Trial Matrix per Participant

Each participant completes **3 independent attempts per condition** across varied distances & angles:

1. **`G01` Clapping:** normal cadence, slow cadence, fast cadence; plus negative controls (hands static together, closed fists, single approach without separation).
2. **`G02` Good Luck:** crossed index fingers (L-over-R and R-over-L); plus negative controls (parallel uncrossed index fingers, open overlapping hands).
3. **`G03` Good:** dual thumbs-up (`near`, `arm_length`, `far`); plus negative controls (1 thumb up only, dual closed fists, sideways/downward thumbs).
4. **`G04` Triangle:** formed apex + thumb base (`near`, `arm_length`, `far`); plus negative controls (incomplete open apex, vertical open palms, inverted hands).

---

## 5. Current Execution Status Log

- **Automated & hardware pre-checks:** Completed (see `MISSION_02_1_LIVE_VALIDATION_REPORT.md` and `mvp4_evaluation_summary.json`).
- **Human participant cohort (`mvp_p01`–`mvp_p05`):** **`PENDING`** — zero human signing sessions have been conducted or recorded during autonomous software validation. No synthetic metrics are reported as human accuracy.

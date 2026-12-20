# Signary — Custom Gesture Platform, Ownership & Publication Governance (Mission 00 · Phase E)

**Objective:** Evolve Signary's existing research dataset infrastructure (`/dataset`) into a safe **Custom Gesture Studio** separating **Personal Private Models** from **Reviewed Public Catalog Publication** — zero shared multi-tenant privilege leakage and zero unsafe `pickle` code execution.

---

## 1. Readiness Audit of Existing Dataset & Training Code (`backend/app/dataset*`, `backend/training/`)

| Capability Checklist Item | Current Status | Exact Codebase Findings | Required Evolution |
|---|---|---|---|
| **User-owned gesture collections** | `NOT IMPLEMENTED` | `DatasetStore` (`store.py`) and `HumanTemporalDatasetStore` (`temporal_store.py`) store datasets globally inside flat `SIGNARY_DATA_DIR` (`datasets/<id>`, `temporal/samples/<id>.jsonl`) with no `owner_user_id`. | Introduce `User`, `UserCollection`, and tenant-scoped authorization predicates on every read/write/train route. |
| **Gesture labels & definitions** | `PARTIALLY IMPLEMENTED` | Static labels accept arbitrary safe slugs (`label`); temporal samples validate `sign_id` via `quality.validate_vocabulary_reference()` (`signary_19_ref`). Custom semantic descriptions, 3D hand rig overrides, and examples are not persisted per collection. | Custom Gesture Studio schema: `(collection_id, sign_id, display_label, hand_mode: 1h|2h, modality: static|temporal, instructions, landmark_glyph_preview)`. |
| **Consent records** | `VERIFIED CURRENT IMPLEMENTATION` | [`ConsentLedger`](../../../backend/app/dataset/consent.py) tracks pseudonymous `participant_id`, purpose separation (`product_use` blocked with `HTTP 403`), PII key/email regex checks, versions, grants, and cascading withdrawals (`withdraw_consent`). | Preserve verbatim as core invariant; bind consent records to creator account vs external participants cleanly. |
| **Dataset capture** | `VERIFIED CURRENT IMPLEMENTATION` | `POST /api/v1/dataset/samples` & `POST /dataset/temporal/samples` + `/dataset/temporal/detect-frame` (`dataset_routes.py`), disabled by default unless `SIGNARY_ENABLE_DATA_CAPTURE=true`. | Keep disabled by default on shared deployments unless user authenticates into scoped Personal Studio; capture **normalized landmarks + quality metadata cleanly without raw video retention** by default. |
| **Sample metadata & validation** | `VERIFIED CURRENT IMPLEMENTATION` | `quality.py` validates landmark shapes, finite values, bounds, frame step monotony, hand presence, lighting/background tags. | Enforce per-user quotas (max frames/sequences, max classes, payload rate limits). |
| **Duplicate detection** | `VERIFIED CURRENT IMPLEMENTATION` | SHA-256 raw pixel / sequence digest + canonical geometric hash dedup (`allow_duplicates`, `allow_duplicate_sequence` overrides). | Enforce across personal collections; verify zero leakage across users during similarity/dedup checks. |
| **Signer-independent splitting** | `VERIFIED CURRENT IMPLEMENTATION` | [`splitting.py`](../../../backend/app/dataset/splitting.py) (`split_participant_dataset`) + `split_dataset.py`: strictly partitions by `participant_id`/`subject_id`, forbids leaking sample splits, errors with `422 insufficient_participants`. | Retain strictly for **Published** public models (`>= 6` distinct signers); allow single-user calibration split (`train/val` by **session**, marked `personal_unvalidated_scope`) strictly for **Personal Models**. |
| **Training jobs** | `PARTIALLY IMPLEMENTED` | `train_landmark_model()` & `train_temporal_model()` run **synchronously inside FastAPI HTTP handlers** (`dataset_routes.py#L1269`) with no queue, resource caps, or multi-tenant concurrency limits. | Extract into **async isolated job queue (`TrainingWorker`)** running one training job per bounded subprocess/container with memory/CPU limits. |
| **Evaluation reports** | `VERIFIED CURRENT IMPLEMENTATION` | Detailed JSON metrics (`macro_f1`, per-class P/R/F1, Wilson CIs, ECE/Brier calibration, stationary OOD probes, confusion matrix) in `train_landmark.py` / `train_temporal.py`. | Persist structured JSON report per `TrainingJob` & `ModelVersion` in DB (`EvaluationReport`). |
| **Model artefacts & manifests** | `PARTIALLY IMPLEMENTED` | Stored under `backend/models/` as **Python `.pkl`** (`pickle.dump`) tracked by a **single monolithic `registry.json`** (`model_registry.py`) with SHA-256 digest of `.pkl`. | Migrate strictly to **non-executable `.onnx` + normalized feature config (`manifest.json`) + Ed25519 signature**. Remove `.pkl` serialization from distributable path! |
| **Model versioning** | `PARTIALLY IMPLEMENTED` | Timestamp IDs (`signary-landmark-ml-<ds>-YYYYMMDD-HHMMSS`) append to `registry.json` (`history` array). Collision bug observed if 2 models train inside the same UTC second (`REGISTRY_ERROR: already exists`). | Use UUIDv7 + monotonic `(owner_id, model_slug, semver/revision)` database constraints. |
| **Private ownership vs submission/review/publication/revocation** | `NOT IMPLEMENTED` | Binary global active model (`activeByEngine`). Zero user ownership ACLs, zero `submitted`/`approved`/`rejected`/`revoked` workflow, zero reviewer RBAC separation. | Implement full separation & state machines below. |

---

## 2. Two Strictly Separated Workflows (`PROPOSED DESIGN`)

### Workflow A — Personal Models *(Private Workspace Only)*
1. **Creation & Access:** Any authenticated registered user creates a personal gesture collection (`visibility = "private"`, `owner_user_id = current_user.id`). Access controls verify `resource.owner_user_id == current_user.id` on every endpoint — invisible to all other users and public catalogs.
2. **Capture & Session Splitting:** User records consented samples across sessions (e.g., own camera lighting/hand variations). Since personal models serve a single signer or household, training permits **session-disjoint splits** when `distinct_participants < 6`, explicitly tagging the resulting artifact **`scope: "personal_signer_only"`** (`validated_public: false`).
3. **Training & Export:** Enqueues a sandboxed `TrainingJob` -> validates feature schemas -> trains candidate pipeline -> exports **`.onnx` (`skl2onnx` / PyTorch ONNX)** -> attaches SHA-256 + private bundle manifest -> stores privately for user's online inference or encrypted download to their Windows/Android device.
4. **Hard Isolation Invariant:** Personal model IDs **never** appear in `/api/v2/catalog/public`, cannot be installed by other accounts, and cannot bypass human reviewer checks to reach public status.

### Workflow B — Published Models *(Reviewed Catalog & Community Submission)*
1. **Submission Eligibility Gate:** Creator explicitly promotes a private `candidate` version into **`submitted_for_review`**, certifying license (`MIT` / `Apache-2.0` / `CC0`), documented language pack binding, zero PII consent proof, and meeting public multi-signer floors (`distinct_participants >= 6` enforced via `splitting.py`, `macro_f1`, `OOD`/`stationary` probes).
2. **Submission Queue & Automated Pre-Flight:** Backend immediately runs automated static validation on an isolated sandbox worker:
   - Verifies `.onnx` graph schema (`opset`, allowed operator whitelist, no custom C++ ops, exact tensor input `(1, D)` / `(1, T, D)` -> softmax probs matching `manifest.json` classes, file size `<= MAX_MODEL_BYTES`).
   - Re-executes evaluation metrics deterministically against sealed holdout/OOD probes — rejecting caller-supplied fake metrics.
3. **Authorised Human Review:** Only principals holding **`role: "reviewer"` or `"admin"`** (strictly enforcing `reviewer_id != submitter_id` separation of duties!) inspect the evaluation card, consent manifest audit, and test sample previews before issuing `approve_publish` or `reject(reason)`.
4. **Cryptographic Signing & Publication:** Approval signs the immutable `(manifest.json + sha256(model.onnx))` payload using Signary's offline/HSM-backed **Ed25519 release signing key**, sets `status = "published"`, and publishes to the catalog & language-pack index.
5. **Emergency Revocation:** Any reviewer/admin can invoke `POST /api/v2/publishing/models/{id}/revoke` (`status = "revoked"`, `revocation_reason`), immediately dropping it from public catalogs and propagating revocation tombstones during client **Offline Synchronisation** so clients uninstall or quarantine revoked packages automatically.

---

## 3. Training Worker Isolation & Resource Safeguards (`PROPOSED DESIGN`)

Because running arbitrary user uploads and `scikit-learn`/`PyTorch` jobs inside the API process threatens service stability and security:
1. **Separate Worker Process / Container Pool:** `dataset_routes` HTTP handlers must ONLY persist validated landmarks + enqueue a job ID (`202 Accepted` + job polling/SSE). A separate `workers/train_worker.py` process pulls queued jobs.
2. **Non-Arbitrary Input Format:** Clients **upload raw numeric landmark sequences (`JSON/Arrow`) or pre-extracted arrays**, NOT raw Python training scripts! Training hyperparameters use a strict server allowlist (`algorithm in {extra_trees, random_forest, mlp}`, bounded `seed`, `min_f1`).
3. **OS Resource Quotas:** Execute each training job inside an isolated worker subprocess capped via wall-clock timeout (e.g., `<= 120s`), memory ceiling (`RLIMIT_AS` / container cgroup `memory.max`), bounded CPU threads (`n_jobs=2` instead of `-1`), read-only access to code, and ephemeral scratch temp directory deleted after export.
4. **Format Firewall (No `pickle` Crossing Trust Boundaries):** Server and clients exchange ONLY static **`.onnx`** models + JSON manifests; `pickle` is never deserialized across user/worker/client boundaries.

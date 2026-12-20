# SYNE — Dataset Acquisition, Provenance & Collection Architecture

Last reconciled: **2026-12-20** (Mission 08 Free Data Pilot) against [`backend/app/dataset/`](../backend/app/dataset/), [`backend/app/recognition/linguistic_validation.py`](../backend/app/recognition/linguistic_validation.py), [`backend/training/`](../backend/training), and [`docs/eval_smoke/report.json`](eval_smoke/report.json).

---

## 1. Repository Dataset Policy

No large image datasets, raw user webcam captures, or third-party corpora are committed to Git (`backend/data/` is git-ignored in [`.gitignore`](../.gitignore)). Only trained artifacts' hashes, compact evaluation summaries (`docs/eval_smoke/report.json`), and tooling to collect, split, and train models live in the repository.

---

## 2. Active Default Engine (`landmark_core`) — Zero Training Set

`signary-landmark-core-v1` is **not** a statistical model trained on a dataset:
- It applies deterministic geometric equations over 21 MediaPipe hand landmarks ([`backend/app/vision/landmark_classifier.py`](../backend/app/vision/landmark_classifier.py)).
- Verified behavior is limited to synthetic perturbed poses in [`backend/tests/test_vision.py`](../backend/tests/test_vision.py) (`120/120` synthetic samples).
- No human-collected landmark corpus currently exists in the repository; collecting and labeling multi-signer samples is a prerequisite before publishing calibrated human-corpus metrics or shipping a trained `landmark_ml` baseline.

---

## 3. External Evaluation Corpus Used Against `signary-cnn-v1`

To audit the inherited Keras CNN weights (`signary-cnn-v1`), `backend/training/evaluate.py` evaluated a 26-image diagnostic smoke set (`1` sample per class `A`–`Z`) sourced from `Marxulia/asl_sign_languages_alphabets_v03`:
- **Provenance & Licensing Caveat**: Upstream Hugging Face / mirror distribution declares **no explicit license** (`not declared`), and its relationship to the original `314Harsh/Sign-Language-Translator` Kaggle-style training split is unknown. Consequently, it is used strictly for offline diagnostic verification and is not redistributed in this repository.
- **Measured Result**: `1/26` correct (`3.85%` top-1 accuracy; chance level) in [`docs/eval_smoke/report.json`](eval_smoke/report.json), triggering the permanent `failed_evaluation` / `usable: false` status on `signary-cnn-v1`.

---

## 4. Local Controlled Data-Collection Workflow (`DatasetStore` + `DatasetStudio`)

When an operator explicitly sets `SIGNARY_ENABLE_DATA_CAPTURE=true` (disabled by default):
- **Storage Layout**: Stored locally under `SIGNARY_DATA_DIR/datasets/<dataset_id>/` (default `backend/data/`) via [`backend/app/dataset/store.py`](../backend/app/dataset/store.py):
  - `samples/<label>/<sample_id>.jpg`
  - `manifest.jsonl` containing `sample_id`, `dataset_id`, `label`, `subject_id`, `session_id`, `handedness`, normalized 21 landmarks, derived geometric feature vector, SHA-256 image digest, consent flag (`consent_granted=true`), and UTC timestamp.
- **Ingestion Guardrails**:
  - Rejects capture if `consent_granted` is not `true` (`403 consent_required`).
  - Validates safe slug identifiers (`subject_id`, `session_id`, `label`, `dataset_id`) to prevent path traversal.
  - Requires MediaPipe hand detection with acceptable minimum hand size before saving.
  - Detects exact SHA-256 duplicates (`409 duplicate_image`) and near-identical normalized landmark poses (`409 near_duplicate_pose`) unless `allow_duplicates=true`.
- **Frontend UI**: Accessible at `/dataset` ([`frontend/src/pages/DatasetStudio.tsx`](../frontend/src/pages/DatasetStudio.tsx)), warning users when `SIGNARY_ENABLE_DATA_CAPTURE` is `false` and supporting optional operator bearer tokens in memory.

---

## 5. Leak-Free Splitting & Repaired Training Pipelines

- **Group-aware splitting ([`backend/training/split_dataset.py`](../backend/training/split_dataset.py))**:
  - Uses `sklearn.model_selection.GroupShuffleSplit` keyed on `subject_id:session_id` (for `DatasetStore` feature records) or directory/sequence groups (for image corpora), preventing near-identical consecutive webcam frames from leaking across `train`, `val`, and `test`.
- **Landmark ML Training ([`backend/training/train_landmark.py`](../backend/training/train_landmark.py))**:
  - Compares `extra_trees`, `random_forest`, and calibrated `rbf_svm` (`CalibratedClassifierCV`) on the `val` split, evaluates latency, accuracy, macro-F1, and OOD rejection on `test`, saves artifacts under `backend/models/`, and gates registration/promotion on `test_macro_f1 >= min_test_f1`.
- **Repaired Image CNN Training ([`backend/training/train_cnn.py`](../backend/training/train_cnn.py))**:
  - Replaces the flawed `legacy/train.py` script (which previously applied chiral-corrupting horizontal flips to handed ASL signs and evaluated on unsplit/leaked data) with explicit `train`/`val`/`test` splits and handedness-safe augmentations (`RandomRotation`, `RandomZoom`, `RandomContrast` — no horizontal flip).

---

## 6. Mission 04 Multimodal Continuous Corpus & Synthetic Benchmark Governance

- **Current Real Human Sequence Inventory (`backend/data/`):**
  - **`0` consented human temporal ASL sequences** and **`0` consented human temporal ISL sequences** currently reside on disk (`HumanTemporalDatasetStore` + `check_human_training_readiness()` fail closed whenever participant counts fall below `minParticipantsTotal = 6`).
  - Only small legacy custom static captures (`backend/data/raw/local_custom*`, `~33` JPG files) exist in local scratch folders and are never used to make human-signer generalization claims.
- **Multimodal Corpus Schema (`multimodal_sequence.py`):**
  - Sequence pipelines require **48-dim per-frame tensors** across `24` normalized time steps integrating dual-hand positions/velocities/orientations/finger articulation, optional upper-body shoulder/chin/chest/forehead anchors (`poseAvailable`), and optional non-manual signals (`brow_raise`, `head_nod_vel`, `head_shake_vel`, `mouth_open`, `nmsAvailable`), tracked strictly separately by `sign_language: "ASL" | "ISL"` (`HumanTemporalDatasetStore`).
- **Required Cohort Specification Before Promotion (`train_multimodal_sequence.py` & `train_temporal.py`):**
  - **Minimum:** `>= 6` distinct consented participants per language (`ASL` and `ISL` independently), **recommended `>= 15`** participants per language covering signer size/speed/lighting variance, evaluated on **unseen participant IDs** (`train ∩ val = ∅`, `train ∩ test = ∅`, `val ∩ test = ∅`, zero shared `sequence_sha256` digests).
  - **Linguistic Validation:** Continuous multi-sign test streams, natural inter-sign pauses, co-articulation transitions, and grammatical NMS must be reviewed by qualified ASL and ISL language signers before removing the `linguisticValidated: false` / `experimental_structured_translator` disclosure.
- **Quarantined Synthetic Architecture Benchmark:**
  - [`train_multimodal_sequence.py`](../backend/training/train_multimodal_sequence.py) synthesizes `12` synthetic signer profiles (`504` sequences, `7` dynamic/multimodal patterns) strictly to benchmark candidate neural sequence topologies (`pooled_extratrees_44d` vs `conv1d_bigru` vs `tcn_attention`) and TFLite mobile export. Every output carries `evaluationTier: "synthetic_architecture_benchmark"` and `humanValidated: false` and is permanently blocked from clinical/human accuracy claims.
- **Personal Gesture Shortcuts Storage Isolation (`PRIV-001` / `SHORT-003`):**
  - End-user personal shortcuts never store raw webcam images or videos — only `79`-dim normalized geometric pose centroids + motion span vectors encrypted locally (`AndroidKeyStore` AES-256-GCM on Android; `WebCrypto` AES-GCM vault in Browser/Desktop) in the `personal_shortcuts` namespace isolated from ASL/ISL dictionaries.

---

## 7. Mission 05 Human Dataset Acquisition, Licensing Gates & QC Controls

- **Public Dataset Acquisition Audit ([`backend/app/dataset/acquisition.py`](../backend/app/dataset/acquisition.py)):**
  - **Blocked for Commercial Product Weights (`license_gate -> allowed=False`):** `WLASL` (`C-UDA`), `MS-ASL` (`MSR-LA-NonCommercial / C-UDA`), `How2Sign` (`CC BY-NC 4.0`), `ASL Citizen` (`MSR-LA-NonCommercial`, commercial inquiries require contacting Microsoft), `ChicagoFSWild / +` (`CC BY-NC 4.0`), `OpenASL` (`Non-Commercial`), `CISLR` (`AFL-3.0 / Non-Commercial`), `iSign` (`Non-Commercial`), `ISL-CSLTR` (`Academic Human-Subjects Release`).
  - **Permissive Commercial Candidates (`CC BY 4.0` with Attribution):**
    - **ASL — `PopSign ASL v1.0`** (`https://signdata.cc.gatech.edu/`): `250` isolated ASL signs, `47` consenting Deaf signers (`31 train / 8 val / 8 test`), `~200k–210k+` selfie clips (`~1.1 TB` raw video; Kaggle landmark mirror). Limitations: isolated signs only (no continuous sentences/grammar); Kaggle mirror requires external credentials.
    - **ISL — `INCLUDE / INCLUDE-50`** (`https://zenodo.org/records/4010759`): Zenodo API verified `license.id = cc-by-4.0`, `46` category zip files totaling `56,751.82 MB` (`~56.75 GB`, `4,292` clips across `263` isolated signs; `Train_Test_Split.zip` absent from Zenodo API files list despite `download_data.sh` reference). Limitations: isolated words only and **no per-clip `signer_id` labels** in the raw archive, so `evaluate_dataset_licensing_gate("include_isl")` fails closed (`missing_signer_id_provenance`) unless validated signer attribution is provided.
- **Strengthened `HumanTemporalDatasetStore` & Annotation Controls (`quality.py`, `temporal_store.py`):**
  - Enforces strict `ASL` vs `ISL` separation, explicit negative/idle vocabulary (`negative_idle`: `stationary_idle`, `rest_pose`, `non_sign_transition`), continuous boundary spans (`segments`, `pause_spans_ms`, `transition_spans`, `is_repetition`, `two_hand_interaction`, `posture_spatial_tags`), MP4/WebM/AVI container header validation (`validate_video_container`), honest per-frame `modality_provenance`, inter-annotator disagreement flagging & blocking (`disagreement_flag` blocks `accepted` transitions), dataset-wide imbalance/QC audit (`compute_qc_report`), and independent ASL vs ISL qualified-reviewer ledger (`linguistic_validation.py`).
- **Mission 06 Live Holistic Capture Integration:**
  - `POST /api/v1/dataset/temporal/detect-frame` and [`DatasetStudio.tsx`](../frontend/src/pages/DatasetStudio.tsx) now invoke [`HolisticLandmarkExtractor`](../backend/app/vision/holistic_detector.py) (`pose_landmarker_lite.task` + `face_landmarker.task`) alongside `HandDetector`, forwarding `pose` anchors and `non_manual` facial signals per frame with synchronized `modality_audit` timing metadata and `ASL` / `ISL` + `sequence_type` selectors (`0` consented human sequences recorded yet on disk).
- **Mission 07 Commercial Provenance & Streaming Video Ingestion (`provenance.py`, `video_ingestion.py`):**
  - Expanded commercial dataset audits to **15** ASL & ISL sources across 7 explicit classifications (`acquisition.py`: `COMMERCIAL_APPROVED`, `COMMERCIAL_CONDITIONAL`, `RESEARCH_ONLY`, `NON_COMMERCIAL`, `RESTRICTED_ACCESS`, `LICENCE_UNCLEAR`, `PROVENANCE_INSUFFICIENT`).
  - Added immutable fail-closed provenance ledger (`ProvenanceStore` + `CommercialProvenancePolicyEngine` enforcing all 6 commercial admission gates, cascading source/participant withdrawals, and PII protection), streaming resumable video-to-holistic ingestion (`VideoIngestionPipeline`, `POST /api/v1/dataset/temporal/ingest-video`), separation between machine auto-proposals vs human gloss/English annotations (`temporal_store.py`), and 11-gate pre-training readiness auditing (`assess_training_readiness`, `GET /api/v1/dataset/temporal/{dataset_id}/training-readiness`). Zero real human cohorts exist on disk today (`humanValidated: false`, `linguisticValidated: false`, `promoted: false`).
- **Mission 08 Free Data Pilot & Licensing Expansion ([`run_mission08_pilot.py`](../backend/training/run_mission08_pilot.py), `acquisition.py`):**
  - Expanded commercial dataset audits to include `NVIDIA ASL 1000` (`RESTRICTED_ACCESS`), `ASL-LEX 2.0` (`COMMERCIAL_CONDITIONAL` — lexical CSVs `signdata.csv` `2,723` rows acquired under OSF `CC-BY-4.0`, videos excluded), `CLERC Épée` (`NON_COMMERCIAL`), `RealSign` (`CC0-1.0` alphabet-only, `PROVENANCE_INSUFFICIENT` lacking `signer_id`), and `ISL-CSLTR` (`RESEARCH_ONLY` due to school human-subjects consent terms despite Mendeley `CC-BY-4.0` tag).
  - Acquired a `50`-clip (`5` ASL words × `5/2/3`, `23` signer-disjoint participants) `PopSign ASL v1.0` `CC-BY-4.0` pilot subset locally on `K:` (`backend/data/`, git-ignored) cleanly validating holistic extraction (`98.5%–100%` pose/NMS continuity), `50/50` provenance clearance, and unseen-signer model comparison (`0.1333` static baseline -> `0.7333` temporal), while keeping `humanValidated: false`, `linguisticValidated: false`, `promoted: false`. `0` commercially cleared free ISL temporal datasets exist today.
- **Mission 09 First-Party Cohort Infrastructure (`consent.py`, `dataset_routes.py`, `DatasetStudio.tsx`):**
  - Enforced 8-clause un-preselected contributor consent (`REQUIRED_CONSENT_CLAUSES`, `demonstration_usage` optional/separate) with automatic `ProvenanceStore.withdraw_participant()` cascade on withdrawal, explicit negative/idle classes (`stationary_idle`, `rest_pose`, `non_sign_transition`), and contributor-friendly onboarding UI. `0` first-party human contributors exist on disk pending owner recruitment authorization (`humanValidated: false`, `linguisticValidated: false`, `promoted: false`).

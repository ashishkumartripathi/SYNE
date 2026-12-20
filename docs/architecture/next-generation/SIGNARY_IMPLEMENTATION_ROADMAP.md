# Signary — Next-Generation Implementation Roadmap (Milestones M0–M9)

**Methodology (`PROPOSED DESIGN`):** Progressive evolution from Signary's audited baseline without rewriting working foundations. Undated sequential & parallel tracks governed strictly by verification gates ([`SIGNARY_VERIFICATION_STRATEGY.md`](SIGNARY_VERIFICATION_STRATEGY.md)).

---

## 1. Concurrency & Dependency Graph

```text
  [ M0 Baseline & Contracts ]
               |
               +----------------------------+-----------------------------+
               v                            v                             v
   [ M1 Engine Separation & ONNX ]  [ M4 DB, Auth & Private Studio ]  [ M7 Language Packs & Voice ]
               |                            |                             |
               +-------------+              +------------+                |
               v             v                           v                |
   [ M2 Two-Hand Static ]  [ M6 Offline & Sync ]   [ M5 Governance & Pub ]|
               |             |                           |                |
               v             +------------+--------------+                |
   [ M3 Temporal Model ]                  |                               |
               |                          v                               v
               +-------------> [ M8 Windows Tauri 2 & Android Capacitor Apps ]
                                          |
                                          v
                           [ M9 Release Hardening & External Validation ]
```

**Parallel Execution Windows (Zero Dependency Conflicts):**
- After **M0** stabilizes `PredictionEnvelopeV2`, golden landmark fixtures, and DB choice: **M1** (Vision/ONNX decoupling), **M4** (Auth/User DB/Private Custom Studio infra), and **M7** (Language-Pack schema & SpeechAdapter interface) run safely in **three parallel workstreams**.
- **M2** (Two-Hand representation) and **M6** (Client WASM MediaPipe + ONNX offline cache/sync) proceed alongside **M5** (Model submission/review/signing) once **M1** & **M4** land.

---

## 2. Detailed Milestone Specifications (M0–M9)

### M0 — Architecture Baseline, Contracts & Hygiene Fixes
- **Objective:** Lock versioned shared contracts (`v2`), resolve baseline contract drifts (`ARC-06`, `api.ts#L214`, CORS `DELETE`, `REC-01` margin unit fix, timestamp ID collision fix), commit existing `feature/signary-3d-experience` baseline cleanly, and introduce SQLite/PostgreSQL metadata layer with Alembic.
- **Prerequisites:** Owner review & commit of current unstaged working tree; acceptance of `ADR-001`.
- **Files / Modules Expected to Change:** `backend/app/{schemas,routes,services,main,model_registry}.py`, new `backend/app/contracts/`, new `backend/migrations/`, `frontend/src/contracts/`, `frontend/src/lib/{api,types}.ts`.
- **Implementation Tasks:** Define strict `PredictionEnvelopeV2` & golden normalization fixtures (`>= 50` vectors across R/L/mirror/aspect); fix `REC-01`, `ARC-06`, CORS `DELETE`, and millisecond UUID model IDs; stand up SQLite/SQLAlchemy + Alembic baseline tables.
- **Database Changes:** Initial Alembic migration (`users`, `consent_records`, `model_metadata`, `audit_events` mirror).
- **API Changes:** Mount `/api/v2/health`, `/api/v2/contracts`; preserve `/api/v1/*` untouched.
- **Frontend Changes:** Add `frontend/src/contracts/`; clean `enrollParticipant` signature.
- **Security Considerations:** Verify CSP headers & clean CORS methods; ensure `SIGNARY_ENABLE_DATA_CAPTURE=false` default stays preserved.
- **Tests:** Golden-vector fixture round-trip test; Vitest contract type check; `pytest` full suite green (`0` timestamp collisions).
- **Acceptance Criteria:** `G1` & `G2` gates pass; zero regressions on all `v1` tests.
- **Risks:** Premature schema churn breaking `v1` Studio UX. **Complexity:** Medium.

### M1 — Recognition Engine Separation & Non-Pickle (ONNX) Export
- **Objective:** Decouple `LandmarkCore`, `SklearnML`, `Temporal`, and quarantined `CNN` behind unified `RecognitionRuntime`, port normalization + `landmark_core` rules to TypeScript (`100%` parity), and migrate `train_landmark.py` to export signed `.onnx` instead of `.pkl`.
- **Prerequisites:** M0 (`golden fixtures`, `ADR-001`, `ADR-007`).
- **Files / Modules Expected to Change:** `backend/app/vision/{landmark_classifier,landmark_features,cnn}.py`, `backend/app/services.py`, `backend/training/train_landmark.py`, `backend/requirements.txt` (`skl2onnx`, `onnxruntime`), new `frontend/src/core/`.
- **Implementation Tasks:** Extract Python `PredictorProtocol`; add `skl2onnx` exporter + runtime parity verification inside training; port `landmark_features` (`79`-dim) & `LandmarkCoreClassifier` (`12` rules) into pure TS (`Float32Array`) + unit test against M0 fixtures.
- **Database Changes:** Add `format` (`onnx`/`rules`) and `feature_schema_hash` columns to `model_metadata`.
- **API Changes:** Support landmark-vector prediction endpoint (`POST /api/v2/predict/landmarks`) alongside pixel endpoints.
- **Frontend Changes:** New `frontend/src/core/` unit-tested against shared fixtures (`vitest`).
- **Security Considerations:** Disallow loading user `.pkl` files; enforce ONNX opset/operator allowlist checker (`onnx.checker`).
- **Tests:** `max |py_score - onnx_score| < 1e-5` & `max |py_feat - ts_feat| < 1e-5` across all fixtures; parity tests pass in Vitest & Pytest.
- **Acceptance Criteria:** Gate `G3` passes; Python & JS runtimes produce identical classifications on static fixtures.
- **Risks:** `sklearn` calibrated classifier export quirks (`CalibratedClassifierCV` opset edge cases). **Complexity:** Medium-High.

### M2 — Two-Hand Detection, Slot Tracking & Spatial Features
- **Objective:** Upgrade static/live feature extraction from single primary hand (`obs.landmarks`) to canonical `(Right, Left)` dual-hand + inter-hand spatial relationships with continuity tracking and explicit mirror flags.
- **Prerequisites:** M1 (`ADR-003`).
- **Files / Modules Expected to Change:** `backend/app/vision/{hand_detector,landmark_features,landmark_classifier,temporal_features}.py`, `frontend/src/core/`, `frontend/src/lib/types.ts`.
- **Implementation Tasks:** Expose `mirrored` frame flag explicitly instead of blind `_swap_label`; build Hungarian/wrist-proximity track associator across adjacent frames; define **`DualHandFrame` (`79 + 79 + 12 = 170`-dim)** supporting symmetric 1-hand zero padding and 2-hand relative vectors (`wrist delta`, palm dot product, cross-hand pinch distance).
- **Database Changes:** Record `hand_mode` (`single` | `dual`) & `mirrored` metadata on samples & dataset versions.
- **API Changes:** Add optional `hands[]` dual-hand telemetry + `mirrored` request flag on `/api/v2/predict/*`.
- **Frontend Changes:** Render dual-hand landmark overlays cleanly inside `Stage.tsx`.
- **Security Considerations:** Bound landmark payload sizes strictly (`maxHands <= 2`).
- **Tests:** Cross-hand swap resilience tests, 1-hand padding parity tests, mirror vs non-mirror chiral tests (`Pytest` + `Vitest`).
- **Acceptance Criteria:** Gate `G4` passes cleanly on synthetic + recorded dual-hand clips.
- **Risks:** MediaPipe `HandLandmarker` self-occlusion flickering labels when palms touch. **Complexity:** High.

### M3 — Temporal Sequence Modeling & Consented Human Corpus Evaluation
- **Objective:** Upgrade `TemporalSequenceClassifier` from 44-dim scalar stats to sequence tensor `(T=24, D)` `.onnx` models (TCN/GRU + stationary baseline probes), collect initial consented multi-signer human sequences, and evaluate against predeclared 10-point gates.
- **Prerequisites:** M2, Dataset capture enabled with ethics approval (`ADR-003`).
- **Files / Modules Expected to Change:** `backend/app/vision/{temporal_features,temporal_classifier,temporal_buffer}.py`, `backend/training/train_temporal.py`, `frontend/src/lib/temporalCommitter.ts`.
- **Implementation Tasks:** Add sequence tensor extractor `(24, D)`; export lightweight temporal `.onnx` architectures alongside baseline RF/MLP (`skl2onnx`); evaluate on real human cohort (`>= 12` participants) cleanly separating non-body-anchored vs body-anchored targets (`PoseLandmarker` exploratory branch if pursued).
- **Database Changes:** Store frame-count, active span (`onset/peak/offset`), and held-out signer split reports per temporal version.
- **API Changes:** Support client-extracted landmark sequences (`POST /api/v2/predict/sequence-landmarks`) alongside raw image sequences.
- **Frontend Changes:** Enable temporal sequence confidence UX inside `/app` ONLY if model entry `validated === true` (`never lower fail-closed barrier`).
- **Security Considerations:** Strict consent verification (`ConsentPurpose.TEMPORAL_TRAINING`), automated PII sweep, stationary false-accept safety floor.
- **Tests:** Held-out participant leakage test, OOD/stationary hold suite, latency benchmark `< 100 ms` per window, ONNX temporal runtime check.
- **Acceptance Criteria:** Gate `G5` passes cleanly OR keeps temporal classes cleanly `blocked` if cohort accuracy thresholds are missed.
- **Risks:** Insufficient real-signer diversity (`high variance` or occlusion); body-anchored target limits. **Complexity:** High.

### M4 — Custom Gesture Studio, Auth & Isolated Private Models
- **Objective:** Deliver multi-user authentication, private user-owned gesture collections, isolated async training workers, and personal `.onnx` download/inference cleanly isolated from the public catalog.
- **Prerequisites:** M0, M1 (`ADR-004`, `ADR-006`).
- **Files / Modules Expected to Change:** New `backend/app/{auth,training_jobs}/`, `backend/workers/train_worker.py`, `backend/app/dataset_routes.py`, new `frontend/src/pages/CustomStudio.tsx`, `frontend/src/lib/api.ts`.
- **Implementation Tasks:** Implement JWT/OIDC session auth (`Authorization: Bearer`); scope datasets/models strictly by `owner_user_id`; build custom capture wizard (guided static & motion samples over landmarks); run isolated subprocess `train_worker.py` with CPU/RAM/time caps emitting personal `.onnx` packages tagged `personal_signer_only`.
- **Database Changes:** Tables for `users`, `auth_sessions`, `gesture_collections`, `collection_samples`, `training_jobs`, `personal_models`.
- **API Changes:** `POST /api/v2/auth/*`, CRUD `/api/v2/studio/collections/*`, `POST /api/v2/studio/collections/{id}/train`, `GET /api/v2/studio/jobs/{id}`.
- **Frontend Changes:** Auth flow + `CustomStudio.tsx` guiding record -> label -> train job progress -> private test inside `/app`.
- **Security Considerations:** Mandatory IDOR tests across users; subprocess sandbox (`RLIMIT` + timeout + ephemeral workdir); non-script JSON/landmark uploads only.
- **Tests:** Cross-user access denial (`403/404`), worker timeout/resource cleanup tests, private calibration flow E2E test.
- **Acceptance Criteria:** Gate `G6` passes (`0` cross-tenant access leaks; zero FastAPI event-loop blocking during training).
- **Risks:** Poor few-shot quality when users capture noisy 3-frame demos -> enforce minimum quality/frame variance warnings before training. **Complexity:** High.

### M5 — Model Registry, Submission Review & Signed Publication Governance
- **Objective:** Build the moderated community submission workflow, isolated evaluation verification, Ed25519 signing, public catalog discovery, and emergency revocation mechanism.
- **Prerequisites:** M4 (`ADR-004`, `ADR-005`).
- **Files / Modules Expected to Change:** New `backend/app/publishing/`, `backend/app/registry/`, `backend/app/privacy_audit.py`, reviewer console UI component inside `CustomStudio` / admin view.
- **Implementation Tasks:** Enforce multi-signer minimum (`>= 6` distinct participants) on submission; automate ONNX static checker + independent server re-evaluation; enforce RBAC (`reviewer != submitter`); implement HSM/offline Ed25519 signing of `manifest.json + model.onnx`; add emergency `/revoke` endpoint propagating revocation status.
- **Database Changes:** Tables `model_submissions`, `review_decisions`, `signing_keys_public`, `revocation_list`.
- **API Changes:** `/api/v2/publishing/submissions/*`, `/api/v2/catalog/models`, `/api/v2/catalog/revocations`.
- **Frontend Changes:** Submission wizard (`license`, `languagePackId`, provenance attestation) + Reviewer audit screen + Public Catalog browser.
- **Security Considerations:** Strictly discard client metrics (`server recomputes`); Ed25519 signature check; prevent self-approval escalation; log all moderation actions in immutable audit chain.
- **Tests:** Self-approval rejection (`403`), spoofed metric overwrite check, tampered `.onnx` / invalid signature rejection test, revocation propagation test.
- **Acceptance Criteria:** Gate `G7` passes cleanly.
- **Risks:** Signing key compromise operational procedures (`ADR-005` mitigates via key rotation + revocations). **Complexity:** Medium-High.

### M6 — Offline Execution, Model Manager & Reconnect Synchronisation
- **Objective:** Enable complete client-side camera detection (`@mediapipe/tasks-vision` WASM/GPU worker), offline ONNX inference (`onnxruntime-web`), Ed25519 signature verification before install, offline encrypted cache, and delta sync on reconnect.
- **Prerequisites:** M1, M5 (`ADR-002`, `ADR-005`, `ADR-007`, `ADR-010`).
- **Files / Modules Expected to Change:** New `frontend/src/platform/web/`, `frontend/src/runtime/{recognitionClient,modelManager,syncClient}.ts`, `backend/app/sync/`, WebWorker bundling config (`vite.config.ts`).
- **Implementation Tasks:** Bundle `hand_landmarker.task` & MediaPipe WASM locally (`zero public CDN fetches` at runtime!); integrate `onnxruntime-web` worker; implement WebCrypto Ed25519 verification + IndexedDB/OPFS `LocalModelManager`; implement `OfflineOutbox` sync protocol with revocation tombstones + consent-withdrawal priority.
- **Database Changes:** Backend `sync_cursors`, `sync_operations` (idempotency keys).
- **API Changes:** `POST /api/v2/sync/push`, `GET /api/v2/sync/pull?since=...`.
- **Frontend Changes:** Offline status pill (`Offline ready · Local engine`), model download/uninstall UI, sync queue indicator.
- **Security Considerations:** Verify Ed25519 signature client-side *before* exposing `.onnx` to ORT; monotonic revocation enforcement on first online handshake; clean client purge on logout/consent withdrawal.
- **Tests:** Playwright offline test (`page.route('**/api/**', route.abort())` + Playwright `context.setOffline(true)` -> full recognition + transcript + speech + model load still works cleanly!); sync conflict / withdrawal cascade tests.
- **Acceptance Criteria:** Gates `G3` & `G8` pass with network disabled.
- **Risks:** Browser memory/GPU limits running MediaPipe WASM alongside Three.js WebGL -> test shared GPU memory budgeting cleanly! **Complexity:** High.

### M7 — Multiple Signed-Language Packs & Personalised Voice Output
- **Objective:** Decouple vocabulary classes, regional sign variants, SVG handshapes, 3D pose animations, and speech preferences into installable versioned **Language Packs** (`ASL Core`, `ISL Demo`, custom packs) + extensible `SpeechAdapter`.
- **Prerequisites:** M0 (`ADR-009`). *(Can build cleanly in parallel with M1/M4!)*
- **Files / Modules Expected to Change:** `backend/app/vocabulary.py` (migrate into signed JSON pack loader), `frontend/src/lib/{signAnimations,useSpeech}.ts`, `frontend/src/components/HandGlyphSvg.tsx`, `frontend/src/landing/vocabulary/vocabularyData.ts`.
- **Implementation Tasks:** Define `LanguagePackManifest` (e.g., `packId`, `signLanguage`, `region`, `semver`, `entries[]`, externalizable `poseKeyframes` JSON & `glyphSvg` refs); refactor UI (`VocabularyShowcase`, `GestureReferenceIndex`, `VocabularyStrip`, `Hero3DScene`) to read active pack dynamically; add speaker preferences (voice URI, pitch, rate, pronunciation aliases per sign ID).
- **Database Changes:** `language_packs`, `user_preferences`.
- **API Changes:** `/api/v2/packs`, `/api/v2/packs/{id}/{version}`.
- **Frontend Changes:** Active Language Pack switcher + Pronunciation/Voice customization card inside `/app` Settings.
- **Security Considerations:** Sanitize dynamic SVG glyphs / reject raw un-escaped HTML in pack descriptions (`XSS prevention`); sign official packs identically to models (`Ed25519`).
- **Tests:** Multi-pack switching test in Vitest; strict SVG XSS injection sanitizer tests; backward compatibility for `Signary Core 12` default pack.
- **Acceptance Criteria:** Zero hardcoded `CORE_LANDMARK_VOCABULARY` leaks in `/app`; switching packs updates studio labels, flashcards & speech aliases cleanly.
- **Risks:** Expecting instant ML support on new language packs without matching trained models -> strictly tie every pack class entry to `requiresModelFamily` capability status badges! **Complexity:** Medium.

### M8 — Windows (Tauri 2) & Android (Capacitor) Applications
- **Objective:** Ship native desktop Windows (`.msi`/`.exe`) and Android (`.apk`/`.aab`) wrappers over the unified `frontend/` SPA backed by native OS camera, TTS, keystore, and storage adapters.
- **Prerequisites:** M6, M7 (`ADR-008`).
- **Files / Modules Expected to Change:** New `platforms/tauri/` (`src-tauri/`), new `platforms/android/` (`capacitor.config.ts`, Kotlin plugins `SignaryCameraPlugin`, `SignaryTtsPlugin`, `SignaryStoragePlugin`), `frontend/src/platform/{tauri,capacitor}/`.
- **Implementation Tasks:**
  - Windows Tauri 2: Configure least-privilege `capabilities/`, bundle `.wasm` & `.task` locally, integrate `tauri-plugin-keyring`, WebView2 camera permission recovery UI, WinRT TTS fallback, signed updater config.
  - Android Capacitor: Configure `androidScheme: 'https'`, `CAMERA` runtime permission flow (`never_ask_again -> Settings`), `@capacitor/app` pause/resume lifecycle camera cleanup, native MediaPipe Tasks + `onnxruntime-android` CameraX landmark bridge, `EncryptedSharedPreferences`/Keystore local vault, native Android `TextToSpeech` plugin.
- **Database Changes:** None (uses sync + client SQLite/encrypted files).
- **API Changes:** None (consumes `v2` sync/catalog/inference endpoints when online).
- **Frontend Changes:** Inject runtime platform adapter cleanly during `main.tsx` bootstrap without duplicating React views.
- **Security Considerations:** Code-sign Windows binaries & Android AAB; restrict Tauri FS capability paths strictly; zero external SD writes on Android; ProGuard keep rules; privacy permission disclosures matching store policies.
- **Tests:** Windows real-device camera permission denial/recovery + offline inference + WinRT TTS check; Android emulator + physical device CameraX + lifecycle background/foreground + Android TTS + offline airplane mode E2E verification.
- **Acceptance Criteria:** Gate `G9` passes on clean physical Windows and Android devices.
- **Risks:** Android mid-range WebGL contention (`CameraX` preview + `Three.js` 3D avatar simultaneously) -> allow automatic 2D glyph mode on low-memory devices! **Complexity:** High.

### M9 — Release Hardening, Legal Audits & External Human Validation
- **Objective:** Close pre-launch legal, accessibility, performance, and human-evaluation blockers prior to any general public release claim.
- **Prerequisites:** M3 (cohort readiness), M8 (`platforms built`).
- **Implementation Tasks:** Resolve **[`michelle.glb`](../../../frontend/public/models/michelle.glb) Mixamo licensing** (legal clearance or swap for CC0/MIT bespoke model alongside MIT `male_presenter.glb`), execute assistive-tech audit (NVDA/JAWS on Windows, TalkBack on Android, keyboard-only & switch testing), conduct multi-signer human usability/accuracy benchmarks under institutional/consented oversight, load-test online API + worker autoscaling, execute third-party security review of `auth/`, `sync/`, and `.onnx` sandbox.
- **Acceptance Criteria:** Gate `G10` (`100%` of baseline human, security, accessibility, and legal gates verified).
- **Risks:** Human evaluation exposing real signer accuracy regressions -> never bypass gates; update model card & publish honest scope disclosures cleanly. **Complexity:** High (`REQUIRES EXTERNAL VALIDATION`).

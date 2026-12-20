# Signary — Target Modular Hybrid Architecture (Mission 00 · Phase H)

**Architecture Stance (`PROPOSED DESIGN`):** Pragmatic modular monolith on the backend + unified multi-adapter React/TypeScript core on the client. Avoids unnecessary microservice sprawl at Signary's current scale while enforcing strict interface boundaries so recognition engines, platform wrappers, storage, and background training scale cleanly.

---

## 1. System Context & Deployment Topology

```text
+----------------------------------------------------------------------------------+
|                       CLIENT LAYER (Shared React/TS Application)                 |
|                                                                                  |
|  [ Web Browser SPA ]         [ Windows (Tauri 2) ]         [ Android (Capacitor) ]
|         |                             |                             |            |
|  +------+-----------------------------+-----------------------------+---------+  |
|  |                    PLATFORM ADAPTER BOUNDARY (TypeScript)                  |  |
|  |  - FrameCaptureAdapter  (getUserMedia / Android Camera2 / WebView2 stream) |  |
|  |  - StorageAdapter       (IndexedDB/OPFS / Tauri AppData / Android Keystore) |  |
|  |  - InferenceAdapter     (Online REST Client vs Offline ONNX/MediaPipe WASM) |  |
|  |  - SpeechAdapter        (Web Speech API / Windows WinRT TTS / Android TTS)  |  |
|  +------------------------------------+---------------------------------------+  |
+---------------------------------------|------------------------------------------+
                                        | HTTPS / TLS (Online + Background Sync)
                                        v
+----------------------------------------------------------------------------------+
|                  BACKEND MODULAR MONOLITH (FastAPI + Worker Process)             |
|                                                                                  |
|  [ Auth / RBAC / Rate-Limit Layer ] -> OIDC/JWT Users, Reviewer Role, Token Gate |
|  [ Inference API (/v2/predict/*)  ] -> Shared Recognition Contract, Online Engine |
|  [ Language Pack & Model Registry ] -> Ed25519 Signed Manifests, Pack Versioning |
|  [ Custom Studio & Dataset API    ] -> Consent Ledger, Ownership ACLs, Splits    |
|  [ Moderation & Review Service    ] -> Submission Queue, Static Audit, Revoke    |
|  [ Audit & Security Layer         ] -> Sanitized Hash-Chained Log + SIEM Hook    |
|                                       |                                          |
|           +---------------------------+---------------------------+              |
|           v                                                       v              |
|  [ PostgreSQL / SQLite Metadata DB ]                 [ Isolated Training Worker ] |
|  Users, Packs, Models, Consent, Sync                Sandboxed Subprocess / Queue  |
|  [ Object / Blob Storage (S3/Disk) ]                 Exports Validated .onnx Only |
+----------------------------------------------------------------------------------+
```

---

## 2. Logical Components & Interface Contracts (`PROPOSED DESIGN`)

### Client & Shared Recognition Core
1. **Shared Recognition Contract (`packages/contract` or `frontend/src/contracts/recognition.ts` + `backend/app/contracts/`):** Versioned `PredictionEnvelopeV2`, `HandLandmarkFrame`, `TemporalWindowSummary`, `RejectionCode`, `EngineCapabilityManifest`. Guarantees identical JSON schemas across online HTTP responses and offline client inference results.
2. **Frame Capture Adapters (`frontend/src/platform/camera/`):** Abstract interface `FrameSource { start(), stop(), captureFrame(): ImageBitmap | VideoFrame, permissions() }`. Implementations: Browser `MediaStream` (`useCamera`), Tauri Windows WebView2 permission-recovery helper, Capacitor Android Camera plugin/stream.
3. **Hand Detection & Landmark Processing:** Unified contract matching MediaPipe `HandLandmarker` output (`21 × (x, y, z)` normalized + physical handedness + presence/tracking IDs + up to `2` hands). Online uses server Python `EnginePool` (`HandDetector`); offline uses `@mediapipe/tasks-vision` (Web/Tauri WASM+WebGL) or Android MediaPipe Tasks (`CameraX` native frame path).
4. **Feature Extraction (`landmarkFeatures` & `temporalFeatures`):** Dual-language parity module (**Python + TypeScript** backed by shared golden-vector JSON fixtures so `79`-dim static per-hand vectors and `104`-dim two-hand spatial + temporal kinematics compute bit-compatible features offline and online).
5. **Recognition Runtime Interface (`RecognitionRuntime`):** Common client interface exposing `classifyStatic(features, policy)` and `classifyTemporal(window, policy)` returning the shared `PredictionEnvelopeV2`.
6. **Online Inference Adapter (`OnlineRecognitionAdapter`):** Wraps `/api/v1` and `/api/v2` FastAPI REST calls with request timeouts, retries on `503`, and compatibility checking (`contractVersion`, `modelId`, `featureSchemaHash`).
7. **Offline Inference Adapter (`OfflineRecognitionAdapter`):** Executes local ONNX/rules models via **ONNX Runtime (`onnxruntime-web` on Web/Tauri, `onnxruntime-android` on mobile)** plus portable TypeScript deterministic `landmark_core` rules — **never executes pickled Python artifacts**.
8. **Local Model Manager (`LocalModelManager`):** Downloads versioned `.onnx` bundles + Ed25519 signature + `manifest.json`, verifies cryptographic signature & SHA-256 checksums before installation, stores under Web OPFS/IndexedDB, Tauri `AppLocalData`, or Android private app files, and enforces rollback/revocation checks when connectivity resumes.
9. **Language-Pack Management (`LanguagePackService`):** Decouples semantic meanings (`hello`, `thank_you`, etc.), display labels, finger hints, SVG glyphs, and 3D bone pose keys from model classes into signed, versioned packs (e.g., `asl-core-v1`, `isl-core-v1`, `user-custom-v1`).
10. **Voice & Speech Adapter (`SpeechAdapter`):** Unifies Web Speech API (browser fallback), Windows SAPI/WinRT OneCore local TTS (via Tauri command when offline or Web Speech unavailable), and Android `TextToSpeech` (via Capacitor plugin) behind the same confirmation gate (`ConfirmationCard`).
11. **Offline Synchronisation (`SyncEngine`):** Local operation log queuing offline metadata events (user custom dataset samples, private model metadata, consent withdrawals, active pack selection) with monotonic HLC/sequence tokens, idempotency keys, and server-side ownership validation upon reconnect.
12. **Platform Adapters (`PlatformBridge`):** Typed capability detection (`isTauri`, `isCapacitor`, `isWeb`) isolating filesystem paths, secure token/key storage, camera permission prompts, and native TTS calls from React UI views.

### Backend Modular Monolith Services
13. **Model Registry (`ModelRegistryService`):** Evolves [`backend/app/model_registry.py`](../../../backend/app/model_registry.py) from single-file JSON to relational metadata backed by signed artifact blobs (`.onnx`, `manifest.json`, `signature.ed25519`), separating `system`, `personal`, and `published` visibility tiers.
14. **Dataset Management (`DatasetService`):** Builds atop [`ConsentLedger`](../../../backend/app/dataset/consent.py), [`HumanTemporalDatasetStore`](../../../backend/app/dataset/temporal_store.py), and `DatasetVersionManager`, enforcing strict `owner_user_id` tenancy, consent linkage, duplicate hashing, and landmark-sequence validation.
15. **Isolated Training Service (`TrainingWorker`):** Moves `train_landmark.py` / `train_temporal.py` OUT of FastAPI HTTP request threads into a bounded subprocess/job queue (`JobStore`) running inside resource-capped worker environments (`timeout`, CPU/RAM quotas, read-only code mount), exporting **validated `.onnx` artifacts (`skl2onnx`)**, never `.pkl`.
16. **Evaluation Service (`EvaluationService`):** Executes predeclared quality/fairness gates (`minParticipants`, disjoint `participant_id` splitting, macro/per-class F1, ECE calibration, OOD/stationary false-accept probes, runtime parity check vs Python reference) before setting `validated=true`.
17. **Model Publishing & Moderation Service (`PublishingService`):** Manages distinct state machine (`draft -> trained_private -> submitted_for_review -> under_review -> approved_published | rejected | revoked`). Reviewer permission strictly decoupled from creator ownership.
18. **Security & Audit Layer (`AuthService`, `PolicyGuard`, `AuditLog`):** Replaces single static bearer token with per-user auth/JWT + scoped RBAC (`user`, `reviewer`, `operator`, `admin`), API rate limiting, strict CSP/frame headers, secret redaction, and hash-chained tamper-evident audit logging forwarded asynchronously to external log sinks in hosted mode.

---

## 3. Proposed Repository Directory Layout (`PROPOSED DESIGN`)

### Backend Target Structure (Evolving Existing `backend/`)
```text
backend/
  app/
    main.py                     # FastAPI factory, security headers, lifespan
    config.py                   # Typed settings + KMS/signing key config
    contracts/                  # NEW: Shared v2 schemas matching TS contract
    auth/                       # NEW: User/JWT/RBAC + ownership dependency guards
    inference/                  # Refactored from routes/services: v1 compat + v2 online API
    vision/                     # Existing detectors + dual-hand & temporal extractors + ONNX runner
    registry/                   # Evolves model_registry.py -> multi-owner signed manifests + language packs
    dataset/                    # Existing consent/store/splitting/versioning + tenant ACLs
    publishing/                 # NEW: Submission queue, reviewer decision, revocation endpoints
    training_jobs/              # NEW: Enqueue/status API + worker queue dispatcher
    sync/                       # NEW: Idempotent offline delta ingestion & conflict handler
    db/                         # NEW: SQLite (single-node dev) / PostgreSQL + Alembic migrations
  workers/
    train_worker.py             # NEW: Isolated non-privileged training subprocess exporting .onnx + parity report
  migrations/                   # NEW: Alembic database schema migrations
```

### Frontend Target Structure (Evolving Existing `frontend/src/`)
```text
frontend/src/
  contracts/                    # NEW: PredictionEnvelopeV2, PackManifest, SyncDelta types
  core/                         # Shared pure TS: landmarkNormalization, geometricRules, transcript, temporalCommitter
  platform/
    detect.ts                   # Runtime selection (Web / Tauri / Capacitor)
    interfaces.ts               # CameraAdapter, SpeechAdapter, StorageAdapter, InferenceAdapter
    web/                        # Existing MediaDevices + Web Speech + IndexedDB/OPFS + ONNX-WASM/MediaPipe-WASM
    tauri/                      # Windows WebView2 recovery, Tauri FS/Keyring, WinRT TTS commands
    capacitor/                  # Android Camera2/WebView bridge, EncryptedPrefs/Files, Android TextToSpeech
  runtime/
    recognitionClient.ts        # Online <-> Offline hybrid orchestrator with latency & parity guard
    modelManager.ts             # Ed25519 signature + SHA-256 verification, local install & pack binding
    syncClient.ts               # Reconnect queue, retry backoff, revocation checks
  app/                          # Existing RecognitionApp UI bound to runtime/ & platform/
  pages/
    DatasetStudio.tsx           # Existing research dataset governance UI
    CustomStudio.tsx            # NEW: Personal gesture training, model submission & language pack selector
  landing/                      # Existing Landing & interactive Vocabulary Showcase preserved cleanly
```

---

## 4. Architectural Boundary Principles

1. **No Unnecessary Microservices:** All backend HTTP domains remain inside **one FastAPI ASGI application** sharing one database transaction boundary and domain library, while separating only CPU-heavy / untrusted **training jobs** into isolated worker processes.
2. **Offline Independence:** Once a model bundle and language pack are installed and signature-verified locally, live camera detection, feature extraction, static/temporal inference, confirmation, transcript assembly, and OS speech work with **zero network dependency**.
3. **Backward Compatibility for v1 API:** Existing `/api/v1/health`, `/api/v1/gestures`, `/api/v1/model/info`, `/api/v1/predict/image`, `/api/v1/predict/frame`, `/api/v1/predict/sequence` routes remain intact during migration via internal adapters into the unified contract.

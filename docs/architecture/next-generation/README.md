# Signary — Next-Generation Architecture Baseline & Migration Documentation (`Mission 00`)

**Repository:** `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype`  
**Audit Baseline:** Branch `feature/signary-3d-experience` (`HEAD` `d2c46906e00ea2c8c64aab47c42c44e40145455d`, dirty preserved tree with `59` modified tracked files & `95` untracked paths prior to Mission 00 docs)  
**Nature of Documents:** Strict **Read-Only Audit + Proposed Migration Blueprint**. All 10 ADRs remain **`Status: Proposed`** awaiting explicit owner authorization. Zero source files, models, configs, databases, or Git states were modified.

---

## Recommended Reading Order

### Phase 1 — Current Codebase & Recognition Truth (What Exists Today)
1. [**`SIGNARY_CURRENT_STATE_AUDIT.md`**](SIGNARY_CURRENT_STATE_AUDIT.md) — Exact repository layout, Git baseline, dependencies, environment flags, persistence architecture (`0` databases), `4` recognition engine statuses, frontend/speech/3D surfaces, test inventory, and next-gen gaps.
2. [**`SIGNARY_RECOGNITION_ARCHITECTURE.md`**](SIGNARY_RECOGNITION_ARCHITECTURE.md) — Stage-by-stage trace (`Camera Input -> Output`) verifying exact files, shapes, limitations (`RunningMode.IMAGE`, `1` active static hand, `pickle`, `~1s` HTTP CPU latency), and verified capability boundaries.

### Phase 2 — Readiness & Technical Feasibility Audits
3. [**`SIGNARY_ONLINE_OFFLINE_ASSESSMENT.md`**](SIGNARY_ONLINE_OFFLINE_ASSESSMENT.md) — Online vs. offline gap analysis + multi-criteria comparison (**MediaPipe Tasks**, **ONNX Runtime**, **LiteRT**, Python) recommending MediaPipe + `.onnx` via ONNX Runtime.
4. [**`SIGNARY_TWO_HAND_TEMPORAL_READINESS.md`**](SIGNARY_TWO_HAND_TEMPORAL_READINESS.md) — Audit of multi-hand tracking, missing-hand/occlusion handling, static vs. kinematic features, and the 5-stage progression to continuous signing.
5. [**`SIGNARY_CUSTOM_GESTURE_PLATFORM.md`**](SIGNARY_CUSTOM_GESTURE_PLATFORM.md) — Audit of dataset capture/consent/splitting, separation between **Personal Private Models** and **Reviewed Published Models**, and sandboxed async worker design.
6. [**`SIGNARY_SECURITY_THREAT_MODEL.md`**](SIGNARY_SECURITY_THREAT_MODEL.md) — Security controls audit (closing `pickle` RCE, loopback token limits, unencrypted Windows storage, missing rate limits) and 9-vector threat model (`T1–T9`).
7. [**`SIGNARY_PLATFORM_MIGRATION_ASSESSMENT.md`**](SIGNARY_PLATFORM_MIGRATION_ASSESSMENT.md) — Head-to-head compatibility evaluation of **Windows (Tauri 2 / WebView2)** and **Android (Capacitor / CameraX)** plus adapter interface boundaries.

### Phase 3 — Target Design, Execution Roadmap & Verification
8. [**`SIGNARY_TARGET_ARCHITECTURE.md`**](SIGNARY_TARGET_ARCHITECTURE.md) — Unified modular hybrid target topology (`18` logical components) and proposed frontend/backend directory layouts.
9. [**`SIGNARY_IMPLEMENTATION_ROADMAP.md`**](SIGNARY_IMPLEMENTATION_ROADMAP.md) — Phased **M0–M9** milestone plan detailing dependencies, parallel tracks, DB/API/UI changes, risks, and complexity.
10. [**`SIGNARY_VERIFICATION_STRATEGY.md`**](SIGNARY_VERIFICATION_STRATEGY.md) — Empirical benchmarking methodology (no invented metrics) and **10 measurable release gates (`G1–G10`)**.

---

## Draft Architecture Decision Records (`Status: Proposed`)

| ADR | Topic | Core Proposal | Key Dependencies |
|---|---|---|---|
| [**ADR-001**](ADR-001-SHARED-RECOGNITION-CONTRACT.md) | Shared Recognition Contract | Versioned `PredictionEnvelopeV2` schema + golden parity vectors across Python & TS | `M0`, `M1`, `M2`, `M6`, `M7` |
| [**ADR-002**](ADR-002-HYBRID-EXECUTION.md) | Hybrid Execution | Local-first offline MediaPipe + ONNX detection/inference with seamless online fallback | `ADR-001`, `ADR-005`, `ADR-007` |
| [**ADR-003**](ADR-003-TWO-HAND-TEMPORAL-REPRESENTATION.md) | Two-Hand & Temporal Schema | `DualHandFrame` (`170`-dim static + inter-hand spatial) & `(T=24, D)` trajectory tensors | `ADR-001`, `M2`, `M3` |
| [**ADR-004**](ADR-004-MODEL-OWNERSHIP.md) | Model Ownership & Publishing | Strict `Personal` vs `Submitted -> Reviewed -> Published` RBAC separation | `M4`, `M5`, `ADR-005` |
| [**ADR-005**](ADR-005-MODEL-PACKAGING-AND-SIGNING.md) | Packaging & Signing | Deprecate `pickle`; ship Ed25519-signed `.onnx` + `manifest.json` bundles | `ADR-004`, `ADR-007`, `M5` |
| [**ADR-006**](ADR-006-DATASET-CONSENT-AND-RETENTION.md) | Consent & Retention | Tenant-isolated, landmark-first storage extending `ConsentLedger` + OS keystore vault | `M4`, `ADR-010` |
| [**ADR-007**](ADR-007-INFERENCE-RUNTIME.md) | Portable Inference Runtime | **MediaPipe Tasks** (Stage A) + **ONNX Runtime** (Stage B) + portable TS rules | `M1`, `M6`, `M8` |
| [**ADR-008**](ADR-008-PLATFORM-ARCHITECTURE.md) | Windows & Android Shell | Unified React SPA + thin OS adapters for **Tauri 2 (Windows)** & **Capacitor (Android)** | `ADR-002`, `ADR-007`, `M8` |
| [**ADR-009**](ADR-009-LANGUAGE-PACKS.md) | Multi-Language Packs | Signed declarative JSON vocabulary, 21-pt SVG, 3D keyframe & TTS alias packs | `ADR-001`, `ADR-005`, `M7` |
| [**ADR-010**](ADR-010-OFFLINE-SYNCHRONISATION.md) | Offline Synchronisation | Idempotent client `OfflineOutbox` with server-authoritative consent & revocation overrides | `ADR-005`, `ADR-006`, `M6` |

---

## Epistemic Labeling Key Used Across All Documents

- **`VERIFIED CURRENT IMPLEMENTATION`** — Directly inspected in live source code / tested outputs inside this repository.
- **`PARTIALLY IMPLEMENTED`** — Code modules/routes exist, but end-to-end activation, persistence, or UI wiring is incomplete.
- **`NOT IMPLEMENTED`** — Absent from current source files (design gap to build).
- **`PROPOSED DESIGN`** — Target architectural design or ADR recommendation (unimplemented).
- **`REQUIRES EXTERNAL VALIDATION`** — Needs real human signer studies, physical OS hardware checks, or third-party legal/security review (`e.g., michelle.glb Mixamo clearance`).
- **`UNKNOWN` / `REQUIRES INVESTIGATION`** — Behavior unmeasured empirically (`e.g., mid-range Android WebGL + MediaPipe frame budget`).

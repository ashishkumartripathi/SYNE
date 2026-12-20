# Signary — Online / Offline Execution & Inference Runtime Assessment (Mission 00 · Phase C)

**Goal:** Determine how Signary transitions from a server-dependent single-origin Python prototype into a hybrid **Online + Offline** recognition platform running seamlessly on Web, Windows Desktop (Tauri 2), and Android (Capacitor).

---

## 1. Online vs. Offline Architecture Audit

### Online Execution Readiness (`VERIFIED CURRENT IMPLEMENTATION` -> `PARTIALLY IMPLEMENTED`)
| Capability | Current Status | Findings & Required Additions |
|---|---|---|
| FastAPI server inference | `VERIFIED` | `/api/v1/predict/{image,frame,sequence}` work via `RecognitionService` + `EnginePool`. |
| Versioned request/response schemas | `PARTIALLY IMPLEMENTED` | Request bodies strictly validated (`ConfigDict(extra="forbid")`); responses typed loosely as `dict[str, Any]` (`schemas.py#L16`) — needs explicit versioned `PredictionEnvelopeV2` schema. |
| Model selection & compat validation | `PARTIALLY IMPLEMENTED` | `?engine=` selects family (`landmark_core`, `landmark_ml`, `landmark_temporal`, `asl_cnn`), **missing** explicit `modelId`, `modelVersion`, `languagePackId`, and `featureSchemaHash` validation between client and server. |
| Authenticated API communication | `PARTIALLY IMPLEMENTED` | Static `SIGNARY_OPERATOR_TOKEN` covers `/dataset/*` only; live inference routes are unauthenticated (needs JWT/OAuth per-user auth & rate limiting for multi-user cloud access). |

### Offline Execution Readiness (`NOT IMPLEMENTED`)
| Required Offline Component | Current Status | Exact Implementation Gap |
|---|---|---|
| Local camera capture | `VERIFIED` (browser) | `useCamera` uses browser `getUserMedia` (no server required once web shell loads), though Tauri WebView2 / Android Capacitor require OS permission bridges. |
| Local hand detection & landmarks | `NOT IMPLEMENTED` | `HandDetector` runs solely in Python `.venv` inside backend FastAPI process; frontend cannot extract 21 hand landmarks without calling `/api/v1/predict/*`. |
| Local inference without network | `NOT IMPLEMENTED` | `LandmarkCoreClassifier` (`12` rules) exists only in Python; `landmark_ml` and `landmark_temporal` serialize via Python `pickle`. |
| Local model install & verification | `NOT IMPLEMENTED` | Models are static backend assets (`backend/models/`). Browser has zero cache (`IndexedDB`/`OPFS`), zero Ed25519 signature validation, and zero SHA-256 verification client-side. |
| Local transcript handling | `VERIFIED` | `transcript.ts` & `useTranscript.ts` run `100%` in browser RAM (`useSpeech.ts` triggers local `window.speechSynthesis` if OS voices installed; offline native TTS adapters needed for reliability). |
| Reconnect synchronisation | `NOT IMPLEMENTED` | No client operation outbox, HLC sequence stamps, conflict resolver, or remote-revocation polling exists. |

---

## 2. Two-Stage On-Device Inference Design Requirement

Signary's recognition architecture separates naturally into **two distinct inference stages**:
1. **Stage A — Hand Landmark Detection (`~7.8 MB` CNN/BlazePalm + HandLandmarker):** Maps RGB pixels -> `21 × 3` keypoints + handedness. Google distributes canonical **`hand_landmarker.task`** (which Signary already bundles at `backend/models/mediapipe/hand_landmarker.task` under **Apache-2.0**!).
2. **Stage B — Pose Normalization + Classification (`< 50 KB` rules or small tabular/sequence classifier):** Converts `21 × 3` landmarks (or dual-hand `16–24` frame windows) -> geometric/kinematic feature vectors -> probabilities + rejection gates.

Trying to replace Stage A (`hand_landmarker.task`) with a custom detector would waste months of computer-vision R&D and fracture cross-platform parity. Therefore, Stage A MUST use **MediaPipe Tasks (`HandLandmarker`)** across all runtimes, while Stage B must pick one universal, non-`pickle` portable model runtime!

---

## 3. Inference Runtime Evaluation Matrix (Phase C Requirement)

| Dimension | **MediaPipe Tasks** *(Detection Stage A)* | **ONNX Runtime (`onnxruntime` / `-web` / `-android`)** | **LiteRT (ex-TFLite)** *(Web/Desktop/Android)* | **Existing Python (`sklearn` pickle + Keras)** |
|---|---|---|---|---|
| **Primary Role** | 21-pt hand detection & tracking across frames | Portable Stage-B classification (static ML & temporal neural/sklearn graphs) | Neural image / sequence execution (TFLite FlatBuffers) | Server-only Python legacy/research execution |
| **Windows Support** | Strong (`mediapipe` Python server; `@mediapipe/tasks-vision` WASM+WebGL inside Tauri WebView2) | **Excellent:** Native C++/Rust/Python (`ort` / `onnxruntime-sys` in Tauri) + `onnxruntime-web` (WASM/WebGPU) | **Good:** Native C++/Python + `@litertjs/core` (WebGPU/WASM), fewer desktop Rust/C# `.pkl`-converter idioms | Poor offline UX (requires shipping ~1–2 GB embedded Python + TF/sklearn env) |
| **Android Support** | **First-class:** `com.google.mediapipe:tasks-vision` native GPU/XNNPACK delegate | **First-class:** `com.microsoft.onnxruntime:onnxruntime-android` (CPU + NNAPI/XNNPACK EP) | **First-class:** `com.google.ai.edge.litert:litert` (XNNPACK/GPU/NPU) | **Infeasible** natively in APK without heavy Chaquopy/Python runtime |
| **Model Compatibility** | Executes `hand_landmarker.task` directly (already in repo!) | Exports `ExtraTrees`, `RandomForest`, `SVC`, `MLP` via `skl2onnx` **AND** PyTorch/Keras sequence models (LSTM/GRU/TCN/Transformer) via `.onnx` | Excels for Keras/TF/PyTorch neural nets, **cannot directly convert `sklearn` `RandomForest` / `ExtraTrees` / `SVC`** cleanly without manual rewrites! | Incompatible outside Python; `pickle.load` introduces **arbitrary code execution risk** |
| **CPU & Memory Footprint** | ~`8 MB` model; WASM/GPU mode runs real-time (`15–30 fps` vs server `~1.1s` HTTP JPEG roundtrip) | Very low (~`5–15 MB` runtime overhead with `.ort`/trimmed web WASM; `< 1 MB` tabular/temporal models) | Low (`~5–10 MB` XNNPACK native mobile); moderate WebGPU WASM bundle | Heavy (`tensorflow==2.22.0` + `sklearn` = hundreds of MB RAM/disk) |
| **Hardware Acceleration** | WebGL/WebGPU in browser/WebView2; Android GPU delegate | Windows DirectML / WebGPU / WASM SIMD; Android NNAPI / XNNPACK | Windows XNNPACK/WebGPU; Android GPU / vendor NPU | Server GPU optional; CPU-bound currently in Windows `.venv` |
| **Conversion Effort** | Zero (`hand_landmarker.task` already matches upstream spec!) | **Low:** `skl2onnx.to_onnx(pipeline, float32[1, D])` + Parity assertion on saved vectors | **High for Signary's current `sklearn` trees/SVMs** (`ExtraTrees`, `RandomForest`, `SVC` lack official TFLite converters) | Zero on server, **impossible on Android/Browser** |
| **Maintenance Burden** | Low — Google maintains upstream `tasks-vision` packages across Web/Android/Python | **Low** — single `.onnx` artifact format runs identically in Python server, Tauri, Web & Android | High dual-format burden if keeping `sklearn` offline/server training alongside TF conversion | High — requires Python C-extension builds per OS |
| **License** | **Apache-2.0** (`mediapipe` + `hand_landmarker.task`) | **MIT License** (`onnxruntime`, `onnxruntime-web`, `onnxruntime-android`); **Apache-2.0** (`skl2onnx`) | **Apache-2.0** | Mixed (`MIT`/`BSD`/`Apache-2.0`); risky security surface on user uploads |
| **Existing Repo Compatibility** | Repo ALREADY uses `mediapipe==1.3.0` + `hand_landmarker.task` (`7.82 MB`) | Installs cleanly in existing Python `requirements.txt` (`skl2onnx` + `onnxruntime`) and Vite `onnxruntime-web` without removing TF/sklearn | `backend/.venv` uses TF `2.22.0`, **but `model.tflite` does NOT exist on disk** (`third_party_notices`) & sklearn ML cannot export easily | Existing `train_landmark.py` & `train_temporal.py` emit `.pkl` (`model_registry.py`) |

---

## 4. Recommended Inference Architecture & Rejected Alternatives (`PROPOSED DESIGN`)

### Verdict: Dual-Standard Architecture (**MediaPipe Tasks** + **ONNX Runtime** + **Portable Deterministic Rules**)

1. **Detection (`Stage A`):** Keep **`MediaPipe Tasks HandLandmarker` (`hand_landmarker.task`, Apache-2.0)** everywhere:
   - Web & Tauri Desktop (Windows): `@mediapipe/tasks-vision` inside WebWorker (`RunningMode.VIDEO` for camera streams -> removes `~1.1s` HTTP latency bottleneck!; `RunningMode.IMAGE` for static uploads).
   - Android (Capacitor): Native Kotlin plugin backed by `com.google.mediapipe:tasks-vision` (processing CameraX frames natively without base64/bridge bottleneck) or WebGL WASM fallback.
   - Server Online API (`/api/v2/predict/*`): Retain Python `EnginePool` MediaPipe `HandLandmarker` **only** as an optional fallback for thin clients uploading raw images, while letting offline/hybrid clients extract landmarks locally (`0` video pixels need to leave the device when signing!).
2. **Feature Extraction & Deterministic Core (`Stage B1`):** Maintain parity implementations of `landmark_features.py` (`79-dim`), dual-hand temporal kinematics, and `landmark_core` rules in **both Python and TypeScript** validated continuously against a canonical JSON test fixture corpus (`cosine/L2 error < 1e-5`).
3. **Trained User & Temporal Models (`Stage B2`):** Standardize **`.onnx`** as Signary's sole distributable model format executed via **ONNX Runtime (`onnxruntime` / `onnxruntime-web` / `onnxruntime-android` / Rust `ort` in Tauri)**:
   - Safely eliminates **`pickle.load()` remote code execution risk** for shared/submitted models.
   - Converts Signary's current `scikit-learn` (`ExtraTrees`, `RandomForest`, `SVC`, `MLP`) training pipelines directly via **`skl2onnx`** (`Apache-2.0`) AND cleanly scales later to PyTorch/Keras temporal sequence neural models (TCN, GRU, Transformer) without changing runtime distribution or signing!

### Alternatives Explicitly Rejected (With Evidence)
- **Rejected — Shipping Python + `scikit-learn` + `pickle` inside Windows/Android installers:** Unacceptable binary bloat (`> 500 MB`), non-starter on Android without bespoke runtime wrappers, and unsafe for user-submitted models due to `pickle` arbitrary code execution.
- **Rejected — LiteRT (`TFLite`) as the primary Stage-B runtime:** Signary's existing trainable classifiers (`train_landmark.py` & `train_temporal.py`) rely heavily on `scikit-learn` tree ensembles and SVMs (`ExtraTrees`, `RandomForest`, `LinearSVC`), which lack direct `sklearn -> TFLite` conversion (`model.tflite` doesn't even exist on disk for `signary-cnn-v1`). Admitting user custom gestures via small-data `ExtraTrees`/MLP exports trivially to `.onnx` via `skl2onnx` today while keeping the door open for deep temporal `.onnx` neural networks later.
- **Rejected — Keeping server-only `HTTP POST /predict/frame` for desktop/mobile camera streams:** Creates `~1.0–1.2s` CPU latency per frame (`PRODUCT_REQUIREMENTS.md`), consumes continuous bandwidth, breaks completely offline, and uploads pixel frames instead of privacy-preserving geometric landmarks.

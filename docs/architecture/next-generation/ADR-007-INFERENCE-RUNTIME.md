# ADR-007: Portable Cross-Platform Inference Runtime Selection

- **Status:** `Proposed` *(Draft recommendation — awaiting owner approval)*

## 1. Context
Signary currently runs Stage-A detection via Python `mediapipe==1.3.0` (`hand_landmarker.task`) and Stage-B classification via deterministic geometric Python rules (`landmark_core`), pickled `sklearn` (`landmark_ml` / `landmark_temporal`), and quarantined Keras/NumPy CNN (`signary-cnn-v1`). Target expansion spans Web, Windows (Tauri 2), and Android (Capacitor) offline and online.

## 2. Problem
Python + `scikit-learn` + `pickle` cannot execute inside web browsers, Tauri WebView2 without shipping Python, or native Android apps cleanly. Meanwhile, shipping incompatible runtimes per OS creates parity bugs between training, server, desktop, and mobile.

## 3. Options Considered
1. **Embed CPython + `sklearn` into Windows & Android installers:** `> 500 MB` binaries, severe Android complexity, unmitigated pickle security exposure.
2. **LiteRT (`TFLite`) for both Stage A & Stage B:** Strong for Keras neural models on Android, **weak for Signary's `sklearn` tree/SVM pipelines (`ExtraTrees`, `RandomForest`, `SVC`)** lacking trivial official TFLite converters.
3. **MediaPipe Tasks (`HandLandmarker`) + ONNX Runtime (`ORT`) + Portable Deterministic Rules (`TS/Python`):** Use Apache-2.0 `MediaPipe Tasks` across Web (`@mediapipe/tasks-vision`), Android (`tasks-vision`), and Python (`hand_landmarker.task` already bundled!) for Stage A, paired with MIT-licensed **ONNX Runtime (`onnxruntime`, `onnxruntime-web`, `onnxruntime-android`)** for all `.onnx`-exported ML/temporal models (`skl2onnx` + PyTorch) and lightweight deterministic rules in `core/`.

## 4. Recommended Decision
Adopt **Option 3 (MediaPipe Tasks + ONNX Runtime + Portable Rules)** across Web, Windows Tauri 2, Android Capacitor, and FastAPI.

## 5. Consequences
- Positive: One `.onnx` package serves Python servers, Windows desktops, web browsers, and Android seamlessly; eliminates `.pkl` code-execution risks; cuts Windows camera latency cleanly via MediaPipe `VIDEO` worker mode.
- Negative: Requires adding `skl2onnx` + `onnxruntime` to `backend/requirements.txt` and bundling local WASM + `hand_landmarker.task` inside offline clients.

## 6. Security Implications
- Enforces standard ONNX operator allowlists (`ai.onnx`, `ai.onnx.ml`); zero native Python code deserialization across client devices.

## 7. Dependencies
- `ADR-001` (Shared contract), `ADR-005` (Signed `.onnx` packages), `M1`, `M6`, `M8`.

## 8. Verification Criteria
- Cross-runtime verification confirms `max |py_prob - onnx_web_prob| < 1e-4` and identical rejection codes offline (`Gate G3`).

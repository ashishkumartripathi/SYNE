# ADR-002: Hybrid Online / Offline Execution Model

- **Status:** `Proposed` *(Draft recommendation — awaiting owner approval)*

## 1. Context
Today every live webcam frame (`<= 640px` JPEG in [`frontend/src/lib/useRecognition.ts`](../../../frontend/src/lib/useRecognition.ts)) uploads over HTTP to FastAPI `EnginePool` (`N=2`, `RunningMode.IMAGE` in [`hand_detector.py`](../../../backend/app/vision/hand_detector.py)), causing `~1,028–1,176 ms` latency and 100% failure offline.

## 2. Problem
Signary must support instantaneous live offline signing on Web/Windows/Android while retaining server-backed online recognition for thin browsers, heavy cloud experiments, and fallback uploads.

## 3. Options Considered
1. **Online-Only FastAPI Inference:** Fails offline, hits `~1s` server CPU bottleneck, and sends raw video frames across the network.
2. **Offline-Only Native Logic:** Forces multi-engine packaging into browsers without server option for large experimental models.
3. **Local-First Hybrid Orchestrator:** Execute hand detection (`MediaPipe Tasks VIDEO mode`) and signed `.onnx`/deterministic classification locally on-device by default whenever local runtime + verified bundle exist, seamlessly delegating to online `/api/v2/predict/{landmarks,image}` when thin clients prefer server execution or large server-only models are selected.

## 4. Recommended Decision
Adopt **Option 3 (Local-First Hybrid Orchestrator)** with identical `RecognitionRuntime` interfaces wrapping `OfflineRecognitionAdapter` (default when bundle installed) and `OnlineRecognitionAdapter`.

## 5. Consequences
- Positive: Cuts per-frame live latency sharply (`<= 33 ms` local tracker vs `~1.1s` HTTP), works in airplane mode, and keeps camera pixels strictly on device.
- Negative: Client ships MediaPipe `.wasm` + `hand_landmarker.task` (`~8 MB`) locally; mobile low-end GPUs require performance profiling (`M8`).

## 6. Security Implications
- Eliminates network transmission of user camera pixels during normal signing; requires Ed25519 signature verification before loading downloaded offline bundles.

## 7. Dependencies
- `ADR-001` (Contract), `ADR-005` (Signed packages), `ADR-007` (MediaPipe + ONNX Runtime).

## 8. Verification Criteria
- Airplane-mode Chromium & native device tests confirm zero CDN calls, live recognition + Confirm + speech work offline (`Gate G8`), and feature parity matches server Python (`Gate G3`).

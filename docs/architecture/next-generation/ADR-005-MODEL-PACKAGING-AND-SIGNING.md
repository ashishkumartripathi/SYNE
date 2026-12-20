# ADR-005: Portable Model Packaging, Manifest Schema & Cryptographic Signing

- **Status:** `Proposed` *(Draft recommendation — awaiting owner approval)*

## 1. Context
Trained ML models in [`backend/training/train_landmark.py`](../../../backend/training/train_landmark.py) and `train_temporal.py` currently serialize as Python **`pickle` (`model.pkl`)**, and [`model_registry.py`](../../../backend/app/model_registry.py) stores only raw SHA-256 digests in local `registry.json`.

## 2. Problem
Python `pickle` files allow arbitrary code execution on deserialization (fatal for user-submitted or community-shared models), fail completely outside Python (Android/Browser), and SHA-256 hashes inside an unsigned manifest fail to authenticate package origin against MITM or local disk tampering.

## 3. Options Considered
1. **Continue distributing `.pkl` + SHA-256:** Unsafe RCE exposure and impossible offline across Web/Android.
2. **Zip archives containing custom Python inference scripts:** Even worse arbitrary code execution risk.
3. **Signed Immutable `.onnx` Package Bundles (`manifest.json` + `model.onnx` + `signature.ed25519`):** Non-executable ONNX computational graphs checked against an operator allowlist, bundled with explicit `featureSchemaHash`, `languagePackId`, `classes`, `thresholds`, `license`, and `sha256`, cryptographically signed by Signary's Ed25519 release/sync key.

## 4. Recommended Decision
Adopt **Option 3 (Ed25519-Signed `.onnx` Package Bundles)** and strictly deprecate loading `.pkl` across trust boundaries.

## 5. Consequences
- Positive: Eliminates pickle RCE vulnerabilities, authenticates downloaded/cached bundles offline via WebCrypto/Rust/Kotlin without network calls, and enables clean revocation lists.
- Negative: Requires `skl2onnx` export verification during training and secure Ed25519 key management/rotation procedures on the backend.

## 6. Security Implications
- Rejects zip-slip paths cleanly during package extraction; checks ONNX opset/operator whitelist before inference; enforces revocation checks on reconnect (`M5` / `M6`).

## 7. Dependencies
- `ADR-007` (ONNX Runtime), `ADR-004` (Publication review trigger for public signing), `M1`/`M5`.

## 8. Verification Criteria
- Negative security tests confirm forged signatures, modified bytes inside `model.onnx`, unauthorized `.onnx` custom operators, and `.pkl` uploads fail hard before loading (`Gate G7`).

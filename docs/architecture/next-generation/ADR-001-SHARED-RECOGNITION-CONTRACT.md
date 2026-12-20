# ADR-001: Shared Recognition Contract (`PredictionEnvelopeV2`)

- **Status:** `Proposed` *(Draft recommendation — awaiting owner approval)*

## 1. Context
Signary currently validates HTTP inputs strictly via Pydantic (`FrameRequest`, `ImageUrlRequest`, `SequenceRequest` with `ConfigDict(extra="forbid")` in [`backend/app/schemas.py`](../../../backend/app/schemas.py)) while returning untyped `dict[str, Any]` (`PredictResponse`), leading to frontend TypeScript drift (`HandInfo.hands` omitted in `frontend/src/lib/types.ts`, confidence floor copy mismatch `0.55` vs `0.62`).

## 2. Problem
In a hybrid Online/Offline system with desktop and mobile clients, HTTP FastAPI inference and local client-side ONNX/geometric rules must produce structurally identical outputs so `ConfirmationCard`, `RecognitionPanel`, `TranscriptPanel`, and logging operate seamlessly across online/offline switches.

## 3. Options Considered
1. **Keep ad-hoc `dict[str, Any]` responses and translate inside UI components:** High drift risk between Python and JS runtimes.
2. **Adopt Protobuf/gRPC binary schemas across all client/server boundaries:** Adds build toolchain complexity (`protoc`) unnecessary for Signary's modest REST/WASM footprint.
3. **Versioned JSON Schema + Dual Pydantic v2 / TypeScript Contract (`PredictionEnvelopeV2`):** Define canonical JSON Schema + shared golden fixtures enforcing `modelFamily`, `handCount`, `hands[]`, `confidence`, `margin`, `rejectionCode`, `predictionCategory`, `languagePackId`, `mirroredInput`, and `executionLocation` (`"server"` | `"local"`).

## 4. Recommended Decision
Adopt **Option 3 (Versioned `PredictionEnvelopeV2` with `schemaVersion: 2`)** checked cleanly against shared golden test vectors while retaining backward compatibility adapters on `/api/v1/predict/*`.

## 5. Consequences
- Positive: UI/Confirmation logic cannot tell whether inference ran locally offline or remotely online; eliminates `ARC-04` type drift.
- Negative: Requires maintaining paired updates when introducing new telemetry fields.

## 6. Security Implications
- Enforces `extra="forbid"` cleanly on both incoming landmark arrays and server payloads; explicit `mirroredInput: boolean` stops spoofed/inverted handedness guesses.

## 7. Dependencies
- Foundational prerequisite (`M0`) for `M1`, `M2`, `M6`, and `M7`.

## 8. Verification Criteria
- 100% of `>= 50` golden JSON vectors parse and serialize identically across Python Pydantic `tests/` and TypeScript `vitest` contract suites (`Gate G2`).

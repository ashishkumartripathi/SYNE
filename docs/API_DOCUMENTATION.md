# Signary — API Documentation

Last reconciled: **2026-12-06** on `feature/signary-3d-experience` against [`backend/app/routes.py`](../backend/app/routes.py), [`backend/app/dataset_routes.py`](../backend/app/dataset_routes.py), [`backend/app/schemas.py`](../backend/app/schemas.py), [`backend/app/main.py`](../backend/app/main.py), and [`frontend/src/lib/api.ts`](../frontend/src/lib/api.ts).

- **Framework / Origin:** FastAPI (`app.main:app`) served by Uvicorn (default `http://127.0.0.1:8000`)
- **API Prefix:** `/api/v1` (plus `/api` index, `/api/docs`, `/api/openapi.json`, `/docs`, `/docs/{filename}`, `/LICENSE`, and SPA fallback `GET`/`HEAD /{full_path:path}`)

---

## 1. Error Envelope

Domain exceptions (`InvalidRequest` 400, `Forbidden` 403, `NotFound` 404, `ConflictError` 409, `PayloadTooLarge` 413, `UnsupportedMediaType` 415, `InferenceBusy`/`ModelUnavailable` 503) return `ErrorEnvelope`:
```json
{
  "error": {
    "code": "dataset_capture_disabled",
    "message": "Human-readable explanation without internal paths or stack traces.",
    "requestId": "uuid-or-null"
  }
}
```
Malformed request bodies or Pydantic `ConfigDict(extra="forbid")` violations return HTTP `422` (`code: "validation_error"` with up to 5 sanitized field details). Unhandled errors return HTTP `500` (`internal_error`).

---

## 2. Public Metadata, Health & Static Asset Endpoints

| Method | Path | Auth | Request Schema | Response Schema | Error Responses | Side Effects | Feature Flag / Dependency |
|---|---|---|---|---|---|---|---|
| `GET` | `/api/v1/health` | Public | None | `{status, version, uptimeSeconds, checks, defaultEngine, model, engines}` | `500` unexpected | None | Startup initializes `ModelRegistry` & `EnginePool` |
| `GET` | `/api/v1/gestures` | Public | Query `engine`: `landmark_core \| landmark_temporal \| asl_cnn \| None` | `landmark_core`: 12 gestures + `referenceVocabulary19` + `capabilityRegistry`; `landmark_temporal`: 19 reference items + `activeTemporalClasses` + `capabilityRegistry`; `asl_cnn`/omitted: 29 CNN labels + 12 `coreGestures` | **`400 invalid_request`** if unknown engine (including **`landmark_ml`** — open `ARC-06`) | None | Requires `service._registry` for temporal active labels |
| `GET` | `/api/v1/model/info` | Public | None | `{model, defaultEngine, engines: {landmark_core, landmark_ml, landmark_temporal, asl_cnn}, decisionPolicy, runtime}` | `503` if no default model loaded | None | Reads `ModelRegistry` & `TemporalRecognizer` |
| `GET` | `/api/v1/models` | Public | None | `{schemaVersion, active, activeByEngine, history, models[]}` (`ModelRegistry.as_public_manifest`) | `503` if registry unavailable | None | Reads `backend/models/registry.json` |
| `GET`, `HEAD` | `/{full_path:path}` | Public | Path lookup inside `SIGNARY_STATIC_DIR` | Static file (`200`, e.g. `/models/michelle.glb` -> `application/octet-stream`) or SPA `index.html` fallback (`200 text/html`) | `404` on `/api*` or missing SPA build | None | Requires `SIGNARY_STATIC_DIR` (`backend/frontend_dist/`) |

---

## 3. Inference Endpoints (Zero Disk Retention)

All `/api/v1/predict/*` handlers process uploads, webcam frames, and sequences strictly in RAM with zero sample persistence.

| Method | Path | Auth | Request Schema | Response Schema | Error Responses | Side Effects | Feature Flag / Dependency |
|---|---|---|---|---|---|---|---|
| `POST` | `/api/v1/predict/frame` | Public | Query `engine` optional (`landmark_core \| landmark_ml \| asl_cnn`); Body `FrameRequest` (`extra="forbid"`, `image` >=32 chars base64/data URI, `capturedAt?`, `includePreview?`, `confidenceThreshold?` `[0.2, 0.99]`, `marginThreshold?` `[0.0, 0.99]`, `engine?`) | `PredictResponse`: `{status, predictionCategory, gesture, confidence, margin, rejection, alternatives, hand, frame, timing, source:"frame", model, modelWarning?, debugPreview?}` | `400`, `413` (`max_frame_bytes=3MB` / `max_base64_chars=12MB`), `415`, `422`, `500` `inference_failed`, `503` `inference_busy`/`model_unavailable` | In-memory logging only (no images/landmarks persisted) | MediaPipe `EnginePool`; `landmark_ml` requires promoted local model |
| `POST` | `/api/v1/predict/image` | Public | Query `engine` optional; `multipart/form-data` (`file` or `image`, optional `includePreview`, `engine`) OR `application/json` `ImageUrlRequest` (`extra="forbid"`: `imageBase64`, `includePreview?`, `engine?`) | `PredictResponse` (`source:"image"`) | `400`, `413` (`max_upload_bytes=8MB`), `415` (non-PNG/JPEG/WEBP/BMP or GIF), `422`, `500`, `503` | In-memory logging only | MediaPipe `EnginePool` |
| `POST` | `/api/v1/predict/sequence` | Public | Body `SequenceRequest` (`extra="forbid"`): either batch `frames` (`1..32` `{image, timestampMs}` items) OR streaming `sessionId` (`[a-zA-Z0-9_-]{1,64}`) + `frame` + `timestampMs`; optional `windowSize` `[8,32]`, `resetBuffer`, thresholds, `engine` (`"landmark_temporal" \| null`, default `"landmark_temporal"`) | `PredictResponse` + `windowStats` (`frameCount`, `validHandFrames`, `twoHandFrames`, `durationMs`, `motionMagnitude`, `primarySpeedRms`, `boundaries`), `source:"sequence"`, `predictionCategory`, `modelWarning` when untrained | `400 invalid_request` (e.g. non-monotonic timestamps / unsupported engine / empty input), `413`, `415`, `422`, `503` | Appends/evicts frames in RAM inside `SessionBufferStore` (`max_sessions=64`, `max_age_ms=2500`, `max_gap_ms=900`) | Active `TemporalFoundationRecognizer` fail-closed (`usable=false`, `trained=false`) unless temporal model promoted |
| `DELETE` | `/api/v1/predict/sequence/{session_id}` | Public | Path `session_id` matching `^[a-zA-Z0-9_-]{1,64}$` | `{"cleared": true, "sessionId": "..."}` | `400` if invalid `session_id` pattern | Clears `session_id` ring buffer in RAM (`ARC-05`) | Same-origin SPA/Vite; note default `CORSMiddleware` only lists `GET, POST, OPTIONS` |

---

## 4. Operator-Gated Dataset, Governance & Model Administration Endpoints

Implemented in [`backend/app/dataset_routes.py`](../backend/app/dataset_routes.py) and protected on every request by `Depends(require_operator_access)`:
- If `SIGNARY_ENABLE_DATA_CAPTURE=false` (default): returns **`403 dataset_capture_disabled`** without creating `data_dir`.
- If `SIGNARY_ENABLE_DATA_CAPTURE=true` and `SIGNARY_OPERATOR_TOKEN` is set: requires `Authorization: Bearer <token>` (`hmac.compare_digest`), else **`403 operator_auth_required`**.
- If `SIGNARY_ENABLE_DATA_CAPTURE=true` and `SIGNARY_OPERATOR_TOKEN` is empty: allows direct loopback clients (`127.0.0.1`, `::1`, `localhost`, `testclient`) without `X-Forwarded-For`/`Forwarded` headers, else **`403 operator_auth_required`**.

| Method | Path | Request Schema | Response Schema | Key Errors | Side Effects |
|---|---|---|---|---|---|
| `GET` | `/api/v1/dataset` | None | `{"datasets": DatasetSummary[]}` | `403` | Appends `dataset_accessed` audit event |
| `GET` | `/api/v1/dataset/{dataset_id}` | Path `dataset_id` | `{dataset_id, path_exists, total_samples, class_counts, subject_count, recent_samples}` | `400`, `403`, `404` | Appends `dataset_accessed` audit event |
| `POST` | `/api/v1/dataset/samples` | `SampleCaptureRequest` (`extra="forbid"`: `dataset_id`, `label`, `subject_id`, `session_id`, `consent_granted`, `consent_purpose`, `consent_version`, `allow_reconsent`, `allow_duplicates`, optional `lighting/background/distance_tag`, `image_base64`) | `{"saved": {...}}` (`201`) | `400`, `403 consent_required` / purpose error, `409 duplicate_image`/`near_duplicate_pose`, `413`, `415`, `422` | Saves image + manifest landmarks under `SIGNARY_DATA_DIR`; logs audit event |
| `GET` | `/api/v1/dataset/consent/policy` | None | Structured privacy, consent separation & retention policy dict | `403` | Audit log (operator access) |
| `GET` | `/api/v1/dataset/consent/{subject_id}` | Path `subject_id`, optional query `dataset_id` | `{...subject consent status...}` | `400`, `403` | Audit log |
| `POST` | `/api/v1/dataset/consent/grant` | `ConsentGrantRequest` (`extra="forbid"`: `subject_id`, `purpose`, `consent_version`, `dataset_id`, `consent_granted`, `allow_reconsent`) | `{"consent": {...}}` (`201`) | `400` PII/un-enrolled, `403 product_use_cannot_authorize_dataset`, `422` | Appends consent grant to ledger + audit log |
| `POST` | `/api/v1/dataset/consent/withdraw` | `ConsentWithdrawRequest` (`extra="forbid"`: `subject_id`, `dataset_id?`, `purpose?`, `reason`, `delete_existing_data`, `delete_participant_profile`) | `{withdrawal, deletion, temporal_deletion, profile_deleted}` | `400`, `403`, `422` | Withdraws consent, optionally cascades delete across static & temporal stores/profile, logs audit event |
| `GET` | `/api/v1/dataset/participants` | Optional query `dataset_id` | `{"participants": [...]}` | `400`, `403` | Audit log |
| `POST` | `/api/v1/dataset/participants` | `ParticipantEnrollRequest` (`extra="forbid"`: `participant_id`, `preferred_hand`, `signer_proficiency`, `language_experience`, `protocol_version`) | `{"participant": {...}}` (`201`) | `400` PII rejected, `403`, `422` *(see §6)* | Enrolls pseudonymous participant (zero PII) + audit log |
| `GET` | `/api/v1/dataset/participants/{participant_id}` | Path `participant_id`, optional query `dataset_id` | `{participant, consent}` | `400`, `403`, `404 participant_not_found` | Audit log |
| `DELETE` | `/api/v1/dataset/{dataset_id}/samples/{sample_id}` | Paths `dataset_id`, `sample_id` | `{"deleted": {...}}` | `400`, `403`, `404` | Deletes static image + manifest entry + audit log |
| `DELETE` | `/api/v1/dataset/subjects/{subject_id}` | Path `subject_id`, query `dataset_id?`, `delete_profile` | `{"deleted": {...}}` | `400`, `403` | Cascading delete across static + temporal samples & optional profile |
| `POST` | `/api/v1/dataset/sessions` | `SessionCreateRequest` (`extra="forbid"`: `dataset_id`, `participant_id`, `vocabulary_id`, `sign_language`, `language_variety?`, `consent_purpose`, `protocol_version`, `recording_metadata?`, `session_id?`) | `{"session": {...}}` (`201`) | `400`, `403` missing/withdrawn consent, `422` | Creates temporal session record + audit log |
| `POST` | `/api/v1/dataset/sessions/{session_id}/complete` | Path `session_id`; `SessionCompleteRequest` (`dataset_id`, `status`) | `{"session": {...}}` | `400`, `403`, `404`, `422` | Locks session summary + audit log |
| `GET` | `/api/v1/dataset/sessions` | Query `dataset_id` (required) | `{"dataset_id": ..., "sessions": [...]}` | `400`, `403`, `422` | Audit log |
| `GET` | `/api/v1/dataset/sessions/{session_id}` | Path `session_id`, query `dataset_id` | `{"session": {...}}` | `400`, `403`, `404 session_not_found` | Audit log |
| `POST` | `/api/v1/dataset/temporal/detect-frame` | `TemporalDetectFrameRequest` (`extra="forbid"`: `image_base64`) | `{frame_width, frame_height, detected, hand_count, hands[{handedness, score, landmarks}]}` | `400`, `413`, `415`, `422`, `503 inference_busy` | In-memory 3D multi-hand landmark extraction only |
| `POST` | `/api/v1/dataset/temporal/samples` | `TemporalSampleCreateRequest` (`extra="forbid"`: `dataset_id`, `session_id`, `participant_id`, `sign_id`, `vocabulary_id`, `sign_language`, `consent_purpose`, `frames[]`, etc.) | `{"sample": {...}}` (`201`) | `400`, `403`, `409` near/exact duplicate, `422` | Stores quality-validated 3D sequence + updates session + audit log |
| `GET` | `/api/v1/dataset/temporal/{dataset_id}/samples` | Query `annotation_status?`, `sign_id?` | `{dataset_id, samples[]}` | `400`, `403` | Audit log |
| `GET` | `/api/v1/dataset/temporal/{dataset_id}/samples/{sample_id}` | Query `include_frames` (`bool`) | `{sample}` | `400`, `403`, `404` | Audit log |
| `DELETE` | `/api/v1/dataset/temporal/{dataset_id}/samples/{sample_id}` | Paths `dataset_id`, `sample_id` | `{deleted}` | `400`, `403`, `404` | Deletes temporal sample + audit log |
| `POST` | `/api/v1/dataset/temporal/{dataset_id}/samples/{sample_id}/annotate` | `SampleAnnotateRequest` (`extra="forbid"`: `target_status`, `source`, `annotator_id?`, `verifier_id?`, `dominant_hand?`, `rejection_reason?`, etc.) | `{sample}` | `400`, `403`, `422` | Enforces distinct-verifier workflow + audit log |
| `POST` | `/api/v1/dataset/temporal/{dataset_id}/split` | `ParticipantSplitRequest` (`extra="forbid"`) | `{"split": sanitized_summary}` | `400`, `422 insufficient_participants`, `403` | Computes participant-disjoint split diagnostics + audit log |
| `GET`, `POST` | `/api/v1/dataset/temporal/{dataset_id}/versions` | `GET`: none; `POST`: `DatasetVersionCreateRequest` (`extra="forbid"`) | `{dataset_id, versions}` / `{version}` (`201`) | `400`, `403`, `409`, `422` | Writes immutable SHA-256 version manifest + audit log |
| `GET` | `/api/v1/dataset/temporal/{dataset_id}/versions/{version_id}` | Paths `dataset_id`, `version_id` | `{manifest, validation}` | `400`, `403`, `404` | Validates version SHA-256 & withdrawal status |
| `GET` | `/api/v1/dataset/temporal/{dataset_id}/evaluation-ready` | Query `version_id?` | Evaluation readiness manifest | `400`, `403`, `404` | Read-only check without training |
| `POST` | `/api/v1/dataset/{dataset_id}/train` | `TrainRequest` (`min_test_f1`, `auto_promote`) | `{validated, auto_promoted, metrics, model}` (`201`) | `400`, `403`, `422` | Trains `landmark_ml`, writes artifact, optionally promotes if validated |
| `POST` | `/api/v1/dataset/temporal/{dataset_id}/train` | `TemporalTrainRequest` (`min_test_macro_f1`, `min_class_f1`, `auto_promote`, `seed`) | `{validated, auto_promoted, metrics, model}` | `400`, `403`, `422`, `503` | Runs participant-disjoint `train_temporal_model` + audit log |
| `POST` | `/api/v1/dataset/retention/purge` | `RetentionPurgeRequest` (`retention_days?`, `dataset_id?`, `dry_run`) | Combined static & temporal purge counts | `400`, `403`, `422` | Deletes expired records if `dry_run=false` + audit log |
| `GET` | `/api/v1/audit/events` | Query `limit` (`1..500`, default `100`) | `{chainIntact, totalEvents, events[]}` | `403`, `422` | Verifies hash chain |
| `POST` | `/api/v1/models/{model_id}/promote` | Path `model_id` | `{promoted}` | `400` (`RegistryError`), `403` | Promotes validated model; blocks unusable/`failed_evaluation` |
| `POST` | `/api/v1/models/rollback` | `RollbackRequest` (`model_family`, default `"landmark_ml"`) | `{active}` | `400` (`RegistryError`), `403`, `422` | Restores prior validated model version in `registry.json` |

---

## 5. Contract Mismatch Investigation (`enrollParticipant`) & Unresolved Gaps

1. **`enrollParticipant` Frontend Type vs Backend Schema (`frontend/src/lib/api.ts#L213-L216` vs `backend/app/dataset_routes.py#L174-L182`):**
   - **Observed State:** `api.ts` types `enrollParticipant(payload: { participant_id: string; notes?: string })`. Meanwhile, `ParticipantEnrollRequest` defines `participant_id`, `preferred_hand`, `signer_proficiency`, `language_experience`, and `protocol_version` — **no `notes` field**, and sets `model_config = ConfigDict(extra="forbid")`.
   - **Verified Runtime Behavior:** Any caller sending `notes` is **rejected with HTTP `422` (`validation_error`, `Extra inputs are not permitted`)**, not accepted or ignored. Currently [`DatasetStudio.tsx#L223`](../frontend/src/pages/DatasetStudio.tsx#L223) only passes `{ participant_id: subjectId }`, so live UI enrollment succeeds, though existing tests in [`DatasetStudio.test.tsx`](../frontend/src/pages/DatasetStudio.test.tsx) mock `api` rather than asserting `notes` rejection end-to-end.
   - **Recommended Resolution:** Update `api.ts` (`enrollParticipant` signature) in a future code fix to match `ParticipantEnrollRequest` (`preferred_hand`, `signer_proficiency`, `language_experience`, `protocol_version`, removing `notes?`) rather than weakening backend Pydantic validation or accepting un-vetted free-text notes (which contradict zero-PII guarantees).
2. **`ARC-06` (`/api/v1/gestures?engine=landmark_ml`):** `backend/app/routes.py#L149-L150` rejects `engine=landmark_ml` with HTTP `400 invalid_request`; [`VocabularyStrip.tsx`](../frontend/src/app/VocabularyStrip.tsx) currently falls back to `landmark_core` client-side.
3. **`ARC-04` Partial Wire Types (`frontend/src/lib/types.ts`):** `HandInfo` omits optional `hands` and `VocabularyResponse` omits `capabilityRegistry`, handled via `as unknown as` casts in [`VocabularyShowcase.tsx`](../frontend/src/landing/sections/VocabularyShowcase.tsx).
4. **CORS `DELETE` Preflight Coverage (`backend/app/main.py#L101`):** `CORSMiddleware` configures `allow_methods=["GET", "POST", "OPTIONS"]`, omitting `DELETE` (unaffected under same-origin `:8000` serving or Vite `:5173` proxy, relevant only if deployed cross-origin).

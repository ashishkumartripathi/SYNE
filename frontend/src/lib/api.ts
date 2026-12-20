import { getBackendEndpointConfig } from '../platform'
import type {
  DatasetSummary,
  HealthResponse,
  ModelInfoResponse,
  ModelRegistryManifest,
  Prediction,
  RecognitionEngineName,
  VocabularyResponse,
} from './types'

/**
 * Resolves the active backend base URL dynamically per request:
 * - Web: same-origin by default (or VITE_API_BASE when configured)
 * - Windows / Android packaged wrappers: user-configured backend URL (or explicit build-time VITE_API_BASE)
 */
function resolveApiPath(path: string): string {
  const cfg = getBackendEndpointConfig()
  if (cfg.requiresExplicitConfig) {
    throw new ApiError(
      0,
      'backend_unconfigured',
      'No backend URL configured. Open Backend settings to connect to your SYNE FastAPI server.',
    )
  }
  return `${cfg.url}/api/v1${path}`
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly requestId?: string

  constructor(status: number, code: string, message: string, requestId?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.requestId = requestId
  }

  /** True when retrying the same request could plausibly succeed. */
  get retryable(): boolean {
    return this.status === 429 || this.status === 503 || this.status === 0
  }
}

interface RequestOptions {
  signal?: AbortSignal
  timeoutMs?: number
  operatorToken?: string
  engine?: RecognitionEngineName
  mirrored?: boolean
}

async function request<T>(path: string, init: RequestInit, options: RequestOptions = {}): Promise<T> {
  const { signal, timeoutMs = 15000, operatorToken } = options
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(new DOMException('timeout', 'TimeoutError')), timeoutMs)
  const onAbort = () => controller.abort(signal?.reason)
  signal?.addEventListener('abort', onAbort, { once: true })

  const headers = new Headers(init.headers)
  if (operatorToken) {
    headers.set('Authorization', `Bearer ${operatorToken}`)
  }

  let response: Response
  try {
    const targetUrl = resolveApiPath(path)
    response = await fetch(targetUrl, { ...init, headers, signal: controller.signal })
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (controller.signal.aborted && signal?.aborted) throw error
    if (controller.signal.aborted) {
      throw new ApiError(0, 'timeout', 'The recognition service did not respond in time.')
    }
    throw new ApiError(0, 'network_error', 'Cannot reach the recognition service.')
  } finally {
    window.clearTimeout(timer)
    signal?.removeEventListener('abort', onAbort)
  }

  if (!response.ok) {
    let code = 'http_error'
    let message = `Request failed with status ${response.status}.`
    let requestId: string | undefined
    try {
      const body = (await response.json()) as {
        error?: { code?: string; message?: string; requestId?: string }
      }
      if (body?.error) {
        code = body.error.code ?? code
        message = body.error.message ?? message
        requestId = body.error.requestId
      }
    } catch {
      /* non-JSON error body: keep the generic message */
    }
    throw new ApiError(response.status, code, message, requestId)
  }

  return (await response.json()) as T
}

export const api = {
  health(options?: RequestOptions): Promise<HealthResponse> {
    return request<HealthResponse>('/health', { method: 'GET' }, { ...options, timeoutMs: 4000 })
  },

  vocabulary(options?: RequestOptions): Promise<VocabularyResponse> {
    const qs = options?.engine ? `?engine=${encodeURIComponent(options.engine)}` : ''
    return request<VocabularyResponse>(`/gestures${qs}`, { method: 'GET' }, options)
  },

  modelInfo(options?: RequestOptions): Promise<ModelInfoResponse> {
    return request<ModelInfoResponse>('/model/info', { method: 'GET' }, options)
  },

  models(options?: RequestOptions): Promise<ModelRegistryManifest> {
    return request<ModelRegistryManifest>('/models', { method: 'GET' }, options)
  },

  /** Motion sequence streaming frame: appends one timestamped webcam frame to server sliding window. */
  predictSequenceStep(
    payload: {
      sessionId: string
      frame: string
      timestampMs: number
      windowSize?: number
      resetBuffer?: boolean
      engine?: RecognitionEngineName
      mirrored?: boolean
    },
    options?: RequestOptions,
  ): Promise<Prediction> {
    const seqEngine =
      payload.engine ?? options?.engine ?? 'landmark_temporal'
    return request<Prediction>(
      '/predict/sequence',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          sessionId: payload.sessionId,
          frame: payload.frame,
          timestampMs: payload.timestampMs,
          windowSize: payload.windowSize ?? 20,
          resetBuffer: payload.resetBuffer ?? false,
          engine: seqEngine,
          ...(payload.mirrored ?? options?.mirrored ? { mirrored: true } : {}),
        }),
      },
      { ...options, timeoutMs: 12000 },
    )
  },

  clearSequenceSession(sessionId: string, options?: RequestOptions): Promise<{ cleared: boolean }> {
    return request<{ cleared: boolean }>(
      `/predict/sequence/${encodeURIComponent(sessionId)}`,
      { method: 'DELETE' },
      options,
    )
  },

  /** Camera frame: base64 JPEG produced by the capture canvas. */
  predictFrame(image: string, options?: RequestOptions): Promise<Prediction> {
    return request<Prediction>(
      '/predict/frame',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          image,
          ...(options?.engine ? { engine: options.engine } : {}),
          ...(options?.mirrored ? { mirrored: true } : {}),
        }),
      },
      { ...options, timeoutMs: 12000 },
    )
  },

  /** Uploaded still image: multipart, same pipeline server-side. */
  predictImage(file: File, options?: RequestOptions): Promise<Prediction> {
    const form = new FormData()
    form.append('file', file, file.name)
    if (options?.engine) {
      form.append('engine', options.engine)
    }
    return request<Prediction>('/predict/image', { method: 'POST', body: form }, { ...options, timeoutMs: 20000 })
  },

  listDatasets(options?: RequestOptions): Promise<{ datasets: DatasetSummary[] }> {
    return request<{ datasets: DatasetSummary[] }>('/dataset', { method: 'GET' }, options)
  },

  saveDatasetSample(
    payload: {
      dataset_id: string
      label: string
      subject_id: string
      session_id: string
      consent_granted: boolean
      image_base64: string
    },
    options?: RequestOptions,
  ): Promise<{ saved: { sample_id: string; label: string; handedness: string } }> {
    return request(
      '/dataset/samples',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
      options,
    )
  },

  trainDataset(
    datasetId: string,
    payload: { min_test_f1?: number; auto_promote?: boolean } = {},
    options?: RequestOptions,
  ): Promise<{ validated: boolean; auto_promoted: boolean; metrics: Record<string, unknown> }> {
    return request(
      `/dataset/${encodeURIComponent(datasetId)}/train`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
      { ...options, timeoutMs: 60000 },
    )
  },

  enrollParticipant(
    payload: {
      participant_id: string
      preferred_hand?: 'unknown' | 'right' | 'left' | 'ambidextrous'
      signer_proficiency?: 'unknown' | 'beginner' | 'intermediate' | 'fluent' | 'native'
      language_experience?: string
      protocol_version?: string
    },
    options?: RequestOptions,
  ): Promise<{ participant: Record<string, unknown> }> {
    return request(
      '/dataset/participants',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
      options,
    )
  },

  grantConsent(
    payload: {
      subject_id: string
      purpose: string
      consent_version: string
      dataset_id: string
      consent_granted: boolean
      allow_reconsent?: boolean
      consent_clauses?: Record<string, boolean>
      require_all_clauses?: boolean
    },
    options?: RequestOptions,
  ): Promise<{ consent: Record<string, unknown> }> {
    return request(
      '/dataset/consent/grant',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
      options,
    )
  },

  createRecordingSession(
    payload: {
      dataset_id: string
      participant_id: string
      vocabulary_id: string
      sign_language: string
      consent_purpose: string
      session_id?: string
      recording_metadata?: Record<string, unknown>
    },
    options?: RequestOptions,
  ): Promise<{ session: { session_id: string; dataset_id: string; participant_id: string } }> {
    return request(
      '/dataset/sessions',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
      options,
    )
  },

  addTemporalSample(
    payload: {
      dataset_id: string
      session_id: string
      participant_id: string
      sign_id: string
      vocabulary_id: string
      sign_language: string
      consent_purpose: string
      two_hands_required: boolean
      allow_duplicate_sequence?: boolean
      recording_metadata?: Record<string, unknown>
      sequence_type?: 'isolated' | 'continuous_multi_sign' | 'idle_negative'
      frames: {
        timestamp_ms: number
        frame_width: number
        frame_height: number
        hands: unknown[]
        pose?: Record<string, unknown> | null
        non_manual?: Record<string, unknown> | null
      }[]
    },
    options?: RequestOptions,
  ): Promise<{ sample: Record<string, unknown> }> {
    return request(
      '/dataset/temporal/samples',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
      { ...options, timeoutMs: 25000 },
    )
  },

  trainTemporalDataset(
    datasetId: string,
    payload: {
      min_test_macro_f1?: number
      min_class_f1?: number
      auto_promote?: boolean
      seed?: number
    } = {},
    options?: RequestOptions,
  ): Promise<{
    validated: boolean
    auto_promoted: boolean
    metrics: Record<string, unknown>
    model: Record<string, unknown>
  }> {
    return request(
      `/dataset/temporal/${encodeURIComponent(datasetId)}/train`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
      { ...options, timeoutMs: 60000 },
    )
  },

  promoteModel(modelId: string, options?: RequestOptions): Promise<void> {
    return request(`/models/${encodeURIComponent(modelId)}/promote`, { method: 'POST' }, options)
  },

  rollbackModel(modelFamily = 'landmark_ml', options?: RequestOptions): Promise<void> {
    return request(
      '/models/rollback',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model_family: modelFamily }),
      },
      options,
    )
  },

  getConsentPolicy(options?: RequestOptions): Promise<Record<string, unknown>> {
    return request('/dataset/consent/policy', { method: 'GET' }, options)
  },

  listParticipants(
    datasetId?: string,
    options?: RequestOptions,
  ): Promise<{ participants: Record<string, unknown>[] }> {
    const qs = datasetId ? `?dataset_id=${encodeURIComponent(datasetId)}` : ''
    return request(`/dataset/participants${qs}`, { method: 'GET' }, options)
  },

  listSessions(
    datasetId: string,
    options?: RequestOptions,
  ): Promise<{ dataset_id: string; sessions: Record<string, unknown>[] }> {
    return request(`/dataset/sessions?dataset_id=${encodeURIComponent(datasetId)}`, { method: 'GET' }, options)
  },

  detectTemporalFrame(
    imageBase64: string,
    options?: RequestOptions & { timestampMs?: number; sessionId?: string; includeHolistic?: boolean },
  ): Promise<{
    frame_width: number
    frame_height: number
    detected: boolean
    hand_count: number
    hands: { handedness: string; score: number; landmarks: number[][] }[]
    pose?: Record<string, unknown> | null
    non_manual?: Record<string, unknown> | null
    modality_audit?: {
      handsObserved: boolean
      poseObserved: boolean
      faceObserved: boolean
      handsLatencyMs: number
      poseLatencyMs: number
      faceLatencyMs: number
      combinedLatencyMs: number
    }
  }> {
    return request(
      '/dataset/temporal/detect-frame',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          image_base64: imageBase64,
          ...(options?.timestampMs !== undefined ? { timestamp_ms: options.timestampMs } : {}),
          ...(options?.sessionId ? { session_id: options.sessionId } : {}),
          include_holistic: options?.includeHolistic ?? true,
        }),
      },
      { ...options, timeoutMs: 8000 },
    )
  },

  listTemporalSamples(
    datasetId: string,
    options?: RequestOptions,
  ): Promise<{ dataset_id: string; samples: Record<string, unknown>[] }> {
    return request(`/dataset/temporal/${encodeURIComponent(datasetId)}/samples`, { method: 'GET' }, options)
  },

  annotateTemporalSample(
    datasetId: string,
    sampleId: string,
    payload: {
      target_status: string
      source?: string
      annotator_id?: string
      verifier_id?: string
      dominant_hand?: string
      rejection_reason?: string
    },
    options?: RequestOptions,
  ): Promise<{ sample: Record<string, unknown> }> {
    return request(
      `/dataset/temporal/${encodeURIComponent(datasetId)}/samples/${encodeURIComponent(sampleId)}/annotate`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
      options,
    )
  },

  listTemporalVersions(
    datasetId: string,
    options?: RequestOptions,
  ): Promise<{ dataset_id: string; versions: Record<string, unknown>[] }> {
    return request(`/dataset/temporal/${encodeURIComponent(datasetId)}/versions`, { method: 'GET' }, options)
  },

  createTemporalVersion(
    datasetId: string,
    payload: { version_id: string; include_split?: boolean; require_accepted_annotation?: boolean },
    options?: RequestOptions,
  ): Promise<{ version: Record<string, unknown> }> {
    return request(
      `/dataset/temporal/${encodeURIComponent(datasetId)}/versions`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
      options,
    )
  },

  validateTemporalVersion(
    datasetId: string,
    versionId: string,
    options?: RequestOptions,
  ): Promise<{ manifest: Record<string, unknown>; validation: Record<string, unknown> }> {
    return request(
      `/dataset/temporal/${encodeURIComponent(datasetId)}/versions/${encodeURIComponent(versionId)}`,
      { method: 'GET' },
      options,
    )
  },

  withdrawConsent(
    payload: {
      subject_id: string
      dataset_id?: string
      reason?: string
      delete_existing_data?: boolean
      delete_participant_profile?: boolean
    },
    options?: RequestOptions,
  ): Promise<Record<string, unknown>> {
    return request(
      '/dataset/consent/withdraw',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
      options,
    )
  },

  purgeRetention(
    payload: { retention_days?: number; dataset_id?: string; dry_run?: boolean },
    options?: RequestOptions,
  ): Promise<Record<string, unknown>> {
    return request(
      '/dataset/retention/purge',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
      options,
    )
  },

  getEvaluationReadiness(
    datasetId: string,
    options?: RequestOptions,
  ): Promise<Record<string, unknown>> {
    return request(
      `/dataset/temporal/${encodeURIComponent(datasetId)}/evaluation-ready`,
      { method: 'GET' },
      options,
    )
  },
}

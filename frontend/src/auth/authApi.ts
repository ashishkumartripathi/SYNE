import { ApiError } from '../lib/api'
import { detectPlatformKind, getBackendEndpointConfig } from '../platform'
import type {
  AuthPlatform,
  AuthSessionInfo,
  AuthStatusSummary,
  AuthTokenBundle,
  AuthUser,
  PreferredHand,
} from './types'

function resolveAuthPath(path: string, explicitBaseUrl?: string): string {
  if (explicitBaseUrl) {
    return `${explicitBaseUrl.replace(/\/+$/, '')}/api/v1/auth${path}`
  }
  const cfg = getBackendEndpointConfig()
  if (cfg.requiresExplicitConfig) {
    throw new ApiError(
      0,
      'backend_unconfigured',
      'No backend URL configured. Open Backend settings to connect to your Syne FastAPI server.',
    )
  }
  return `${cfg.url}/api/v1/auth${path}`
}

async function authFetch<T>(
  path: string,
  init: RequestInit = {},
  options: { accessToken?: string; baseUrl?: string; timeoutMs?: number } = {},
): Promise<T> {
  const { accessToken, baseUrl, timeoutMs = 12000 } = options
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(new DOMException('timeout', 'TimeoutError')), timeoutMs)

  const headers = new Headers(init.headers)
  if (!headers.has('Content-Type') && init.body) {
    headers.set('Content-Type', 'application/json')
  }
  if (accessToken) {
    headers.set('Authorization', `Bearer ${accessToken}`)
  }

  let response: Response
  try {
    const url = resolveAuthPath(path, baseUrl)
    response = await fetch(url, { ...init, headers, signal: controller.signal })
  } catch (err) {
    if (err instanceof ApiError) throw err
    if (controller.signal.aborted) {
      throw new ApiError(0, 'timeout', 'The identity server did not respond in time.')
    }
    throw new ApiError(0, 'network_error', 'Cannot reach the Syne identity service.')
  } finally {
    window.clearTimeout(timer)
  }

  if (!response.ok) {
    let code = `http_${response.status}`
    let message = `Request failed (HTTP ${response.status}).`
    let requestId: string | undefined
    try {
      const payload = (await response.json()) as {
        error?: { code?: string; message?: string; requestId?: string }
      }
      if (payload?.error?.message) message = payload.error.message
      if (payload?.error?.code) code = payload.error.code
      if (payload?.error?.requestId) requestId = payload.error.requestId
    } catch {
      // ignore non-JSON body
    }
    throw new ApiError(response.status, code, message, requestId)
  }

  return (await response.json()) as T
}

function clientPlatformTag(): AuthPlatform {
  return detectPlatformKind() === 'windows_tauri' ? 'windows_tauri' : 'web'
}

function clientDeviceName(): string {
  return detectPlatformKind() === 'windows_tauri'
    ? 'Syne Windows Desktop'
    : 'Syne Web Browser'
}

export const authApi = {
  status(baseUrl?: string): Promise<AuthStatusSummary> {
    return authFetch<AuthStatusSummary>('/status', { method: 'GET' }, { baseUrl, timeoutMs: 5000 })
  },

  register(input: {
    email: string
    password: string
    displayName: string
    deviceName?: string
  }): Promise<AuthTokenBundle> {
    return authFetch<AuthTokenBundle>('/register', {
      method: 'POST',
      body: JSON.stringify({
        email: input.email.trim(),
        password: input.password,
        displayName: input.displayName.trim(),
        deviceName: input.deviceName ?? clientDeviceName(),
        platform: clientPlatformTag(),
      }),
    })
  },

  login(input: { email: string; password: string; deviceName?: string }): Promise<AuthTokenBundle> {
    return authFetch<AuthTokenBundle>('/login', {
      method: 'POST',
      body: JSON.stringify({
        email: input.email.trim(),
        password: input.password,
        deviceName: input.deviceName ?? clientDeviceName(),
        platform: clientPlatformTag(),
      }),
    })
  },

  refresh(refreshToken: string, baseUrl?: string): Promise<AuthTokenBundle> {
    return authFetch<AuthTokenBundle>(
      '/refresh',
      {
        method: 'POST',
        body: JSON.stringify({ refreshToken }),
      },
      { baseUrl },
    )
  },

  logout(accessToken: string, allDevices: boolean): Promise<{ loggedOut: boolean; revokedCount: number }> {
    return authFetch(
      '/logout',
      {
        method: 'POST',
        body: JSON.stringify({ allDevices }),
      },
      { accessToken },
    )
  },

  me(accessToken: string): Promise<{ user: AuthUser; session: AuthSessionInfo; emailDeliveryConfigured: boolean }> {
    return authFetch('/me', { method: 'GET' }, { accessToken })
  },

  updateProfile(
    accessToken: string,
    patch: { displayName?: string; preferredHand?: PreferredHand; bio?: string },
  ): Promise<{ user: AuthUser; session: AuthSessionInfo }> {
    return authFetch(
      '/me',
      {
        method: 'PATCH',
        body: JSON.stringify(patch),
      },
      { accessToken },
    )
  },

  listSessions(accessToken: string): Promise<{ sessions: AuthSessionInfo[] }> {
    return authFetch('/sessions', { method: 'GET' }, { accessToken })
  },

  revokeSession(accessToken: string, sessionId: string): Promise<{ revoked: boolean; sessionId: string }> {
    return authFetch(`/sessions/${encodeURIComponent(sessionId)}`, { method: 'DELETE' }, { accessToken })
  },

  changePassword(
    accessToken: string,
    payload: { currentPassword: string; newPassword: string; revokeOtherSessions: boolean },
  ): Promise<{ changed: boolean; revokedOtherSessions: number }> {
    return authFetch(
      '/password/change',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
      { accessToken },
    )
  },

  requestVerification(accessToken: string | undefined, email?: string): Promise<{ accepted: boolean; message: string }> {
    return authFetch(
      '/verification/request',
      {
        method: 'POST',
        body: JSON.stringify(email ? { email } : {}),
      },
      { accessToken },
    )
  },

  confirmVerification(token: string): Promise<{ verified: boolean; user: AuthUser }> {
    return authFetch('/verification/confirm', {
      method: 'POST',
      body: JSON.stringify({ token: token.trim() }),
    })
  },

  requestPasswordReset(email: string): Promise<{ accepted: boolean; message: string }> {
    return authFetch('/password-reset/request', {
      method: 'POST',
      body: JSON.stringify({ email: email.trim() }),
    })
  },

  confirmPasswordReset(token: string, newPassword: string): Promise<{ reset: boolean }> {
    return authFetch('/password-reset/confirm', {
      method: 'POST',
      body: JSON.stringify({ token: token.trim(), newPassword }),
    })
  },
}

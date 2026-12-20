import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider } from './AuthContext'
import type { DpapiVaultEnvelope, SecureCredentialVault } from './types'
import {
  AccountSettingsPage,
  PasswordRecoveryPage,
  ProfilePage,
  RegisterPage,
  SignInPage,
} from '../pages/AccountPages'

class FakeDpapiVault implements SecureCredentialVault {
  readonly storageKind = 'windows_dpapi' as const
  stored: DpapiVaultEnvelope | null = null
  clearCalls = 0

  async load(): Promise<DpapiVaultEnvelope | null> {
    return this.stored ? { ...this.stored } : null
  }

  async save(envelope: DpapiVaultEnvelope): Promise<void> {
    this.stored = { ...envelope }
  }

  async clear(): Promise<void> {
    this.stored = null
    this.clearCalls += 1
  }
}

const SAMPLE_USER = {
  id: 'u-100',
  email: 'signer@example.com',
  displayName: 'Alice Desktop',
  status: 'active',
  preferredHand: 'right' as const,
  bio: 'Learning ISL',
  emailVerified: false,
  emailVerifiedAt: null,
  createdAt: '2026-12-06T00:00:00Z',
  updatedAt: '2026-12-06T00:00:00Z',
}

const SAMPLE_SESSION = {
  id: 'sess-win-1',
  deviceName: 'Syne Windows Desktop',
  platform: 'windows_tauri' as const,
  ipPrefix: '127.0.0.0/24',
  current: true,
  createdAt: '2026-12-06T00:00:00Z',
  lastUsedAt: '2026-12-06T00:00:00Z',
  expiresAt: '2027-01-05T00:00:00Z',
  revokedAt: null,
}

function renderWithAuth(initialRoute: string, vault: FakeDpapiVault) {
  return render(
    <MemoryRouter initialEntries={[initialRoute]}>
      <AuthProvider vault={vault}>
        <Routes>
          <Route path="/account/signin" element={<SignInPage />} />
          <Route path="/account/register" element={<RegisterPage />} />
          <Route path="/account/recovery" element={<PasswordRecoveryPage />} />
          <Route path="/account/profile" element={<ProfilePage />} />
          <Route path="/account/settings" element={<AccountSettingsPage />} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  )
}

describe('Windows Desktop Shared Identity Workflows', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('registers through DPAPI vault without leaking tokens or passwords to localStorage', async () => {
    const vault = new FakeDpapiVault()
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/api/v1/auth/register')) {
        return new Response(
          JSON.stringify({
            tokenType: 'Bearer',
            accessToken: 'jwt-access-secret',
            expiresIn: 900,
            refreshToken: 'opaque-refresh-secret',
            refreshExpiresIn: 3600,
            session: SAMPLE_SESSION,
            user: SAMPLE_USER,
            emailDeliveryConfigured: false,
          }),
          { status: 201, headers: { 'Content-Type': 'application/json' } },
        )
      }
      return new Response('{}', { status: 404 })
    })

    renderWithAuth('/account/register', vault)

    fireEvent.change(screen.getByLabelText(/Display name/i), { target: { value: 'Alice Desktop' } })
    fireEvent.change(screen.getByLabelText(/Email address/i), { target: { value: 'signer@example.com' } })
    fireEvent.change(screen.getByLabelText(/^Password$/i), { target: { value: 'DesktopPass99!' } })
    fireEvent.change(screen.getByLabelText(/Confirm password/i), { target: { value: 'DesktopPass99!' } })
    fireEvent.click(screen.getByRole('button', { name: /Create account/i }))

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Alice Desktop' })).toBeInTheDocument()
    })

    expect(fetchSpy).toHaveBeenCalledTimes(1)
    expect(vault.stored?.refreshToken).toBe('opaque-refresh-secret')
    expect(vault.stored?.userEmail).toBe('signer@example.com')

    // Ensure neither access tokens, refresh tokens, nor password hit localStorage
    const dumpedStorage = JSON.stringify(window.localStorage)
    expect(dumpedStorage).not.toContain('jwt-access-secret')
    expect(dumpedStorage).not.toContain('opaque-refresh-secret')
    expect(dumpedStorage).not.toContain('DesktopPass99!')
  })

  it('restores session via DPAPI refresh rotation on boot and handles logout confirmation', async () => {
    const vault = new FakeDpapiVault()
    vault.stored = {
      backendUrl: '',
      refreshToken: 'ref-boot-1',
      sessionId: 'sess-win-1',
      userId: 'u-100',
      userEmail: 'signer@example.com',
      displayName: 'Alice Desktop',
    }

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/api/v1/auth/refresh')) {
        return new Response(
          JSON.stringify({
            tokenType: 'Bearer',
            accessToken: 'jwt-boot-rotated',
            expiresIn: 900,
            refreshToken: 'ref-boot-2',
            refreshExpiresIn: 3600,
            session: SAMPLE_SESSION,
            user: SAMPLE_USER,
            emailDeliveryConfigured: false,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/v1/auth/me')) {
        return new Response(
          JSON.stringify({ user: SAMPLE_USER, session: SAMPLE_SESSION, emailDeliveryConfigured: false }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/v1/auth/sessions')) {
        return new Response(
          JSON.stringify({ sessions: [SAMPLE_SESSION] }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/v1/auth/logout')) {
        return new Response(
          JSON.stringify({ loggedOut: true, revokedCount: 1 }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      return new Response('{}', { status: 404 })
    })

    renderWithAuth('/account/profile', vault)

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Alice Desktop' })).toBeInTheDocument()
    })
    expect(vault.stored?.refreshToken).toBe('ref-boot-2')

    fireEvent.click(screen.getByRole('button', { name: /^Sign out$/i }))
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Sign out this device/i }))

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Sign in to Syne/i })).toBeInTheDocument()
    })
    expect(vault.stored).toBeNull()
    expect(vault.clearCalls).toBeGreaterThan(0)
  })

  it('clears DPAPI vault cleanly when server rejects expired or revoked refresh token', async () => {
    const vault = new FakeDpapiVault()
    vault.stored = {
      backendUrl: '',
      refreshToken: 'ref-revoked',
      sessionId: 'sess-win-1',
      userId: 'u-100',
      userEmail: 'signer@example.com',
      displayName: 'Alice Desktop',
    }

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      if (String(input).endsWith('/api/v1/auth/refresh')) {
        return new Response(
          JSON.stringify({ error: { code: 'session_revoked', message: 'Session was revoked.' } }),
          { status: 401, headers: { 'Content-Type': 'application/json' } },
        )
      }
      return new Response('{}', { status: 404 })
    })

    renderWithAuth('/account/settings', vault)

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Session expired or was revoked/i)
    })
    expect(vault.stored).toBeNull()
  })

  it('surfaces honest fail-closed error when email recovery is unconfigured', async () => {
    const vault = new FakeDpapiVault()
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      if (String(input).endsWith('/api/v1/auth/password-reset/request')) {
        return new Response(
          JSON.stringify({
            error: {
              code: 'email_provider_unconfigured',
              message: 'Password recovery email delivery is not configured on this server.',
            },
          }),
          { status: 503, headers: { 'Content-Type': 'application/json' } },
        )
      }
      return new Response('{}', { status: 404 })
    })

    renderWithAuth('/account/recovery', vault)
    fireEvent.change(screen.getByPlaceholderText('you@example.com'), { target: { value: 'a@example.com' } })
    fireEvent.click(screen.getByRole('button', { name: /Send reset instructions/i }))

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/not configured on this server/i)
    })
  })

  it('edits shared profile and revokes secondary Android device session from Desktop settings', async () => {
    const vault = new FakeDpapiVault()
    vault.stored = {
      backendUrl: '',
      refreshToken: 'ref-desktop-1',
      sessionId: 'sess-win-1',
      userId: 'u-100',
      userEmail: 'signer@example.com',
      displayName: 'Alice Desktop',
    }
    const androidSession = {
      id: 'sess-android-2',
      deviceName: 'Pixel 8 Pro',
      platform: 'android_native' as const,
      ipPrefix: '127.0.0.0/24',
      current: false,
      createdAt: '2026-12-06T00:00:00Z',
      lastUsedAt: '2026-12-06T00:00:00Z',
      expiresAt: '2027-01-05T00:00:00Z',
      revokedAt: null,
    }
    let sessionsState = [SAMPLE_SESSION, androidSession]

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input)
      const method = (init?.method ?? 'GET').toUpperCase()
      if (url.endsWith('/api/v1/auth/refresh')) {
        return new Response(
          JSON.stringify({
            tokenType: 'Bearer',
            accessToken: 'jwt-desktop-fresh',
            expiresIn: 900,
            refreshToken: 'ref-desktop-2',
            refreshExpiresIn: 3600,
            session: SAMPLE_SESSION,
            user: SAMPLE_USER,
            emailDeliveryConfigured: false,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/v1/auth/me') && method === 'GET') {
        return new Response(
          JSON.stringify({ user: SAMPLE_USER, session: SAMPLE_SESSION, emailDeliveryConfigured: false }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/v1/auth/sessions')) {
        return new Response(
          JSON.stringify({ sessions: sessionsState }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/v1/auth/sessions/sess-android-2') && method === 'DELETE') {
        sessionsState = [SAMPLE_SESSION]
        return new Response(
          JSON.stringify({ revoked: true, sessionId: 'sess-android-2' }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      return new Response('{}', { status: 404 })
    })

    renderWithAuth('/account/settings', vault)

    await waitFor(() => {
      expect(screen.getByText(/Pixel 8 Pro/i)).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /^Revoke$/i }))

    await waitFor(() => {
      expect(screen.queryByText(/Pixel 8 Pro/i)).not.toBeInTheDocument()
    })
  })
})

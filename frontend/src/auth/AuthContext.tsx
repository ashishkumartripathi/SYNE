import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { ApiError } from '../lib/api'
import { getBackendEndpointConfig, subscribeBackendConfig, subscribePlatformLifecycle } from '../platform'
import { authApi } from './authApi'
import type {
  AuthSessionInfo,
  AuthTokenBundle,
  AuthUser,
  PreferredHand,
  SecureCredentialVault,
} from './types'
import { createDefaultCredentialVault } from './vault'

interface AuthContextValue {
  user: AuthUser | null
  session: AuthSessionInfo | null
  sessions: AuthSessionInfo[]
  isAuthenticated: boolean
  isLoading: boolean
  isOffline: boolean
  sessionExpired: boolean
  emailDeliveryConfigured: boolean | null
  vaultStorageKind: 'windows_dpapi' | 'memory_only'
  error: string | null
  errorCode: string | null
  notice: string | null
  signIn: (email: string, password: string) => Promise<boolean>
  register: (email: string, password: string, displayName: string) => Promise<boolean>
  refreshAccount: () => Promise<boolean>
  updateProfile: (patch: { displayName?: string; preferredHand?: PreferredHand; bio?: string }) => Promise<boolean>
  revokeSession: (sessionId: string) => Promise<boolean>
  signOut: (allDevices: boolean) => Promise<void>
  changePassword: (currentPassword: string, newPassword: string, revokeOtherSessions: boolean) => Promise<boolean>
  requestVerification: () => Promise<boolean>
  confirmVerification: (token: string) => Promise<boolean>
  requestPasswordReset: (email: string) => Promise<boolean>
  confirmPasswordReset: (token: string, newPassword: string) => Promise<boolean>
  clearMessages: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({
  children,
  vault: injectedVault,
}: {
  children: ReactNode
  vault?: SecureCredentialVault
}) {
  const vaultRef = useRef<SecureCredentialVault>(injectedVault ?? createDefaultCredentialVault())

  const [user, setUser] = useState<AuthUser | null>(null)
  const [session, setSession] = useState<AuthSessionInfo | null>(null)
  const [sessions, setSessions] = useState<AuthSessionInfo[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [isOffline, setIsOffline] = useState(
    typeof navigator !== 'undefined' ? navigator.onLine === false : false,
  )
  const [sessionExpired, setSessionExpired] = useState(false)
  const [emailDeliveryConfigured, setEmailDeliveryConfigured] = useState<boolean | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [errorCode, setErrorCode] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  // Short-lived access token lives ONLY in JS heap memory; refresh token lives in Windows DPAPI vault.
  const accessTokenRef = useRef<string | null>(null)
  const accessExpiresAtMsRef = useRef<number>(0)
  const refreshInFlightRef = useRef<Promise<string | null> | null>(null)

  const clearInMemoryAndVault = useCallback(async () => {
    accessTokenRef.current = null
    accessExpiresAtMsRef.current = 0
    await vaultRef.current.clear()
    setUser(null)
    setSession(null)
    setSessions([])
  }, [])

  const persistAuthBundle = useCallback(async (bundle: AuthTokenBundle) => {
    accessTokenRef.current = bundle.accessToken
    accessExpiresAtMsRef.current = Date.now() + bundle.expiresIn * 1000
    const cfg = getBackendEndpointConfig()
    await vaultRef.current.save({
      backendUrl: cfg.url,
      refreshToken: bundle.refreshToken,
      sessionId: bundle.session.id,
      userId: bundle.user.id,
      userEmail: bundle.user.email,
      displayName: bundle.user.displayName,
    })
    setUser(bundle.user)
    setSession(bundle.session)
    setEmailDeliveryConfigured(bundle.emailDeliveryConfigured)
    setSessionExpired(false)
    setIsOffline(false)
  }, [])

  const rotateRefreshSingleFlight = useCallback(async (): Promise<string | null> => {
    if (refreshInFlightRef.current) {
      return refreshInFlightRef.current
    }
    const task = (async () => {
      const stored = await vaultRef.current.load()
      if (!stored) return null
      try {
        const refreshed = await authApi.refresh(stored.refreshToken, stored.backendUrl || undefined)
        await persistAuthBundle(refreshed)
        return refreshed.accessToken
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          await clearInMemoryAndVault()
          setSessionExpired(true)
          setErrorCode(err.code)
          setError('Session expired or was revoked. Please sign in again.')
        } else if (err instanceof ApiError && (err.code === 'network_error' || err.code === 'timeout')) {
          setIsOffline(true)
          setErrorCode(err.code)
          setError(err.message)
        }
        return null
      } finally {
        refreshInFlightRef.current = null
      }
    })()
    refreshInFlightRef.current = task
    return task
  }, [clearInMemoryAndVault, persistAuthBundle])

  const getValidAccessToken = useCallback(async (): Promise<string | null> => {
    const token = accessTokenRef.current
    if (token && Date.now() < accessExpiresAtMsRef.current - 30_000) {
      return token
    }
    return rotateRefreshSingleFlight()
  }, [rotateRefreshSingleFlight])

  const withAccessToken = useCallback(
    async <T,>(fn: (token: string) => Promise<T>): Promise<T> => {
      const token = await getValidAccessToken()
      if (!token) {
        throw new ApiError(401, 'session_expired', 'Your session has expired. Please sign in again.')
      }
      try {
        return await fn(token)
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          const rotated = await rotateRefreshSingleFlight()
          if (!rotated) throw err
          return await fn(rotated)
        }
        throw err
      }
    },
    [getValidAccessToken, rotateRefreshSingleFlight],
  )

  const refreshAccount = useCallback(async (): Promise<boolean> => {
    setIsLoading(true)
    setError(null)
    setErrorCode(null)
    try {
      const meRes = await withAccessToken((token) => authApi.me(token))
      const sessRes = await withAccessToken((token) => authApi.listSessions(token))
      setUser(meRes.user)
      setSession(meRes.session)
      setSessions(sessRes.sessions)
      setEmailDeliveryConfigured(meRes.emailDeliveryConfigured)
      setIsOffline(false)
      setSessionExpired(false)
      return true
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.code === 'network_error' || err.code === 'timeout') setIsOffline(true)
        if (err.status === 401) {
          await clearInMemoryAndVault()
          setSessionExpired(true)
        }
        setErrorCode(err.code)
        setError(err.message)
      }
      return false
    } finally {
      setIsLoading(false)
    }
  }, [clearInMemoryAndVault, withAccessToken])

  useEffect(() => {
    let active = true
    const boot = async () => {
      const cfg = getBackendEndpointConfig()
      if (cfg.requiresExplicitConfig) {
        if (active) setIsLoading(false)
        return
      }
      const stored = await vaultRef.current.load()
      if (!active) return
      if (!stored) {
        setIsLoading(false)
        return
      }
      setIsLoading(true)
      const token = await rotateRefreshSingleFlight()
      if (!active) return
      if (token) {
        await refreshAccount()
      } else {
        setIsLoading(false)
      }
    }
    void boot()

    const unsubBackend = subscribeBackendConfig(() => {
      if (!getBackendEndpointConfig().requiresExplicitConfig) {
        void vaultRef.current.load().then((stored) => {
          if (stored) {
            void refreshAccount()
          }
        })
      }
    })
    const unsubLifecycle = subscribePlatformLifecycle({
      onOffline: () => setIsOffline(true),
      onOnline: () => {
        setIsOffline(false)
        if (accessTokenRef.current) {
          void refreshAccount()
        }
      },
    })

    return () => {
      active = false
      unsubBackend()
      unsubLifecycle()
    }
  }, [refreshAccount, rotateRefreshSingleFlight])

  const handleApiError = useCallback((err: unknown) => {
    if (err instanceof ApiError) {
      if (err.code === 'network_error' || err.code === 'timeout') setIsOffline(true)
      setErrorCode(err.code)
      setError(err.message)
      return
    }
    setErrorCode('unexpected_error')
    setError('Unexpected authentication error.')
  }, [])

  const signIn = useCallback(
    async (email: string, password: string): Promise<boolean> => {
      setIsLoading(true)
      setError(null)
      setErrorCode(null)
      setNotice(null)
      try {
        const bundle = await authApi.login({ email, password })
        await persistAuthBundle(bundle)
        const sess = await authApi.listSessions(bundle.accessToken).catch(() => ({
          sessions: [bundle.session],
        }))
        setSessions(sess.sessions)
        setNotice(`Signed in as ${bundle.user.displayName}.`)
        return true
      } catch (err) {
        handleApiError(err)
        return false
      } finally {
        setIsLoading(false)
      }
    },
    [handleApiError, persistAuthBundle],
  )

  const register = useCallback(
    async (email: string, password: string, displayName: string): Promise<boolean> => {
      setIsLoading(true)
      setError(null)
      setErrorCode(null)
      setNotice(null)
      try {
        const bundle = await authApi.register({ email, password, displayName })
        await persistAuthBundle(bundle)
        setSessions([bundle.session])
        setNotice('Account created and signed in.')
        return true
      } catch (err) {
        handleApiError(err)
        return false
      } finally {
        setIsLoading(false)
      }
    },
    [handleApiError, persistAuthBundle],
  )

  const updateProfile = useCallback(
    async (patch: { displayName?: string; preferredHand?: PreferredHand; bio?: string }): Promise<boolean> => {
      setIsLoading(true)
      setError(null)
      setErrorCode(null)
      setNotice(null)
      try {
        const res = await withAccessToken((token) => authApi.updateProfile(token, patch))
        setUser(res.user)
        setSession(res.session)
        setNotice('Profile saved.')
        return true
      } catch (err) {
        handleApiError(err)
        return false
      } finally {
        setIsLoading(false)
      }
    },
    [handleApiError, withAccessToken],
  )

  const revokeSession = useCallback(
    async (sessionId: string): Promise<boolean> => {
      setIsLoading(true)
      setError(null)
      setNotice(null)
      const isCurrent = session?.id === sessionId
      try {
        await withAccessToken((token) => authApi.revokeSession(token, sessionId))
        if (isCurrent) {
          await clearInMemoryAndVault()
          setNotice('Current session revoked.')
        } else {
          const list = await withAccessToken((token) => authApi.listSessions(token))
          setSessions(list.sessions)
          setNotice('Device session revoked.')
        }
        return true
      } catch (err) {
        handleApiError(err)
        return false
      } finally {
        setIsLoading(false)
      }
    },
    [clearInMemoryAndVault, handleApiError, session?.id, withAccessToken],
  )

  const signOut = useCallback(
    async (allDevices: boolean): Promise<void> => {
      setIsLoading(true)
      setError(null)
      try {
        const token = accessTokenRef.current ?? (await getValidAccessToken())
        if (token) {
          await authApi.logout(token, allDevices).catch(() => {})
        }
      } finally {
        await clearInMemoryAndVault()
        setSessionExpired(false)
        setNotice(allDevices ? 'Signed out across all devices.' : 'Signed out on this device.')
        setIsLoading(false)
      }
    },
    [clearInMemoryAndVault, getValidAccessToken],
  )

  const changePassword = useCallback(
    async (currentPassword: string, newPassword: string, revokeOtherSessions: boolean): Promise<boolean> => {
      setIsLoading(true)
      setError(null)
      setNotice(null)
      try {
        await withAccessToken((token) =>
          authApi.changePassword(token, { currentPassword, newPassword, revokeOtherSessions }),
        )
        const list = await withAccessToken((token) => authApi.listSessions(token))
        setSessions(list.sessions)
        setNotice('Password updated.')
        return true
      } catch (err) {
        handleApiError(err)
        return false
      } finally {
        setIsLoading(false)
      }
    },
    [handleApiError, withAccessToken],
  )

  const requestVerification = useCallback(async (): Promise<boolean> => {
    setIsLoading(true)
    setError(null)
    setNotice(null)
    try {
      const res = await withAccessToken((token) => authApi.requestVerification(token))
      setNotice(res.message)
      return true
    } catch (err) {
      handleApiError(err)
      return false
    } finally {
      setIsLoading(false)
    }
  }, [handleApiError, withAccessToken])

  const confirmVerification = useCallback(
    async (token: string): Promise<boolean> => {
      setIsLoading(true)
      setError(null)
      setNotice(null)
      try {
        const res = await authApi.confirmVerification(token)
        setUser(res.user)
        setNotice('Email address verified.')
        return true
      } catch (err) {
        handleApiError(err)
        return false
      } finally {
        setIsLoading(false)
      }
    },
    [handleApiError],
  )

  const requestPasswordReset = useCallback(
    async (email: string): Promise<boolean> => {
      setIsLoading(true)
      setError(null)
      setNotice(null)
      try {
        const res = await authApi.requestPasswordReset(email)
        setNotice(res.message)
        return true
      } catch (err) {
        handleApiError(err)
        return false
      } finally {
        setIsLoading(false)
      }
    },
    [handleApiError],
  )

  const confirmPasswordReset = useCallback(
    async (token: string, newPassword: string): Promise<boolean> => {
      setIsLoading(true)
      setError(null)
      setNotice(null)
      try {
        await authApi.confirmPasswordReset(token, newPassword)
        await clearInMemoryAndVault()
        setNotice('Password reset complete. Sign in with your new password.')
        return true
      } catch (err) {
        handleApiError(err)
        return false
      } finally {
        setIsLoading(false)
      }
    },
    [clearInMemoryAndVault, handleApiError],
  )

  const clearMessages = useCallback(() => {
    setError(null)
    setErrorCode(null)
    setNotice(null)
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      session,
      sessions,
      isAuthenticated: Boolean(user && session),
      isLoading,
      isOffline,
      sessionExpired,
      emailDeliveryConfigured,
      vaultStorageKind: vaultRef.current.storageKind,
      error,
      errorCode,
      notice,
      signIn,
      register,
      refreshAccount,
      updateProfile,
      revokeSession,
      signOut,
      changePassword,
      requestVerification,
      confirmVerification,
      requestPasswordReset,
      confirmPasswordReset,
      clearMessages,
    }),
    [
      user,
      session,
      sessions,
      isLoading,
      isOffline,
      sessionExpired,
      emailDeliveryConfigured,
      error,
      errorCode,
      notice,
      signIn,
      register,
      refreshAccount,
      updateProfile,
      revokeSession,
      signOut,
      changePassword,
      requestVerification,
      confirmVerification,
      requestPasswordReset,
      confirmPasswordReset,
      clearMessages,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useOptionalAuth(): AuthContextValue | null {
  return useContext(AuthContext)
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider')
  }
  return ctx
}

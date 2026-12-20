import { useEffect, useState, type ReactNode } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import BackendSettingsPanel from '../components/BackendSettingsPanel'
import Logo from '../components/Logo'
import { useAuth } from '../auth/AuthContext'
import type { PreferredHand } from '../auth/types'
import { detectPlatformKind, getBackendEndpointConfig } from '../platform'

function AccountShell({
  title,
  subtitle,
  children,
}: {
  title: string
  subtitle: string
  children: ReactNode
}) {
  const isDesktopApp = detectPlatformKind() === 'windows_tauri'
  const { user, isAuthenticated, isOffline, error, notice, clearMessages } = useAuth()
  const [backendOpen, setBackendOpen] = useState(false)
  const [endpointUnconfigured, setEndpointUnconfigured] = useState(
    () => getBackendEndpointConfig().requiresExplicitConfig,
  )

  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="border-b border-line bg-surface/95 backdrop-blur-md">
        <div className="container-page flex h-[64px] items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Link to="/" aria-label="Syne home">
              <Logo size={26} />
            </Link>
            <span className="hidden h-4 w-px bg-line sm:block" aria-hidden="true" />
            <span className="hidden font-mono text-[10px] uppercase tracking-[0.14em] text-brand-700 sm:inline">
              Shared Identity
            </span>
          </div>
          <nav className="flex flex-wrap items-center gap-2 text-xs">
            <button
              type="button"
              onClick={() => setBackendOpen((v) => !v)}
              className="btn-quiet !px-3 !py-1.5"
            >
              {endpointUnconfigured ? 'Connect backend' : 'Backend settings'}
            </button>
            {isAuthenticated ? (
              <>
                <Link to="/account/profile" className="btn-quiet !px-3 !py-1.5">
                  Profile ({user?.displayName})
                </Link>
                <Link to="/account/settings" className="btn-quiet !px-3 !py-1.5">
                  Account Settings
                </Link>
              </>
            ) : (
              <>
                <Link to="/account/signin" className="btn-quiet !px-3 !py-1.5">
                  Sign in
                </Link>
                <Link to="/account/register" className="btn-quiet !px-3 !py-1.5">
                  Register
                </Link>
              </>
            )}
            <Link to={isDesktopApp ? '/' : '/app'} className="btn-accent !px-4 !py-1.5">
              {isDesktopApp ? 'Workspace' : 'Recognition Studio'}
            </Link>
          </nav>
        </div>
      </header>

      <main className="container-page max-w-3xl py-8 space-y-5">
        <BackendSettingsPanel
          open={backendOpen || endpointUnconfigured}
          onClose={() => setBackendOpen(false)}
          onConnected={() => setEndpointUnconfigured(false)}
        />

        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-brand-600">
            SYNE ACCOUNT
          </p>
          <h1 className="mt-1 font-display text-2xl font-semibold text-ink">{title}</h1>
          <p className="mt-1 text-sm text-ink-soft">{subtitle}</p>
        </div>

        {isOffline && (
          <div
            role="status"
            className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900"
          >
            Network disconnected. Local gesture recognition and learning in the studio remain available.
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="flex items-start justify-between gap-3 rounded-xl border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-800"
          >
            <span>{error}</span>
            <button type="button" onClick={clearMessages} className="text-xs underline">
              Dismiss
            </button>
          </div>
        )}

        {notice && !error && (
          <div
            role="status"
            className="flex items-start justify-between gap-3 rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-3 text-sm text-emerald-900"
          >
            <span>{notice}</span>
            <button type="button" onClick={clearMessages} className="text-xs underline">
              Dismiss
            </button>
          </div>
        )}

        {children}
      </main>
    </div>
  )
}

function LogoutConfirmationModal({
  open,
  onClose,
  onConfirm,
}: {
  open: boolean
  onClose: () => void
  onConfirm: (allDevices: boolean) => void
}) {
  if (!open) return null
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="logout-confirm-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
    >
      <div className="w-full max-w-md rounded-2xl border border-line bg-surface p-6 shadow-xl space-y-4">
        <h2 id="logout-confirm-title" className="text-lg font-semibold text-ink">
          Sign out of Syne?
        </h2>
        <p className="text-sm text-ink-soft">
          This revokes your active server session and clears Windows DPAPI / device credentials.
          Local gesture recognition and learning remain accessible.
        </p>
        <div className="flex flex-wrap justify-end gap-2 pt-2">
          <button type="button" onClick={onClose} className="btn-quiet !px-4 !py-2 text-sm">
            Cancel
          </button>
          <button
            type="button"
            onClick={() => onConfirm(true)}
            className="rounded-full border border-red-300 px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-50"
          >
            Sign out all devices
          </button>
          <button
            type="button"
            onClick={() => onConfirm(false)}
            className="rounded-full bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700"
          >
            Sign out this device
          </button>
        </div>
      </div>
    </div>
  )
}

export function AccountIndexRedirect() {
  const { isAuthenticated } = useAuth()
  return <Navigate to={isAuthenticated ? '/account/profile' : '/account/signin'} replace />
}

export function SignInPage() {
  const navigate = useNavigate()
  const { signIn, isLoading, isAuthenticated } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  useEffect(() => {
    if (isAuthenticated) {
      navigate('/account/profile', { replace: true })
    }
  }, [isAuthenticated, navigate])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (await signIn(email, password)) {
      navigate('/account/profile')
    }
  }

  return (
    <AccountShell
      title="Sign in to Syne"
      subtitle="Use the same account credentials across Windows Desktop and Native Android."
    >
      <form onSubmit={handleSubmit} className="card space-y-4 p-6">
        <div>
          <label htmlFor="signin-email" className="block text-xs font-medium text-ink-muted">
            Email address
          </label>
          <input
            id="signin-email"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm"
            placeholder="you@example.com"
          />
        </div>
        <div>
          <label htmlFor="signin-password" className="block text-xs font-medium text-ink-muted">
            Password
          </label>
          <input
            id="signin-password"
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm"
          />
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <Link to="/account/recovery" className="text-brand-600 hover:underline">
            Forgot password?
          </Link>
          <Link to="/account/register" className="text-brand-600 hover:underline">
            Create a Syne account
          </Link>
        </div>
        <button
          type="submit"
          disabled={isLoading || !email.trim() || !password}
          className="btn-accent w-full !py-2.5 text-sm disabled:opacity-50"
        >
          {isLoading ? 'Signing in...' : 'Sign in'}
        </button>
      </form>
    </AccountShell>
  )
}

export function RegisterPage() {
  const navigate = useNavigate()
  const { register, isLoading } = useAuth()
  const [displayName, setDisplayName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')

  const hasLen = password.length >= 10
  const hasUpper = /[A-Z]/.test(password)
  const hasLower = /[a-z]/.test(password)
  const hasDigit = /\d/.test(password)
  const matches = password.length > 0 && password === confirm

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!matches) return
    if (await register(email, password, displayName)) {
      navigate('/account/profile')
    }
  }

  return (
    <AccountShell
      title="Create your Syne account"
      subtitle="Register once and sign in on Windows and Android with the same PostgreSQL-backed identity."
    >
      <form onSubmit={handleSubmit} className="card space-y-4 p-6">
        <div>
          <label htmlFor="reg-name" className="block text-xs font-medium text-ink-muted">
            Display name
          </label>
          <input
            id="reg-name"
            type="text"
            required
            minLength={2}
            maxLength={80}
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm"
            placeholder="Alex Signer"
          />
        </div>
        <div>
          <label htmlFor="reg-email" className="block text-xs font-medium text-ink-muted">
            Email address
          </label>
          <input
            id="reg-email"
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm"
            placeholder="you@example.com"
          />
        </div>
        <div>
          <label htmlFor="reg-password" className="block text-xs font-medium text-ink-muted">
            Password
          </label>
          <input
            id="reg-password"
            type="password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm"
          />
          <p className="mt-1.5 text-xs text-ink-muted">
            Policy: {hasLen ? 'OK' : 'Need'} 10+ chars · {hasUpper ? 'OK' : 'Need'} uppercase ·{' '}
            {hasLower ? 'OK' : 'Need'} lowercase · {hasDigit ? 'OK' : 'Need'} digit
          </p>
        </div>
        <div>
          <label htmlFor="reg-confirm" className="block text-xs font-medium text-ink-muted">
            Confirm password
          </label>
          <input
            id="reg-confirm"
            type="password"
            required
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm"
          />
          {confirm && !matches && (
            <p className="mt-1 text-xs text-red-700">Passwords do not match.</p>
          )}
        </div>
        <button
          type="submit"
          disabled={
            isLoading ||
            displayName.trim().length < 2 ||
            !email.trim() ||
            !(hasLen && hasUpper && hasLower && hasDigit && matches)
          }
          className="btn-accent w-full !py-2.5 text-sm disabled:opacity-50"
        >
          {isLoading ? 'Creating account...' : 'Create account'}
        </button>
        <p className="text-center text-xs text-ink-soft">
          Already have an account?{' '}
          <Link to="/account/signin" className="text-brand-600 hover:underline">
            Sign in
          </Link>
        </p>
      </form>
    </AccountShell>
  )
}

export function PasswordRecoveryPage() {
  const navigate = useNavigate()
  const { requestPasswordReset, confirmPasswordReset, isLoading } = useAuth()
  const [email, setEmail] = useState('')
  const [token, setToken] = useState('')
  const [newPassword, setNewPassword] = useState('')

  const handleRequest = async (e: React.FormEvent) => {
    e.preventDefault()
    await requestPasswordReset(email)
  }

  const handleConfirm = async (e: React.FormEvent) => {
    e.preventDefault()
    if (await confirmPasswordReset(token, newPassword)) {
      navigate('/account/signin')
    }
  }

  return (
    <AccountShell
      title="Password Recovery"
      subtitle="Request a single-use recovery code or apply a code received via configured email delivery."
    >
      <div className="grid gap-5 md:grid-cols-2">
        <form onSubmit={handleRequest} className="card space-y-3 p-5">
          <h2 className="font-semibold text-ink">1. Request recovery email</h2>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={isLoading || !email.trim()}
            className="btn-accent w-full !py-2 text-sm disabled:opacity-50"
          >
            Send reset instructions
          </button>
        </form>

        <form onSubmit={handleConfirm} className="card space-y-3 p-5">
          <h2 className="font-semibold text-ink">2. Apply recovery code</h2>
          <input
            type="text"
            required
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="Recovery token from email"
            className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm"
          />
          <input
            type="password"
            required
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            placeholder="New password (10+ characters)"
            className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={isLoading || token.trim().length < 16 || newPassword.length < 10}
            className="btn-quiet w-full border border-line !py-2 text-sm disabled:opacity-50"
          >
            Confirm password reset
          </button>
        </form>
      </div>
    </AccountShell>
  )
}

export function ProfilePage() {
  const navigate = useNavigate()
  const {
    user,
    sessions,
    isLoading,
    refreshAccount,
    updateProfile,
    requestVerification,
    confirmVerification,
    signOut,
  } = useAuth()

  const [displayName, setDisplayName] = useState(user?.displayName ?? '')
  const [preferredHand, setPreferredHand] = useState<PreferredHand>(user?.preferredHand ?? 'unspecified')
  const [bio, setBio] = useState(user?.bio ?? '')
  const [verifCode, setVerifCode] = useState('')
  const [logoutModalOpen, setLogoutModalOpen] = useState(false)

  useEffect(() => {
    if (user) {
      setDisplayName(user.displayName)
      setPreferredHand(user.preferredHand)
      setBio(user.bio)
    }
  }, [user])

  if (!user) {
    return (
      <AccountShell
        title="Syne Profile"
        subtitle="Sign in to view and edit your shared profile."
      >
        <div className="card p-6 space-y-3">
          <p className="text-sm text-ink-soft">No active session found on this desktop.</p>
          <Link to="/account/signin" className="btn-accent inline-flex !px-5 !py-2 text-sm">
            Sign in or Register
          </Link>
        </div>
      </AccountShell>
    )
  }

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    await updateProfile({ displayName, preferredHand, bio })
  }

  return (
    <AccountShell
      title={user.displayName}
      subtitle={`${user.email} · Account status: ${user.status}`}
    >
      <LogoutConfirmationModal
        open={logoutModalOpen}
        onClose={() => setLogoutModalOpen(false)}
        onConfirm={async (allDevices) => {
          setLogoutModalOpen(false)
          await signOut(allDevices)
          navigate('/account/signin')
        }}
      />

      <div className="card p-5 flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1 text-sm">
          <p>
            Email verification:{' '}
            <span className={user.emailVerified ? 'font-semibold text-emerald-700' : 'font-semibold text-amber-700'}>
              {user.emailVerified ? 'Verified' : 'Unverified'}
            </span>
          </p>
          <p className="text-xs text-ink-soft">
            {sessions.length} active session(s) across connected clients
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void refreshAccount()}
            className="btn-quiet border border-line !px-3.5 !py-1.5 text-xs"
          >
            Sync profile
          </button>
          <Link to="/account/settings" className="btn-quiet border border-line !px-3.5 !py-1.5 text-xs">
            Account settings
          </Link>
          <button
            type="button"
            onClick={() => setLogoutModalOpen(true)}
            className="rounded-full border border-red-300 px-3.5 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50"
          >
            Sign out
          </button>
        </div>
      </div>

      {!user.emailVerified && (
        <div className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-ink">Verify email ownership</h2>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void requestVerification()}
              disabled={isLoading}
              className="btn-quiet border border-line !px-3.5 !py-1.5 text-xs"
            >
              Send verification email
            </button>
            <input
              type="text"
              value={verifCode}
              onChange={(e) => setVerifCode(e.target.value)}
              placeholder="Paste verification code"
              className="rounded-lg border border-line bg-paper px-3 py-1.5 text-xs"
            />
            <button
              type="button"
              onClick={() => void confirmVerification(verifCode)}
              disabled={isLoading || verifCode.trim().length < 16}
              className="btn-accent !px-3.5 !py-1.5 text-xs disabled:opacity-50"
            >
              Confirm
            </button>
          </div>
        </div>
      )}

      <form onSubmit={handleSave} className="card space-y-4 p-6">
        <h2 className="font-semibold text-ink">Edit profile information</h2>
        <div>
          <label htmlFor="profile-name" className="block text-xs font-medium text-ink-muted">
            Display name
          </label>
          <input
            id="profile-name"
            type="text"
            required
            minLength={2}
            maxLength={80}
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label htmlFor="profile-hand" className="block text-xs font-medium text-ink-muted">
            Preferred signing hand
          </label>
          <select
            id="profile-hand"
            value={preferredHand}
            onChange={(e) => setPreferredHand(e.target.value as PreferredHand)}
            className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm"
          >
            <option value="unspecified">Unspecified</option>
            <option value="left">Left</option>
            <option value="right">Right</option>
          </select>
        </div>
        <div>
          <label htmlFor="profile-bio" className="block text-xs font-medium text-ink-muted">
            Bio / Profile note
          </label>
          <textarea
            id="profile-bio"
            rows={2}
            maxLength={240}
            value={bio}
            onChange={(e) => setBio(e.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm"
          />
        </div>
        <button
          type="submit"
          disabled={isLoading || displayName.trim().length < 2}
          className="btn-accent !px-5 !py-2 text-sm disabled:opacity-50"
        >
          {isLoading ? 'Saving...' : 'Save profile'}
        </button>
      </form>
    </AccountShell>
  )
}

export function AccountSettingsPage() {
  const navigate = useNavigate()
  const {
    user,
    sessions,
    vaultStorageKind,
    isLoading,
    refreshAccount,
    changePassword,
    revokeSession,
    signOut,
  } = useAuth()

  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [revokeOthers, setRevokeOthers] = useState(true)
  const [logoutModalOpen, setLogoutModalOpen] = useState(false)

  if (!user) {
    return (
      <AccountShell title="Account Settings" subtitle="Sign in to manage sessions and security.">
        <Link to="/account/signin" className="btn-accent inline-flex !px-5 !py-2 text-sm">
          Sign in
        </Link>
      </AccountShell>
    )
  }

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault()
    if (await changePassword(currentPassword, newPassword, revokeOthers)) {
      setCurrentPassword('')
      setNewPassword('')
    }
  }

  return (
    <AccountShell
      title="Account Settings & Sessions"
      subtitle={`Signed in as ${user.email} · Credential vault: ${
        vaultStorageKind === 'windows_dpapi' ? 'Windows DPAPI OS protection' : 'In-memory session'
      }`}
    >
      <LogoutConfirmationModal
        open={logoutModalOpen}
        onClose={() => setLogoutModalOpen(false)}
        onConfirm={async (allDevices) => {
          setLogoutModalOpen(false)
          await signOut(allDevices)
          navigate('/account/signin')
        }}
      />

      <div className="card space-y-3 p-6">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold text-ink">Active Device Sessions ({sessions.length})</h2>
          <button
            type="button"
            onClick={() => void refreshAccount()}
            className="btn-quiet border border-line !px-3 !py-1 text-xs"
          >
            Refresh list
          </button>
        </div>
        <div className="divide-y divide-line">
          {sessions.map((s) => (
            <div key={s.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
              <div>
                <p className="font-medium text-ink">
                  {s.deviceName} {s.current ? '(Current device)' : ''}
                </p>
                <p className="text-xs text-ink-soft">
                  Platform: {s.platform} · Last active: {s.lastUsedAt.slice(0, 19).replace('T', ' ')}
                </p>
              </div>
              <button
                type="button"
                disabled={isLoading}
                onClick={async () => {
                  const ok = await revokeSession(s.id)
                  if (ok && s.current) {
                    navigate('/account/signin')
                  }
                }}
                className="text-xs font-medium text-red-700 hover:underline"
              >
                {s.current ? 'Sign out' : 'Revoke'}
              </button>
            </div>
          ))}
        </div>
      </div>

      <form onSubmit={handlePasswordChange} className="card space-y-3 p-6">
        <h2 className="font-semibold text-ink">Change password</h2>
        <input
          type="password"
          required
          value={currentPassword}
          onChange={(e) => setCurrentPassword(e.target.value)}
          placeholder="Current password"
          className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm"
        />
        <input
          type="password"
          required
          value={newPassword}
          onChange={(e) => setNewPassword(e.target.value)}
          placeholder="New password (10+ characters)"
          className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm"
        />
        <label className="flex items-center gap-2 text-xs text-ink-soft">
          <input
            type="checkbox"
            checked={revokeOthers}
            onChange={(e) => setRevokeOthers(e.target.checked)}
          />
          Sign out all other devices when password changes
        </label>
        <button
          type="submit"
          disabled={isLoading || !currentPassword || newPassword.length < 10}
          className="btn-accent !px-5 !py-2 text-sm disabled:opacity-50"
        >
          Update password
        </button>
      </form>

      <div className="card p-5 flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold text-ink">Sign out</h2>
          <p className="text-xs text-ink-soft">Revoke current or all cross-platform sessions.</p>
        </div>
        <button
          type="button"
          onClick={() => setLogoutModalOpen(true)}
          className="rounded-full border border-red-300 px-4 py-2 text-xs font-medium text-red-700 hover:bg-red-50"
        >
          Sign out...
        </button>
      </div>
    </AccountShell>
  )
}

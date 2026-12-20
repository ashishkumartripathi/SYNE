import { lazy, Suspense, useEffect } from 'react'
import { Route, Routes, useLocation } from 'react-router-dom'
import { AuthProvider } from './auth/AuthContext'
import LandingPage from './landing/LandingPage'
import { PresenterProvider } from './lib/presenter'
import { detectPlatformKind } from './platform'

const RecognitionApp = lazy(() => import('./app/RecognitionApp'))
const DatasetStudio = lazy(() => import('./pages/DatasetStudio'))
const AccountIndexRedirect = lazy(() =>
  import('./pages/AccountPages').then((m) => ({ default: m.AccountIndexRedirect })),
)
const SignInPage = lazy(() => import('./pages/AccountPages').then((m) => ({ default: m.SignInPage })))
const RegisterPage = lazy(() => import('./pages/AccountPages').then((m) => ({ default: m.RegisterPage })))
const PasswordRecoveryPage = lazy(() =>
  import('./pages/AccountPages').then((m) => ({ default: m.PasswordRecoveryPage })),
)
const ProfilePage = lazy(() => import('./pages/AccountPages').then((m) => ({ default: m.ProfilePage })))
const AccountSettingsPage = lazy(() =>
  import('./pages/AccountPages').then((m) => ({ default: m.AccountSettingsPage })),
)

function ScrollToTop() {
  const { pathname, hash } = useLocation()
  useEffect(() => {
    if (hash) {
      const el = document.querySelector(hash)
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'start' })
        return
      }
    }
    window.scrollTo({ top: 0, behavior: 'auto' })
  }, [pathname, hash])
  return null
}

function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-paper px-6 text-center text-ink">
      <span className="eyebrow">404</span>
      <h1 className="text-display-md">This page does not exist.</h1>
      <p className="max-w-[38ch] text-sm text-ink-muted">
        The address may be mistyped, or the page may have moved.
      </p>
      <a href="/" className="btn-primary mt-2">
        Back to Syne
      </a>
    </div>
  )
}

const WorkspaceFallback = (
  <div className="flex min-h-screen items-center justify-center bg-paper">
    <span className="font-mono text-[11px] uppercase tracking-[0.14em] text-ink-muted">
      Loading Syne workspace…
    </span>
  </div>
)

function RootEntry() {
  // Desktop app launches directly into Syne's primary communication workspace, never the web landing page.
  if (detectPlatformKind() === 'windows_tauri') {
    return (
      <Suspense fallback={WorkspaceFallback}>
        <RecognitionApp />
      </Suspense>
    )
  }
  return <LandingPage />
}

export default function App() {
  return (
    <AuthProvider>
      <PresenterProvider>
        <ScrollToTop />
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-brand-700 focus:px-4 focus:py-2 focus:text-sm focus:text-surface"
        >
          Skip to content
        </a>
        <Routes>
          <Route path="/" element={<RootEntry />} />
          <Route
            path="/app"
            element={
              <Suspense fallback={WorkspaceFallback}>
                <RecognitionApp />
              </Suspense>
            }
          />
          <Route
            path="/dataset"
            element={
              <Suspense
                fallback={
                  <div className="flex min-h-screen items-center justify-center bg-paper">
                    <span className="font-mono text-[11px] uppercase tracking-[0.14em] text-ink-muted">
                      Loading dataset studio…
                    </span>
                  </div>
                }
              >
                <DatasetStudio />
              </Suspense>
            }
          />
          <Route
            path="/account"
            element={
              <Suspense fallback={<div className="min-h-screen bg-paper" />}>
                <AccountIndexRedirect />
              </Suspense>
            }
          />
          <Route
            path="/account/signin"
            element={
              <Suspense fallback={<div className="min-h-screen bg-paper" />}>
                <SignInPage />
              </Suspense>
            }
          />
          <Route
            path="/account/register"
            element={
              <Suspense fallback={<div className="min-h-screen bg-paper" />}>
                <RegisterPage />
              </Suspense>
            }
          />
          <Route
            path="/account/recovery"
            element={
              <Suspense fallback={<div className="min-h-screen bg-paper" />}>
                <PasswordRecoveryPage />
              </Suspense>
            }
          />
          <Route
            path="/account/profile"
            element={
              <Suspense fallback={<div className="min-h-screen bg-paper" />}>
                <ProfilePage />
              </Suspense>
            }
          />
          <Route
            path="/account/settings"
            element={
              <Suspense fallback={<div className="min-h-screen bg-paper" />}>
                <AccountSettingsPage />
              </Suspense>
            }
          />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </PresenterProvider>
    </AuthProvider>
  )
}

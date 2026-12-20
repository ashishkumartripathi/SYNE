import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useOptionalAuth } from '../auth/AuthContext'
import Logo from '../components/Logo'

const LINKS = [
  { href: '#introduction', label: 'Introduction' },
  { href: '#demo', label: 'Live demo' },
  { href: '#vocabulary', label: 'Vocabulary' },
  { href: '#accessibility-privacy', label: 'Accessibility & privacy' },
  { href: '/docs/AI_MODEL_CARD.md', label: 'Docs' },
]

export default function Nav() {
  const [scrolled, setScrolled] = useState(false)
  const [open, setOpen] = useState(false)
  const auth = useOptionalAuth()

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 12)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  return (
    <header
      className={`fixed inset-x-0 top-0 z-50 transition-all duration-300 ease-out ${
        scrolled
          ? 'border-b border-line bg-[#FAF7F2]/95 shadow-sm backdrop-blur-md'
          : 'border-b border-transparent bg-[#FAF7F2]/85 backdrop-blur-sm'
      }`}
    >
      <nav className="container-page flex h-[68px] items-center justify-between gap-6" aria-label="Main navigation">
        <Link to="/" className="shrink-0" aria-label="Syne home">
          <Logo />
        </Link>

        <ul className="hidden items-center gap-7 lg:flex">
          {LINKS.map((link) => (
            <li key={link.href}>
              <a
                href={link.href}
                className="text-[0.84rem] font-medium text-ink-muted transition-colors hover:text-ink"
              >
                {link.label}
              </a>
            </li>
          ))}
        </ul>

        <div className="flex items-center gap-2.5">
          <Link
            to="/account"
            className="btn-quiet hidden !px-3 !py-2 text-[0.82rem] md:inline-flex"
          >
            {auth?.isAuthenticated ? `Account (${auth.user?.displayName})` : 'Account'}
          </Link>
          <Link
            to="/dataset"
            className="btn-quiet hidden !px-3 !py-2 text-[0.82rem] md:inline-flex"
          >
            Evaluation & Dataset
          </Link>
          <Link to="/app" className="btn-accent hidden !px-5 !py-2.5 text-[0.82rem] sm:inline-flex">
            Launch Sign Recognition
          </Link>
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            className="btn-quiet lg:hidden"
            aria-expanded={open}
            aria-controls="mobile-nav"
            aria-label={open ? 'Close menu' : 'Open menu'}
          >
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
              {open ? (
                <path d="M5 5l10 10M15 5L5 15" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
              ) : (
                <path d="M3 6h14M3 10h14M3 14h14" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
              )}
            </svg>
          </button>
        </div>
      </nav>

      {open && (
        <div id="mobile-nav" className="border-t border-line bg-surface lg:hidden">
          <ul className="container-page grid gap-1 py-4">
            {LINKS.map((link) => (
              <li key={link.href}>
                <a
                  href={link.href}
                  onClick={() => setOpen(false)}
                  className="block rounded-lg px-2 py-2.5 text-sm text-ink-soft hover:bg-paper-deep"
                >
                  {link.label}
                </a>
              </li>
            ))}
            <li>
              <Link
                to="/account"
                onClick={() => setOpen(false)}
                className="block rounded-lg px-2 py-2.5 text-sm text-ink-soft hover:bg-paper-deep"
              >
                {auth?.isAuthenticated ? `Account (${auth.user?.displayName})` : 'Account / Sign in'}
              </Link>
            </li>
            <li>
              <Link
                to="/dataset"
                onClick={() => setOpen(false)}
                className="block rounded-lg px-2 py-2.5 text-sm text-ink-soft hover:bg-paper-deep"
              >
                Evaluation & Dataset
              </Link>
            </li>
            <li className="pt-2">
              <Link to="/app" className="btn-accent w-full" onClick={() => setOpen(false)}>
                Launch Sign Recognition
              </Link>
            </li>
          </ul>
        </div>
      )}
    </header>
  )
}

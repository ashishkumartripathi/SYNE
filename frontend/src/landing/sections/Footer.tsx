import { Link } from 'react-router-dom'
import Logo from '../../components/Logo'

const COLUMNS = [
  {
    title: 'Product',
    links: [
      { label: 'Recognition studio', to: '/app' },
      { label: 'Dataset studio', to: '/dataset' },
      { label: 'Supported vocabulary', href: '/#vocabulary' },
      { label: 'Limitations', href: '/#limitations' },
    ],
  },
  {
    title: 'Documentation',
    links: [
      { label: 'AI model card', href: '/docs/AI_MODEL_CARD.md' },
      { label: 'API reference (OpenAPI)', href: '/api/docs' },
      { label: 'Architecture', href: '/docs/ARCHITECTURE.md' },
      { label: 'Testing report', href: '/docs/TESTING_REPORT.md' },
    ],
  },
  {
    title: 'Governance & notices',
    links: [
      { label: 'Security & privacy', href: '/docs/SECURITY_AND_PRIVACY.md' },
      { label: 'Third-party notices', href: '/docs/THIRD_PARTY_NOTICES.md' },
      { label: 'Licence (MIT)', href: '/LICENSE' },
    ],
  },
]

export default function Footer() {
  return (
    <footer className="border-t border-white/10 bg-[#0A0908] text-charcoal-ink">
      <div className="container-page py-16">
        <div className="grid gap-10 sm:grid-cols-2 lg:grid-cols-[1.4fr_1fr_1fr_1fr]">
          <div>
            <Logo tone="light" />
            <p className="mt-4 max-w-[30ch] text-[0.86rem] leading-relaxed text-charcoal-muted">
              Accessible static hand-gesture recognition over 21 MediaPipe landmarks with local
              inference and dual 3D presenters.
            </p>
            <p className="mt-4 font-mono text-[10px] uppercase tracking-[0.12em] text-signal">
              Local FastAPI · Closed 12-gesture scope
            </p>
          </div>

          {COLUMNS.map((column) => (
            <nav key={column.title} aria-label={column.title}>
              <h3 className="font-mono text-[10px] uppercase tracking-[0.14em] text-charcoal-muted">
                {column.title}
              </h3>
              <ul className="mt-4 grid gap-2.5">
                {column.links.map((link) =>
                  'to' in link && link.to ? (
                    <li key={link.label}>
                      <Link
                        to={link.to}
                        className="text-[0.86rem] text-charcoal-ink/85 transition-colors hover:text-signal"
                      >
                        {link.label}
                      </Link>
                    </li>
                  ) : (
                    <li key={link.label}>
                      <a
                        href={link.href}
                        className="text-[0.86rem] text-charcoal-ink/85 transition-colors hover:text-signal"
                      >
                        {link.label}
                      </a>
                    </li>
                  ),
                )}
              </ul>
            </nav>
          ))}
        </div>

        <div className="mt-12 flex flex-col gap-3 border-t border-white/10 pt-6 sm:flex-row sm:items-center sm:justify-between">
          <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-charcoal-muted">
            © {new Date().getFullYear()} Syne · Sign-language communication platform
          </p>
          <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-charcoal-muted">
            Includes MIT & open-source 3D assets · see Third-Party Notices
          </p>
        </div>
      </div>
    </footer>
  )
}

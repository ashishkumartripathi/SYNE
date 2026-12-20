import { Link } from 'react-router-dom'
import Reveal from '../../components/Reveal'

export default function FinalCTA() {
  return (
    <section className="relative overflow-hidden bg-[#0E0D0C] text-charcoal-ink">
      {/* Angled crimson/orange polygonal horizon cut */}
      <div aria-hidden="true" className="relative h-12 w-full bg-paper-deep sm:h-16">
        <svg viewBox="0 0 1440 64" preserveAspectRatio="none" className="block h-full w-full">
          <polygon points="0,64 1440,64 1440,8 520,52 0,18" fill="#0E0D0C" />
        </svg>
      </div>

      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 opacity-85"
        style={{
          background:
            'radial-gradient(ellipse 64% 68% at 84% 74%, rgba(255,90,31,0.44), rgba(163,28,20,0.28) 44%, transparent 74%), radial-gradient(ellipse 46% 52% at 15% 24%, rgba(217,56,14,0.18), transparent 68%)',
        }}
      />

      <div className="container-page relative py-20 sm:py-28">
        <div className="flex flex-col items-start justify-between gap-10 lg:flex-row lg:items-end">
          <Reveal className="max-w-[42rem]">
            <span className="font-mono text-[10.5px] uppercase tracking-[0.18em] text-signal">
              Local studio ready
            </span>
            <h2 className="mt-5 text-display-lg text-charcoal-ink text-balance">
              Show a sign.{' '}
              <span className="bg-gradient-to-r from-[#FF8C5A] via-[#FF5A1F] to-[#E23E1B] bg-clip-text italic text-transparent">
                Inspect every prediction.
              </span>
            </h2>
            <p className="mt-4 max-w-[42ch] text-[0.98rem] leading-relaxed text-charcoal-muted text-pretty">
              No cloud login required. Run live webcam frames, still uploads, and dual 3D presenters locally.
            </p>
          </Reveal>

          <Reveal delay={0.06} className="flex flex-wrap items-center gap-3.5">
            <Link to="/app" className="btn-accent group">
              Launch Sign Recognition
              <svg
                width="15"
                height="15"
                viewBox="0 0 15 15"
                fill="none"
                aria-hidden="true"
                className="transition-transform duration-300 group-hover:translate-x-0.5"
              >
                <path
                  d="M2.5 7.5h9M8 3.5l4 4-4 4"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </Link>
            <Link
              to="/dataset"
              className="btn border border-white/25 bg-white/[0.06] px-6 py-3 text-charcoal-ink backdrop-blur-sm hover:border-signal/60 hover:bg-white/[0.12]"
            >
              Open Dataset Studio
            </Link>
          </Reveal>
        </div>
      </div>
    </section>
  )
}

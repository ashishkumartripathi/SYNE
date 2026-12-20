import Reveal from '../../components/Reveal'
import { Section, SectionHead } from '../../components/Section'

const GUARANTEES = [
  {
    badge: 'Privacy',
    title: 'Zero-retention inference',
    body: 'Frames decoded on /api/v1/predict/frame & /image stay strictly in memory and discard immediately.',
  },
  {
    badge: 'Consent',
    title: 'Operator-gated capture',
    body: 'Dataset storage is disabled by default (SIGNARY_ENABLE_DATA_CAPTURE=false) with consent & audit records.',
  },
  {
    badge: 'Accessibility',
    title: 'Contrast & keyboard first',
    body: 'High-contrast obsidian ink on warm ivory (#121110 on #FAF7F2), semantic focus rings, and aria-live announcements.',
  },
  {
    badge: 'Resilience',
    title: 'Reduced-motion & 2D fallback',
    body: 'Honors prefers-reduced-motion automatically and switches cleanly when WebGL is unavailable.',
  },
] as const

export default function AccessibilityPrivacy() {
  return (
    <Section id="accessibility-privacy" tone="travertine">
      <SectionHead
        eyebrow="Accessibility & privacy"
        index="09"
        title={
          <>
            Accessible by design,{' '}
            <span className="italic text-brand-600">private by default.</span>
          </>
        }
        intro="Zero third-party video clouds. Core recognition runs even when 3D motion is disabled."
      />

      <div className="mt-12 grid gap-x-12 gap-y-0 border-t border-line sm:grid-cols-2">
        {GUARANTEES.map((item, i) => (
          <Reveal key={item.title} delay={(i % 2) * 0.04} className="min-w-0 break-words border-b border-line py-7">
            <span className="font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-signal">
              {item.badge}
            </span>
            <h3 className="mt-2 text-[1.22rem] text-ink">{item.title}</h3>
            <p className="mt-2 text-[0.9rem] leading-relaxed text-ink-muted text-pretty">
              {item.body}
            </p>
          </Reveal>
        ))}
      </div>
    </Section>
  )
}

import HandGlyphSvg from '../../components/HandGlyphSvg'
import Reveal from '../../components/Reveal'
import { Section, SectionHead } from '../../components/Section'

const FACTS = [
  { figure: '21', label: '3D landmarks per hand', note: 'Wrist-centered & scale normalized' },
  { figure: '12', label: 'Verified static signs', note: 'Deterministic anatomical geometry' },
  { figure: '0', label: 'External frame uploads', note: 'In-memory local inference' },
] as const

export default function Solution() {
  return (
    <Section id="solution" tone="paper" className="border-b border-line">
      <div className="grid items-center gap-14 lg:grid-cols-[0.95fr_1.05fr] lg:gap-20">
        <Reveal delay={0.05} className="relative order-2 lg:order-1">
          <div className="relative grid gap-5 sm:grid-cols-[1.05fr_0.95fr] sm:items-end">
            <div className="overflow-hidden rounded-2xl border border-line bg-surface shadow-card">
              <img
                src="/images/sign-ok-hand-studio.webp"
                alt="Studio photograph of a human hand forming the OK sign"
                width={683}
                height={1024}
                loading="lazy"
                className="aspect-[4/5] w-full object-cover object-center"
              />
            </div>

            <div className="relative flex flex-col justify-between gap-5 rounded-2xl border border-line bg-surface p-6 shadow-card">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-muted">
                  21-pt Geometry
                </span>
                <span className="font-mono text-[10px] font-medium text-signal">+0.34 PASS</span>
              </div>

              <div className="flex justify-center py-2">
                <HandGlyphSvg gestureId="ok_sign" className="h-24 w-24" />
              </div>

              <div>
                <div className="flex items-baseline justify-between font-mono text-[11px]">
                  <span className="font-semibold text-ink">OK</span>
                  <span className="tabular text-brand-600">89%</span>
                </div>
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-paper-deep">
                  <div className="h-full w-[89%] rounded-full bg-gradient-to-r from-[#FF5A1F] to-[#961A12]" />
                </div>
                <div className="mt-4 border-t border-line pt-3 font-mono text-xs text-ink">
                  HELLO OK{' '}
                  <span className="inline-block h-[1em] w-[2px] translate-y-[2px] animate-breathe bg-signal align-middle" />
                </div>
              </div>
            </div>
          </div>
        </Reveal>

        <div className="order-1 lg:order-2">
          <SectionHead
            eyebrow="Visual translation"
            index="02"
            title={
              <>
                Handshape in,{' '}
                <span className="italic text-brand-600">spoken clarity</span> out.
              </>
            }
            intro="No black-box overlays. Every prediction renders as landmark geometry, score, and confirmable text."
          />

          <dl className="mt-12 grid gap-0 border-t border-line">
            {FACTS.map((fact, i) => (
              <Reveal
                key={fact.label}
                delay={i * 0.05}
                className="grid grid-cols-[5.5rem_1fr] items-baseline gap-4 border-b border-line py-5"
              >
                <dt className="font-display text-4xl text-brand-600 tabular">{fact.figure}</dt>
                <dd>
                  <div className="text-[1.06rem] font-medium text-ink">{fact.label}</div>
                  <div className="mt-0.5 text-[0.86rem] text-ink-muted">{fact.note}</div>
                </dd>
              </Reveal>
            ))}
          </dl>
        </div>
      </div>
    </Section>
  )
}

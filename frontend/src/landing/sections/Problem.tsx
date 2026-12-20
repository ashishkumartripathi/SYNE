import Reveal from '../../components/Reveal'
import { Section, SectionHead } from '../../components/Section'

const STATEMENTS = [
  {
    n: '01',
    keyword: 'Real frames only',
    note: 'Every frame routes locally through FastAPI and MediaPipe.',
  },
  {
    n: '02',
    keyword: 'Uncertainty beats guessing',
    note: 'Ambiguous handshapes surface as uncertain—never silent spam.',
  },
  {
    n: '03',
    keyword: 'Confidence + Margin',
    note: 'Both score (≥ 0.55) and lead (+0.20) must hold across 3 steady frames.',
  },
] as const

const METRICS = [
  { value: '0.55', label: 'Score floor' },
  { value: '+0.20', label: 'Margin lead' },
  { value: '3×', label: 'Steady lock' },
] as const

export default function Problem() {
  return (
    <Section id="introduction" tone="brand" className="overflow-hidden border-b border-white/10">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -right-32 top-0 h-[440px] w-[440px] rounded-full opacity-40 blur-3xl"
        style={{
          background: 'radial-gradient(circle, rgba(255,90,31,0.28), rgba(150,26,18,0.12) 55%, transparent 75%)',
        }}
      />

      <div className="relative grid items-center gap-14 lg:grid-cols-[0.96fr_1.04fr] lg:gap-16">
        <div>
          <SectionHead
            eyebrow="Why Syne exists"
            index="01"
            invert
            title={
              <>
                Communication barriers{' '}
                <span className="bg-gradient-to-r from-[#FF7A45] via-[#FF5A1F] to-[#D9380E] bg-clip-text italic text-transparent">
                  are real.
                </span>
              </>
            }
            intro="Understanding starts with precision and honest boundaries."
          />

          <div className="mt-10 grid grid-cols-3 gap-4 border-y border-white/12 py-6">
            {METRICS.map((m) => (
              <div key={m.label}>
                <div className="font-display text-3xl text-charcoal-ink tabular sm:text-4xl">
                  {m.value}
                </div>
                <div className="mt-1 font-mono text-[10px] uppercase tracking-[0.14em] text-charcoal-muted">
                  {m.label}
                </div>
              </div>
            ))}
          </div>

          <ul className="mt-8 grid gap-0">
            {STATEMENTS.map((item, i) => (
              <Reveal
                as="li"
                key={item.n}
                delay={i * 0.06}
                className="flex items-baseline gap-5 border-t border-white/10 py-5 first:border-t-0 first:pt-0"
              >
                <span className="font-mono text-[11px] font-medium tracking-[0.14em] text-signal">
                  {item.n}
                </span>
                <div>
                  <h3 className="text-[1.22rem] text-charcoal-ink">{item.keyword}</h3>
                  <p className="mt-1 text-[0.9rem] text-charcoal-muted">{item.note}</p>
                </div>
              </Reveal>
            ))}
          </ul>
        </div>

        <Reveal delay={0.08} className="relative">
          <div className="relative overflow-hidden rounded-2xl bg-[#090808] shadow-ember">
            <img
              src="/images/sign-language-hands-studio.webp"
              alt="Two human hands forming clear sign language handshapes against a dark obsidian backdrop"
              width={1024}
              height={683}
              loading="lazy"
              className="aspect-[16/11] w-full object-cover object-center opacity-95"
            />
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0"
              style={{
                background:
                  'linear-gradient(180deg, rgba(14,13,12,0.12) 0%, rgba(14,13,12,0) 48%, rgba(14,13,12,0.86) 100%)',
              }}
            />
            <div className="relative flex flex-wrap items-center justify-between gap-2 border-t border-white/10 px-5 py-3.5 font-mono text-[10px] uppercase tracking-[0.12em]">
              <span className="text-charcoal-ink">Human handshape · Raw signal</span>
              <span className="text-signal">Gate 0.55 · Lead +0.20</span>
            </div>
          </div>
        </Reveal>
      </div>
    </Section>
  )
}

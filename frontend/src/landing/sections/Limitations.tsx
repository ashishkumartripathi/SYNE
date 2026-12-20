import Reveal from '../../components/Reveal'
import { Section, SectionHead } from '../../components/Section'

const ITEMS = [
  { tag: 'Scope', title: 'Static handshapes only', body: 'Single frames only—motion and facial grammar remain in research.' },
  { tag: 'Scope', title: 'Closed 12-gesture set', body: 'Outputs confirmed labels from a documented closed set.' },
  { tag: 'Model', title: 'ASL CNN disabled (3.85%)', body: 'Inherited CNN failed external verification and stays off by default.' },
  { tag: 'Model', title: 'Geometric rules baseline', body: 'Default landmark_core evaluates deterministic 21-point geometry.' },
  { tag: 'Input', title: 'One primary hand per frame', body: 'Pipeline tracks the highest-confidence hand detection.' },
  { tag: 'Safety', title: 'Prototype—not medical tooling', body: 'Do not rely on Syne as a sole safety-critical emergency channel.' },
] as const

const TAG_TONE: Record<string, string> = {
  Scope: 'border-brand-200 bg-brand-50 text-brand-700',
  Model: 'border-warn/25 bg-warn-soft text-warn',
  Input: 'border-line bg-surface text-ink-soft',
  Safety: 'border-danger/25 bg-danger-soft text-danger',
}

export default function Limitations() {
  return (
    <Section id="limitations" tone="paper" className="border-b border-line">
      <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
        <SectionHead
          eyebrow="Honest boundaries"
          index="08"
          title={
            <>
              Clear limits, <span className="italic text-brand-600">upfront.</span>
            </>
          }
          intro="Reliability begins by stating what is verified versus out of scope."
        />
        <a href="/docs/AI_MODEL_CARD.md" className="link-underline shrink-0 self-start text-[0.88rem] font-medium lg:self-end">
          Read AI Model Card
        </a>
      </div>

      <div className="mt-12 grid gap-x-10 gap-y-0 border-t border-line sm:grid-cols-2">
        {ITEMS.map((item, i) => (
          <Reveal key={item.title} delay={(i % 2) * 0.04} className="flex items-baseline gap-4 border-b border-line py-6">
            <span
              className={`shrink-0 rounded border px-2 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.1em] ${TAG_TONE[item.tag]}`}
            >
              {item.tag}
            </span>
            <div>
              <h3 className="text-[1.1rem] text-ink">{item.title}</h3>
              <p className="mt-1 text-[0.87rem] leading-relaxed text-ink-muted">{item.body}</p>
            </div>
          </Reveal>
        ))}
      </div>
    </Section>
  )
}

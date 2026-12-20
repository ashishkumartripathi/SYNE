import Reveal from '../../components/Reveal'
import { Section, SectionHead } from '../../components/Section'

const LAYERS = [
  {
    layer: 'Frontend & 3D',
    items: ['React 18', 'Three.js + R3F', 'Framer Motion'],
    note: 'Lazy WebGL stage with Michelle & Liam + crisp 2D fallback.',
  },
  {
    layer: 'FastAPI Runtime',
    items: ['FastAPI', 'Pydantic v2', 'Uvicorn'],
    note: 'Same-origin API with typed contracts and SHA-256 verification.',
  },
  {
    layer: 'Vision Pipeline',
    items: ['MediaPipe Hands', 'OpenCV', 'NumPy'],
    note: 'Extracts 21 landmarks; empty backgrounds exit early as "no hand".',
  },
  {
    layer: 'Engine Registry',
    items: ['landmark_core', 'landmark_ml', 'asl_cnn'],
    note: 'Deterministic rules active; diagnostic ML/CNN strictly separated.',
  },
] as const

const FLOW = [
  { n: '01', label: 'Browser', detail: 'camera / upload' },
  { n: '02', label: 'API', detail: 'validate · route' },
  { n: '03', label: 'Landmarks', detail: '21 pts · normalize' },
  { n: '04', label: 'Classifier', detail: '12 rules / ML' },
  { n: '05', label: 'Transcript', detail: '3x confirm · voice' },
] as const

export default function Technology() {
  return (
    <Section id="technology" tone="paper" className="overflow-hidden">
      <SectionHead
        eyebrow="Architecture"
        index="06"
        title={
          <>
            Local footprint,{' '}
            <span className="italic text-brand-600">modular</span> stack.
          </>
        }
        intro="Built to run cleanly on local hardware with bounded inference workers."
      />

      <Reveal delay={0.04} className="mt-12">
        <div className="grid border-y border-line md:grid-cols-5 md:divide-x md:divide-line">
          {FLOW.map((node) => (
            <div key={node.label} className="flex flex-col justify-between gap-2 px-4 py-5">
              <span className="font-mono text-[10px] font-medium tracking-[0.16em] text-signal">
                {node.n}
              </span>
              <span className="font-display text-2xl text-ink">{node.label}</span>
              <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-muted">
                {node.detail}
              </span>
            </div>
          ))}
        </div>
      </Reveal>

      <div className="mt-12 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
        {LAYERS.map((layer, i) => (
          <Reveal key={layer.layer} delay={i * 0.04} className="border-t border-line pt-5">
            <h3 className="text-[1.15rem] text-ink">{layer.layer}</h3>
            <ul className="mt-3 flex flex-wrap gap-1.5">
              {layer.items.map((item) => (
                <li
                  key={item}
                  className="rounded border border-line bg-surface px-2 py-0.5 font-mono text-[10px] text-ink-soft"
                >
                  {item}
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[0.84rem] leading-relaxed text-ink-muted">{layer.note}</p>
          </Reveal>
        ))}
      </div>
    </Section>
  )
}

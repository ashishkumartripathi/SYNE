import Reveal from '../../components/Reveal'
import { Section, SectionHead } from '../../components/Section'

const CAPABILITIES = [
  { n: '01', title: 'Live Camera · 4 fps', summary: '21 MediaPipe landmarks decoded locally in memory.' },
  { n: '02', title: 'Direct Upload', summary: 'PNG, JPEG, WebP & BMP routed identically to camera frames.' },
  { n: '03', title: 'Margin Gating', summary: 'Top score and +0.20 runner-up lead checked on every frame.' },
  { n: '04', title: '3D Dual Presenters', summary: 'Michelle & Liam sign with Pause, Replay, and 0.5x cadence.' },
  { n: '05', title: '3-Frame Confirm', summary: 'Stable locks stage explicit Confirm, Reject, or Retry review.' },
  { n: '06', title: 'Editable Speech', summary: 'Direct text editing paired with Web Speech vocal output.' },
] as const

export default function Features() {
  return (
    <Section id="features" tone="travertine" className="border-b border-line">
      <div className="grid gap-12 lg:grid-cols-[0.78fr_1.22fr] lg:gap-16">
        <div className="lg:sticky lg:top-24 lg:self-start">
          <SectionHead
            eyebrow="Product capabilities"
            index="05"
            title={
              <>
                Six essential controls,{' '}
                <span className="italic text-brand-600">zero noise.</span>
              </>
            }
            intro="Every interaction in Syne maps directly to verified live routes."
          />
        </div>

        <ul className="border-t border-line">
          {CAPABILITIES.map((item, i) => (
            <Reveal
              as="li"
              key={item.n}
              delay={(i % 3) * 0.04}
              className="grid grid-cols-[3rem_1fr] items-baseline gap-4 border-b border-line py-6 sm:grid-cols-[3.5rem_14rem_1fr]"
            >
              <span className="font-mono text-[11px] font-semibold tracking-[0.14em] text-signal">
                {item.n}
              </span>
              <h3 className="text-[1.28rem] text-ink">{item.title}</h3>
              <p className="col-span-2 text-[0.9rem] leading-relaxed text-ink-muted sm:col-span-1">
                {item.summary}
              </p>
            </Reveal>
          ))}
        </ul>
      </div>
    </Section>
  )
}

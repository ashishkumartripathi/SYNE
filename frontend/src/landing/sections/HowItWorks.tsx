import { motion, useReducedMotion, useScroll, useTransform } from 'framer-motion'
import { useRef, useState } from 'react'
import Reveal from '../../components/Reveal'
import { Section, SectionHead } from '../../components/Section'

const FLOW_NODES = [
  {
    step: '01',
    label: 'Sign',
    caption: 'Camera frame or still captured locally',
    detail: 'Video samples every 250 ms (<=640 px) or uploaded images process directly in memory.',
    tag: '4 fps / JPEG',
  },
  {
    step: '02',
    label: 'Recognize',
    caption: '21 MediaPipe 3D landmarks mapped',
    detail: 'Coordinates center at wrist and normalize by palm width for distance invariance.',
    tag: '21 pts · 3D',
  },
  {
    step: '03',
    label: 'Understand',
    caption: 'Rules + margin gate verified',
    detail: 'Both score (>= 0.55) and margin over runner-up (+0.20) must hold before staging.',
    tag: '>= 0.55 · +0.20',
  },
  {
    step: '04',
    label: 'Communicate',
    caption: '3 steady frames trigger 3D & speech',
    detail: 'Confirmed tokens append cleanly, sign via Michelle or Liam, and speak aloud on command.',
    tag: '3x confirm · 3D',
  },
] as const

export default function HowItWorks() {
  const [activeStage, setActiveStage] = useState(0)
  const reduce = useReducedMotion()
  const activeNode = FLOW_NODES[activeStage]
  const wrapRef = useRef<HTMLDivElement>(null)
  const { scrollYProgress } = useScroll({
    target: wrapRef,
    offset: ['start end', 'end start'],
  })
  const emberGlow = useTransform(scrollYProgress, [0, 0.5, 1], [0.15, 0.5, 0.2])

  return (
    <Section id="how-it-works" tone="charcoal" className="overflow-hidden border-b border-white/10">
      <div ref={wrapRef} className="relative">
        <motion.div
          aria-hidden="true"
          style={reduce ? { opacity: 0.3 } : { opacity: emberGlow }}
          className="pointer-events-none absolute -left-24 top-10 h-[380px] w-[520px] rounded-full blur-3xl"
        >
          <div
            className="h-full w-full rounded-full"
            style={{
              background:
                'radial-gradient(circle, rgba(255,90,31,0.34), rgba(150,26,18,0.14) 55%, transparent 78%)',
            }}
          />
        </motion.div>

        <SectionHead
          eyebrow="Communication journey"
          index="03"
          invert
          title={
            <>
              Four transitions from{' '}
              <span className="italic text-[#FF7A45]">motion to voice.</span>
            </>
          }
          intro="Inspect each gate along the real-time path."
        />

        <Reveal delay={0.05} className="relative mt-12">
          <div
            className="grid gap-0 border-y border-white/15 md:grid-cols-4 md:divide-x md:divide-white/12"
            role="tablist"
            aria-label="Syne communication journey stages"
          >
            {FLOW_NODES.map((node, i) => {
              const isSelected = activeStage === i
              return (
                <button
                  key={node.step}
                  type="button"
                  role="tab"
                  aria-selected={isSelected}
                  onClick={() => setActiveStage(i)}
                  className={`group relative flex flex-col justify-between p-6 text-left transition-colors ${
                    isSelected ? 'bg-white/[0.06]' : 'hover:bg-white/[0.03]'
                  }`}
                >
                  <span
                    aria-hidden="true"
                    className={`absolute inset-x-0 top-0 h-[2px] transition-opacity ${
                      isSelected
                        ? 'bg-gradient-to-r from-[#FF5A1F] to-[#A31C14] opacity-100'
                        : 'bg-white/20 opacity-0 group-hover:opacity-60'
                    }`}
                  />
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`font-mono text-xs font-semibold tracking-[0.16em] ${
                        isSelected ? 'text-signal' : 'text-charcoal-muted'
                      }`}
                    >
                      {node.step}
                    </span>
                    <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-charcoal-muted">
                      {node.tag}
                    </span>
                  </div>
                  <div className="mt-7">
                    <div className="font-display text-3xl text-charcoal-ink">{node.label}</div>
                    <p className="mt-1.5 text-[0.84rem] leading-snug text-charcoal-muted">
                      {node.caption}
                    </p>
                  </div>
                </button>
              )
            })}
          </div>

          <motion.div
            key={activeNode.step}
            initial={reduce ? false : { opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
            className="mt-6 flex flex-wrap items-center justify-between gap-4 border-l-2 border-signal pl-5"
            role="tabpanel"
          >
            <div>
              <span className="font-mono text-[10.5px] font-medium uppercase tracking-[0.14em] text-signal">
                Stage {activeNode.step} · {activeNode.label}
              </span>
              <p className="mt-1 max-w-[66ch] text-[0.95rem] text-charcoal-ink">
                {activeNode.detail}
              </p>
            </div>
            <span className="font-mono text-[11px] uppercase tracking-[0.12em] text-charcoal-muted">
              {activeNode.tag}
            </span>
          </motion.div>
        </Reveal>
      </div>
    </Section>
  )
}

import { motion, useReducedMotion, useScroll, useTransform } from 'framer-motion'
import { useRef } from 'react'
import { Link } from 'react-router-dom'
import ApiStatus from '../../components/ApiStatus'
import HeroSceneWrapper from '../HeroSceneWrapper'

export default function Hero() {
  const reduce = useReducedMotion()
  const sectionRef = useRef<HTMLElement>(null)
  const { scrollYProgress } = useScroll({
    target: sectionRef,
    offset: ['start start', 'end start'],
  })
  const glowY = useTransform(scrollYProgress, [0, 1], [0, 80])
  const facetX = useTransform(scrollYProgress, [0, 1], [0, -36])

  return (
    <section
      ref={sectionRef}
      className="relative overflow-hidden bg-paper pt-[76px]"
      aria-labelledby="hero-heading"
    >
      {/* Diffused warm ember & deep-red atmospheric layers */}
      <motion.div
        aria-hidden="true"
        style={reduce ? undefined : { y: glowY }}
        className="pointer-events-none absolute -top-24 right-[-8%] h-[560px] w-[560px] rounded-full opacity-75 blur-3xl"
      >
        <div
          className="h-full w-full rounded-full"
          style={{
            background:
              'radial-gradient(circle at 42% 42%, rgba(255,90,31,0.22), rgba(169,46,17,0.12) 48%, transparent 74%)',
          }}
        />
      </motion.div>

      <motion.div
        aria-hidden="true"
        style={reduce ? undefined : { x: facetX }}
        className="pointer-events-none absolute -left-24 bottom-8 h-[400px] w-[460px] opacity-60 blur-3xl"
      >
        <div
          className="h-full w-full rounded-full"
          style={{
            background:
              'radial-gradient(circle at 50% 50%, rgba(255,112,56,0.16), rgba(150,26,18,0.06) 55%, transparent 75%)',
          }}
        />
      </motion.div>

      {/* Architectural hairline vector grid + polygonal diagonal plane */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          backgroundImage:
            'linear-gradient(to right, rgba(18,17,16,0.032) 1px, transparent 1px), linear-gradient(to bottom, rgba(18,17,16,0.032) 1px, transparent 1px)',
          backgroundSize: '96px 96px',
        }}
      />

      <div className="container-page relative grid items-center gap-y-12 pb-20 pt-10 lg:grid-cols-[1.08fr_0.92fr] lg:gap-x-12 lg:pb-24 lg:pt-14">
        <div className="min-w-0 w-full max-w-[40rem]">
          <motion.div
            initial={reduce ? false : { opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}
            className="inline-flex flex-wrap items-center gap-2.5 rounded-full border border-brand-200 bg-surface/85 px-3.5 py-1.5 backdrop-blur-sm"
          >
            <span className="h-1.5 w-1.5 rounded-full bg-signal" aria-hidden="true" />
            <span className="font-mono text-[10px] font-medium uppercase tracking-[0.16em] text-brand-700">
              Sign language · AI · Communication
            </span>
          </motion.div>

          <motion.h1
            id="hero-heading"
            initial={reduce ? false : { opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7, delay: 0.05, ease: [0.22, 1, 0.36, 1] }}
            className="mt-6 text-display-xl text-ink text-balance"
          >
            Communication,{' '}
            <span className="bg-gradient-to-r from-[#FF5A1F] via-[#D9380E] to-[#8C1914] bg-clip-text italic text-transparent">
              made more accessible.
            </span>
          </motion.h1>

          <motion.p
            initial={reduce ? false : { opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.65, delay: 0.12, ease: [0.22, 1, 0.36, 1] }}
            className="mt-6 max-w-[42ch] text-[1.05rem] leading-relaxed text-ink-soft text-pretty"
          >
            A person signs, Syne inspects static handshape locally (with motion recognition in
            experimental research), and your 3D presenter responds cleanly.
          </motion.p>

          <motion.div
            initial={reduce ? false : { opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.65, delay: 0.18, ease: [0.22, 1, 0.36, 1] }}
            className="mt-9 flex flex-wrap items-center gap-3.5"
          >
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
            <a href="#introduction" className="btn-ghost">
              Explore Syne
            </a>
          </motion.div>

          <div className="mt-10 flex flex-wrap items-center justify-between gap-4 border-t border-line pt-5">
            <div className="flex items-center gap-4 font-mono text-[10px] uppercase tracking-[0.14em] text-ink-muted">
              <span>01 Sign</span>
              <span aria-hidden="true" className="text-signal">→</span>
              <span>02 Recognize</span>
              <span aria-hidden="true" className="text-signal">→</span>
              <span>03 Speak</span>
            </div>
            <ApiStatus />
          </div>
        </div>

        <div className="relative min-w-0 w-full">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -inset-4 -z-10 rounded-[2rem] opacity-65 blur-2xl"
            style={{
              background:
                'radial-gradient(circle at 60% 35%, rgba(255,90,31,0.18), rgba(150,26,18,0.08) 55%, transparent 78%)',
            }}
          />
          <HeroSceneWrapper />
        </div>
      </div>

      {/* Polygonal architectural cut transitioning into obsidian dark Problem section */}
      <div aria-hidden="true" className="relative h-14 w-full overflow-hidden bg-paper sm:h-20">
        <svg
          viewBox="0 0 1440 80"
          preserveAspectRatio="none"
          className="block h-full w-full"
        >
          <polygon points="0,80 1440,80 1440,12 960,54 380,6 0,48" fill="#0E0D0C" />
          <polyline
            points="0,48 380,6 960,54 1440,12"
            fill="none"
            stroke="#FF5A1F"
            strokeOpacity="0.45"
            strokeWidth="1.5"
          />
        </svg>
      </div>
    </section>
  )
}

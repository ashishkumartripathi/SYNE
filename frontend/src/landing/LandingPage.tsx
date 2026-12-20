import { Suspense } from 'react'
import AmbientPhysicsBall from '../components/AmbientPhysicsBall'
import Reveal from '../components/Reveal'
import { Section, SectionHead } from '../components/Section'
import LiveDemo from './LiveDemo'
import Nav from './Nav'
import AccessibilityPrivacy from './sections/AccessibilityPrivacy'
import Features from './sections/Features'
import FinalCTA from './sections/FinalCTA'
import Footer from './sections/Footer'
import Hero from './sections/Hero'
import HowItWorks from './sections/HowItWorks'
import Limitations from './sections/Limitations'
import Problem from './sections/Problem'
import Solution from './sections/Solution'
import Technology from './sections/Technology'
import VocabularyShowcase from './sections/VocabularyShowcase'

export default function LandingPage() {
  return (
    <div className="relative">
      <AmbientPhysicsBall />
      <div className="relative z-10">
        <Nav />
        <main id="main">
        <Hero />
        <Problem />
        <Solution />
        <HowItWorks />

        <Section id="demo" tone="paper" className="border-b border-line">
          <div className="grid gap-10 lg:grid-cols-[0.72fr_1.28fr] lg:items-start lg:gap-14">
            <div className="lg:sticky lg:top-24">
              <SectionHead
                eyebrow="Live inference demo"
                index="04"
                title={
                  <>
                    Real on-device recognition,{' '}
                    <span className="italic text-brand-600">not a mock-up.</span>
                  </>
                }
                intro="Drop a hand image or enable your camera to test live recognition with confidence gates."
              />
              <ul className="mt-7 grid gap-2 border-t border-line pt-5">
                {[
                  'Local camera & image landmark inference',
                  'Explicit confidence, uncertainty, and human confirmation',
                ].map((item) => (
                  <li key={item} className="flex items-center gap-2.5 font-mono text-[11px] uppercase tracking-[0.08em] text-ink-soft">
                    <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-signal" aria-hidden="true" />
                    {item}
                  </li>
                ))}
              </ul>
            </div>

            <Reveal delay={0.05}>
              <Suspense fallback={<div className="card h-[360px] animate-pulse bg-paper" />}>
                <LiveDemo />
              </Suspense>
            </Reveal>
          </div>
        </Section>

        <Features />
        <Technology />
        <div aria-hidden="true" className="relative h-12 w-full bg-paper sm:h-16">
          <svg viewBox="0 0 1440 64" preserveAspectRatio="none" className="block h-full w-full">
            <polygon points="0,64 1440,64 1440,6 760,50 0,14" fill="#0E0D0C" />
            <polyline
              points="0,14 760,50 1440,6"
              fill="none"
              stroke="#FF5A1F"
              strokeOpacity="0.4"
              strokeWidth="1.4"
            />
          </svg>
        </div>
        <VocabularyShowcase />
        <Limitations />
        <AccessibilityPrivacy />
        <FinalCTA />
        </main>
        <Footer />
      </div>
    </div>
  )
}

import type { ReactNode } from 'react'
import Reveal from './Reveal'

export function Section({
  id,
  children,
  className = '',
  tone = 'paper',
}: {
  id?: string
  children: ReactNode
  className?: string
  tone?: 'paper' | 'card' | 'brand' | 'charcoal' | 'travertine'
}) {
  const bg =
    tone === 'brand'
      ? 'bg-charcoal text-charcoal-ink'
      : tone === 'charcoal'
        ? 'bg-charcoal-soft text-charcoal-ink'
        : tone === 'travertine'
          ? 'bg-paper-deep text-ink'
          : tone === 'card'
            ? 'bg-surface text-ink'
            : 'bg-paper text-ink'
  return (
    <section id={id} className={`relative scroll-mt-[68px] py-20 sm:py-24 lg:py-28 ${bg} ${className}`}>
      <div className="container-page">{children}</div>
    </section>
  )
}

export function SectionHead({
  eyebrow,
  title,
  intro,
  align = 'left',
  invert = false,
  index,
}: {
  eyebrow: string
  title: ReactNode
  intro?: ReactNode
  align?: 'left' | 'center'
  invert?: boolean
  index?: string
}) {
  return (
    <Reveal className={align === 'center' ? 'mx-auto max-w-[48rem] text-center' : 'max-w-[48rem]'}>
      <div className={`flex items-center gap-3 ${align === 'center' ? 'justify-center' : ''}`}>
        <span className={`h-px w-8 ${invert ? 'bg-signal' : 'bg-line-strong'}`} />
        <span className={`eyebrow ${invert ? '!text-signal' : ''}`}>{eyebrow}</span>
        {index && (
          <span className={`font-mono text-[10px] tracking-[0.16em] ${invert ? 'text-charcoal-muted' : 'text-ink-faint'}`}>
            {index}
          </span>
        )}
      </div>
      <h2 className={`mt-4 text-display-md text-balance ${invert ? 'text-charcoal-ink' : 'text-ink'}`}>
        {title}
      </h2>
      {intro && (
        <p
          className={`mt-4 max-w-[52ch] text-[1rem] leading-relaxed text-pretty ${
            align === 'center' ? 'mx-auto' : ''
          } ${invert ? 'text-charcoal-muted' : 'text-ink-muted'}`}
        >
          {intro}
        </p>
      )}
    </Reveal>
  )
}

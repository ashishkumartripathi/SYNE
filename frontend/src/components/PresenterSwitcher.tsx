import { usePresenter, type PresenterId } from '../lib/presenter'

interface PresenterSwitcherProps {
  compact?: boolean
  className?: string
}

function AvatarSilhouette({ gender, active }: { gender: 'female' | 'male'; active: boolean }) {
  return (
    <svg
      width="26"
      height="26"
      viewBox="0 0 28 28"
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <circle
        cx="14"
        cy="14"
        r="13"
        fill={active ? '#E8F1FC' : '#F4F7FB'}
        stroke={active ? '#2463A6' : '#CBD5E1'}
        strokeWidth="1.2"
      />
      {gender === 'female' ? (
        <>
          <path
            d="M9.5 11.5C9.5 8.5 11.4 6.5 14 6.5C16.6 6.5 18.5 8.5 18.5 11.5V14.2C18.5 14.2 17 13.6 14 13.6C11 13.6 9.5 14.2 9.5 14.2V11.5Z"
            fill="#174574"
          />
          <circle cx="14" cy="10.8" r="2.9" fill="#F2C8A2" />
          <path d="M8.5 22.5C9 18.8 11.2 17 14 17C16.8 17 19 18.8 19.5 22.5H8.5Z" fill="#2463A6" />
        </>
      ) : (
        <>
          <path d="M10.8 9.2C11.2 7.2 12.5 6.4 14 6.4C15.5 6.4 16.8 7.2 17.2 9.2H10.8Z" fill="#1E293B" />
          <circle cx="14" cy="10.8" r="2.9" fill="#E8BA92" />
          <path d="M8 22.5C8.6 18.5 10.9 16.8 14 16.8C17.1 16.8 19.4 18.5 20 22.5H8Z" fill="#475569" />
        </>
      )}
    </svg>
  )
}

/**
 * Shared female / male presenter selector persisted across the Landing Page
 * and `/app` Recognition Studio.
 */
export default function PresenterSwitcher({ compact = false, className = '' }: PresenterSwitcherProps) {
  const { presenterId, setPresenterId, presenters } = usePresenter()
  const list: PresenterId[] = ['female', 'male']

  return (
    <div
      className={`inline-flex items-center gap-1 rounded-full border border-line bg-surface/92 p-1 shadow-sm backdrop-blur-md ${className}`}
      role="group"
      aria-label="Select 3D presenter"
    >
      {list.map((id) => {
        const p = presenters[id]
        const selected = presenterId === id
        return (
          <button
            key={id}
            type="button"
            aria-pressed={selected}
            onClick={() => setPresenterId(id)}
            title={
              p.available
                ? `${p.name} (${p.roleLabel})`
                : `${p.name} (${p.roleLabel}) — male GLB asset pending`
            }
            className={`inline-flex items-center gap-1.5 rounded-full transition-colors ${
              compact ? 'px-2 py-0.5 text-[10.5px]' : 'px-2.5 py-1 text-[11px]'
            } font-medium ${
              selected
                ? 'bg-brand-500 text-surface shadow-sm'
                : 'text-ink-soft hover:bg-paper hover:text-ink'
            }`}
          >
            <AvatarSilhouette gender={p.gender} active={selected} />
            <span>{p.name}</span>
            {!p.available && (
              <span
                className={`rounded-full px-1.5 py-0.2 font-mono text-[8.5px] uppercase tracking-[0.06em] ${
                  selected ? 'bg-surface/20 text-surface' : 'bg-warn-soft text-warn'
                }`}
              >
                Asset req.
              </span>
            )}
          </button>
        )
      })}
    </div>
  )
}

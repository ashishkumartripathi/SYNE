import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

export type PresenterId = 'female' | 'male'

export type PresenterProbeState = 'checking' | 'ready' | 'missing' | 'error'

export interface PresenterProfile {
  id: PresenterId
  name: string
  roleLabel: string
  gender: 'female' | 'male'
  modelUrl: string
  available: boolean
  probeState: PresenterProbeState
  hasFacialMorphs: boolean
  voiceRate: number
  voicePitch: number
  missingAssetNotice?: string
}

export const PRESENTER_STORAGE_KEY = 'signary.presenter.v1'

export const BASE_PRESENTERS: Record<PresenterId, PresenterProfile> = {
  female: {
    id: 'female',
    name: 'Michelle',
    roleLabel: 'Female presenter',
    gender: 'female',
    modelUrl: '/models/michelle.glb',
    available: true,
    probeState: 'ready',
    hasFacialMorphs: false,
    voiceRate: 0.96,
    voicePitch: 1.04,
  },
  male: {
    id: 'male',
    name: 'Liam',
    roleLabel: 'Male presenter',
    gender: 'male',
    modelUrl: '/models/male_presenter.glb',
    available: false,
    probeState: 'checking',
    hasFacialMorphs: false,
    voiceRate: 0.95,
    voicePitch: 0.92,
    missingAssetNotice:
      'Required Mixamo male GLB not installed at frontend/public/models/male_presenter.glb (29 torso/arm/hand bones, realistic silhouette, <= 6 MiB). Voice synthesis and transcript remain active.',
  },
}

interface PresenterContextValue {
  presenterId: PresenterId
  setPresenterId: (id: PresenterId) => void
  presenter: PresenterProfile
  presenters: Record<PresenterId, PresenterProfile>
  retryProbe: () => void
}

const PresenterContext = createContext<PresenterContextValue | null>(null)

function readInitialPresenterId(): PresenterId {
  try {
    const raw = window.localStorage.getItem(PRESENTER_STORAGE_KEY)
    if (raw === 'male' || raw === 'female') return raw
  } catch {
    /* ignore storage errors in private / jsdom contexts */
  }
  return 'female'
}

export function PresenterProvider({ children }: { children: ReactNode }) {
  const [presenterId, setPresenterIdState] = useState<PresenterId>(readInitialPresenterId)
  const [maleGlbAvailable, setMaleGlbAvailable] = useState(false)
  const [maleProbeState, setMaleProbeState] = useState<PresenterProbeState>('checking')
  const [probeNonce, setProbeNonce] = useState(0)

  useEffect(() => {
    let cancelled = false
    setMaleProbeState('checking')
    // Auto-enable male 3D presenter only if a real binary GLB (not SPA text/html fallback) responds.
    fetch(BASE_PRESENTERS.male.modelUrl, { method: 'HEAD' })
      .then((res) => {
        if (cancelled) return
        const ct = (res.headers.get('content-type') || '').toLowerCase()
        const isGlb = res.ok && !ct.includes('text/html')
        setMaleGlbAvailable(isGlb)
        setMaleProbeState(isGlb ? 'ready' : 'missing')
      })
      .catch(() => {
        if (!cancelled) {
          setMaleGlbAvailable(false)
          setMaleProbeState('error')
        }
      })
    return () => {
      cancelled = true
    }
  }, [probeNonce])

  const retryProbe = useCallback(() => {
    setProbeNonce((n) => n + 1)
  }, [])

  const setPresenterId = useCallback((id: PresenterId) => {
    setPresenterIdState(id)
    try {
      window.localStorage.setItem(PRESENTER_STORAGE_KEY, id)
    } catch {
      /* ignore storage failures */
    }
  }, [])

  const presenters = useMemo<Record<PresenterId, PresenterProfile>>(
    () => ({
      female: BASE_PRESENTERS.female,
      male: {
        ...BASE_PRESENTERS.male,
        available: maleGlbAvailable,
        probeState: maleProbeState,
      },
    }),
    [maleGlbAvailable, maleProbeState],
  )

  const presenter = presenters[presenterId]

  const value = useMemo(
    () => ({ presenterId, setPresenterId, presenter, presenters, retryProbe }),
    [presenterId, setPresenterId, presenter, presenters, retryProbe],
  )

  return <PresenterContext.Provider value={value}>{children}</PresenterContext.Provider>
}

export function usePresenter(): PresenterContextValue {
  const ctx = useContext(PresenterContext)
  if (!ctx) {
    return {
      presenterId: 'female',
      setPresenterId: () => undefined,
      presenter: BASE_PRESENTERS.female,
      presenters: BASE_PRESENTERS,
      retryProbe: () => undefined,
    }
  }
  return ctx
}

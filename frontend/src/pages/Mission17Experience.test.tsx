import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import * as THREE from 'three'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import RecognitionApp from '../app/RecognitionApp'
import LandingPage from '../landing/LandingPage'
import { api } from '../lib/api'
import { PRESENTER_STORAGE_KEY, PresenterProvider } from '../lib/presenter'
import { computeBoneBasisAdjustments, indexMixamoBones } from '../lib/presenterRig'

describe('Mission 17 Liam presenter calibration, CC0 imagery & communication journey UX', () => {
  beforeEach(() => {
    window.localStorage.clear()
    vi.restoreAllMocks()
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
    if (!('IntersectionObserver' in globalThis)) {
      vi.stubGlobal(
        'IntersectionObserver',
        class {
          observe() {}
          unobserve() {}
          disconnect() {}
        },
      )
    }
    Object.defineProperty(navigator, 'mediaDevices', {
      value: { getUserMedia: vi.fn().mockRejectedValue(new DOMException('No camera', 'NotFoundError')) },
      configurable: true,
    })

    vi.spyOn(api, 'health').mockResolvedValue({
      status: 'ok',
      version: '1.0.0',
      uptimeSeconds: 5,
      checks: { registry: 'ok', classifier: 'ok', detector: 'ok' },
      model: { id: 'signary-landmark-core-v1', version: '1.0.0', loaded: true },
      engines: 2,
    })
    vi.spyOn(api, 'modelInfo').mockResolvedValue({
      defaultEngine: 'landmark_core',
      engines: { landmark_ml: { available: false } },
      model: {
        id: 'signary-landmark-core-v1',
        version: '1.0.0',
        displayName: 'Signary Landmark Core v1',
        architecture: '21-landmark rules',
        inputSize: 21,
        status: 'active',
        usable: true,
        trained: false,
        calibrated: false,
        createdAt: '2026-12-06T00:00:00Z',
        classCount: 12,
        rawClasses: ['open_palm', 'peace_sign', 'l_sign'],
        sha256: {},
        provenance: {},
        metrics: {},
        decisionPolicy: { confidenceThreshold: 0.62, marginThreshold: 0.14 },
        notes: 'Deterministic baseline',
      },
      decisionPolicy: {
        confidenceThreshold: 0.62,
        marginThreshold: 0.14,
        handDetectionConfidence: 0.55,
        cropPadding: 0.28,
        minHandFraction: 0.04,
      },
      runtime: { engines: 2, registry: 'ok', classifier: 'ok', detector: 'ok', startupError: null },
    })
  })

  it('computes identity adjustments for canonical Mixamo rigs and corrects rotated VALID rest axes', () => {
    const canonicalGroup = new THREE.Group()
    const headA = new THREE.Bone()
    headA.name = 'mixamorig:Head'
    canonicalGroup.add(headA)
    const indexedA = indexMixamoBones(canonicalGroup)
    const adjA = computeBoneBasisAdjustments(canonicalGroup, indexedA.bones)
    expect(adjA.size).toBe(0)

    const rotatedGroup = new THREE.Group()
    const headB = new THREE.Bone()
    headB.name = 'Head'
    headB.quaternion.setFromEuler(new THREE.Euler(0, Math.PI / 2, 0))
    rotatedGroup.add(headB)
    const indexedB = indexMixamoBones(rotatedGroup)
    const adjB = computeBoneBasisAdjustments(rotatedGroup, indexedB.bones)
    expect(adjB.has('mixamorig:Head')).toBe(true)
  })

  it('renders Landing Page communication journey tabs and verified CC0 photography', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(new Uint8Array([0x67, 0x6c, 0x54, 0x46]), {
        status: 200,
        headers: { 'content-type': 'model/gltf-binary' },
      }),
    )
    const user = userEvent.setup()

    render(
      <MemoryRouter>
        <PresenterProvider>
          <LandingPage />
        </PresenterProvider>
      </MemoryRouter>,
    )

    expect(screen.getByText(/Sign language · AI · Communication/i)).toBeInTheDocument()
    const imgs = screen.getAllByRole('img')
    const photoSrcs = imgs
      .filter((el) => el.tagName === 'IMG')
      .map((el) => el.getAttribute('src'))
    expect(photoSrcs).toContain('/images/sign-language-hands-studio.webp')
    expect(photoSrcs).toContain('/images/sign-ok-hand-studio.webp')

    const understandTab = screen.getByRole('tab', { name: /Understand/i })
    await user.click(understandTab)
    expect(understandTab).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByText(/Stage 03 · Understand/i)).toBeInTheDocument()
  })

  it('activates Liam 3D presenter cleanly inside Recognition Studio when male_presenter.glb returns binary HTTP 200', async () => {
    window.localStorage.setItem(PRESENTER_STORAGE_KEY, 'male')
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(new Uint8Array([0x67, 0x6c, 0x54, 0x46]), {
        status: 200,
        headers: { 'content-type': 'model/gltf-binary' },
      }),
    )

    render(
      <MemoryRouter>
        <PresenterProvider>
          <RecognitionApp />
        </PresenterProvider>
      </MemoryRouter>,
    )

    await waitFor(() => {
      const liamBtns = screen.getAllByRole('button', { name: /Liam/i })
      expect(liamBtns[0]).toHaveAttribute('aria-pressed', 'true')
    })
    expect(screen.queryByText(/Male 3D asset missing/i)).not.toBeInTheDocument()
  })
})

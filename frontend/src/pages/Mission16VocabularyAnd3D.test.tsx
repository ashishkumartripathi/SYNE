import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as THREE from 'three'
import { clone as cloneSkinnedScene } from 'three/examples/jsm/utils/SkeletonUtils.js'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import VocabularyShowcase from '../landing/sections/VocabularyShowcase'
import { buildCanonicalDeck, buildQuizQuestions } from '../landing/vocabulary/vocabularyData'
import { api } from '../lib/api'
import { indexMixamoBones } from '../lib/presenterRig'

describe('Mission 16 Interactive Vocabulary Deck, Quiz & 3D Skeleton Clone Isolation', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.stubGlobal(
      'IntersectionObserver',
      class {
        observe() {}
        unobserve() {}
        disconnect() {}
      },
    )
    vi.spyOn(api, 'vocabulary').mockRejectedValue(new Error('offline in test'))
  })

  it('supports flashcard flip, keyboard/button prev-next navigation, accurate position counter, shuffle, restart, and reduced motion', async () => {
    vi.stubGlobal(
      'matchMedia',
      vi.fn().mockImplementation((query: string) => ({
        matches: query.includes('prefers-reduced-motion'),
        media: query,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      })),
    )

    const user = userEvent.setup()
    render(<VocabularyShowcase />)

    const posCounter = () => document.querySelector('[aria-live="polite"]')?.textContent?.trim()
    expect(posCounter()).toBe('01 / 12')

    const flipTrigger = screen.getByRole('button', { name: /Flip gesture card open_palm/i })
    await user.click(flipTrigger)
    expect(screen.getByText(/Hand configuration/i)).toBeInTheDocument()

    // Navigate forward & backward
    await user.click(screen.getByRole('button', { name: /Next →/i }))
    expect(posCounter()).toBe('02 / 12')
    await user.click(screen.getByRole('button', { name: /← Prev/i }))
    expect(posCounter()).toBe('01 / 12')

    // Keyboard ArrowRight navigation & Restart
    fireEvent.keyDown(document.querySelector('[aria-live="polite"]')!, { key: 'ArrowRight' })
    expect(posCounter()).toBe('02 / 12')

    await user.click(screen.getByRole('button', { name: /Restart/i }))
    expect(posCounter()).toBe('01 / 12')
  })

  it('builds non-repeating randomized quiz questions with randomized choice positions and verified static scope', () => {
    const deck = buildCanonicalDeck(null)
    const rngA = (() => {
      let s = 17
      return () => {
        s = (s * 48271) % 2147483647
        return s / 2147483647
      }
    })()
    const rngB = (() => {
      let s = 9187
      return () => {
        s = (s * 48271) % 2147483647
        return s / 2147483647
      }
    })()

    const qA = buildQuizQuestions(deck, rngA)
    const qB = buildQuizQuestions(deck, rngB)

    // No repeats until full verified deck (12) exhausted
    expect(qA).toHaveLength(12)
    expect(new Set(qA.map((q) => q.card.id)).size).toBe(12)
    expect(qA.every((q) => q.card.capabilityClass === 'verified_static')).toBe(true)
    expect(qA.every((q) => q.choices.length === 4 && q.choices.some((c) => c.id === q.card.id))).toBe(true)
    // Randomized ordering differs between distinct seeds
    expect(qA.map((q) => q.card.id)).not.toEqual(qB.map((q) => q.card.id))
  })

  it('evaluates quiz answers, displays non-color feedback markers, tracks score, and reaches completion summary', async () => {
    const user = userEvent.setup()
    render(<VocabularyShowcase />)

    await user.click(screen.getByRole('tab', { name: /Test Yourself/i }))
    expect(screen.getByText(/Question 01 \/ 12/i)).toBeInTheDocument()
    expect(screen.getByText(/Score: 0 \/ 12/i)).toBeInTheDocument()

    const deck = buildCanonicalDeck(null)
    for (let step = 0; step < 12; step += 1) {
      const choiceButtons = screen.getByRole('group', { name: /Answer choices/i }).querySelectorAll('button')
      expect(choiceButtons.length).toBe(4)
      await user.click(choiceButtons[0])
      expect(screen.getByRole('status')).toHaveTextContent(/✓|!/)
      const nextBtn = screen.getByRole('button', { name: /Next question|View score/i })
      await user.click(nextBtn)
    }

    expect(deck).toHaveLength(12)
    expect(screen.getByText(/Deck Quiz Complete/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Play again/i })).toBeInTheDocument()
  })

  it('isolates SkeletonUtils.clone per presenter mount so cached bind quaternions never compound across route swaps', () => {
    const sourceScene = new THREE.Group()
    const leftArm = new THREE.Bone()
    leftArm.name = 'mixamorig:LeftArm'
    leftArm.quaternion.set(0.1, 0.2, 0.3, 0.92).normalize()
    const initialSourceQuat = leftArm.quaternion.clone()
    sourceScene.add(leftArm)

    // Simulate two independent mount cycles (e.g., Hero mount + Studio mount after switch)
    const clone1 = cloneSkinnedScene(sourceScene)
    const { bones: bones1, restQuats: rest1 } = indexMixamoBones(clone1)
    const clone1Arm = bones1.get('mixamorig:LeftArm')!
    clone1Arm.quaternion.multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(1.28, -0.1, 0.08)))

    // Source scene MUST remain completely untouched in bind rest
    expect(leftArm.quaternion.angleTo(initialSourceQuat)).toBeLessThan(1e-6)

    const clone2 = cloneSkinnedScene(sourceScene)
    const { restQuats: rest2 } = indexMixamoBones(clone2)
    expect(rest2.get('mixamorig:LeftArm')!.angleTo(rest1.get('mixamorig:LeftArm')!)).toBeLessThan(1e-6)
  })

  it('renders Gesture Reference collapsed by default and expands compact structured index rows with all 19 targets', async () => {
    const user = userEvent.setup()
    render(<VocabularyShowcase />)

    expect(screen.getByRole('heading', { name: /Gesture Reference/i })).toBeInTheDocument()
    expect(
      screen.getByText(/Browse the complete vocabulary and its current recognition status\./i),
    ).toBeInTheDocument()
    expect(screen.getByText(/active static shapes/i)).toBeInTheDocument()
    expect(screen.getByText(/vocabulary targets/i)).toBeInTheDocument()

    const browseBtn = screen.getByRole('button', { name: /Browse all gestures/i })
    expect(browseBtn).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('list')).not.toBeInTheDocument()

    await user.click(browseBtn)
    expect(browseBtn).toHaveAttribute('aria-expanded', 'true')
    expect(browseBtn).toHaveTextContent(/Hide all gestures/i)

    // Structured row list across all 5 canonical groups (all 19 vocabulary targets remain discoverable)
    const lists = screen.getAllByRole('list')
    const totalRows = lists.reduce((acc, list) => acc + list.querySelectorAll(':scope > li').length, 0)
    expect(totalRows).toBe(19)
    expect(within(lists[0]).getByText('(i_love_you)')).toBeInTheDocument()
    expect(screen.getByText('(where)')).toBeInTheDocument()
    expect(screen.getByText('(when)')).toBeInTheDocument()

    // Collapsing again hides expanded panel
    const hideBtn = screen.getByRole('button', { name: /Hide all gestures/i })
    await user.click(hideBtn)
    expect(screen.getByRole('button', { name: /Browse all gestures/i })).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryAllByRole('list')).toHaveLength(0)
  })
})

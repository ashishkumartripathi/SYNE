import { render, screen, fireEvent, act } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { renderHook } from '@testing-library/react'
import { PresenterProvider } from '../lib/presenter'
import RecognitionApp from './RecognitionApp'
import TranscriptPanel from './TranscriptPanel'
import { useTranscript } from './useTranscript'

vi.mock('../recognition/mediapipeLocal', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../recognition/mediapipeLocal')>()
  return {
    ...actual,
    getLatestHolisticObservation: () => null,
    getLatestObservedLocalHands: () => [],
    prewarmLocalRecognizer: vi.fn().mockResolvedValue(false),
    recognizeImageFileLocally: vi.fn().mockResolvedValue(null),
    recognizeVideoFrameLocally: vi.fn().mockResolvedValue(null),
  }
})

describe('Mission 10 Frontend Remediation (ARC-02, ARC-03, ARC-07)', () => {
  it('ARC-07: commitGesture returns CommitEvent synchronously without relying on async state batching', () => {
    const { result } = renderHook(() => useTranscript())
    let emitted: ReturnType<typeof result.current.commitGesture> = null
    act(() => {
      emitted = result.current.commitGesture({
        id: 'hello',
        label: 'hello',
        display: 'Hello',
        kind: 'word',
        meaning: 'Greeting',
      })
    })
    expect(emitted).not.toBeNull()
    expect((emitted as { text: string } | null)?.text).toBe('Hello')
    expect(result.current.text).toBe('Hello')
  })

  it('ARC-02: blocks image upload in landmark_temporal mode with recovery actions', async () => {
    render(
      <MemoryRouter>
        <PresenterProvider>
          <RecognitionApp />
        </PresenterProvider>
      </MemoryRouter>,
    )

    // Reveal engine selector if hidden in desktop simple mode
    if (!screen.queryByLabelText(/recognition engine/i)) {
      const advBtn = await screen.findByRole('button', { name: /advanced/i })
      fireEvent.click(advBtn)
    }

    const engineSelect = screen.getByLabelText(/recognition engine/i) as HTMLSelectElement
    fireEvent.change(engineSelect, { target: { value: 'landmark_temporal' } })

    const uploadTab = screen.getAllByRole('button', { name: /upload/i })[0]
    fireEvent.click(uploadTab)

    expect(
      screen.getByText(/A single image cannot provide a motion sequence/i),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: /Switch to Static \(Landmark Core\)/i }),
    ).toBeInTheDocument()
  })

  it('ARC-03: TranscriptPanel uses shared speech cancellation control when speaking', () => {
    const onStopSpeech = vi.fn()
    render(
      <TranscriptPanel
        text="Hello world"
        onChange={vi.fn()}
        onUndo={vi.fn()}
        onClear={vi.fn()}
        onSpace={vi.fn()}
        lastEvent={null}
        speaking={true}
        speechSupported={true}
        onSpeakText={vi.fn()}
        onStopSpeech={onStopSpeech}
      />,
    )

    const stopBtn = screen.getByRole('button', { name: /Speaking… \(Stop\)/i })
    fireEvent.click(stopBtn)
    expect(onStopSpeech).toHaveBeenCalledTimes(1)
  })
})

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { AudioPlayer } from './AudioPlayer'

const queue = [
  { id: 1, title: 'Recording one' },
  { id: 2, title: 'Recording two' },
]

function audioElement() {
  return document.querySelector('audio') as HTMLAudioElement
}

describe('AudioPlayer', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('yoto_ui_token', 'test-token')
    vi.stubGlobal('fetch', vi.fn(() =>
      Promise.resolve(new Response(new Blob(['audio-bytes']), { status: 200, headers: { 'Content-Type': 'audio/mp4' } })),
    ))
    vi.stubGlobal('URL', {
      ...URL,
      createObjectURL: vi.fn(() => 'blob:mock-url'),
      revokeObjectURL: vi.fn(),
    })
    vi.spyOn(window.HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined)
    vi.spyOn(window.HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  })

  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
  })

  it('plays the first recording and toggles play/pause', async () => {
    render(<AudioPlayer queue={queue} />)

    const playBtn = await screen.findByRole('button', { name: 'Play' })
    await waitFor(() => expect(audioElement()).toBeTruthy())

    fireEvent.click(playBtn)
    const pauseBtn = await screen.findByRole('button', { name: 'Pause' })
    expect((pauseBtn as HTMLButtonElement).getAttribute('aria-pressed')).toBe('true')
    // the audio element was driven to play and the blob source is present
    expect(audioElement().src).toBe('blob:mock-url')

    fireEvent.click(pauseBtn)
    await screen.findByRole('button', { name: 'Play' })
  })

  it('advances 5s and 15s via the fast-forward buttons', async () => {
    render(<AudioPlayer queue={queue} />)

    const playBtn = await screen.findByRole('button', { name: 'Play' })
    await waitFor(() => expect(audioElement()).toBeTruthy())
    fireEvent.click(playBtn)
    await screen.findByRole('button', { name: 'Pause' })

    const audio = audioElement()
    expect(audio.currentTime).toBe(0)

    fireEvent.click(screen.getByRole('button', { name: '+5s' }))
    expect(audio.currentTime).toBe(5)
    expect(screen.getByText(/0:05/)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '+15s' }))
    expect(audio.currentTime).toBe(20)
    expect(screen.getByText(/0:20/)).toBeTruthy()
  })

  it('advances to the next queued recording when the current one ends', async () => {
    render(<AudioPlayer queue={queue} onEnded={() => {}} />)

    await screen.findByText('Recording one')
    fireEvent(audioElement(), new Event('ended'))
    await waitFor(() => expect(screen.getByText('Recording two')).toBeTruthy())
    screen.getByText(/Recording 2 of 2/)
  })

  it('stops at the end of the queue', async () => {
    const onEnded = vi.fn()
    render(<AudioPlayer queue={queue} onEnded={onEnded} />)

    await screen.findByText('Recording one')
    fireEvent(audioElement(), new Event('ended'))
    await waitFor(() => expect(screen.getByText('Recording two')).toBeTruthy())
    fireEvent(audioElement(), new Event('ended'))
    await waitFor(() => expect(onEnded).toHaveBeenCalled())
  })

  it('shows an error when the audio cannot be loaded', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response('missing', { status: 404, statusText: 'Not Found' }))))

    render(<AudioPlayer queue={queue} />)
    await screen.findByText(/missing/)
  })
})

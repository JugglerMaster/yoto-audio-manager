import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { PlaybackLibrary } from './PlaybackLibrary'
import type { CanonFact, Episode, EpisodeRecordingLink, Recording, Saga } from './lib/api'

const recording10: Recording = {
  id: 10,
  title: 'First',
  original_filename: 'first.m4a',
  source_path: '/data/audio/first.m4a',
  sha256: 'abc',
  size_bytes: 10,
  imported_at: '2026-01-01T00:00:00Z',
  transcript_status: 'done',
}

const recording20: Recording = {
  id: 20,
  title: 'Second',
  original_filename: 'second.m4a',
  source_path: '/data/audio/second.m4a',
  sha256: 'def',
  size_bytes: 10,
  imported_at: '2026-01-01T00:00:00Z',
  transcript_status: 'done',
}

const recording30: Recording = {
  id: 30,
  title: 'Canon Source',
  original_filename: 'canonical.m4a',
  source_path: '/data/audio/canonical.m4a',
  sha256: 'ghi',
  size_bytes: 10,
  imported_at: '2026-01-01T00:00:00Z',
  transcript_status: 'done',
}

const saga: Saga = { id: 1, title: 'Saga A', description: '', status: 'active' }
const episode1: Episode = { id: 1, saga_id: 1, title: 'First story', order_index: 0, status: 'recorded', summary: 'one' }
const episode2: Episode = { id: 2, saga_id: 1, title: 'Second story', order_index: 1, status: 'draft', summary: '' }

const linksForEpisode1: EpisodeRecordingLink[] = [
  { id: 101, episode_id: episode1.id, take_id: 10, order_index: 0 },
  { id: 102, episode_id: episode1.id, take_id: 20, order_index: 1 },
]
const linksForEpisode2: EpisodeRecordingLink[] = [
  { id: 201, episode_id: episode2.id, take_id: 20, order_index: 0 },
]

const canonFacts: CanonFact[] = [
  { id: 55, saga_id: 1, title: 'Fact 1', fact: 'truth one', status: 'accepted', source: 'manual', source_take_id: 30 },
  { id: 56, saga_id: 1, title: 'Fact 2', fact: 'truth two', status: 'proposed', source: 'manual' },
]

function authedFetch(url: string, init?: RequestInit) {
  if (url.startsWith('/api/story/sagas/1/episodes')) {
    return Promise.resolve(new Response(JSON.stringify([episode1, episode2]), { status: 200 }))
  }
  if (url.startsWith('/api/story/episodes/1/recordings')) {
    if (init?.method === 'DELETE') {
      return Promise.resolve(new Response(JSON.stringify({ episode_id: 1, take_id: Number(url.split('/').pop()), removed: true }), { status: 200 }))
    }
    return Promise.resolve(new Response(JSON.stringify(linksForEpisode1), { status: 200 }))
  }
  if (url.startsWith('/api/story/episodes/2/recordings')) {
    return Promise.resolve(new Response(JSON.stringify(linksForEpisode2), { status: 200 }))
  }
  if (url.startsWith('/api/story/sagas/1/canon')) return Promise.resolve(new Response(JSON.stringify(canonFacts), { status: 200 }))
  if (url.startsWith('/api/story/sagas')) return Promise.resolve(new Response(JSON.stringify([saga]), { status: 200 }))
  if (url.startsWith('/api/takes/10/audio') || url.startsWith('/api/takes/30/audio')) {
    return Promise.resolve(new Response(new Blob(['audio-bytes']), { status: 200, headers: { 'Content-Type': 'audio/mp4' } }))
  }
  if (url.startsWith('/api/takes')) return Promise.resolve(new Response(JSON.stringify([recording10, recording20, recording30]), { status: 200 }))
  throw new Error(`Unhandled fetch ${url}`)
}

function stubMedia() {
  vi.stubGlobal('URL', {
    ...URL,
    createObjectURL: vi.fn(() => 'blob:mock-audio'),
    revokeObjectURL: vi.fn(),
  })
  vi.spyOn(window.HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined)
  vi.spyOn(window.HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
}

describe('PlaybackLibrary', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('yoto_ui_token', 'test-token')
    vi.stubGlobal('fetch', vi.fn(authedFetch))
    stubMedia()
  })

  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
  })

  it('lists sagas, stories and canon facts with source recordings playable', async () => {
    render(<PlaybackLibrary />)

    await screen.findByText('First story')
    await screen.findByText('Fact 1')
    expect(screen.getByText('Second story')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Play story First story' })).toBeTruthy()
    // a canon fact without a source recording has no play button
    expect(screen.queryByRole('button', { name: 'Play source recording for Fact 2' })).toBeNull()
  })

  it('plays a story via the Play button', async () => {
    render(<PlaybackLibrary />)

    const playButton = await screen.findByRole('button', { name: 'Play story First story' })
    fireEvent.click(playButton)

    // the player briefly shows the current recording; the queue was built and started
    await waitFor(() => expect(screen.getByText(/Recording 1 of 2/)).toBeTruthy())
  })

  it('plays the source recording of a canon fact', async () => {
    render(<PlaybackLibrary />)

    const canonPlay = await screen.findByRole('button', { name: 'Play source recording for Fact 1' })
    fireEvent.click(canonPlay)

    await waitFor(() => expect(screen.getByText('Canon Source')).toBeTruthy())
  })

  it('removes a recording from a story', async () => {
    render(<PlaybackLibrary />)

    const removeButton = await screen.findByRole('button', { name: 'Remove recording Second from First story' })
    fireEvent.click(removeButton)

    await waitFor(() => {
      const fetchMock = fetch as ReturnType<typeof vi.fn>
      expect(fetchMock.mock.calls.some(call => String(call[0]) === '/api/story/episodes/1/recordings/20' && call[1]?.method === 'DELETE')).toBe(true)
    })
    const firstStoryCard = screen.getByText('First story').closest('article')
    expect(firstStoryCard).not.toBeNull()
    await waitFor(() => expect(within(firstStoryCard as HTMLElement).getByText('1 recording')).toBeTruthy())
  })

  it('disables the Play story button when a story has no recordings', async () => {
    vi.stubGlobal('fetch', vi.fn(url => {
      if (url.startsWith('/api/story/sagas/1/episodes')) return Promise.resolve(new Response(JSON.stringify([episode1]), { status: 200 }))
      if (url.startsWith('/api/story/episodes/1/recordings')) return Promise.resolve(new Response('[]', { status: 200 }))
      if (url.startsWith('/api/story/sagas/1/canon')) return Promise.resolve(new Response('[]', { status: 200 }))
      if (url.startsWith('/api/story/sagas')) return Promise.resolve(new Response(JSON.stringify([saga]), { status: 200 }))
      if (url.startsWith('/api/takes')) return Promise.resolve(new Response(JSON.stringify([recording10]), { status: 200 }))
      throw new Error(`Unhandled fetch ${url}`)
    }))

    render(<PlaybackLibrary />)

    const playButton = await screen.findByRole('button', { name: 'Play story First story' })
    expect((playButton as HTMLButtonElement).disabled).toBe(true)
  })
})

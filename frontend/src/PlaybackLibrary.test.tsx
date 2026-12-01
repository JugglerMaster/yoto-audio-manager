import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { PlaybackLibrary } from './PlaybackLibrary'
import type { CanonFact, Episode, Saga, StorySegment, Take } from './lib/api'

const take10: Take = {
  id: 10,
  title: 'First',
  original_filename: 'first.m4a',
  source_path: '/data/audio/first.m4a',
  sha256: 'abc',
  size_bytes: 10,
  imported_at: '2026-01-01T00:00:00Z',
  transcript_status: 'done',
}

const take20: Take = {
  id: 20,
  title: 'Second',
  original_filename: 'second.m4a',
  source_path: '/data/audio/second.m4a',
  sha256: 'def',
  size_bytes: 10,
  imported_at: '2026-01-01T00:00:00Z',
  transcript_status: 'done',
}

const take30: Take = {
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

const segmentsForEpisode1: StorySegment[] = [
  { id: 100, episode_id: episode1.id, take_id: 10, order_index: 0, text: 'First beat', source: 'transcript', notes: '' },
  { id: 101, episode_id: episode1.id, take_id: 10, order_index: 1, text: 'Second beat', source: 'transcript', notes: '' },
  { id: 102, episode_id: episode1.id, order_index: 2, text: 'Manual beat', source: 'manual', notes: '' },
]
const segmentsForEpisode2: StorySegment[] = [
  { id: 200, episode_id: episode2.id, take_id: 20, order_index: 0, text: 'Other beat', source: 'transcript', notes: '' },
]

const canonFacts: CanonFact[] = [
  { id: 55, saga_id: 1, title: 'Fact 1', fact: 'truth one', status: 'accepted', source: 'manual', source_take_id: 30 },
  { id: 56, saga_id: 1, title: 'Fact 2', fact: 'truth two', status: 'proposed', source: 'manual' },
]

function authedFetch(url: string) {
  if (url.startsWith('/api/story/sagas/1/episodes')) return Promise.resolve(new Response(JSON.stringify([episode1, episode2]), { status: 200 }))
  if (url.startsWith('/api/story/episodes/1/segments')) return Promise.resolve(new Response(JSON.stringify(segmentsForEpisode1), { status: 200 }))
  if (url.startsWith('/api/story/episodes/2/segments')) return Promise.resolve(new Response(JSON.stringify(segmentsForEpisode2), { status: 200 }))
  if (url.startsWith('/api/story/sagas/1/canon')) return Promise.resolve(new Response(JSON.stringify(canonFacts), { status: 200 }))
  if (url.startsWith('/api/story/sagas')) return Promise.resolve(new Response(JSON.stringify([saga]), { status: 200 }))
  if (url.startsWith('/api/takes/10/audio') || url.startsWith('/api/takes/30/audio')) {
    return Promise.resolve(new Response(new Blob(['audio-bytes']), { status: 200, headers: { 'Content-Type': 'audio/mp4' } }))
  }
  if (url.startsWith('/api/takes')) return Promise.resolve(new Response(JSON.stringify([take10, take20, take30]), { status: 200 }))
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

  it('lists sagas, stories and canon facts with source takes playable', async () => {
    render(<PlaybackLibrary />)

    await screen.findByText('First story')
    await screen.findByText('Fact 1')
    expect(screen.getByText('Second story')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Play story First story' })).toBeTruthy()
    // a canon fact without a source take has no play button
    expect(screen.queryByRole('button', { name: 'Play source take for Fact 2' })).toBeNull()
  })

  it('plays a story via the Play button', async () => {
    render(<PlaybackLibrary />)

    const playButton = await screen.findByRole('button', { name: 'Play story First story' })
    fireEvent.click(playButton)

    // the player briefly shows the current take; the queue was built and started
    await waitFor(() => expect(screen.getByText('First')).toBeTruthy())
    expect(screen.getByText(/Take 1 of 1/)).toBeTruthy()
  })

  it('plays the source take of a canon fact', async () => {
    render(<PlaybackLibrary />)

    const canonPlay = await screen.findByRole('button', { name: 'Play source take for Fact 1' })
    fireEvent.click(canonPlay)

    await waitFor(() => expect(screen.getByText('Canon Source')).toBeTruthy())
  })
})

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from './App'

const recording = {
  id: 1,
  title: 'Bunny',
  original_filename: 'bunny.m4a',
  source_path: '/data/audio/bunny.m4a',
  sha256: 'abc',
  size_bytes: 10,
  imported_at: '2026-01-01T00:00:00Z',
  transcript_status: 'done',
}

const transcript = {
  take_id: 1,
  status: 'done',
  text: 'Once upon a time',
  segments: [{ idx: 0, start: 0, end: 3, text: 'Once upon a time' }],
}

function authedFetch(url: string, init?: RequestInit) {
  let payload: unknown = []
  if (url.startsWith('/api/setup/env-file')) {
    if (init?.method === 'POST') {
      payload = {
        path: '.env',
        absolute_path: '/home/dev/.env',
        exists: true,
        action: 'created',
        yoto_client_id_set: true,
        yoto_client_secret_set: false,
        yoto_redirect_uri_set: false,
        restart_required: false,
        message: '.env written with YOTO_CLIENT_ID. Changes are live now.',
      }
    } else {
      payload = {
        path: '.env',
        absolute_path: '/home/dev/.env',
        exists: false,
        yoto_client_id_set: false,
        yoto_client_secret_set: false,
        yoto_redirect_uri_set: false,
      }
    }
  } else if (url.startsWith('/api/yoto/auth/status')) {
    payload = { client_id_configured: false, redirect_uri_configured: false, authenticated: false, access_token_expired: false, pkce_login_pending: false }
  } else if (url.startsWith('/api/takes/1/transcript')) {
    payload = transcript
  } else if (url.startsWith('/api/takes')) {
    payload = [recording]
  }
  return Promise.resolve(new Response(JSON.stringify(payload), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  }))
}

describe('tabs', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('yoto_ui_token', 'test-token')
    vi.stubGlobal('fetch', vi.fn(authedFetch))
  })

  afterEach(() => cleanup())

  it('opens on Home with pending audio, workers and jobs', async () => {
    render(<App />)
    await screen.findByText('Pending audio transcriptions')
    expect(screen.getByText('Workers')).toBeTruthy()
    expect(screen.getByText('Recent jobs')).toBeTruthy()
    expect((screen.getByRole('button', { name: 'Queue all pending' }) as HTMLButtonElement).disabled).toBe(true)
    expect(screen.queryByText('Transcript Library')).toBeNull()
    expect(screen.queryByText('Transcript reader')).toBeNull()
    expect((screen.getByRole('tab', { name: 'Home' }) as HTMLElement).getAttribute('aria-selected')).toBe('true')
  })

  it('opens the transcript reader in the Transcripts tab', async () => {
    render(<App />)
    await screen.findByText('Pending audio transcriptions')
    fireEvent.click(screen.getByRole('tab', { name: 'Transcripts' }))
    await screen.findByText('Transcript Library')
    expect(screen.getByText('Select a recording in the Transcript Library.')).toBeTruthy()

    fireEvent.click(screen.getByText('Bunny'))
    await waitFor(() => expect(screen.getByText('Once upon a time')).toBeTruthy())
    expect(screen.getByRole('button', { name: 'Full text' })).toBeTruthy()
  })

  it('switches to Story / Canon', async () => {
    render(<App />)
    await screen.findByText('Pending audio transcriptions')
    fireEvent.click(screen.getByRole('tab', { name: 'Story / Canon' }))
    await waitFor(() => {
      expect(screen.getByText('Story / Canon (staged)')).toBeTruthy()
      expect(screen.queryByText('Recent jobs')).toBeNull()
    })
  })

  it('switches to Playback', async () => {
    render(<App />)
    await screen.findByText('Pending audio transcriptions')
    fireEvent.click(screen.getByRole('tab', { name: 'Playback' }))
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Playback' })).toBeTruthy()
      expect(screen.queryByText('Recent jobs')).toBeNull()
    })
  })

  it('switches to Yoto', async () => {
    render(<App />)
    await screen.findByText('Pending audio transcriptions')
    fireEvent.click(screen.getByRole('tab', { name: 'Yoto' }))
    await waitFor(() => {
      expect(screen.getByText(/Yoto MYO publishing/)).toBeTruthy()
      expect(screen.queryByText('Recent jobs')).toBeNull()
    })
  })

  it('shows the env file target and writes credentials', async () => {
    render(<App />)
    await screen.findByText('Pending audio transcriptions')
    fireEvent.click(screen.getByRole('tab', { name: 'Yoto' }))
    await screen.findByText('Yoto configuration')

    expect(screen.getByText(/\.env file:/)).toBeTruthy()
    expect(screen.getByText('/home/dev/.env')).toBeTruthy()
    expect(screen.getByText(/Client ID not configured/)).toBeTruthy()

    fireEvent.change(screen.getByPlaceholderText('YOTO_CLIENT_ID'), { target: { value: 'test-client-id' } })
    fireEvent.change(screen.getByPlaceholderText('YOTO_REDIRECT_URI (https, registered in dashboard)'), { target: { value: 'https://callback.test/auth/callback' } })
    fireEvent.click(screen.getByRole('button', { name: 'Write .env' }))
    await screen.findByText(/Changes are live now/)
    expect((screen.getByPlaceholderText('YOTO_CLIENT_ID') as HTMLInputElement).value).toBe('')
    expect((screen.getByPlaceholderText('YOTO_REDIRECT_URI (https, registered in dashboard)') as HTMLInputElement).value).toBe('')
    const envCalls = vi.mocked(fetch).mock.calls.filter(c => String(c[0]).startsWith('/api/setup/env-file') && c[1]?.method === 'POST')
    expect(JSON.parse(String(envCalls[0][1]?.body)).redirect_uri).toBe('https://callback.test/auth/callback')
  })
})

describe('story tab', () => {
  const saga = { id: 1, title: 'Saga', description: '', status: 'active' }
  const episode = { id: 1, saga_id: 1, title: 'Story One', order_index: 0, status: 'draft', summary: '' }
  const segment = { id: 1, episode_id: 1, take_id: null, transcript_segment_idx: null, order_index: 0, text: 'intro', source: 'manual', notes: '' }

  function storyFetch(url: string, init?: RequestInit) {
    if (url === '/api/story/sagas') return Promise.resolve(new Response(JSON.stringify([saga]), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    if (url === '/api/story/sagas/1/episodes') return Promise.resolve(new Response(JSON.stringify([episode]), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    if (url === '/api/story/sagas/1/canon') return Promise.resolve(new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } }))
    if (url === '/api/story/episodes/1/segments' && !init?.method) return Promise.resolve(new Response(JSON.stringify([segment]), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    if (url === '/api/story/episodes/1' && init?.method === 'PATCH') {
      return Promise.resolve(new Response(JSON.stringify({ ...episode, title: JSON.parse(String(init.body)).title ?? episode.title, status: 'recorded' }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    }
    if (url === '/api/story/episodes/1' && init?.method === 'DELETE') {
      return Promise.resolve(new Response(JSON.stringify({ episode_id: 1, segments_deleted: 1 }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    }
    if (url.startsWith('/api/yoto/auth/status')) {
      return Promise.resolve(new Response(JSON.stringify({ client_id_configured: false, redirect_uri_configured: false, authenticated: false, access_token_expired: false, pkce_login_pending: false }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    }
    if (url.startsWith('/api/yoto/publications')) return Promise.resolve(new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } }))
    if (url.startsWith('/api/takes')) return Promise.resolve(new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } }))
    if (url.startsWith('/api/jobs')) return Promise.resolve(new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } }))
    if (url === '/api/workers') return Promise.resolve(new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } }))
    if (url.startsWith('/api/suggestions')) return Promise.resolve(new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } }))
    return Promise.resolve(new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } }))
  }

  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('yoto_ui_token', 'test-token')
    vi.stubGlobal('fetch', vi.fn(storyFetch))
  })

  afterEach(() => {
    vi.restoreAllMocks()
    cleanup()
  })

  it('renames an episode via the Save button', async () => {
    render(<App />)
    await screen.findByText('Pending audio transcriptions')
    fireEvent.click(screen.getByRole('tab', { name: 'Story / Canon' }))
    await screen.findByLabelText('Episode title')
    fireEvent.change(screen.getByLabelText('Episode title'), { target: { value: 'Story One Renamed' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => {
      const fetchMock = fetch as ReturnType<typeof vi.fn>
      const patchCall = fetchMock.mock.calls.find(call => String(call[0]) === '/api/story/episodes/1' && call[1]?.method === 'PATCH')
      expect(patchCall).toBeTruthy()
      expect(JSON.parse(String(patchCall![1]!.body))).toMatchObject({ title: 'Story One Renamed' })
    })
  })

  it('shows a confirm and deletes an episode', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    render(<App />)
    await screen.findByText('Pending audio transcriptions')
    fireEvent.click(screen.getByRole('tab', { name: 'Story / Canon' }))
    await screen.findByLabelText('Episode title')
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    await waitFor(() => {
      const fetchMock = fetch as ReturnType<typeof vi.fn>
      expect(fetchMock.mock.calls.some(call => String(call[0]) === '/api/story/episodes/1' && call[1]?.method === 'DELETE')).toBe(true)
    })
  })

  it('cancels the delete when confirm is dismissed', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(false)
    render(<App />)
    await screen.findByText('Pending audio transcriptions')
    fireEvent.click(screen.getByRole('tab', { name: 'Story / Canon' }))
    await screen.findByLabelText('Episode title')
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    await waitFor(() => {
      const fetchMock = fetch as ReturnType<typeof vi.fn>
      expect(fetchMock.mock.calls.some(call => String(call[0]) === '/api/story/episodes/1' && call[1]?.method === 'DELETE')).toBe(false)
    })
  })
})

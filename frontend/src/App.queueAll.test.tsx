import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from './App'

const pendingRecordings = [
  {
    id: 11,
    title: 'First pending story',
    original_filename: 'first.m4a',
    source_path: '/data/audio/first.m4a',
    sha256: 'aaa',
    size_bytes: 10,
    imported_at: '2026-01-01T00:00:00Z',
    transcript_status: 'pending',
  },
  {
    id: 12,
    title: 'Second pending story',
    original_filename: 'second.m4a',
    source_path: '/data/audio/second.m4a',
    sha256: 'bbb',
    size_bytes: 20,
    imported_at: '2026-01-01T00:00:00Z',
    transcript_status: 'failed',
  },
]

type FetchCall = { url: string; init?: RequestInit }

function mockFetch() {
  const calls: FetchCall[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, init })
    if (url === '/api/jobs/transcribe' && init?.method === 'POST') {
      return new Response(JSON.stringify({ jobs: [], count: 2 }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }
    let payload: unknown = []
    if (url.startsWith('/api/takes')) payload = pendingRecordings
    if (url.startsWith('/api/yoto/auth/status')) {
      payload = { client_id_configured: false, redirect_uri_configured: false, authenticated: false, access_token_expired: false, pkce_login_pending: false }
    }
    return new Response(JSON.stringify(payload), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })
  }))
  return calls
}

describe('queue all pending transcription', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('yoto_ui_token', 'test-token')
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })

  it('sends every pending recording id in one request', async () => {
    const calls = mockFetch()
    render(<App />)
    await screen.findByText('Pending audio transcriptions')

    const button = screen.getByRole('button', { name: 'Queue all pending' }) as HTMLButtonElement
    expect(button.disabled).toBe(false)
    fireEvent.click(button)

    await waitFor(() => expect(screen.getByText('Queued 2 transcription job(s)')).toBeTruthy())
    const post = calls.find(c => c.url === '/api/jobs/transcribe')
    expect(post).toBeTruthy()
    expect(JSON.parse(String(post?.init?.body))).toMatchObject({ take_ids: [11, 12] })
  })
})

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from './App'

const take = {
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

function authedFetch(url: string) {
  let payload: unknown = []
  if (url.startsWith('/api/yoto/auth/status')) {
    payload = { client_id_configured: false, authenticated: false, access_token_expired: false, device_auth_pending: false }
  } else if (url.startsWith('/api/takes/1/transcript')) {
    payload = transcript
  } else if (url.startsWith('/api/takes')) {
    payload = [take]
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
    expect(screen.getByText('Select a take in the Transcript Library.')).toBeTruthy()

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
})

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from './App'

function take(id: number, title: string, transcriptStatus: string) {
  return {
    id,
    title,
    original_filename: `${title.toLowerCase().replace(/\s+/g, '-')}.m4a`,
    source_path: `/data/audio/${id}.m4a`,
    sha256: `hash-${id}`,
    size_bytes: 100,
    imported_at: '2026-01-01T00:00:00Z',
    transcript_status: transcriptStatus,
  }
}

const takes = [
  take(1, 'Finished Bunny', 'done'),
  take(2, 'Pending Bunny', 'pending'),
  take(3, 'Queued Bunny', 'queued'),
  take(4, 'Failed Bunny', 'failed'),
  take(5, 'Finished Second', 'done'),
]

describe('transcript library', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('yoto_ui_token', 'test-token')
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      let payload: unknown = []
      if (url.startsWith('/api/takes')) payload = takes
      if (url.startsWith('/api/yoto/auth/status')) {
        payload = { client_id_configured: false, authenticated: false, access_token_expired: false, device_auth_pending: false }
      }
      return new Response(JSON.stringify(payload), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }))
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })

  it('shows only finished transcripts and no transcribe actions', async () => {
    render(<App />)
    await screen.findByText('Pending audio transcriptions')
    fireEvent.click(screen.getByRole('tab', { name: 'Transcripts' }))
    await waitFor(() => expect(screen.getByText('2 finished · click a story to open the reader')).toBeTruthy())

    expect(screen.getByText('Finished Bunny')).toBeTruthy()
    expect(screen.getByText('Finished Second')).toBeTruthy()
    expect(screen.queryByText('Pending Bunny')).toBeNull()
    expect(screen.queryByText('Queued Bunny')).toBeNull()
    expect(screen.queryByText('Failed Bunny')).toBeNull()
    expect(screen.queryAllByRole('button', { name: 'Transcribe' })).toHaveLength(0)
    expect(screen.getByText('Finished Bunny').closest('tr')?.className).toContain('story-row')
  })
})

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from './App'
import { formatRecordedAt } from './TranscriptReader'

const bunnyRecorded = '2024-01-02T10:00:00Z'
const secondRecorded = '2025-05-06T08:30:00Z'

function recording(id: number, title: string, transcriptStatus: string, recordedAt?: string) {
  return {
    id,
    title,
    original_filename: `${title.toLowerCase().replace(/\s+/g, '-')}.m4a`,
    source_path: `/data/audio/${id}.m4a`,
    sha256: `hash-${id}`,
    size_bytes: 100,
    imported_at: '2026-01-01T00:00:00Z',
    recorded_at: recordedAt ?? null,
    transcript_status: transcriptStatus,
  }
}

const recordings = [
  recording(1, 'Finished Bunny', 'done', bunnyRecorded),
  recording(2, 'Pending Bunny', 'pending'),
  recording(3, 'Queued Bunny', 'queued'),
  recording(4, 'Failed Bunny', 'failed'),
  recording(5, 'Finished Second', 'done', secondRecorded),
]

const transcript = {
  take_id: 1,
  status: 'done',
  text: 'A recorded bunny story.',
  segments: [],
}

function rowTitles(): string[] {
  return screen.getAllByRole('row').slice(1)
    .map(row => row.querySelector('td div')?.textContent ?? '')
}

describe('transcript library', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('yoto_ui_token', 'test-token')
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      let payload: unknown = []
      if (url.startsWith('/api/takes/1/transcript')) payload = transcript
      else if (url.startsWith('/api/takes')) payload = recordings
      if (url.startsWith('/api/yoto/auth/status')) {
        payload = { client_id_configured: false, redirect_uri_configured: false, authenticated: false, access_token_expired: false, pkce_login_pending: false }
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
    await waitFor(() => expect(screen.getByText('2 finished')).toBeTruthy())

    expect(screen.getByText('Finished Bunny')).toBeTruthy()
    expect(screen.getByText('Finished Second')).toBeTruthy()
    expect(screen.queryByText('Pending Bunny')).toBeNull()
    expect(screen.queryByText('Queued Bunny')).toBeNull()
    expect(screen.queryByText('Failed Bunny')).toBeNull()
    expect(screen.queryAllByRole('button', { name: 'Transcribe' })).toHaveLength(0)
    expect(screen.getByText('Finished Bunny').closest('tr')?.className).toContain('story-row')
  })

  it('shows the original recorded date in the library and reader', async () => {
    render(<App />)
    await screen.findByText('Pending audio transcriptions')
    fireEvent.click(screen.getByRole('tab', { name: 'Transcripts' }))
    await waitFor(() => expect(screen.getByText('2 finished')).toBeTruthy())

    const dateCell = screen.getByText('Finished Bunny').closest('tr')?.querySelectorAll('td')[1]
    expect(dateCell?.getAttribute('title')).toBe(formatRecordedAt(bunnyRecorded))

    fireEvent.click(screen.getByText('Finished Bunny'))
    await waitFor(() => expect(screen.getByText(`recorded=${formatRecordedAt(bunnyRecorded)}`)).toBeTruthy())
  })

  it('sorts by title and recorded date', async () => {
    render(<App />)
    await screen.findByText('Pending audio transcriptions')
    fireEvent.click(screen.getByRole('tab', { name: 'Transcripts' }))
    await waitFor(() => expect(screen.getByText('2 finished')).toBeTruthy())

    expect(rowTitles()).toEqual(['Finished Bunny', 'Finished Second'])

    fireEvent.click(screen.getByRole('button', { name: /^Recorded/ }))
    expect(rowTitles()).toEqual(['Finished Second', 'Finished Bunny'])

    fireEvent.click(screen.getByRole('button', { name: /^Recorded/ }))
    expect(rowTitles()).toEqual(['Finished Bunny', 'Finished Second'])

    fireEvent.click(screen.getByRole('button', { name: /^Title/ }))
    expect(rowTitles()).toEqual(['Finished Bunny', 'Finished Second'])
  })
})

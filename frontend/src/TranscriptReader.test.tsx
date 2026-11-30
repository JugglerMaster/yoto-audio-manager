import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { formatTimestamp, TranscriptReader, transcriptText } from './TranscriptReader'
import type { Transcript } from './lib/api'

const transcript: Transcript = {
  take_id: 1,
  status: 'done',
  text: 'Once upon a time\nThere was a bunny.',
  language: 'en',
  model: 'small',
  error: null,
  segments: [
    { idx: 0, start: 0, end: 5.4, text: 'Once upon a time' },
    { idx: 1, start: 65, end: 70, text: 'There was a bunny.' },
  ],
}

describe('TranscriptReader', () => {
  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
  })

  it('formats timestamps and falls back to segment text', () => {
    expect(formatTimestamp(null)).toBe('—')
    expect(formatTimestamp(0)).toBe('0:00')
    expect(formatTimestamp(65)).toBe('1:05')
    expect(formatTimestamp(3661)).toBe('1:01:01')
    expect(transcriptText({ ...transcript, text: '' })).toBe('Once upon a time\nThere was a bunny.')
  })

  it('shows full text by default and an empty state when there is no transcript', () => {
    const { rerender } = render(<TranscriptReader transcript={transcript} title="Bunny" />)
    expect(screen.getByText('Once upon a time')).toBeTruthy()
    expect(screen.getByText('There was a bunny.')).toBeTruthy()
    rerender(<TranscriptReader transcript={null} title="Bunny" />)
    expect(screen.getByText(/no transcript yet/i)).toBeTruthy()
  })

  it('shows timestamped segments and filters them by search', () => {
    render(<TranscriptReader transcript={transcript} title="Bunny" />)
    fireEvent.click(screen.getByRole('button', { name: /segments/i }))
    expect(screen.getByText('0:00–0:05')).toBeTruthy()
    expect(screen.getByText('1:05–1:10')).toBeTruthy()

    fireEvent.change(screen.getByLabelText('Search transcript'), { target: { value: 'bunny' } })
    expect(screen.getAllByRole('listitem')).toHaveLength(1)
    expect(screen.queryByText('0:00–0:05')).toBeNull()
  })

  it('highlights matches in full text', () => {
    render(<TranscriptReader transcript={transcript} title="Bunny" />)
    fireEvent.change(screen.getByLabelText('Search transcript'), { target: { value: 'bunny' } })
    expect(screen.getAllByText('bunny').length).toBeGreaterThan(0)
    expect(screen.getByText(/1 match/)).toBeTruthy()
  })

  it('copies and downloads the transcript', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    const createObjectURL = vi.fn(() => 'blob:test')
    const revokeObjectURL = vi.fn()
    vi.stubGlobal('URL', { ...URL, createObjectURL, revokeObjectURL })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

    render(<TranscriptReader transcript={transcript} title="Baby Bear" />)
    fireEvent.click(screen.getByRole('button', { name: 'Copy' }))
    await vi.waitFor(() => expect(writeText).toHaveBeenCalledWith(transcript.text))

    fireEvent.click(screen.getByRole('button', { name: 'Download .txt' }))
    expect(createObjectURL).toHaveBeenCalled()
    expect(click).toHaveBeenCalled()
    expect(revokeObjectURL).toHaveBeenCalled()
  })
})

import { useMemo, useState, type ReactNode } from 'react'
import { Paginated } from './Paginated'
import type { Transcript } from './lib/api'

export function formatTimestamp(seconds?: number | null): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return '—'
  const total = Math.max(0, Math.round(seconds))
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const secs = (total % 60).toString().padStart(2, '0')
  return hours > 0 ? `${hours}:${minutes.toString().padStart(2, '0')}:${secs}` : `${minutes}:${secs}`
}

export function transcriptText(transcript: Transcript | null): string {
  if (!transcript) return ''
  if (transcript.text?.trim()) return transcript.text
  return transcript.segments.map(s => s.text).join('\n')
}

export function formatRecordedAt(value?: string | null, includeTime = true): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return includeTime
    ? date.toLocaleString()
    : date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })
}

function highlight(text: string, query: string): ReactNode {
  const needle = query.trim().toLowerCase()
  if (!needle) return text
  const lower = text.toLowerCase()
  const parts: ReactNode[] = []
  let from = 0
  let key = 0
  while (from < text.length) {
    const at = lower.indexOf(needle, from)
    if (at < 0) break
    if (at > from) parts.push(text.slice(from, at))
    parts.push(<mark key={key++}>{text.slice(at, at + needle.length)}</mark>)
    from = at + needle.length
  }
  parts.push(text.slice(from))
  return parts
}

export function TranscriptReader({ transcript, title, recordedAt }: { transcript: Transcript | null; title: string; recordedAt?: string | null }) {
  const [view, setView] = useState<'text' | 'segments'>('text')
  const [query, setQuery] = useState('')
  const [copied, setCopied] = useState(false)
  const text = useMemo(() => transcriptText(transcript), [transcript])
  const exportText = useMemo(
    () => recordedAt ? `Recorded: ${formatRecordedAt(recordedAt)}\n\n${text}` : text,
    [recordedAt, text],
  )
  const needle = query.trim().toLowerCase()
  const segments = transcript?.segments ?? []
  const filteredSegments = needle
    ? segments.filter(s => s.text.toLowerCase().includes(needle))
    : segments
  const matchCount = needle ? text.toLowerCase().split(needle).length - 1 : 0

  function download() {
    if (!text) return
    const blob = new Blob([exportText], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${title.replace(/[^a-z0-9_-]+/gi, '-') || 'transcript'}.txt`
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
  }

  async function copy() {
    if (!text || !navigator.clipboard?.writeText) return
    await navigator.clipboard.writeText(exportText)
    setCopied(true)
  }

  if (!text && segments.length === 0) {
    return <p className="empty">No transcript yet. Queue a job and run a helper.</p>
  }

  return (
    <div className="transcript-reader stack">
      <div className="row wrap transcript-toolbar">
        <div className="segmented" role="group" aria-label="Transcript view">
          <button type="button" className={view === 'text' ? 'active' : ''} onClick={() => setView('text')}>Full text</button>
          <button type="button" className={view === 'segments' ? 'active' : ''} onClick={() => setView('segments')}>Segments ({segments.length})</button>
        </div>
        <input aria-label="Search transcript" value={query} onChange={e => { setQuery(e.target.value); setCopied(false) }} placeholder="Search transcript…" />
        {needle && <span className="mono">{matchCount} match{matchCount === 1 ? '' : 'es'}</span>}
      </div>
      <div className="row wrap">
        <button type="button" disabled={!text} onClick={copy}>{copied ? 'Copied' : 'Copy'}</button>
        <button type="button" disabled={!text} onClick={download}>Download .txt</button>
      </div>
      {view === 'text' ? (
        <div className="transcript-body" aria-label="Transcript text">
          {text.split('\n').map((line, i) => <p key={i}>{highlight(line, query)}</p>)}
          {needle && matchCount === 0 && <p className="empty">No matches.</p>}
        </div>
      ) : (
        <Paginated items={filteredSegments} label="Transcript segments">
          {pageItems => <ol className="transcript-body segment-list" aria-label="Transcript segments">
            {pageItems.map(s => (
              <li key={s.idx}>
                <span className="mono segment-time">{formatTimestamp(s.start)}–{formatTimestamp(s.end)}</span>
                <span>{highlight(s.text, query)}</span>
              </li>
            ))}
            {filteredSegments.length === 0 && <li className="empty">No matching segments.</li>}
          </ol>}
        </Paginated>
      )}
    </div>
  )
}

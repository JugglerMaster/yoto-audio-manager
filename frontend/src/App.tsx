import { FormEvent, useEffect, useState } from 'react'
import { importPath, listTakes, Take, uploadFile } from './lib/api'

function fmtDuration(seconds?: number | null) {
  if (!seconds && seconds !== 0) return '—'
  const m = Math.floor(seconds / 60)
  const s = Math.round(seconds % 60).toString().padStart(2, '0')
  return `${m}:${s}`
}

export function App() {
  const [takes, setTakes] = useState<Take[]>([])
  const [q, setQ] = useState('')
  const [path, setPath] = useState('')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)

  async function refresh(query = q) {
    setTakes(await listTakes(query))
  }

  useEffect(() => { refresh('').catch(e => setStatus(String(e))) }, [])

  async function onSearch(e: FormEvent) {
    e.preventDefault()
    await refresh(q)
  }

  async function onImport(e: FormEvent) {
    e.preventDefault()
    if (!path.trim()) return
    setBusy(true); setStatus('Importing...')
    try {
      const result = await importPath(path.trim())
      setStatus(`Scanned ${result.scanned}, imported ${result.imported_count}, duplicates ${result.duplicate_count}, errors ${result.error_count}`)
      await refresh()
    } catch (err) {
      setStatus(String(err))
    } finally { setBusy(false) }
  }

  async function onUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    setBusy(true); setStatus(`Uploading ${file.name}...`)
    try {
      await uploadFile(file)
      setStatus(`Uploaded ${file.name}`)
      await refresh()
    } catch (err) { setStatus(String(err)) }
    finally { setBusy(false); e.target.value = '' }
  }

  return (
    <main className="app">
      <header>
        <h1>Yoto Audio Manager</h1>
        <p>LAN library scaffold. Local NAS compute/transcription is <strong>disabled by default</strong>.</p>
      </header>

      <section className="panel grid">
        <form onSubmit={onImport} className="stack">
          <label>Import local folder/file path (NAS-visible path)</label>
          <div className="row">
            <input value={path} onChange={e => setPath(e.target.value)} placeholder="/mnt/media/Voice Memos" />
            <button disabled={busy} type="submit">Import</button>
          </div>
        </form>
        <div className="stack">
          <label>Or upload a file</label>
          <input type="file" accept="audio/*,.m4a,.mp3,.wav,.aac,.flac,.ogg,.opus" onChange={onUpload} disabled={busy} />
        </div>
      </section>

      <section className="panel">
        <form onSubmit={onSearch} className="row">
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search takes..." />
          <button type="submit">Search</button>
          <button type="button" onClick={() => { setQ(''); refresh('') }}>Clear</button>
        </form>
        {status && <p className="status">{status}</p>}
      </section>

      <section className="panel">
        <div className="row between"><h2>Library</h2><span>{takes.length} items</span></div>
        <table>
          <thead><tr><th>Title</th><th>Recorded</th><th>Duration</th><th>Transcript</th><th>File</th></tr></thead>
          <tbody>
            {takes.map(t => (
              <tr key={t.id}>
                <td>{t.title}</td>
                <td>{t.recorded_at ? new Date(t.recorded_at).toLocaleString() : '—'}</td>
                <td>{fmtDuration(t.duration_seconds)}</td>
                <td><span className={`badge ${t.transcript_status}`}>{t.transcript_status}</span></td>
                <td className="mono">{t.original_filename}</td>
              </tr>
            ))}
            {takes.length === 0 && <tr><td colSpan={5} className="empty">No takes imported yet.</td></tr>}
          </tbody>
        </table>
      </section>
    </main>
  )
}

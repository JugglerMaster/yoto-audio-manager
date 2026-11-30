import { FormEvent, useEffect, useState } from 'react'
import { cancelJob, enqueueTranscription, getTranscript, getUiToken, importPath, Job, listJobs, listSuggestions, listTakes, listWorkers, requeueJob, setSuggestionStatus, setUiToken, Suggestion, Take, Transcript, uploadFiles, Worker } from './lib/api'

function fmtDuration(seconds?: number | null) {
  if (!seconds && seconds !== 0) return '—'
  const m = Math.floor(seconds / 60)
  const s = Math.round(seconds % 60).toString().padStart(2, '0')
  return `${m}:${s}`
}

export function App() {
  const [takes, setTakes] = useState<Take[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [workers, setWorkers] = useState<Worker[]>([])
  const [suggestions, setSuggestions] = useState<Suggestion[]>([])
  const [selected, setSelected] = useState<Take | null>(null)
  const [transcript, setTranscript] = useState<Transcript | null>(null)
  const [q, setQ] = useState('')
  const [path, setPath] = useState('')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const [needsAuth, setNeedsAuth] = useState(false)
  const [tokenInput, setTokenInput] = useState(getUiToken())

  async function refresh(query = q) {
    try {
      const [t, j, w, sg] = await Promise.all([listTakes(query), listJobs(), listWorkers(), listSuggestions().catch(() => [])])
      setTakes(t); setJobs(j); setWorkers(w); setSuggestions(sg); setNeedsAuth(false)
      if (selected) {
        const next = t.find(x => x.id === selected.id) || null
        setSelected(next)
        if (next) setTranscript(await getTranscript(next.id).catch(() => null))
      }
    } catch (e: any) {
      if (String(e?.message) === 'AUTH_REQUIRED') { setNeedsAuth(true); return }
      throw e
    }
  }

  useEffect(() => { refresh('').catch(e => setStatus(String(e))) }, [])
  useEffect(() => {
    const id = setInterval(() => { refresh().catch(() => {}) }, 5000)
    return () => clearInterval(id)
  }, [q, selected?.id])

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
    const files = Array.from(e.target.files || [])
    if (!files.length) return
    setBusy(true); setStatus(`Uploading ${files.length} file(s)...`)
    try {
      const result = await uploadFiles(files)
      setStatus(`Uploaded ${files.length}: imported ${result.imported_count}, duplicates ${result.duplicate_count}, errors ${result.error_count}`)
      await refresh()
    } catch (err) { setStatus(String(err)) }
    finally { setBusy(false); e.target.value = '' }
  }

  async function onTranscribe(take: Take) {
    setBusy(true); setStatus(`Enqueueing transcription for ${take.title}...`)
    try {
      await enqueueTranscription([take.id])
      setStatus(`Queued transcription for ${take.title}`)
      await refresh()
    } catch (err) { setStatus(String(err)) }
    finally { setBusy(false) }
  }

  async function onSelect(take: Take) {
    setSelected(take)
    setTranscript(await getTranscript(take.id).catch(() => null))
  }

  async function onSaveToken(e: FormEvent) {
    e.preventDefault()
    setUiToken(tokenInput.trim())
    setStatus('')
    await refresh().catch(err => setStatus(String(err)))
  }

  if (needsAuth) {
    return <main className="app"><section className="panel stack" style={{maxWidth:520, margin:'60px auto'}}>
      <h1>Yoto Audio Manager</h1>
      <p>UI password required.</p>
      <form onSubmit={onSaveToken} className="stack">
        <input type="password" value={tokenInput} onChange={e => setTokenInput(e.target.value)} placeholder="UI password / token" />
        <button type="submit">Sign in</button>
      </form>
      {status && <p className="status">{status}</p>}
    </section></main>
  }

  return (
    <main className="app">
      <header>
        <div className="row between"><h1>Yoto Audio Manager</h1><button type="button" onClick={() => { setUiToken(''); setTokenInput(''); setNeedsAuth(true) }}>Sign out</button></div>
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
          <label>Or upload files</label>
          <input type="file" multiple accept="audio/*,.m4a,.mp3,.wav,.aac,.flac,.ogg,.opus" onChange={onUpload} disabled={busy} />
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

      <section className="panel grid-2">
        <div>
          <div className="row between"><h2>Library</h2><span>{takes.length} items</span></div>
          <table>
            <thead><tr><th>Title</th><th>Duration</th><th>Transcript</th><th>Actions</th></tr></thead>
            <tbody>
              {takes.map(t => (
                <tr key={t.id} className={selected?.id === t.id ? 'selected' : ''} onClick={() => onSelect(t)}>
                  <td><div>{t.title}</div><div className="mono">{t.original_filename}</div></td>
                  <td>{fmtDuration(t.duration_seconds)}</td>
                  <td><span className={`badge ${t.transcript_status}`}>{t.transcript_status}</span></td>
                  <td><button disabled={busy} onClick={(e) => { e.stopPropagation(); onTranscribe(t) }}>Transcribe</button></td>
                </tr>
              ))}
              {takes.length === 0 && <tr><td colSpan={4} className="empty">No takes imported yet.</td></tr>}
            </tbody>
          </table>
        </div>
        <div>
          <h2>Transcript</h2>
          {!selected && <p className="empty">Select a take.</p>}
          {selected && <div className="stack">
            <div><strong>{selected.title}</strong></div>
            <div className="mono">status={transcript?.status || selected.transcript_status} model={transcript?.model || '—'} lang={transcript?.language || '—'}</div>
            {transcript?.error && <p className="error">{transcript.error}</p>}
            <pre className="transcript">{transcript?.text || 'No transcript yet. Queue a job and run a helper.'}</pre>
          </div>}
          <h3>Workers</h3>
          <table>
            <thead><tr><th>ID</th><th>Status</th><th>Last seen</th><th>Model</th></tr></thead>
            <tbody>
              {workers.map(w => <tr key={w.id}><td className="mono">{w.id}</td><td><span className={`badge ${w.status}`}>{w.status}</span></td><td className="mono">{w.last_seen_at ? new Date(w.last_seen_at).toLocaleTimeString() : '—'}</td><td className="mono">{w.capabilities?.model || '—'} {w.capabilities?.device ? `(${w.capabilities.device}/${w.capabilities.compute_type || ''})` : ''}</td></tr>)}
              {workers.length === 0 && <tr><td colSpan={4} className="empty">No workers seen.</td></tr>}
            </tbody>
          </table>

          <h3>Suggestions (staged)</h3>
          <table>
            <thead><tr><th>ID</th><th>Kind</th><th>Title</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              {suggestions.map(s => (
                <tr key={s.id}>
                  <td>{s.id}</td>
                  <td className="mono">{s.kind}</td>
                  <td><div>{s.title}</div><div className="mono">{s.body}</div></td>
                  <td><span className={`badge ${s.status}`}>{s.status}</span></td>
                  <td className="row">
                    <button disabled={busy} onClick={async () => { setBusy(true); try { await setSuggestionStatus(s.id, 'accepted'); await refresh() } finally { setBusy(false) } }}>Accept</button>
                    <button disabled={busy} onClick={async () => { setBusy(true); try { await setSuggestionStatus(s.id, 'rejected'); await refresh() } finally { setBusy(false) } }}>Reject</button>
                  </td>
                </tr>
              ))}
              {suggestions.length === 0 && <tr><td colSpan={5} className="empty">No suggestions.</td></tr>}
            </tbody>
          </table>

          <h3>Recent jobs</h3>
          <table>
            <thead><tr><th>ID</th><th>Take</th><th>Status</th><th>Worker</th><th>Actions</th></tr></thead>
            <tbody>
              {jobs.map(j => (
                <tr key={j.id}>
                  <td>{j.id}</td>
                  <td>{j.take_id}</td>
                  <td><span className={`badge ${j.status}`}>{j.status}</span><div className="mono">{j.error || ''}</div></td>
                  <td className="mono">{j.worker_id || '—'}</td>
                  <td className="row">
                    <button disabled={busy} onClick={async () => { setBusy(true); try { await requeueJob(j.id); await refresh() } finally { setBusy(false) } }}>Retry</button>
                    <button disabled={busy} onClick={async () => { setBusy(true); try { await cancelJob(j.id); await refresh() } finally { setBusy(false) } }}>Cancel</button>
                  </td>
                </tr>
              ))}
              {jobs.length === 0 && <tr><td colSpan={5} className="empty">No jobs.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  )
}

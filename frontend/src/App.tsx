import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import { TranscriptReader, formatRecordedAt } from './TranscriptReader'
import { PlaybackLibrary } from './PlaybackLibrary'
import { Schedules } from './Schedules'
import { UploadReview, type UploadDuplicate } from './UploadReview'
import { Paginated } from './Paginated'
import { stuckJobIds } from './lib/jobs'
import { addSegment, approveYotoPublication, cancelJob, createEpisode, createSaga, deleteEpisode, deleteRecording, enqueueTranscriptions, getEnvFileStatus, getTranscriptRecording, getUiToken, getYotoAuthStatus, importPath, Job, listCanon, listEpisodes, listJobs, listSagas, listSegments, listSuggestions, listRecordings, listWorkers, listYotoPublications, moveEpisode, proposeCanon, publishYotoPublication, requeueJob, setCanonStatus, setSuggestionStatus, setUiToken, setYotoRefreshToken, stageYotoPublication, startYotoPkceLogin, Recording, Transcript, updateEpisode, uploadFiles, writeEnvFile, CanonFact, EnvFileStatus, Episode, Saga, StorySegment, Suggestion, Worker, YotoAuthStatus, YotoPublication } from './lib/api'

function fmtDuration(seconds?: number | null) {
  if (!seconds && seconds !== 0) return '—'
  const m = Math.floor(seconds / 60)
  const s = Math.round(seconds % 60).toString().padStart(2, '0')
  return `${m}:${s}`
}

export function App() {
  const [recordings, setRecordings] = useState<Recording[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [workers, setWorkers] = useState<Worker[]>([])
  const [suggestions, setSuggestions] = useState<Suggestion[]>([])
  const [sagas, setSagas] = useState<Saga[]>([])
  const [episodes, setEpisodes] = useState<Episode[]>([])
  const [segments, setSegments] = useState<StorySegment[]>([])
  const [canon, setCanon] = useState<CanonFact[]>([])
  const [selectedSagaId, setSelectedSagaId] = useState<number | null>(null)
  const [selectedEpisodeId, setSelectedEpisodeId] = useState<number | null>(null)
  const [moveTargetSagaId, setMoveTargetSagaId] = useState<number | null>(null)
  const [newSagaTitle, setNewSagaTitle] = useState('')
  const [newEpisodeTitle, setNewEpisodeTitle] = useState('')
  const [newSegmentText, setNewSegmentText] = useState('')
  const [newCanonTitle, setNewCanonTitle] = useState('')
  const [newCanonFact, setNewCanonFact] = useState('')
  const [yotoAuth, setYotoAuth] = useState<YotoAuthStatus | null>(null)
  const [yotoPublications, setYotoPublications] = useState<YotoPublication[]>([])
  const [yotoTitle, setYotoTitle] = useState('')
  const [yotoDescription, setYotoDescription] = useState('')
  const [yotoRecordingIds, setYotoRecordingIds] = useState('')
  const [yotoRefreshToken, setYotoRefreshToken] = useState('')
  const [envStatus, setEnvStatus] = useState<EnvFileStatus | null>(null)
  const [envClientId, setEnvClientId] = useState('')
  const [envRedirectUri, setEnvRedirectUri] = useState('')
  const [envBusy, setEnvBusy] = useState(false)
  const [selected, setSelected] = useState<Recording | null>(null)
  const [transcript, setTranscript] = useState<Transcript | null>(null)
  const [q, setQ] = useState('')
  const [librarySort, setLibrarySort] = useState<{ key: 'title' | 'recorded_at'; dir: 'asc' | 'desc' }>({ key: 'title', dir: 'asc' })
  const [path, setPath] = useState('')
  const [status, setStatus] = useState('')
  const [uploadReview, setUploadReview] = useState<UploadDuplicate[]>([])
  const [busy, setBusy] = useState(false)
  const autoRequeuedRef = useRef<Set<number>>(new Set())
  const refreshGenRef = useRef(0)
  const autoRequeueBusyRef = useRef(false)
  const [activeTab, setActiveTab] = useState<'home' | 'transcripts' | 'story' | 'playback' | 'yoto' | 'schedules'>('home')
  const [needsAuth, setNeedsAuth] = useState(false)
  const [signingIn, setSigningIn] = useState(false)
  const [tokenInput, setTokenInput] = useState(getUiToken())
  const [episodeTitle, setEpisodeTitle] = useState('')
  const [episodeSummary, setEpisodeSummary] = useState('')
  const [episodeStatus, setEpisodeStatus] = useState('draft')
  const lastSyncedEpisodeRef = useRef<number | null>(null)

  useEffect(() => {
    if (selectedEpisodeId === lastSyncedEpisodeRef.current) return
    const ep = episodes.find(e => e.id === selectedEpisodeId)
    setEpisodeTitle(ep?.title ?? '')
    setEpisodeSummary(ep?.summary ?? '')
    setEpisodeStatus(ep?.status ?? 'draft')
    lastSyncedEpisodeRef.current = selectedEpisodeId
  }, [selectedEpisodeId, episodes])

  async function refresh(query = q, sagaId: number | null | undefined = undefined, episodeId: number | null | undefined = undefined, keepSelection = false): Promise<boolean> {
    const gen = ++refreshGenRef.current
    try {
      const [t, j, w, sg, sagaList, yAuth, yPubs, envStatus] = await Promise.all([
        listRecordings(query), listJobs(), listWorkers(), listSuggestions().catch(() => []), listSagas().catch(() => []),
        getYotoAuthStatus().catch(() => null), listYotoPublications().catch(() => []), getEnvFileStatus().catch(() => null),
      ])
      if (gen !== refreshGenRef.current) return true // stale; discard everything (no side effects)
      setRecordings(t); setJobs(j); setWorkers(w); setSuggestions(sg); setSagas(sagaList); setYotoAuth(yAuth); setYotoPublications(yPubs); setEnvStatus(envStatus); setNeedsAuth(false)

      for (const id of [...autoRequeuedRef.current]) {
        const job = j.find(x => x.id === id)
        if (!job || (job.status !== 'leased' && job.status !== 'running')) autoRequeuedRef.current.delete(id)
      }
      const stuckIds = stuckJobIds(j).filter(id => !autoRequeuedRef.current.has(id))
      if (stuckIds.length && !autoRequeueBusyRef.current) {
        autoRequeueBusyRef.current = true
        try {
          const requeued: number[] = []
          for (const id of stuckIds) {
            autoRequeuedRef.current.add(id)
            try { await requeueJob(id); requeued.push(id) }
            catch { autoRequeuedRef.current.delete(id) }
          }
          if (requeued.length) {
            setJobs(await listJobs())
            setStatus(`Auto-requeued stuck job(s): ${requeued.join(', ')}`)
          }
        } finally { autoRequeueBusyRef.current = false }
      }

      if (keepSelection) {
        // Silent refresh: keep the user's explicitly committed selection; touch only home data.
        if (selectedSagaId) {
          const [eps, cf] = await Promise.all([listEpisodes(selectedSagaId).catch(() => []), listCanon(selectedSagaId).catch(() => [])])
          setEpisodes(eps); setCanon(cf)
        }
        if (selected) setSelected(t.find(x => x.id === selected.id) || null)
        return true
      }
      const activeSagaId = sagaId ?? (sagaList[0]?.id ?? null)
      setSelectedSagaId(activeSagaId)
      if (activeSagaId) {
        const [eps, cf] = await Promise.all([listEpisodes(activeSagaId).catch(() => []), listCanon(activeSagaId).catch(() => [])])
        setEpisodes(eps); setCanon(cf)
        const activeEpisodeId = episodeId === undefined ? (eps[0]?.id ?? null) : episodeId
        setSelectedEpisodeId(activeEpisodeId)
        if (activeEpisodeId) setSegments(await listSegments(activeEpisodeId).catch(() => []))
        else setSegments([])
      } else { setEpisodes([]); setSegments([]); setCanon([]); setSelectedEpisodeId(null) }
      if (selected) {
        const next = t.find(x => x.id === selected.id) || null
        setSelected(next)
        if (next) setTranscript(await getTranscriptRecording(next.id).catch(() => null))
      }
      return true
    } catch (e: any) {
      if (String(e?.message) === 'AUTH_REQUIRED') { setNeedsAuth(true); return false }
      throw e
    }
  }

  const qRef = useRef(q); qRef.current = q

  const refreshCurrent = () => refresh(q, selectedSagaId, selectedEpisodeId)

  useEffect(() => { refresh('').catch(e => setStatus(String(e))) }, [])

  // After the Yoto PKCE browser sign-in, the server redirects the browser back to
  // /?yoto_login=success|error. Capture it, clear the params, and refresh state.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const outcome = params.get('yoto_login')
    if (!outcome) return
    window.history.replaceState(null, '', window.location.pathname)
    if (outcome === 'success') {
      setStatus('Yoto sign-in complete')
      refreshCurrent().catch(() => {})
    } else {
      const reason = params.get('reason')
      setStatus(`Yoto sign-in failed${reason ? `: ${reason}` : ''}`)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const id = setInterval(() => { refresh(qRef.current, undefined, undefined, true).catch(() => {}) }, 5000)
    return () => clearInterval(id)
  }, [])

  async function onSearch(e: FormEvent) {
    e.preventDefault()
    await refreshCurrent()
  }

  async function onImport(e: FormEvent) {
    e.preventDefault()
    if (!path.trim()) return
    setBusy(true); setStatus('Importing...')
    try {
      const result = await importPath(path.trim())
      setStatus(`Scanned ${result.scanned}, stored ${result.imported_count}, byte-identical copies ${result.duplicate_count}, errors ${result.error_count}`)
      await refreshCurrent()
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
      const unique = result.imported_count - result.duplicate_count
      setStatus(`Uploaded ${files.length}: ${unique} unique, ${result.duplicate_count} byte-identical copies kept with their own names, errors ${result.error_count}`)
      const duplicates = (result.results || [])
        .filter((r: any) => r.recording && !r.created)
        .map((r: any) => ({ take_id: r.recording.id, filename: r.filename, duplicate_of: r.recording.duplicate_of }))
      setUploadReview(duplicates)
      await refreshCurrent()
    } catch (err) { setStatus(String(err)) }
    finally { setBusy(false); e.target.value = '' }
  }

  async function onTranscribe(recording: Recording) {
    setBusy(true); setStatus(`Enqueueing transcription for ${recording.title}...`)
    try {
      await enqueueTranscriptions([recording.id])
      setStatus(`Queued transcription for ${recording.title}`)
      await refreshCurrent()
    } catch (err) { setStatus(String(err)) }
    finally { setBusy(false) }
  }

  async function onQueueAllPending() {
    const ids = pendingRecordings.map(t => t.id)
    if (!ids.length) return
    setBusy(true); setStatus(`Enqueueing transcription for ${ids.length} pending file(s)...`)
    try {
      const result = await enqueueTranscriptions(ids)
      setStatus(`Queued ${result?.count ?? ids.length} transcription job(s)`)
      await refreshCurrent()
    } catch (err) { setStatus(String(err)) }
    finally { setBusy(false) }
  }

  async function onSelect(recording: Recording, openTab = false) {
    if (openTab) setActiveTab('transcripts')
    setSelected(recording)
    setTranscript(null)
    setTranscript(await getTranscriptRecording(recording.id).catch(() => null))
  }

  const pendingRecordings = recordings.filter(t => t.transcript_status !== 'done')
  const finishedRecordings = recordings.filter(t => t.transcript_status === 'done')

  function toggleLibrarySort(key: 'title' | 'recorded_at') {
    setLibrarySort(current => current.key === key
      ? { key, dir: current.dir === 'asc' ? 'desc' : 'asc' }
      : { key, dir: key === 'recorded_at' ? 'desc' : 'asc' })
  }

  const sortedFinishedRecordings = useMemo(() => {
    const factor = librarySort.dir === 'asc' ? 1 : -1
    return [...finishedRecordings].sort((a, b) => {
      if (librarySort.key === 'title') {
        return a.title.localeCompare(b.title, undefined, { sensitivity: 'base', numeric: true }) * factor
      }
      const at = a.recorded_at ? Date.parse(a.recorded_at) : Number.NaN
      const bt = b.recorded_at ? Date.parse(b.recorded_at) : Number.NaN
      const aValid = Number.isFinite(at)
      const bValid = Number.isFinite(bt)
      if (!aValid && !bValid) return 0
      if (!aValid) return 1
      if (!bValid) return -1
      return (at - bt) * factor
    })
  }, [finishedRecordings, librarySort])

  function sortIndicator(key: 'title' | 'recorded_at') {
    return librarySort.key === key ? (librarySort.dir === 'asc' ? ' ↑' : ' ↓') : ''
  }

  async function onSaveToken(e: FormEvent) {
    e.preventDefault()
    const value = tokenInput.trim()
    if (!value) {
      setStatus('Enter your UI password.')
      return
    }
    setSigningIn(true)
    setStatus('Signing in…')
    setUiToken(value)
    try {
      const ok = await refresh('', undefined, undefined)
      if (ok) {
        setStatus('')
        setTokenInput('')
      } else {
        setUiToken('')
        setStatus('Invalid UI password or token. Check the password on your NAS and try again.')
      }
    } catch (err: any) {
      setUiToken('')
      setStatus(`Sign in failed: ${err?.message || String(err)}`)
    } finally {
      setSigningIn(false)
    }
  }

  async function onSaveEpisode() {
    const ep = episodes.find(e => e.id === selectedEpisodeId)
    if (!ep) return
    setBusy(true)
    try {
      const updated = await updateEpisode(ep.id, { title: episodeTitle.trim(), summary: episodeSummary.trim(), status: episodeStatus })
      setStatus(`Updated "${updated.title}"`)
      setEpisodeTitle(updated.title)
      await refresh(q, selectedSagaId, updated.id, true)
    } catch (err) { setStatus(String(err)) }
    finally { setBusy(false) }
  }

  async function onDeleteEpisode() {
    const ep = episodes.find(e => e.id === selectedEpisodeId)
    if (!ep) return
    if (!window.confirm(`Delete "${ep.title}"? This permanently removes ${segments.length} segment${segments.length === 1 ? '' : 's'}. Canon facts in the saga are kept.`)) return
    setBusy(true)
    try {
      const result = await deleteEpisode(ep.id)
      setStatus(`Deleted "${ep.title}" (${result.segments_deleted} segment${result.segments_deleted === 1 ? '' : 's'})`)
      await refresh(q, selectedSagaId)
    } catch (err) { setStatus(String(err)) }
    finally { setBusy(false) }
  }

  async function removeDuplicate(recordingId: number) {
    setBusy(true)
    try {
      await deleteRecording(recordingId)
      setUploadReview(prev => prev.filter(item => item.take_id !== recordingId))
      await refreshCurrent()
    } catch (err) { setStatus(String(err)) }
    finally { setBusy(false) }
  }

  async function removeAllDuplicates() {
    if (!window.confirm(`Delete ${uploadReview.length} flagged duplicate recordings? Originals are not affected.`)) return
    setBusy(true)
    try {
      for (const item of uploadReview) await deleteRecording(item.take_id)
      setUploadReview([])
      await refreshCurrent()
    } catch (err) { setStatus(String(err)) }
    finally { setBusy(false) }
  }

  if (needsAuth) {
    return <main className="app"><section className="panel stack" style={{maxWidth:520, margin:'60px auto'}}>
      <h1>Yoto Audio Manager</h1>
      <p>UI password required.</p>
      <form onSubmit={onSaveToken} className="stack">
        <input type="password" value={tokenInput} onChange={e => setTokenInput(e.target.value)} placeholder="UI password / token" autoFocus autoComplete="current-password" disabled={signingIn} />
        <button type="submit" disabled={signingIn || !tokenInput.trim()}>{signingIn ? 'Signing in…' : 'Sign in'}</button>
      </form>
      {status && <p className="status" aria-live="polite">{status}</p>}
    </section></main>
  }

  return (
    <main className="app">
      <header>
        <div className="row between"><h1>Yoto Audio Manager</h1><button type="button" onClick={() => { setUiToken(''); setTokenInput(''); setNeedsAuth(true) }}>Sign out</button></div>
        <p>LAN library scaffold. Local NAS compute/transcription is <strong>disabled by default</strong>.</p>
      </header>

      <nav className="tabs" role="tablist" aria-label="Main sections">
        <button type="button" role="tab" aria-selected={activeTab === 'home'} onClick={() => setActiveTab('home')}>Home</button>
        <button type="button" role="tab" aria-selected={activeTab === 'transcripts'} onClick={() => setActiveTab('transcripts')}>Transcripts</button>
        <button type="button" role="tab" aria-selected={activeTab === 'story'} onClick={() => setActiveTab('story')}>Story / Canon</button>
        <button type="button" role="tab" aria-selected={activeTab === 'playback'} onClick={() => setActiveTab('playback')}>Playback</button>
        <button type="button" role="tab" aria-selected={activeTab === 'yoto'} onClick={() => setActiveTab('yoto')}>Yoto</button>
        <button type="button" role="tab" aria-selected={activeTab === 'schedules'} onClick={() => setActiveTab('schedules')}>Schedules</button>
      </nav>
      {status && <p className="status" role="status">{status}</p>}
      <UploadReview
        items={uploadReview}
        busy={busy}
        onDelete={removeDuplicate}
        onKeep={recordingId => setUploadReview(prev => prev.filter(item => item.take_id !== recordingId))}
        onDeleteAll={removeAllDuplicates}
      />

      {activeTab === 'home' && <>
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
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search recordings..." />
          <button type="submit">Search</button>
          <button type="button" onClick={() => { setQ(''); refreshCurrent() }}>Clear</button>
        </form>
      </section>

      <section className="panel grid-2">
        <div>
          <div className="row between">
            <h2>Pending audio transcriptions</h2>
            <div className="row">
              <span className="mono">{pendingRecordings.length} pending</span>
              <button disabled={busy || pendingRecordings.length === 0} onClick={onQueueAllPending}>Queue all pending</button>
            </div>
          </div>
          <Paginated items={pendingRecordings} label="Pending audio transcriptions">
            {pageItems => <table>
              <thead><tr><th>Title</th><th>Status</th><th>Actions</th></tr></thead>
              <tbody>
                {pageItems.map(t => (
                  <tr key={t.id}>
                    <td><div>{t.title}</div><div className="mono">{t.original_filename}</div></td>
                    <td><span className={`badge ${t.transcript_status}`}>{t.transcript_status}</span></td>
                    <td className="row">
                      <button disabled={busy} onClick={() => onTranscribe(t)}>Transcribe</button>
                      <button disabled={busy} onClick={() => onSelect(t, true)}>Open reader</button>
                    </td>
                  </tr>
                ))}
                {pendingRecordings.length === 0 && <tr><td colSpan={3} className="empty">No pending audio — everything is transcribed.</td></tr>}
              </tbody>
            </table>}
          </Paginated>
        </div>
        <div>
          <h3>Workers</h3>
          <Paginated items={workers} label="Workers">
            {pageItems => <table>
              <thead><tr><th>ID</th><th>Status</th><th>Last seen</th><th>Model</th></tr></thead>
              <tbody>
                {pageItems.map(w => <tr key={w.id}><td className="mono">{w.id}</td><td><span className={`badge ${w.status}`}>{w.status}</span></td><td className="mono">{w.last_seen_at ? new Date(w.last_seen_at).toLocaleTimeString() : '—'}</td><td className="mono">{w.capabilities?.model || '—'} {w.capabilities?.device ? `(${w.capabilities.device}/${w.capabilities.compute_type || ''})` : ''}</td></tr>)}
                {workers.length === 0 && <tr><td colSpan={4} className="empty">No workers seen.</td></tr>}
              </tbody>
            </table>}
          </Paginated>

          <h3>Suggestions (staged)</h3>
          <Paginated items={suggestions} label="Suggestions">
            {pageItems => <table>
              <thead><tr><th>ID</th><th>Kind</th><th>Title</th><th>Status</th><th>Actions</th></tr></thead>
              <tbody>
                {pageItems.map(s => (
                  <tr key={s.id}>
                    <td>{s.id}</td>
                    <td className="mono">{s.kind}</td>
                    <td><div>{s.title}</div><div className="mono">{s.body}</div></td>
                    <td><span className={`badge ${s.status}`}>{s.status}</span></td>
                    <td className="row">
                      <button disabled={busy} onClick={async () => { setBusy(true); try { await setSuggestionStatus(s.id, 'accepted'); await refreshCurrent() } finally { setBusy(false) } }}>Accept</button>
                      <button disabled={busy} onClick={async () => { setBusy(true); try { await setSuggestionStatus(s.id, 'rejected'); await refreshCurrent() } finally { setBusy(false) } }}>Reject</button>
                    </td>
                  </tr>
                ))}
                {suggestions.length === 0 && <tr><td colSpan={5} className="empty">No suggestions.</td></tr>}
              </tbody>
            </table>}
          </Paginated>

          <h3>Recent jobs</h3>
          <Paginated items={jobs} label="Recent jobs">
            {pageItems => <table>
              <thead><tr><th>ID</th><th>Recording</th><th>Status</th><th>Worker</th><th>Actions</th></tr></thead>
              <tbody>
                {pageItems.map(j => (
                  <tr key={j.id}>
                    <td>{j.id}</td>
                    <td>{j.take_id}</td>
                    <td>
                      <span className={`badge ${j.status}`}>{j.status}</span>
                      <div className="progress" title={`${Math.round(j.progress || 0)}%`}><div style={{width: `${Math.max(0, Math.min(100, j.progress || 0))}%`}} /></div>
                      <div className="mono">{j.error || ''}</div>
                      {j.logs && j.logs.length > 0 && <details className="mono"><summary>logs ({j.logs.length})</summary><pre>{j.logs.map(l => `${l.at} [${l.level}] ${l.message}`).join('\n')}</pre></details>}
                    </td>
                    <td className="mono">{j.worker_id || '—'}</td>
                    <td className="row">
                      <button disabled={busy} onClick={async () => { setBusy(true); try { await requeueJob(j.id); await refreshCurrent() } finally { setBusy(false) } }}>Retry</button>
                      <button disabled={busy} onClick={async () => { setBusy(true); try { await cancelJob(j.id); await refreshCurrent() } finally { setBusy(false) } }}>Cancel</button>
                    </td>
                  </tr>
                ))}
                {jobs.length === 0 && <tr><td colSpan={5} className="empty">No jobs.</td></tr>}
              </tbody>
            </table>}
          </Paginated>
        </div>
      </section>
      </>}

      {activeTab === 'transcripts' && <>
      <section className="panel">
        <form onSubmit={onSearch} className="row">
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search recordings..." />
          <button type="submit">Search</button>
          <button type="button" onClick={() => { setQ(''); refreshCurrent() }}>Clear</button>
        </form>
      </section>
      <section className="panel grid-2">
        <div>
          <div className="row between"><h2>Transcript Library</h2><span className="mono">{finishedRecordings.length} finished</span></div>
          <Paginated items={sortedFinishedRecordings} label="Transcript Library">
            {pageItems => <table>
              <thead><tr>
                <th><button type="button" className="sort-header" onClick={() => toggleLibrarySort('title')}>Title{sortIndicator('title')}</button></th>
                <th><button type="button" className="sort-header" onClick={() => toggleLibrarySort('recorded_at')}>Recorded{sortIndicator('recorded_at')}</button></th>
                <th>Duration</th>
              </tr></thead>
              <tbody>
                {pageItems.map(t => (
                  <tr key={t.id} className={`story-row${selected?.id === t.id ? ' selected' : ''}`} onClick={() => onSelect(t)}>
                    <td><div>{t.title}</div><div className="mono">{t.original_filename}</div>{t.duplicate_of && <div className="mono">dup of #{t.duplicate_of}</div>}</td>
                    <td className="mono" title={formatRecordedAt(t.recorded_at)}>{formatRecordedAt(t.recorded_at, false)}</td>
                    <td>{fmtDuration(t.duration_seconds)}</td>
                  </tr>
                ))}
                {sortedFinishedRecordings.length === 0 && <tr><td colSpan={3} className="empty">No finished transcripts yet.</td></tr>}
              </tbody>
            </table>}
          </Paginated>
        </div>
        <div>
          {!selected && <p className="empty">Select a recording in the Transcript Library.</p>}
          {selected && <div className="stack">
            <div><strong>{selected.title}</strong></div>
            <div className="mono">recorded={formatRecordedAt(selected.recorded_at)}</div>
            <div className="mono">status={transcript?.status || selected.transcript_status} model={transcript?.model || '—'} lang={transcript?.language || '—'}</div>
            {transcript?.error && <p className="error">{transcript.error}</p>}
            <TranscriptReader transcript={transcript} title={selected.title} recordedAt={selected.recorded_at} />
          </div>}
        </div>
      </section>
      </>}

      {activeTab === 'story' && <>
      <section className="panel">
        <div className="row between"><h2>Story / Canon (staged)</h2><span className="mono">Agents propose; humans review</span></div>
        <div className="grid-2">
          <div className="stack">
            <div className="row">
              <input value={newSagaTitle} onChange={e => setNewSagaTitle(e.target.value)} placeholder="New saga title" />
              <button disabled={busy || !newSagaTitle.trim()} onClick={async () => { setBusy(true); try { const s = await createSaga(newSagaTitle.trim()); setNewSagaTitle(''); await refresh(q, s.id, null) } finally { setBusy(false) } }}>Add saga</button>
            </div>
            <div className="row">
              <select value={selectedSagaId ?? ''} onChange={e => refresh(q, Number(e.target.value) || null, undefined)}>
                <option value="">Select saga...</option>
                {sagas.map(s => <option key={s.id} value={s.id}>{s.title}</option>)}
              </select>
            </div>
            {selectedSagaId && <>
              <div className="row">
                <input value={newEpisodeTitle} onChange={e => setNewEpisodeTitle(e.target.value)} placeholder="New episode title" />
                <button disabled={busy || !newEpisodeTitle.trim()} onClick={async () => { setBusy(true); try { const ep = await createEpisode(selectedSagaId, newEpisodeTitle.trim(), episodes.length); setNewEpisodeTitle(''); await refresh(q, selectedSagaId, ep.id) } finally { setBusy(false) } }}>Add episode</button>
              </div>
              <div className="row">
                <select value={selectedEpisodeId ?? ''} onChange={e => refresh(q, selectedSagaId, Number(e.target.value) || null)}>
                  <option value="">Select episode...</option>
                  {episodes.map(ep => <option key={ep.id} value={ep.id}>{ep.order_index}: {ep.title}</option>)}
                </select>
              </div>
              {selectedEpisodeId && <div className="row" style={{ alignItems: 'center', gap: 8 }}>
                <select value={moveTargetSagaId ?? ''} onChange={e => setMoveTargetSagaId(e.target.value ? Number(e.target.value) : null)} style={{ flex: 1 }}>
                  <option value="">Move this story to saga...</option>
                  {sagas.filter(s => s.id !== selectedSagaId).map(s => <option key={s.id} value={s.id}>{s.title}</option>)}
                </select>
                <button disabled={busy || !moveTargetSagaId} onClick={async () => {
                  const ep = episodes.find(e => e.id === selectedEpisodeId)
                  if (!ep || !moveTargetSagaId) return
                  setBusy(true)
                  try {
                    const updated = await moveEpisode(ep.id, moveTargetSagaId)
                    const saga = sagas.find(x => x.id === moveTargetSagaId)
                    setStatus(`Moved "${updated.title}" to "${saga?.title ?? '?'}"`)
                    setMoveTargetSagaId(null)
                    await refresh(q, selectedSagaId, null)
                  } catch (err) { setStatus(String(err)) } finally { setBusy(false) }
                }}>Move</button>
              </div>}
              {selectedEpisodeId && <div className="stack">
                <label htmlFor="episode-title">Episode title</label>
                <input id="episode-title" value={episodeTitle} onChange={e => setEpisodeTitle(e.target.value)} placeholder="Episode title" />
                <label htmlFor="episode-summary">Summary</label>
                <input id="episode-summary" value={episodeSummary} onChange={e => setEpisodeSummary(e.target.value)} placeholder="Summary (optional)" />
                <label htmlFor="episode-status">Status</label>
                <select id="episode-status" value={episodeStatus} onChange={e => setEpisodeStatus(e.target.value)}>
                  {['draft', 'planned', 'recorded', 'published'].map(v => <option key={v} value={v}>{v}</option>)}
                </select>
                <div className="row">
                  <button disabled={busy || !episodeTitle.trim()} onClick={onSaveEpisode}>Save</button>
                  <button disabled={busy} onClick={onDeleteEpisode}>Delete</button>
                </div>
              </div>}
              <p className="mono" style={{ fontSize: 11 }}>Moving keeps segments with the story; canon facts stay in the original saga.</p>
              <div className="stack">
                <label>Add segment {selected ? `(from selected recording #${selected.id})` : ''}</label>
                <textarea value={newSegmentText} onChange={e => setNewSegmentText(e.target.value)} placeholder="Segment text / beat..." rows={3} />
                <button disabled={busy || !selectedEpisodeId || !newSegmentText.trim()} onClick={async () => { if (!selectedEpisodeId) return; setBusy(true); try { await addSegment(selectedEpisodeId, { text: newSegmentText.trim(), take_id: selected?.id, source: selected ? 'transcript' : 'manual', order_index: segments.length }); setNewSegmentText(''); await refreshCurrent() } finally { setBusy(false) } }}>Add segment</button>
              </div>
              <Paginated items={segments} label="Story segments">
                {pageItems => <table>
                  <thead><tr><th>#</th><th>Text</th><th>Source</th></tr></thead>
                  <tbody>
                    {pageItems.map(seg => <tr key={seg.id}><td>{seg.order_index}</td><td>{seg.text}<div className="mono">recording={seg.take_id ?? '—'}</div></td><td className="mono">{seg.source}</td></tr>)}
                    {segments.length === 0 && <tr><td colSpan={3} className="empty">No segments.</td></tr>}
                  </tbody>
                </table>}
              </Paginated>
            </>}
          </div>
          <div className="stack">
            <h3>Canon facts</h3>
            {selectedSagaId ? <>
              <input value={newCanonTitle} onChange={e => setNewCanonTitle(e.target.value)} placeholder="Canon fact title" />
              <textarea value={newCanonFact} onChange={e => setNewCanonFact(e.target.value)} placeholder="Fact..." rows={3} />
              <button disabled={busy || !newCanonTitle.trim() || !newCanonFact.trim()} onClick={async () => { setBusy(true); try { await proposeCanon(selectedSagaId, newCanonTitle.trim(), newCanonFact.trim()); setNewCanonTitle(''); setNewCanonFact(''); await refreshCurrent() } finally { setBusy(false) } }}>Propose canon fact</button>
              <Paginated items={canon} label="Canon facts">
                {pageItems => <table>
                  <thead><tr><th>Fact</th><th>Status</th><th>Actions</th></tr></thead>
                  <tbody>
                    {pageItems.map(c => <tr key={c.id}><td>
                    <div>{c.title}</div><div className="mono">{c.fact}</div>
                    {c.rationale && <div className="mono">why: {c.rationale}</div>}
                    {(c.source_take_id || c.source_segment_id || c.suggestion_id) && <div className="mono">src: recording={c.source_take_id ?? '—'} seg={c.source_segment_id ?? '—'} sug={c.suggestion_id ?? '—'}</div>}
                    {c.history && c.history.length > 0 && <details className="mono"><summary>history ({c.history.length})</summary><pre>{c.history.map(h => `${h.created_at} ${h.action} ${h.old_status || ''}→${h.new_status || ''} [${h.actor}] ${h.note || ''}`).join('\n')}</pre></details>}
                  </td><td><span className={`badge ${c.status}`}>{c.status}</span></td><td className="row"><button disabled={busy} onClick={async () => { setBusy(true); try { await setCanonStatus(c.id, 'accepted'); await refreshCurrent() } finally { setBusy(false) } }}>Accept</button><button disabled={busy} onClick={async () => { setBusy(true); try { await setCanonStatus(c.id, 'rejected'); await refreshCurrent() } finally { setBusy(false) } }}>Reject</button></td></tr>)}
                    {canon.length === 0 && <tr><td colSpan={3} className="empty">No canon facts.</td></tr>}
                  </tbody>
                </table>}
              </Paginated>
            </> : <p className="empty">Select a saga to manage canon.</p>}
          </div>
        </div>
      </section>
      </>}

      {activeTab === 'playback' && <PlaybackLibrary />}

      {activeTab === 'schedules' && <Schedules />}

      {activeTab === 'yoto' && <>
      <section className="panel">
        <div className="row between"><h2>Yoto configuration</h2><span className="mono">writes the server .env</span></div>
        <div className="mono">
          .env file: <strong>{envStatus?.absolute_path || '—'}</strong>
          {envStatus?.exists ? ` (exists)` : ' (missing)'}
        </div>
        <div className="grid-2">
          <div className="stack">
            <h3>Credentials — public client</h3>
            <p className="mono">This app authenticates with a <strong>public</strong> client via the browser-based PKCE flow (redirects the browser to Yoto and back). No secret is used — the dashboard shows Client Secret as “not in use with public clients” — only the client ID and the callback URL.</p>
            <input type="password" className="env-field" value={envClientId} onChange={e => setEnvClientId(e.target.value)} placeholder="YOTO_CLIENT_ID" autoComplete="off" />
            <p className={`field-status ${envStatus?.yoto_client_id_set ? 'ok' : 'bad'}`}>
              {envStatus?.yoto_client_id_set ? 'Client ID configured.' : 'Client ID not configured.'}
            </p>
            <input className="env-field" value={envRedirectUri} onChange={e => setEnvRedirectUri(e.target.value)} placeholder="YOTO_REDIRECT_URI (https, registered in dashboard)" autoComplete="off" />
            <p className={`field-status ${envStatus?.yoto_redirect_uri_set ? 'ok' : 'bad'}`}>
              {envStatus?.yoto_redirect_uri_set ? 'Callback URL configured.' : 'Callback URL not configured — register https://…/auth/callback in the Yoto dashboard.'}
            </p>
            <button disabled={envBusy || !envClientId.trim()} onClick={async () => {
              setEnvBusy(true)
              try {
                const result = await writeEnvFile(envClientId.trim(), envRedirectUri.trim() || undefined)
                setEnvClientId('')
                setEnvRedirectUri('')
                setStatus(`${result.message}`)
                await refreshCurrent()
              } catch (e) { setStatus(String(e)) } finally { setEnvBusy(false) }
            }}>{envBusy ? 'Writing…' : 'Write .env'}</button>
          </div>
          <div className="stack">
            <h3>Where to put it</h3>
            <p>The file the server reads is your <strong>server-side <code>.env</code></strong> in the app directory — not the browser.</p>
            <ul className="mono">
              <li><strong>Local dev:</strong> <code>.env</code> in the repo root (the directory the server runs from)</li>
              <li><strong>NAS (Docker Compose):</strong> <code>config/.env</code> in <code>/home/dadisc01/yoto-audio-manager/config/</code> (see DEPLOY.md)</li>
            </ul>
            <p className="mono">Changes are live immediately — the running server and MCP tools pick them up without a restart. The server never echoes the file contents back.</p>
            <h3>Required scopes</h3>
            <ul className="mono">
              <li><strong>user:content:manage</strong> — create, edit and delete MYO content (required)</li>
              <li><strong>offline_access</strong> — retain the refresh token across sessions (required)</li>
              <li>family:library:view, user:content:view, user:icons:manage — auto-included by Yoto (not required)</li>
              <li><strong>family:devices:view, family:devices:control, family:devices:manage</strong> — issued by the same PKCE scope, required for scheduled player control (read devices, send commands, update settings)</li>
            </ul>
            <p className="mono">Anything else — and the client secret — is not used with a public client.</p>
          </div>
        </div>
      </section>
      <section className="panel">
        <div className="row between"><h2>Yoto MYO publishing (human approval required)</h2><span className="mono">MCP stages only; UI publishes</span></div>
        <div className="grid-2">
          <div className="stack">
            <h3>Authorization</h3>
            <div className="mono">
              client={yotoAuth?.client_id_configured ? 'configured' : 'missing'} ·
              callback={yotoAuth?.redirect_uri_configured ? 'configured' : 'missing'} ·
              auth={yotoAuth?.authenticated ? 'yes' : 'no'} ·
              scope={yotoAuth?.scope || '—'}
            </div>
            <div className="row">
              <button disabled={busy} onClick={async () => {
                setBusy(true)
                try {
                  const result = await startYotoPkceLogin()
                  setStatus('Redirecting to Yoto…')
                  window.location.href = result.authorization_url
                } catch (e) { setStatus(String(e)); setBusy(false) }
              }}>Start Yoto login</button>
            </div>
            {yotoAuth?.pkce_login_pending && !yotoAuth?.pkce_login_expired && <div className="stack">
              <p>Waiting for the Yoto browser sign-in — the browser is redirected to Yoto and back.</p>
            </div>}
            <div className="row">
              <input type="password" value={yotoRefreshToken} onChange={e => setYotoRefreshToken(e.target.value)} placeholder="Or paste refresh token" />
              <button disabled={busy || !yotoRefreshToken.trim()} onClick={async () => { setBusy(true); try { await setYotoRefreshToken(yotoRefreshToken.trim()); setYotoRefreshToken(''); setStatus('Yoto refresh token saved'); await refreshCurrent() } catch (e) { setStatus(String(e)) } finally { setBusy(false) } }}>Save</button>
            </div>
          </div>
          <div className="stack">
            <h3>Stage a MYO card plan</h3>
            <input value={yotoTitle} onChange={e => setYotoTitle(e.target.value)} placeholder="Card title" />
            <input value={yotoDescription} onChange={e => setYotoDescription(e.target.value)} placeholder="Description (optional)" />
            <div className="row">
              <input value={yotoRecordingIds} onChange={e => setYotoRecordingIds(e.target.value)} placeholder="Recording IDs, comma separated" />
              <button disabled={busy} onClick={() => setYotoRecordingIds(selected ? String(selected.id) : yotoRecordingIds)}>Use selected</button>
            </div>
            <button disabled={busy || !yotoTitle.trim() || !yotoRecordingIds.trim()} onClick={async () => {
              const ids = yotoRecordingIds.split(',').map(x => Number(x.trim())).filter(Boolean)
              if (!ids.length) { setStatus('Enter at least one recording ID'); return }
              setBusy(true)
              try { await stageYotoPublication(yotoTitle.trim(), ids, yotoDescription.trim()); setYotoTitle(''); setYotoDescription(''); setStatus('Yoto plan staged'); await refreshCurrent() }
              catch (e) { setStatus(String(e)) } finally { setBusy(false) }
            }}>Stage plan</button>
            <Paginated items={yotoPublications} label="Yoto plans">
              {pageItems => <table>
                <thead><tr><th>Plan</th><th>Status</th><th>Card</th><th>Actions</th></tr></thead>
                <tbody>
                  {pageItems.map(p => <tr key={p.id}>
                    <td><div>{p.title}</div><div className="mono">{p.description}</div></td>
                    <td><span className={`badge ${p.status}`}>{p.status}</span>{p.error && <div className="mono">{p.error}</div>}</td>
                    <td className="mono">{p.card_id || '—'}</td>
                    <td className="row">
                      <button disabled={busy || p.status !== 'staged'} onClick={async () => { setBusy(true); try { await approveYotoPublication(p.id); await refreshCurrent() } finally { setBusy(false) } }}>Approve</button>
                      <button disabled={busy || p.status !== 'approved'} onClick={async () => {
                        if (!window.confirm(`Publish "${p.title}" to Yoto? This creates a MYO card.`)) return
                        setBusy(true); try { await publishYotoPublication(p.id); setStatus('Published to Yoto'); await refreshCurrent() } catch (e) { setStatus(String(e)) } finally { setBusy(false) }
                      }}>Publish</button>
                    </td>
                  </tr>)}
                  {yotoPublications.length === 0 && <tr><td colSpan={4} className="empty">No Yoto plans.</td></tr>}
                </tbody>
              </table>}
            </Paginated>
          </div>
        </div>
      </section>
      </>}
    </main>
  )
}

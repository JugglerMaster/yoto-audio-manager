import { useEffect, useMemo, useState } from 'react'
import { AudioPlayer, type PlayQueueItem } from './AudioPlayer'
import { listCanon, listEpisodes, listSagas, listSegments, listTakes } from './lib/api'
import type { CanonFact, Episode, Saga, StorySegment, Take } from './lib/api'

type SegmentMap = Record<number, StorySegment[]>

export function PlaybackLibrary() {
  const [sagas, setSagas] = useState<Saga[]>([])
  const [selectedSagaId, setSelectedSagaId] = useState<number | null>(null)
  const [episodes, setEpisodes] = useState<Episode[]>([])
  const [segmentMap, setSegmentMap] = useState<SegmentMap>({})
  const [canon, setCanon] = useState<CanonFact[]>([])
  const [takes, setTakes] = useState<Take[]>([])
  const [queue, setQueue] = useState<PlayQueueItem[] | null>(null)
  const [queueStoryId, setQueueStoryId] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  // Load saga list once
  useEffect(() => {
    let cancelled = false
    listSagas()
      .then(list => {
        if (cancelled) return
        setSagas(list)
        setSelectedSagaId(prev => (prev === null && list.length > 0 ? list[0].id : prev))
      })
      .catch(err => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err))
      })
    return () => {
      cancelled = true
    }
  }, [reloadKey])

  // Load story workspace + canon + takes for the selected saga
  useEffect(() => {
    if (selectedSagaId == null) {
      setEpisodes([])
      setSegmentMap({})
      setCanon([])
      setTakes([])
      setLoading(false)
      return
    }
    let cancelled = false
    setLoading(true)
    const sagaId = selectedSagaId

    async function load() {
      try {
        const [eps, canonFacts, takesList] = await Promise.all([
          listEpisodes(sagaId),
          listCanon(sagaId),
          listTakes(''),
        ])
        const segsPerEpisode = await Promise.all(
          eps.map(e => listSegments(e.id).catch(() => [])),
        )
        if (cancelled) return
        setEpisodes(eps)
        setSegmentMap(Object.fromEntries(eps.map((e, i) => [e.id, segsPerEpisode[i]])))
        setCanon(canonFacts)
        setTakes(takesList)
        setError(null)
        setLoading(false)
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : String(err))
          setLoading(false)
        }
      }
    }

    load()
    return () => {
      cancelled = true
    }
  }, [selectedSagaId, reloadKey])

  const takeTitles = useMemo(() => new Map(takes.map(t => [t.id, t.title])), [takes])

  function buildStoryItems(episode: Episode): PlayQueueItem[] {
    const segs = (segmentMap[episode.id] ?? [])
      .slice()
      .sort((a, b) => a.order_index - b.order_index)
    const takeIds: number[] = []
    for (const s of segs) {
      if (s.take_id == null) continue
      if (!takeIds.includes(s.take_id)) takeIds.push(s.take_id)
    }
    return takeIds.map(id => ({ id, title: takeTitles.get(id) ?? `Take #${id}` }))
  }

  function onPlayStory(episode: Episode) {
    const items = buildStoryItems(episode)
    if (items.length === 0) return
    setQueue(items)
    setQueueStoryId(episode.id)
  }

  function onPlayCanon(fact: CanonFact) {
    if (!fact.source_take_id) return
    setQueue([{ id: fact.source_take_id, title: takeTitles.get(fact.source_take_id) ?? `Take #${fact.source_take_id}` }])
    setQueueStoryId(null)
  }

  function handleEnded() {
    setQueue(null)
    setQueueStoryId(null)
  }

  function handleStop() {
    setQueue(null)
    setQueueStoryId(null)
  }

  const sortedEpisodes = useMemo(
    () => episodes.slice().sort((a, b) => a.order_index - b.order_index),
    [episodes],
  )

  return (
    <main className="playback-library stack">
      <div className="row between" style={{ marginTop: 4 }}>
        <h2 style={{ margin: 0 }}>Playback</h2>
        <button type="button" onClick={() => setReloadKey(k => k + 1)} aria-label="Refresh playback data">
          Refresh
        </button>
      </div>

      <section className="panel">
        <div className="row" style={{ alignItems: 'flex-end' }}>
          <div className="stack" style={{ flex: 1 }}>
            <label htmlFor="saga-select">Saga (canon)</label>
            <select id="saga-select" value={selectedSagaId ?? ''} onChange={e => setSelectedSagaId(Number(e.target.value) || null)} aria-label="Select saga">
              <option value="">Select saga…</option>
              {sagas.map(s => (
                <option key={s.id} value={s.id}>{s.title}</option>
              ))}
            </select>
          </div>
          {selectedSagaId != null && <span className="mono">{episodes.length} {episodes.length === 1 ? 'story' : 'stories'}</span>}
        </div>

        {selectedSagaId != null && canon.length > 0 && (
          <>
            <h3 style={{ margin: '16px 0 8px' }}>Canon facts in this saga</h3>
            <ul className="playback-canon-list" style={{ listStyle: 'none', margin: 0, padding: 0 }}>
              {canon.map(fact => (
                <li key={fact.id}>
                  <div className="row between wrap" style={{ gap: 8, width: '100%' }}>
                    <div style={{ minWidth: 0 }}>
                      <div>{fact.title}</div>
                      <div className="mono">{fact.fact}</div>
                      {fact.source_take_id != null && (
                        <div className="mono">source take: #{fact.source_take_id}</div>
                      )}
                    </div>
                    <div className="row" style={{ gap: 6, flex: '0 0 auto' }}>
                      <span className={`badge ${fact.status}`}>{fact.status}</span>
                      {fact.source_take_id != null && (
                        <button type="button" onClick={() => onPlayCanon(fact)} aria-label={`Play source take for ${fact.title}`} title="Play source take">Play</button>
                      )}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
        {selectedSagaId != null && canon.length === 0 && !loading && (
          <p className="empty">No canon facts in this saga yet.</p>
        )}
      </section>

      <AudioPlayer
        queue={queue}
        onEnded={handleEnded}
        onStop={handleStop}
      />

      {selectedSagaId == null ? (
        <p className="empty">Select a saga to play its stories.</p>
      ) : loading ? (
        <p className="mono">Loading stories…</p>
      ) : error ? (
        <p className="error" role="alert">{error}</p>
      ) : sortedEpisodes.length === 0 ? (
        <p className="empty">No stories in this saga yet.</p>
      ) : (
        <div className="story-cards">
          {sortedEpisodes.map(episode => {
            const segs = (segmentMap[episode.id] ?? [])
              .slice()
              .sort((a, b) => a.order_index - b.order_index)
            const takeBacked = new Set(segs.map(s => s.take_id).filter(id => id != null))
            const items = buildStoryItems(episode)
            const isPlaying = queueStoryId === episode.id && queue != null
            return (
              <article key={episode.id} className="story-card">
                <div className="row between wrap" style={{ alignItems: 'flex-start' }}>
                  <div style={{ minWidth: 0 }}>
                    <h3 style={{ margin: '0 0 2px' }}>
                      <span className="mono">{episode.order_index}: </span>{episode.title}
                    </h3>
                    <div className="mono">
                      status:{episode.status}
                      {episode.summary ? ` · ${episode.summary}` : ''}
                    </div>
                    <div className="mono">{segs.length} segment{segs.length === 1 ? '' : 's'} · {takeBacked.size} take{takeBacked.size === 1 ? '' : 's'}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onPlayStory(episode)}
                    disabled={items.length === 0}
                    aria-label={`Play story ${episode.title}`}
                    title={items.length === 0 ? 'This story has no take-backed segments' : `Play story ${episode.title}`}
                    className={isPlaying ? 'play-btn-active' : undefined}
                  >
                    {isPlaying ? 'Playing…' : 'Play story'}
                  </button>
                </div>
                {segs.length > 0 ? (
                  <ul className="story-segments" style={{ listStyle: 'none', margin: '10px 0 0', padding: 0 }}>
                    {segs.map(seg => (
                      <li key={seg.id} className="story-segment">
                        <div style={{ minWidth: 0 }}>
                          <div>{seg.text}</div>
                          <div className="mono">
                            {seg.take_id != null ? `take #${seg.take_id}` : 'manual'} · {seg.source}
                          </div>
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mono">No segments yet.</p>
                )}
              </article>
            )
          })}
        </div>
      )}
    </main>
  )
}

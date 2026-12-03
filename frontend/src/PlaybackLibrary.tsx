import { useEffect, useMemo, useState } from 'react'
import { AudioPlayer, type PlayQueueItem } from './AudioPlayer'
import {
  listCanon,
  listEpisodeRecordings,
  listEpisodes,
  listRecordings,
  listSagas,
  removeEpisodeRecording,
} from './lib/api'
import type { CanonFact, Episode, EpisodeRecordingLink, Recording, Saga } from './lib/api'

type LinkMap = Record<number, EpisodeRecordingLink[]>

export function PlaybackLibrary() {
  const [sagas, setSagas] = useState<Saga[]>([])
  const [selectedSagaId, setSelectedSagaId] = useState<number | null>(null)
  const [episodes, setEpisodes] = useState<Episode[]>([])
  const [links, setLinks] = useState<LinkMap>({})
  const [canon, setCanon] = useState<CanonFact[]>([])
  const [recordings, setRecordings] = useState<Recording[]>([])
  const [queue, setQueue] = useState<PlayQueueItem[] | null>(null)
  const [queueStoryId, setQueueStoryId] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [cardErrors, setCardErrors] = useState<Record<number, string | null>>({})
  const [reloadKey, setReloadKey] = useState(0)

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
    return () => { cancelled = true }
  }, [reloadKey])

  useEffect(() => {
    if (selectedSagaId == null) {
      setEpisodes([])
      setLinks({})
      setCanon([])
      setLoading(false)
      return
    }
    let cancelled = false
    setLoading(true)
    const sagaId = selectedSagaId

    async function load() {
      try {
        const [eps, canonFacts, recs] = await Promise.all([
          listEpisodes(sagaId),
          listCanon(sagaId),
          listRecordings(''),
        ])
        const linkResults = await Promise.all(eps.map(e => listEpisodeRecordings(e.id).catch(() => [])))
        if (cancelled) return
        setEpisodes(eps)
        setCanon(canonFacts)
        setRecordings(recs)
        setLinks(Object.fromEntries(eps.map((e, i) => [e.id, linkResults[i]])))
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
    return () => { cancelled = true }
  }, [selectedSagaId, reloadKey])

  const recordingTitles = useMemo(
    () => new Map(recordings.map(r => [r.id, r.title])),
    [recordings],
  )

  function buildStoryItems(episode: Episode): PlayQueueItem[] {
    const linked = (links[episode.id] ?? [])
      .slice()
      .sort((a, b) => a.order_index - b.order_index)
    const ids: number[] = []
    for (const link of linked) {
      if (!ids.includes(link.take_id)) ids.push(link.take_id)
    }
    return ids.map(id => ({ id, title: recordingTitles.get(id) ?? `Recording #${id}` }))
  }

  function onPlayStory(episode: Episode) {
    const items = buildStoryItems(episode)
    if (items.length === 0) return
    setQueue(items)
    setQueueStoryId(episode.id)
  }

  function onPlayRecording(recordingId: number) {
    const title = recordingTitles.get(recordingId) ?? `Recording #${recordingId}`
    setQueue([{ id: recordingId, title }])
    setQueueStoryId(null)
  }

  function onRemoveRecording(episode: Episode, takeId: number) {
    setCardErrors(prev => ({ ...prev, [episode.id]: null }))
    removeEpisodeRecording(episode.id, takeId)
      .then(() => {
        setLinks(prev => ({
          ...prev,
          [episode.id]: (prev[episode.id] ?? []).filter(l => l.take_id !== takeId),
        }))
      })
      .catch(err => setCardErrors(prev => ({ ...prev, [episode.id]: String(err?.message || err) })))
  }

  function handleEnded() {
    setQueue(null)
    setQueueStoryId(null)
  }

  function handleStop() {
    setQueue(null)
    setQueueStoryId(null)
  }

  function onPlayCanonFact(fact: CanonFact) {
    if (!fact.source_take_id) return
    setQueue([{ id: fact.source_take_id, title: recordingTitles.get(fact.source_take_id) ?? `Recording #${fact.source_take_id}` }])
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
              <option key="__placeholder__" value="">Select saga…</option>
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
                        <div className="mono">source recording: #{fact.source_take_id}</div>
                      )}
                    </div>
                    <div className="row" style={{ gap: 6, flex: '0 0 auto' }}>
                      <span className={`badge ${fact.status}`}>{fact.status}</span>
                      {fact.source_take_id != null && (
                        <button type="button" onClick={() => onPlayCanonFact(fact)} aria-label={`Play source recording for ${fact.title}`} title="Play source recording">Play</button>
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

      <AudioPlayer queue={queue} onEnded={handleEnded} onStop={handleStop} />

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
            const episodeLinks = (links[episode.id] ?? []).slice().sort((a, b) => a.order_index - b.order_index)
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
                      status: {episode.status}
                      {episode.summary ? ` · ${episode.summary}` : ''}
                    </div>
                    <div className="mono">{episodeLinks.length} recording{episodeLinks.length === 1 ? '' : 's'}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onPlayStory(episode)}
                    disabled={items.length === 0}
                    aria-label={`Play story ${episode.title}`}
                    title={items.length === 0 ? 'This story has no recordings' : `Play story ${episode.title}`}
                    className={isPlaying ? 'play-btn-active' : undefined}
                  >
                    {isPlaying ? 'Playing…' : 'Play story'}
                  </button>
                </div>

                {episodeLinks.length > 0 ? (
                  <ul className="story-recordings" style={{ listStyle: 'none', margin: '10px 0 0', padding: 0 }}>
                    {episodeLinks.map(link => {
                      const title = recordingTitles.get(link.take_id) ?? `Recording #${link.take_id}`
                      return (
                        <li key={link.id} className="story-recording">
                          <div style={{ minWidth: 0 }}>
                            <div>{title}</div>
                            <div className="mono">recording #{link.take_id}</div>
                          </div>
                          <div className="row" style={{ gap: 6 }}>
                            <button type="button" onClick={() => onPlayRecording(link.take_id)} aria-label={`Play recording ${title}`}>Play</button>
                            <button type="button" className="remove-btn" onClick={() => onRemoveRecording(episode, link.take_id)} aria-label={`Remove recording ${title} from ${episode.title}`} title="Remove from this story">Remove</button>
                          </div>
                        </li>
                      )
                    })}
                  </ul>
                ) : (
                  <p className="mono">No recordings linked yet.</p>
                )}

                {cardErrors[episode.id] && <p className="error" role="alert">{cardErrors[episode.id]}</p>}
              </article>
            )
          })}
        </div>
      )}
    </main>
  )
}

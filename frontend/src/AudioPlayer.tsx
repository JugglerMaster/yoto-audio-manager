import { useEffect, useRef, useState } from 'react'
import { fetchRecordingAudio } from './lib/api'
import { formatTimestamp } from './TranscriptReader'

export type PlayQueueItem = {
  id: number
  title: string
}

type AudioPlayerProps = {
  queue: PlayQueueItem[] | null
  onEnded?: () => void
  onStop?: () => void
}

export function AudioPlayer({ queue, onEnded, onStop }: AudioPlayerProps) {
  const audioRef = useRef<HTMLAudioElement>(null)
  const [index, setIndex] = useState(0)
  const [src, setSrc] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [playing, setPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration, setDuration] = useState(0)

  const currentItem = queue && queue.length ? queue[Math.min(index, queue.length - 1)] : null

  // A new queue (new story or canon source recording) restarts the queue from the first item.
  useEffect(() => {
    setIndex(0)
  }, [queue])

  useEffect(() => {
    if (!queue || queue.length === 0) {
      setSrc(null)
      setIndex(0)
      setCurrentTime(0)
      setDuration(0)
      setPlaying(false)
      setLoading(false)
      return () => {}
    }

    const item = queue[Math.min(index, queue.length - 1)]
    let cancelled = false
    let objectUrl: string | null = null

    setLoading(true)
    setError(null)
    setSrc(null)
    setCurrentTime(0)
    setDuration(0)
    setPlaying(false)

    fetchRecordingAudio(item.id)
      .then(blob => {
        if (cancelled) return
        objectUrl = URL.createObjectURL(blob)
        setSrc(objectUrl)
        setLoading(false)
      })
      .catch(err => {
        if (!cancelled) {
          setError(String(err?.message || err))
          setLoading(false)
        }
      })

    return () => {
      cancelled = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
      if (audioRef.current) {
        try {
          audioRef.current.pause()
        } catch {
          // jsdom / non-playing elements tolerate this
        }
      }
    }
  }, [queue, index])

  function toggle() {
    if (!src) return
    const a = audioRef.current
    if (!a) return
    if (playing) {
      a.pause()
      setPlaying(false)
    } else {
      const p = a.play()
      if (p && p.catch) p.catch(() => setPlaying(false))
      setPlaying(true)
    }
  }

  function skip(seconds: number) {
    const a = audioRef.current
    if (!a) return
    const d = a.duration
    const target = Number.isFinite(d) && d > 0 ? Math.min(a.currentTime + seconds, d) : a.currentTime + seconds
    a.currentTime = Math.max(0, target)
    setCurrentTime(a.currentTime)
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLDivElement>) {
    if (e.key === ' ') {
      e.preventDefault()
      toggle()
    } else if (e.key === 'ArrowRight') {
      e.preventDefault()
      skip(e.shiftKey ? 15 : 5)
    } else if (e.key === 'Escape') {
      if (onStop) onStop()
    }
  }

  function handleEnded() {
    setPlaying(false)
    if (!queue) return
    if (index + 1 < queue.length) {
      setIndex(i => i + 1)
    } else if (onEnded) {
      onEnded()
    }
  }

  function handleLoadedMetadata() {
    const a = audioRef.current
    if (!a) return
    setDuration(Number.isFinite(a.duration) && a.duration > 0 ? a.duration : 0)
    const p = a.play()
    if (p && p.catch) p.catch(() => setPlaying(false))
    setPlaying(true)
  }

  function onSeek(value: number) {
    const a = audioRef.current
    if (!a) return
    a.currentTime = Math.max(0, Math.min(value, Number.isFinite(a.duration) ? a.duration : value))
    setCurrentTime(a.currentTime)
  }

  const progressMax = Number.isFinite(duration) && duration > 0 ? duration : 1
  const progressValue = Math.min(currentTime, progressMax)

  return (
    <div
      className="audio-player"
      tabIndex={0}
      onKeyDown={handleKeyDown}
      aria-label="Audio player — left click to focus, then Space to play/pause, ArrowRight for +5s, Shift+ArrowRight for +15s"
    >
      {queue && currentItem ? (
        <>
          <div className="row between wrap player-main">
            <button type="button" className="play-btn" onClick={toggle} aria-pressed={playing} aria-label={playing ? 'Pause' : 'Play'}>
              {playing ? 'Pause' : 'Play'}
            </button>
            <div className="player-info">
              <div><strong>{currentItem.title}</strong></div>
              <div className="mono">Recording {index + 1} of {queue.length} · {formatTimestamp(currentTime)} / {formatTimestamp(duration)}</div>
            </div>
            <div className="row" role="group" aria-label="Fast forward">
              <button type="button" onClick={() => skip(5)}>+5s</button>
              <button type="button" onClick={() => skip(15)}>+15s</button>
              {queue.length > 1 ? (
                <button type="button" onClick={() => onStop?.()} title="Stop playback">Stop</button>
              ) : null}
            </div>
          </div>
          <input
            type="range"
            className="player-scrubber"
            aria-label="Seek"
            min={0}
            max={progressMax}
            step={1}
            value={progressValue}
            onChange={e => onSeek(parseFloat(e.target.value))}
          />
          <audio
            ref={audioRef}
            src={src ?? undefined}
            onLoadedMetadata={handleLoadedMetadata}
            onEnded={handleEnded}
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            onTimeUpdate={() => setCurrentTime(audioRef.current?.currentTime ?? 0)}
            onError={() => { setError('Unable to load audio'); setLoading(false) }}
            style={{ display: 'none' }}
          />
          {loading && <p className="mono" aria-live="polite">Loading…</p>}
          {error && <p className="error" role="alert">{error}</p>}
        </>
      ) : (
        <div className="stack">
          <p className="mono">Choose a story and press “Play story” to start playback.</p>
          <audio style={{ display: 'none' }} />
        </div>
      )}
    </div>
  )
}

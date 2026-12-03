import { useEffect, useMemo, useState } from 'react'
import {
  createSchedule,
  deleteSchedule,
  listScheduleCatalog,
  listScheduleDevices,
  listScheduleRuns,
  listSchedules,
  runScheduleNow,
  updateSchedule,
  type Schedule,
  type ScheduleAction,
  type ScheduleCatalogEntry,
  type ScheduleDevice,
  type ScheduleRun,
} from './lib/api'

function supportedTimezones(): string[] {
  try {
    return (Intl as any).supportedValuesOf?.('timeZone') ?? ['UTC']
  } catch {
    return ['UTC']
  }
}

const DEFAULT_TZ = 'system'

function formatTzLabel(tz: string): string {
  if (tz === '') return 'System / NAS timezone'
  if (tz === DEFAULT_TZ) return 'System / NAS timezone'
  return tz
}

function FieldInput({
  field,
  value,
  onChange,
}: {
  field: { key: string; label: string; type: string; min?: number; max?: number; options?: string[]; default?: any; required?: boolean }
  value: any
  onChange: (v: any) => void
}) {
  if (field.type === 'boolean') {
    return (
      <label className="check">
        <input type="checkbox" checked={Boolean(value)} onChange={e => onChange(e.target.checked)} />
        {field.label}
      </label>
    )
  }
  if (field.type === 'choice') {
    return (
      <select value={value ?? (field.default ?? '')} onChange={e => onChange(e.target.value)}>
        {(field.options ?? []).map(opt => (
          <option key={opt} value={opt}>{opt}</option>
        ))}
      </select>
    )
  }
  if (field.type === 'color') {
    return <input type="color" value={value ?? '#000000'} onChange={e => onChange(e.target.value)} />
  }
  if (field.type === 'number') {
    return (
      <input
        type="number"
        min={field.min}
        max={field.max}
        step="1"
        value={value ?? field.default ?? ''}
        onChange={e => onChange(e.target.value === '' ? '' : Number(e.target.value))}
      />
    )
  }
  if (field.type === 'time') {
    return (
      <input type="time" value={value ?? '07:30'} onChange={e => onChange(e.target.value)} />
    )
  }
  return <input type="text" value={value ?? ''} onChange={e => onChange(e.target.value)} placeholder={field.label} />
}

function defaultParams(entry: ScheduleCatalogEntry): Record<string, any> {
  const out: Record<string, any> = {}
  for (const f of entry.fields) out[f.key] = f.default ?? (f.type === 'boolean' ? false : '')
  return out
}

export function Schedules() {
  const [schedules, setSchedules] = useState<Schedule[]>([])
  const [catalog, setCatalog] = useState<ScheduleCatalogEntry[]>([])
  const [devices, setDevices] = useState<ScheduleDevice[]>([])
  const [runs, setRuns] = useState<Record<number, ScheduleRun[]>>({})
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const tzList = useMemo(() => supportedTimezones(), [])

  const [name, setName] = useState('')
  const [time, setTime] = useState('23:00')
  const [timezone, setTimezone] = useState('')
  const [devicesSelected, setDevicesSelected] = useState<string[]>([])
  const [enabled, setEnabled] = useState(true)
  const [actions, setActions] = useState<ScheduleAction[]>([])
  const [expandedRuns, setExpandedRuns] = useState<number | null>(null)

  async function refresh() {
    const [s, c, d] = await Promise.all([
      listSchedules().catch(() => []),
      listScheduleCatalog().catch(() => []),
      listScheduleDevices().catch(() => []),
    ])
    setSchedules(s)
    setCatalog(c)
    setDevices(d)
  }

  useEffect(() => {
    refresh()
  }, [])

  async function refreshRuns() {
    const next: Record<number, ScheduleRun[]> = {}
    for (const s of schedules) {
      next[s.id] = await listScheduleRuns(s.id).catch(() => [])
    }
    setRuns(next)
  }

  useEffect(() => {
    if (expandedRuns !== null) refreshRuns()
  }, [expandedRuns, schedules])

  async function submit(newActions: ScheduleAction[], opts: { name?: string; time?: string; tz?: string; devices?: string[]; enable?: boolean }) {
    setBusy(true)
    try {
      await createSchedule({
        name: opts.name ?? name,
        time: opts.time ?? time,
        timezone: opts.tz ?? timezone,
        enabled: opts.enable ?? enabled,
        devices: opts.devices ?? devicesSelected,
        actions: newActions,
      })
      setStatus('Schedule created')
      setName('')
      setActions([])
      setDevicesSelected([])
      await refresh()
    } catch (e) {
      setStatus(String(e))
    } finally {
      setBusy(false)
    }
  }

  async function patchSchedule(id: number, patch: Partial<Schedule>) {
    try {
      await updateSchedule(id, patch)
      await refresh()
    } catch (e) {
      setStatus(String(e))
    }
  }

  async function deleteScheduleNow(id: number) {
    setBusy(true)
    try {
      await deleteSchedule(id)
      await refresh()
    } catch (e) {
      setStatus(String(e))
    } finally {
      setBusy(false)
    }
  }

  async function runNow(id: number) {
    setBusy(true)
    try {
      const res = await runScheduleNow(id)
      setStatus(`Run now: ${res.status}`)
      await refresh()
    } catch (e) {
      setStatus(String(e))
    } finally {
      setBusy(false)
    }
  }

  function addAction(type: string) {
    const entry = catalog.find(c => c.key === type)
    if (!entry) return
    setActions(prev => [...prev, { type: entry.key, params: defaultParams(entry) }])
  }

  function updateAction(idx: number, key: string, value: any) {
    setActions(prev => prev.map((a, i) => (i === idx ? { type: a.type, params: { ...a.params, [key]: value } } : a)))
  }

  function removeAction(idx: number) {
    setActions(prev => prev.filter((_, i) => i !== idx))
  }

  function toggleDevice(deviceId: string) {
    setDevicesSelected(prev => (prev.includes(deviceId) ? prev.filter(d => d !== deviceId) : [...prev, deviceId]))
  }

  return (
    <div>
      <div className="row between">
        <h2>Scheduled player control</h2>
        <span className="mono">runs unattended at the scheduled time</span>
      </div>
      <p className="mono">
        The scheduler ticks every 30 s inside the FastAPI app. Missed runs are skipped silently (a run is audited, not re-run).
        <strong> card/start is intentionally not implemented</strong> — stop and friends are the core use case.
      </p>

      <section className="panel">
        <div className="row between"><h3>New schedule</h3></div>
        <div className="grid-2">
          <div className="stack">
            <label>Name</label>
            <input value={name} onChange={e => setName(e.target.value)} placeholder="e.g. 11pm night plan" />
            <label>Time (local)</label>
            <input type="time" value={time} onChange={e => setTime(e.target.value)} />
            <label>Timezone</label>
            <select value={timezone} onChange={e => setTimezone(e.target.value)}>
              <option value="">System / NAS timezone</option>
              {tzList.map(tz => <option key={tz} value={tz}>{tz}</option>)}
            </select>
            <label className="check">
              <input type="checkbox" checked={enabled} onChange={e => setEnabled(e.target.checked)} />
              Enabled
            </label>
          </div>
          <div className="stack">
            <label>Devices</label>
            {devices.length === 0 ? <p className="mono">No devices found — authenticate with Yoto first.</p> : (
              <div className="stack">
                {devices.map(d => (
                  <label key={d.device_id} className="check">
                    <input type="checkbox" checked={devicesSelected.includes(d.device_id)} onChange={() => toggleDevice(d.device_id)} />
                    {d.name || d.device_id}
                    {d.online != null ? <span className="mono"> ({d.online ? 'online' : 'off'})</span> : null}
                  </label>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="stack">
          <div className="row between"><h3>Actions</h3></div>
          {actions.length === 0 && <p className="mono">No actions — add one below.</p>}
          {actions.map((a, i) => {
            const entry = catalog.find(c => c.key === a.type)
            return (
              <div key={i} className="stack">
                <div className="row between">
                  <strong>{entry?.label ?? a.type}</strong>
                  <button type="button" onClick={() => removeAction(i)} className="danger">Remove</button>
                </div>
                {entry?.fields.map(field => (
                  <label key={field.key}>
                    {field.label}
                    <FieldInput field={field} value={a.params[field.key]} onChange={v => updateAction(i, field.key, v)} />
                  </label>
                ))}
              </div>
            )
          })}
          <div className="row">
            <select defaultValue="" onChange={e => { addAction(e.target.value); e.target.value = '' }}>
              <option value="">Add action…</option>
              {catalog.map(c => <option key={c.key} value={c.key}>{c.label}</option>)}
            </select>
          </div>
        </div>

        <button
          disabled={busy || !name.trim() || !time || actions.length === 0 || devicesSelected.length === 0}
          onClick={() => submit(actions, {})}
        >
          Create schedule
        </button>
      </section>

      {status && <p className="status" role="status">{status}</p>}

      <section className="panel">
        <div className="row between"><h2>Schedules</h2><span className="mono">{schedules.length} configured</span></div>
        {schedules.length === 0 && (
          <div className="empty">
            <p>No schedules yet — start one above (e.g. 11pm stop + night volume).</p>
          </div>
        )}
        <table>
          <thead>
            <tr>
              <th>Name</th><th>Time</th><th>Timezone</th><th>Devices</th><th>Enabled</th><th>Last run</th><th />
            </tr>
          </thead>
          <tbody>
            {schedules.map(s => (
              <tr key={s.id}>
                <td>{s.name}</td>
                <td className="mono">{s.time}</td>
                <td className="mono">{formatTzLabel(s.timezone)}</td>
                <td className="mono">{s.devices.length ? `${s.devices.length} device(s)` : '—'}</td>
                <td>
                  <input type="checkbox" checked={s.enabled} aria-label={`Enable ${s.name}`} onChange={e => patchSchedule(s.id, { enabled: e.target.checked })} />
                </td>
                <td className="mono">{s.last_run_date || '—'}</td>
                <td className="row">
                  <button type="button" onClick={() => runNow(s.id)} className="secondary">Run now</button>
                  <button type="button" onClick={() => setExpandedRuns(expandedRuns === s.id ? null : s.id)} className="secondary">
                    {expandedRuns === s.id ? 'Hide runs' : 'Runs'}
                  </button>
                  <button type="button" onClick={() => deleteScheduleNow(s.id)} className="danger">Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {expandedRuns !== null && (
          <div className="stack">
            <h3>Recent runs</h3>
            {(runs[expandedRuns] ?? []).length === 0 ? (
              <p className="mono">No runs recorded yet.</p>
            ) : (
              (runs[expandedRuns] ?? []).map(r => (
                <div key={r.id} className="stack">
                  <div className="row between">
                    <strong className="mono">#{r.id} · {r.status}</strong>
                    <span className="mono">{r.ran_at}</span>
                  </div>
                  <ul className="mono">
                    {Object.entries(r.details).map(([deviceId, d]) => (
                      <li key={deviceId}>
                        {deviceId}: {d.status}{d.error ? ` — ${d.error}` : ''}
                      </li>
                    ))}
                  </ul>
                </div>
              ))
            )}
          </div>
        )}
      </section>
    </div>
  )
}

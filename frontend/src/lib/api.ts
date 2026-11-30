export type Take = {
  id: number
  title: string
  original_filename: string
  source_path: string
  sha256: string
  size_bytes: number
  duration_seconds?: number | null
  recorded_at?: string | null
  imported_at: string
  transcript_status: string
  transcript_text?: string | null
  transcript_language?: string | null
  transcript_model?: string | null
  transcript_error?: string | null
}

export type Job = {
  id: number
  type: string
  status: string
  take_id?: number | null
  payload?: any
  result?: any
  error?: string | null
  worker_id?: string | null
  attempts: number
  max_attempts: number
  created_at?: string | null
  updated_at?: string | null
}

export type Transcript = {
  take_id: number
  status: string
  text?: string | null
  language?: string | null
  model?: string | null
  error?: string | null
  segments: { idx: number; start?: number | null; end?: number | null; text: string }[]
}

export async function listTakes(q = ''): Promise<Take[]> {
  const params = new URLSearchParams()
  if (q) params.set('q', q)
  const res = await fetch(`/api/takes?${params.toString()}`)
  if (!res.ok) throw new Error(`Failed to load takes: ${res.status}`)
  return res.json()
}

export async function importPath(path: string): Promise<any> {
  const params = new URLSearchParams({ path, recursive: 'true', copy: 'true' })
  const res = await fetch(`/api/takes/import-path?${params.toString()}`, { method: 'POST' })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function uploadFile(file: File): Promise<any> {
  const fd = new FormData()
  fd.append('file', file)
  const res = await fetch('/api/takes/upload', { method: 'POST', body: fd })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function listJobs(): Promise<Job[]> {
  const res = await fetch('/api/jobs?limit=50')
  if (!res.ok) throw new Error(`Failed to load jobs: ${res.status}`)
  return res.json()
}

export async function requeueJob(jobId: number): Promise<Job> {
  const res = await fetch(`/api/jobs/${jobId}/requeue`, { method: 'POST' })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function cancelJob(jobId: number): Promise<Job> {
  const res = await fetch(`/api/jobs/${jobId}/cancel`, { method: 'POST' })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function enqueueTranscription(takeIds: number[]): Promise<any> {
  const res = await fetch('/api/jobs/transcribe', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ take_ids: takeIds, profile: 'draft-int8-cpu' }),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function getTranscript(takeId: number): Promise<Transcript> {
  const res = await fetch(`/api/takes/${takeId}/transcript`)
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

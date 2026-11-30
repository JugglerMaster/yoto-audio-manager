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

export type Worker = {
  id: string
  status: string
  capabilities: any
  last_seen_at?: string | null
  last_job_id?: number | null
}

export type Suggestion = {
  id: number
  kind: string
  status: string
  take_id?: number | null
  title: string
  body: string
  source: string
  created_at: string
}

const TOKEN_KEY = 'yoto_ui_token'

export function getUiToken(): string {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function setUiToken(token: string) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

async function req(url: string, init?: RequestInit) {
  const headers = new Headers(init?.headers || {})
  const token = getUiToken()
  if (token) headers.set('X-UI-Token', token)
  const res = await fetch(url, { ...init, headers })
  if (res.status === 401) {
    throw new Error('AUTH_REQUIRED')
  }
  if (!res.ok) throw new Error(await res.text())
  return res
}

export async function listTakes(q = ''): Promise<Take[]> {
  const params = new URLSearchParams()
  if (q) params.set('q', q)
  return (await req(`/api/takes?${params.toString()}`)).json()
}

export async function importPath(path: string): Promise<any> {
  const params = new URLSearchParams({ path, recursive: 'true', copy: 'true' })
  return (await req(`/api/takes/import-path?${params.toString()}`, { method: 'POST' })).json()
}

export async function uploadFiles(files: File[]): Promise<any> {
  const fd = new FormData()
  for (const file of files) fd.append('files', file)
  return (await req('/api/takes/upload', { method: 'POST', body: fd })).json()
}

export async function uploadFile(file: File): Promise<any> {
  return uploadFiles([file])
}

export async function listJobs(): Promise<Job[]> {
  return (await req('/api/jobs?limit=50')).json()
}

export async function listWorkers(): Promise<Worker[]> {
  return (await req('/api/workers')).json()
}

export async function enqueueTranscription(takeIds: number[]): Promise<any> {
  return (await req('/api/jobs/transcribe', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ take_ids: takeIds, profile: 'draft-int8-cpu' }),
  })).json()
}

export async function getTranscript(takeId: number): Promise<Transcript> {
  return (await req(`/api/takes/${takeId}/transcript`)).json()
}

export async function requeueJob(jobId: number): Promise<Job> {
  return (await req(`/api/jobs/${jobId}/requeue`, { method: 'POST' })).json()
}

export async function cancelJob(jobId: number): Promise<Job> {
  return (await req(`/api/jobs/${jobId}/cancel`, { method: 'POST' })).json()
}

export async function listSuggestions(): Promise<Suggestion[]> {
  return (await req('/api/suggestions?limit=50')).json()
}

export async function setSuggestionStatus(id: number, status: string): Promise<Suggestion> {
  const params = new URLSearchParams({ status })
  return (await req(`/api/suggestions/${id}/status?${params.toString()}`, { method: 'POST' })).json()
}

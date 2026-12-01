export type Take = {
  id: number
  title: string
  original_filename: string
  source_path: string
  sha256: string
  duplicate_of?: number | null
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
  lease_expires_at?: string | null
  heartbeat_at?: string | null
  attempts: number
  max_attempts: number
  progress?: number
  logs?: { at: string; level: string; message: string; progress?: number }[]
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

export type Saga = { id: number; title: string; description: string; status: string }
export type Episode = { id: number; saga_id: number; title: string; order_index: number; status: string; summary: string }
export type StorySegment = { id: number; episode_id: number; take_id?: number | null; transcript_segment_idx?: number | null; order_index: number; text: string; source: string; notes: string }
export type CanonFact = {
  id: number
  saga_id: number
  title: string
  fact: string
  status: string
  source: string
  suggestion_id?: number | null
  source_take_id?: number | null
  source_segment_id?: number | null
  rationale?: string
  history?: { id: number; action: string; old_status?: string | null; new_status?: string | null; actor: string; note: string; created_at: string }[]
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
  const params = new URLSearchParams({ limit: '500' })
  if (q) params.set('q', q)
  return (await req(`/api/takes?${params.toString()}`)).json()
}

export async function importPath(path: string): Promise<any> {
  const params = new URLSearchParams({ path, recursive: 'true', copy: 'true' })
  return (await req(`/api/takes/import-path?${params.toString()}`, { method: 'POST' })).json()
}

export async function deleteTake(takeId: number): Promise<{ deleted: number }> {
  return (await req(`/api/takes/${takeId}`, { method: 'DELETE' })).json()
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
  return (await req('/api/jobs?limit=500')).json()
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

export async function fetchTakeAudio(takeId: number): Promise<Blob> {
  const headers = new Headers()
  const token = getUiToken()
  if (token) headers.set('X-UI-Token', token)
  const res = await fetch(`/api/takes/${takeId}/audio`, { headers })
  if (res.status === 401) throw new Error('AUTH_REQUIRED')
  if (!res.ok) throw new Error(await res.text())
  return res.blob()
}

export async function requeueJob(jobId: number): Promise<Job> {
  return (await req(`/api/jobs/${jobId}/requeue`, { method: 'POST' })).json()
}

export async function cancelJob(jobId: number): Promise<Job> {
  return (await req(`/api/jobs/${jobId}/cancel`, { method: 'POST' })).json()
}

export async function listSuggestions(): Promise<Suggestion[]> {
  return (await req('/api/suggestions?limit=500')).json()
}

export async function setSuggestionStatus(id: number, status: string): Promise<Suggestion> {
  const params = new URLSearchParams({ status })
  return (await req(`/api/suggestions/${id}/status?${params.toString()}`, { method: 'POST' })).json()
}


export async function listSagas(): Promise<Saga[]> { return (await req('/api/story/sagas')).json() }
export async function createSaga(title: string, description = ''): Promise<Saga> {
  return (await req('/api/story/sagas', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title, description }) })).json()
}
export async function listEpisodes(sagaId: number): Promise<Episode[]> { return (await req(`/api/story/sagas/${sagaId}/episodes`)).json() }
export async function createEpisode(sagaId: number, title: string, order_index = 0): Promise<Episode> {
  return (await req(`/api/story/sagas/${sagaId}/episodes`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title, order_index }) })).json()
}
export async function moveEpisode(episodeId: number, sagaId: number, orderIndex?: number): Promise<Episode> {
  const body = orderIndex === undefined ? { saga_id: sagaId } : { saga_id: sagaId, order_index: orderIndex }
  return (await req(`/api/story/episodes/${episodeId}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })).json()
}

export type EnvFileStatus = {
  path: string
  absolute_path: string
  exists: boolean
  yoto_client_id_set: boolean
  yoto_client_secret_set: boolean
}

export type EnvFileWriteResult = {
  path: string
  absolute_path: string
  exists: boolean
  action: 'created' | 'updated'
  yoto_client_id_set: boolean
  yoto_client_secret_set: boolean
  restart_required: boolean
  message: string
}

export async function getEnvFileStatus(): Promise<EnvFileStatus> {
  return (await req('/api/setup/env-file')).json()
}
export async function writeEnvFile(clientId: string, clientSecret: string): Promise<EnvFileWriteResult> {
  return (await req('/api/setup/env-file', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ client_id: clientId, client_secret: clientSecret }) })).json()
}
export type EpisodeUpdate = {
  title?: string
  summary?: string
  status?: string
  order_index?: number
  saga_id?: number
}
export async function updateEpisode(episodeId: number, fields: EpisodeUpdate): Promise<Episode> {
  return (await req(`/api/story/episodes/${episodeId}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(fields) })).json()
}
export async function deleteEpisode(episodeId: number): Promise<{ episode_id: number; segments_deleted: number }> {
  return (await req(`/api/story/episodes/${episodeId}`, { method: 'DELETE' })).json()
}
export async function listSegments(episodeId: number): Promise<StorySegment[]> { return (await req(`/api/story/episodes/${episodeId}/segments`)).json() }
export async function addSegment(episodeId: number, payload: Partial<StorySegment> & { text: string }): Promise<StorySegment> {
  return (await req(`/api/story/episodes/${episodeId}/segments`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })).json()
}
export async function listCanon(sagaId: number): Promise<CanonFact[]> { return (await req(`/api/story/sagas/${sagaId}/canon`)).json() }
export async function proposeCanon(sagaId: number, title: string, fact: string): Promise<CanonFact> {
  return (await req(`/api/story/sagas/${sagaId}/canon`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title, fact, source: 'ui' }) })).json()
}
export async function setCanonStatus(factId: number, status: string): Promise<CanonFact> {
  const params = new URLSearchParams({ status })
  return (await req(`/api/story/canon/${factId}/status?${params.toString()}`, { method: 'POST' })).json()
}

export type YotoAuthStatus = {
  client_id_configured: boolean
  authenticated: boolean
  access_token_expires_at?: string | null
  access_token_expired: boolean
  scope?: string | null
  device_auth_pending: boolean
  device_user_code?: string | null
  device_verification_uri?: string | null
}

export type YotoPublication = {
  id: number
  title: string
  description: string
  status: string
  card_id?: string | null
  error?: string | null
  plan: any
  content?: any | null
  result?: any | null
  created_at: string
  updated_at: string
  published_at?: string | null
}

export async function getYotoAuthStatus(): Promise<YotoAuthStatus> { return (await req('/api/yoto/auth/status')).json() }
export async function startYotoDeviceAuth(): Promise<any> {
  return (await req('/api/yoto/auth/device/start', { method: 'POST' })).json()
}
export async function completeYotoDeviceAuth(): Promise<YotoAuthStatus> {
  return (await req('/api/yoto/auth/device/complete', { method: 'POST' })).json()
}
export async function setYotoRefreshToken(refreshToken: string): Promise<YotoAuthStatus> {
  return (await req('/api/yoto/auth/refresh-token', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: refreshToken }),
  })).json()
}
export async function listYotoPublications(): Promise<YotoPublication[]> { return (await req('/api/yoto/publications')).json() }
export async function stageYotoPublication(title: string, takeIds: number[], description = ''): Promise<YotoPublication> {
  return (await req('/api/yoto/publications/plan', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, take_ids: takeIds, description }),
  })).json()
}
export async function approveYotoPublication(id: number): Promise<YotoPublication> {
  return (await req(`/api/yoto/publications/${id}/approve`, { method: 'POST' })).json()
}
export async function publishYotoPublication(id: number): Promise<YotoPublication> {
  return (await req(`/api/yoto/publications/${id}/publish`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ confirm: true }),
  })).json()
}

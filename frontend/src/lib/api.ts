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

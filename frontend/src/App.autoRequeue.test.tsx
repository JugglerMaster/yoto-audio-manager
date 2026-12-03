import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { App } from './App'
import type { Job } from './lib/api'

function activeJob(id: number, updatedAt: string): Job {
  return {
    id,
    type: 'transcribe',
    status: 'running',
    take_id: id,
    worker_id: 'ollm',
    attempts: 1,
    max_attempts: 3,
    progress: 50,
    logs: [],
    created_at: '2026-01-01T00:00:00Z',
    updated_at: updatedAt,
    lease_expires_at: '2099-01-01T00:00:00Z',
  }
}

describe('automatic stuck-job recovery', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('yoto_ui_token', 'test-token')
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })

  it('requeues an orphaned running job once', async () => {
    let jobs: Job[] = [
      activeJob(8, '2026-01-01T00:01:00Z'),
      activeJob(9, '2026-01-01T00:02:00Z'),
    ]
    const requeueCalls: number[] = []

    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      if (url === '/api/jobs/8/requeue' && init?.method === 'POST') {
        requeueCalls.push(8)
        jobs = [{ ...jobs[0], status: 'pending', progress: 0 }, jobs[1]]
      }
      let payload: unknown = []
      if (url.startsWith('/api/jobs')) payload = jobs
      if (url.startsWith('/api/takes')) payload = []
      if (url.startsWith('/api/workers')) payload = []
      if (url.startsWith('/api/yoto/auth/status')) {
        payload = { client_id_configured: false, redirect_uri_configured: false, authenticated: false, access_token_expired: false, pkce_login_pending: false }
      }
      return new Response(JSON.stringify(payload), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }))

    render(<App />)
    await waitFor(() => expect(screen.getByText('Auto-requeued stuck job(s): 8')).toBeTruthy())
    expect(requeueCalls).toEqual([8])
  })
})

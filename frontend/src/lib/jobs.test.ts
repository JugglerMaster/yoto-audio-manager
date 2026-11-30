import { describe, expect, it } from 'vitest'
import type { Job } from './api'
import { stuckJobIds } from './jobs'

function job(id: number, overrides: Partial<Job> = {}): Job {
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
    updated_at: '2026-01-01T00:01:00Z',
    ...overrides,
  }
}

describe('stuckJobIds', () => {
  it('finds an older active job orphaned by a newer job on the same worker', () => {
    const orphan = job(8, { updated_at: '2026-01-01T00:01:00Z' })
    const current = job(9, { updated_at: '2026-01-01T00:02:00Z' })
    const done = job(10, { status: 'succeeded', updated_at: '2026-01-01T00:03:00Z' })

    expect(stuckJobIds([done, current, orphan])).toEqual([8])
  })

  it('finds an active job whose lease has expired', () => {
    const expired = job(12, {
      lease_expires_at: '2026-01-01T00:02:00Z',
      updated_at: '2026-01-01T00:01:00Z',
    })

    expect(stuckJobIds([expired], Date.parse('2026-01-01T00:03:00Z'))).toEqual([12])
  })

  it('leaves a fresh single active job alone', () => {
    const active = job(14, {
      lease_expires_at: '2026-01-01T00:06:00Z',
      updated_at: '2026-01-01T00:05:00Z',
    })

    expect(stuckJobIds([active], Date.parse('2026-01-01T00:05:30Z'))).toEqual([])
  })
})

import type { Job } from './api'

const ACTIVE_STATUSES = new Set(['leased', 'running'])

function timestamp(value?: string | null): number {
  if (!value) return 0
  const parsed = Date.parse(value)
  return Number.isFinite(parsed) ? parsed : 0
}

export function stuckJobIds(jobs: Job[], now: number = Date.now()): number[] {
  const active = jobs.filter(job => ACTIVE_STATUSES.has(job.status) && job.worker_id)
  const newestByWorker = new Map<string, Job>()

  for (const job of active) {
    const workerId = job.worker_id as string
    const newest = newestByWorker.get(workerId)
    if (!newest || timestamp(job.updated_at) > timestamp(newest.updated_at)) {
      newestByWorker.set(workerId, job)
    }
  }

  return active
    .filter(job => {
      const workerId = job.worker_id as string
      const orphaned = newestByWorker.get(workerId)?.id !== job.id
      const leaseExpired = !!job.lease_expires_at && timestamp(job.lease_expires_at) <= now
      return orphaned || leaseExpired
    })
    .map(job => job.id)
}

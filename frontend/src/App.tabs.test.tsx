import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from './App'

function authedFetch(url: string) {
  const payload: unknown = url.startsWith('/api/yoto/auth/status')
    ? { client_id_configured: false, authenticated: false, access_token_expired: false, device_auth_pending: false }
    : []
  return Promise.resolve(new Response(JSON.stringify(payload), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  }))
}

describe('tabs', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('yoto_ui_token', 'test-token')
    vi.stubGlobal('fetch', vi.fn(authedFetch))
  })

  afterEach(() => cleanup())

  it('opens on Home with audio, workers and jobs', async () => {
    render(<App />)
    await screen.findByText('Library')
    expect(screen.getByText('Workers')).toBeTruthy()
    expect(screen.getByText('Recent jobs')).toBeTruthy()
    expect(screen.queryByText('Story / Canon (staged)')).toBeNull()
    expect(screen.queryByText(/Yoto MYO publishing/)).toBeNull()
    expect((screen.getByRole('tab', { name: 'Home' }) as HTMLElement).getAttribute('aria-selected')).toBe('true')
  })

  it('switches to Story / Canon', async () => {
    render(<App />)
    await screen.findByText('Library')
    fireEvent.click(screen.getByRole('tab', { name: 'Story / Canon' }))
    await waitFor(() => {
      expect(screen.getByText('Story / Canon (staged)')).toBeTruthy()
      expect(screen.queryByText('Recent jobs')).toBeNull()
    })
  })

  it('switches to Yoto', async () => {
    render(<App />)
    await screen.findByText('Library')
    fireEvent.click(screen.getByRole('tab', { name: 'Yoto' }))
    await waitFor(() => {
      expect(screen.getByText(/Yoto MYO publishing/)).toBeTruthy()
      expect(screen.queryByText('Recent jobs')).toBeNull()
    })
  })
})

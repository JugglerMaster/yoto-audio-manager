import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from './App'

const password = 'correct-password'

function mockFetch() {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const headers = new Headers(init?.headers || {})
    const authed = headers.get('X-UI-Token') === password
    if (!authed) return new Response('UI authentication required', { status: 401 })
    const payload = (() => {
      if (url.startsWith('/api/takes')) return []
      if (url.startsWith('/api/jobs')) return []
      if (url.startsWith('/api/workers')) return []
      if (url.startsWith('/api/suggestions')) return []
      if (url.startsWith('/api/story/sagas')) return []
      if (url.startsWith('/api/yoto/auth/status')) return {
        client_id_configured: false, authenticated: false, access_token_expired: false, device_auth_pending: false,
      }
      if (url.startsWith('/api/yoto/publications')) return []
      return {}
    })()
    return new Response(JSON.stringify(payload), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })
  }))
}

async function submit(value: string) {
  const input = await screen.findByPlaceholderText('UI password / token')
  fireEvent.change(input, { target: { value } })
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
}

describe('sign in', () => {
  beforeEach(() => {
    localStorage.clear()
    mockFetch()
  })

  afterEach(() => cleanup())

  it('shows a visible error when the password is wrong', async () => {
    render(<App />)
    await screen.findByText('UI password required.')
    await submit('wrong-password')
    await waitFor(() => {
      expect(screen.getByText(/invalid ui password or token/i)).toBeTruthy()
    })
    expect(localStorage.getItem('yoto_ui_token')).toBeNull()
  })

  it('disables sign in until a password is entered', async () => {
    render(<App />)
    await screen.findByText('UI password required.')
    expect((screen.getByRole('button', { name: 'Sign in' }) as HTMLButtonElement).disabled).toBe(true)
  })

  it('signs in with the correct password', async () => {
    render(<App />)
    await screen.findByText('UI password required.')
    await submit(password)
    await waitFor(() => {
      expect(screen.queryByText('UI password required.')).toBeNull()
      expect(screen.getByText('Yoto Audio Manager')).toBeTruthy()
    })
  })
})

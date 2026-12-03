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
        client_id_configured: false, redirect_uri_configured: false, authenticated: false, access_token_expired: false, pkce_login_pending: false,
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

  it('captures the PKCE success redirect and clears the query', async () => {
    window.history.pushState(null, '', '/?yoto_login=success')
    render(<App />)
    await waitFor(() => {
      expect(screen.queryByText('Yoto sign-in complete')).toBeTruthy()
    })
    expect(window.location.search).toBe('')
    window.history.pushState(null, '', '/')
  })

  it('captures the PKCE error redirect and shows the reason', async () => {
    window.history.pushState(null, '', '/?yoto_login=error&reason=state%20mismatch')
    render(<App />)
    await waitFor(() => {
      expect(screen.queryByText(/state mismatch/)).toBeTruthy()
    })
    window.history.pushState(null, '', '/')
  })

  it('redirects the browser to the PKCE authorization URL', async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      const headers = new Headers(init?.headers || {})
      const authed = headers.get('X-UI-Token') === password
      if (!authed) return new Response('UI authentication required', { status: 401 })
      if (url.startsWith('/api/yoto/auth/pkce/start')) {
        return new Response(JSON.stringify({ authorization_url: 'https://yoto.test/authorize?response_type=code', redirect_uri: 'https://callback.test/auth/callback', expires_at: '2026-01-01T00:00:00Z' }), { status: 200, headers: { 'Content-Type': 'application/json' } })
      }
      if (url.startsWith('/api/yoto/auth/status')) return new Response(JSON.stringify({ client_id_configured: true, redirect_uri_configured: true, authenticated: false, access_token_expired: false, pkce_login_pending: false }), { status: 200, headers: { 'Content-Type': 'application/json' } })
      return new Response(JSON.stringify([]), { status: 200, headers: { 'Content-Type': 'application/json' } })
    })
    vi.stubGlobal('fetch', fetchMock)

    render(<App />)
    const input = await screen.findByPlaceholderText('UI password / token')
    fireEvent.change(input, { target: { value: password } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    await waitFor(() => { expect(screen.queryByText('UI password required.')).toBeNull() })

    fireEvent.click(screen.getByRole('tab', { name: 'Yoto' }))
    fireEvent.click(screen.getByRole('button', { name: 'Start Yoto login' }))
    await waitFor(() => {
      expect(fetchMock.mock.calls.some(c => String(c[0]).startsWith('/api/yoto/auth/pkce/start'))).toBe(true)
    })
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

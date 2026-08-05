/** GoogleDriveConnect — OAuth connect/disconnect button for Google Drive.
 *
 * Flow: request auth URL from backend → open popup → listen for postMessage
 * callback with the authorization code → exchange code via backend → update
 * status. Handles popup-blocked, auth-failed, and network errors.
 *
 * On mount it first calls /auth/google/config. If Google Drive is not
 * configured server-side (missing env vars), it shows a setup message with a
 * link to the setup guide instead of the Connect button.
 */

import { useEffect, useState, useCallback, useRef } from 'react'
import { api, getClientId } from '../api/client'
import { Loader2 } from 'lucide-react'

export interface GoogleDriveConnectProps {
  userId?: string
  onConnected?: (email: string) => void
  onDisconnected?: () => void
}

export function GoogleDriveConnect({
  userId = getClientId(),
  onConnected,
  onDisconnected,
}: GoogleDriveConnectProps) {
  const [connected, setConnected] = useState(false)
  const [email, setEmail] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [configured, setConfigured] = useState<boolean | null>(null)
  const [redirectUri, setRedirectUri] = useState<string>('')
  const messageHandlerRef = useRef<((e: MessageEvent) => void) | null>(null)
  const pollRef = useRef<number | null>(null)

  // Clean up any leftover popup listeners/intervals when the component unmounts.
  useEffect(() => {
    return () => {
      if (messageHandlerRef.current) {
        window.removeEventListener('message', messageHandlerRef.current)
        messageHandlerRef.current = null
      }
      if (pollRef.current) {
        window.clearInterval(pollRef.current)
        pollRef.current = null
      }
    }
  }, [])

  // Check Google Drive configuration + connection status on mount.
  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const config = await api.getGoogleConfig()
        if (cancelled) return
        setConfigured(config.configured)
        setRedirectUri(config.redirect_uri || '')
        if (!config.configured) return
      } catch (err) {
        if (cancelled) return
        // If the error is "server not available", show that message.
        const msg = (err as Error).message
        if (msg.includes('Server not available') || msg.includes('backend may not be running')) {
          setConfigured(false)
          setError('The Jarword backend server is not running. Google Drive requires a backend server with GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET environment variables.')
          return
        }
        // Other errors: assume configured so the user can still try.
        setConfigured(true)
      }
      try {
        const status = await api.getGoogleStatus(userId)
        if (cancelled) return
        setConnected(status.connected)
        setEmail(status.email)
      } catch {
        // Non-fatal: default to disconnected.
      }
    })()
    return () => {
      cancelled = true
    }
  }, [userId])

  const handleConnect = useCallback(async () => {
    setError(null)
    setLoading(true)
    try {
      // Server-side OAuth flow: Google redirects to the backend, which
      // exchanges the code and redirects the popup to our /callback page.
      // The frontend callback URL and per-client user_id are passed in the
      // state parameter so Google sees a clean redirect_uri without query params
      // and tokens stay isolated per browser.
      const frontendCallback = `${window.location.origin}/callback`
      const backendRedirect = redirectUri || 'https://jarword.fly.dev/auth/google/callback'
      const state = JSON.stringify({ callback: frontendCallback, user_id: userId })
      const { auth_url } = await api.getGoogleAuthUrl(backendRedirect, state)

      const popup = window.open(auth_url, 'google-auth', 'width=500,height=650')
      if (!popup) {
        setError('Popup blocked. Please allow popups for this site and try again.')
        setLoading(false)
        return
      }

      // Listen for the callback page to postMessage the result back.
      // The backend handles the code exchange; the callback page just
      // signals success/failure to the parent window.
      const handler = async (e: MessageEvent) => {
        if (e.origin !== window.location.origin) return
        const data = e.data
        if (!data || typeof data !== 'object') return
        if (data.type !== 'google-auth-callback') return

        window.removeEventListener('message', handler)
        messageHandlerRef.current = null

        if (data.error) {
          if (pollRef.current) {
            window.clearInterval(pollRef.current)
            pollRef.current = null
          }
          setError(`Authentication failed: ${data.error}`)
          setLoading(false)
          return
        }
        if (data.status === 'success') {
          if (pollRef.current) {
            window.clearInterval(pollRef.current)
            pollRef.current = null
          }
          setConnected(true)
          setEmail(data.email || '')
          onConnected?.(data.email || '')
          setLoading(false)
          // Refresh connection status from backend
          try {
            const status = await api.getGoogleStatus(userId)
            setConnected(status.connected)
            setEmail(status.email)
          } catch {
            // Keep the success state
          }
        } else if (data.code) {
          // Fallback: the popup posted a raw code (old/server-side exchange flow).
          try {
            const result = await api.exchangeGoogleCode(data.code, backendRedirect, userId)
            setConnected(result.connected)
            setEmail(result.email)
            if (result.connected) {
              onConnected?.(result.email)
            } else {
              setError('Authentication failed: could not exchange code.')
            }
          } catch (e) {
            setError(`Authentication failed: ${(e as Error).message}`)
          } finally {
            setLoading(false)
          }
        } else {
          setError('Authentication failed: unknown error.')
          setLoading(false)
        }
      }
      messageHandlerRef.current = handler
      window.addEventListener('message', handler)

      // Detect popup closed manually before completing.
      pollRef.current = window.setInterval(() => {
        if (popup.closed) {
          window.clearInterval(pollRef.current || undefined)
          pollRef.current = null
          if (messageHandlerRef.current) {
            window.removeEventListener('message', messageHandlerRef.current)
            messageHandlerRef.current = null
            // Check if we actually connected (the message might have been received)
            api.getGoogleStatus(userId).then((status) => {
              if (status.connected) {
                setConnected(true)
                setEmail(status.email)
                onConnected?.(status.email || '')
              } else {
                setError('Authentication window closed before completing.')
              }
            }).catch(() => {
              setError('Authentication window closed before completing.')
            }).finally(() => {
              setLoading(false)
            })
          }
        }
      }, 500)
    } catch (e) {
      setError(`Network error: ${(e as Error).message}`)
      setLoading(false)
    }
  }, [userId, onConnected])

  const handleDisconnect = useCallback(async () => {
    setError(null)
    setLoading(true)
    try {
      await api.disconnectGoogle(userId)
      setConnected(false)
      setEmail(null)
      onDisconnected?.()
    } catch (e) {
      setError(`Disconnect failed: ${(e as Error).message}`)
    } finally {
      setLoading(false)
    }
  }, [userId, onDisconnected])

  if (connected) {
    return (
      <div className="gdrive-connect gdrive-connected" role="status" aria-label="Google Drive connected">
        <span className="gdrive-connected-email" aria-label={`Connected as ${email ?? ''}`}>
          Connected as {email ?? 'unknown'}
        </span>
        <button
          onClick={handleDisconnect}
          disabled={loading}
          className="btn btn-sm gdrive-disconnect-btn"
          aria-label="Disconnect Google Drive"
        >
          {loading ? <Loader2 size={14} className="spin" /> : 'Disconnect'}
        </button>
        {error && <div className="gdrive-error" role="alert">{error}</div>}
      </div>
    )
  }

  // Not configured: show a setup message with a link to the setup guide.
  if (configured === false) {
    return (
      <div
        className="gdrive-connect gdrive-not-configured"
        role="alert"
        aria-label="Google Drive is not configured"
      >
        <p className="gdrive-not-configured-msg">
          Google Drive is not configured. See the{' '}
          <a
            href="/docs/google-drive-setup.md"
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Open the Google Drive setup guide"
          >
            setup guide
          </a>
          .
        </p>
        {error && <div className="gdrive-error" role="alert" style={{ marginTop: '8px' }}>{error}</div>}
      </div>
    )
  }

  return (
    <div className="gdrive-connect" role="region" aria-label="Connect to Google Drive">
      <button
        onClick={handleConnect}
        disabled={loading}
        className="btn gdrive-connect-btn"
        aria-label="Connect to Google Drive"
      >
        {loading ? (
          <>
            <Loader2 size={16} className="spin" />
            Connecting...
          </>
        ) : (
          <>
            <span className="gdrive-g" aria-hidden="true">G</span>
            Connect to Google Drive
          </>
        )}
      </button>
      {error && <div className="gdrive-error" role="alert">{error}</div>}
    </div>
  )
}

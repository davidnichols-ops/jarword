/** GoogleDriveConnect — OAuth connect/disconnect button for Google Drive.
 *
 * Flow: request auth URL from backend → open popup → listen for postMessage
 * callback with the authorization code → exchange code via backend → update
 * status. Handles popup-blocked, auth-failed, and network errors.
 */

import { useEffect, useState, useCallback, useRef } from 'react'
import { api } from '../api/client'
import { Loader2 } from 'lucide-react'

export interface GoogleDriveConnectProps {
  userId?: string
  onConnected?: (email: string) => void
  onDisconnected?: () => void
}

export function GoogleDriveConnect({
  userId = 'local-user',
  onConnected,
  onDisconnected,
}: GoogleDriveConnectProps) {
  const [connected, setConnected] = useState(false)
  const [email, setEmail] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const messageHandlerRef = useRef<((e: MessageEvent) => void) | null>(null)

  // Check connection status on mount.
  useEffect(() => {
    let cancelled = false
    ;(async () => {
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
      const redirectUri = `${window.location.origin}/auth/google/callback`
      const { auth_url } = await api.getGoogleAuthUrl(redirectUri)

      const popup = window.open(auth_url, 'google-auth', 'width=500,height=650')
      if (!popup) {
        setError('Popup blocked. Please allow popups for this site and try again.')
        setLoading(false)
        return
      }

      // Listen for the callback page to post the auth code back.
      const handler = async (e: MessageEvent) => {
        if (e.origin !== window.location.origin) return
        const data = e.data
        if (!data || typeof data !== 'object') return
        if (data.type !== 'google-auth-callback') return

        window.removeEventListener('message', handler)
        messageHandlerRef.current = null

        if (data.error) {
          setError(`Authentication failed: ${data.error}`)
          setLoading(false)
          return
        }
        if (!data.code) {
          setError('Authentication failed: no code returned.')
          setLoading(false)
          return
        }
        try {
          const result = await api.exchangeGoogleCode(data.code, redirectUri, userId)
          setConnected(result.connected)
          setEmail(result.email)
          onConnected?.(result.email)
        } catch (e2) {
          setError(`Code exchange failed: ${(e2 as Error).message}`)
        } finally {
          setLoading(false)
        }
      }
      messageHandlerRef.current = handler
      window.addEventListener('message', handler)

      // Detect popup closed manually before completing.
      const poll = window.setInterval(() => {
        if (popup.closed) {
          window.clearInterval(poll)
          if (messageHandlerRef.current) {
            window.removeEventListener('message', messageHandlerRef.current)
            messageHandlerRef.current = null
            setError('Authentication window closed before completing.')
            setLoading(false)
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

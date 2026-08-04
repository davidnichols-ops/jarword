/** useOnlineStatus — track browser online/offline state.
 *
 * Subscribes to the `online` and `offline` window events and reports the
 * current status via `navigator.onLine`. Fires a toast notification when
 * the status transitions so the user is always aware of connectivity.
 *
 * Returns:
 *  - isOnline:    whether the browser currently reports connectivity
 *  - wasOffline:  whether the session has been offline at least once
 *                 (useful for showing "synced" confirmations on reconnect)
 */

import { useEffect, useRef, useState } from 'react'
import { toast } from '../lib/toast'

export interface OnlineStatus {
  isOnline: boolean
  wasOffline: boolean
}

export function useOnlineStatus(): OnlineStatus {
  const [isOnline, setIsOnline] = useState<boolean>(() =>
    typeof navigator === 'undefined' ? true : navigator.onLine,
  )
  const [wasOffline, setWasOffline] = useState<boolean>(false)
  // Track the previous value so we only toast on actual transitions.
  const prevRef = useRef<boolean>(isOnline)

  useEffect(() => {
    const handleOnline = () => {
      setIsOnline(true)
      if (prevRef.current === false) {
        toast.success('Back online — changes will sync now')
      }
      prevRef.current = true
    }

    const handleOffline = () => {
      setIsOnline(false)
      setWasOffline(true)
      if (prevRef.current === true) {
        toast.warning("You're offline — changes will sync when reconnected")
      }
      prevRef.current = false
    }

    window.addEventListener('online', handleOnline)
    window.addEventListener('offline', handleOffline)

    return () => {
      window.removeEventListener('online', handleOnline)
      window.removeEventListener('offline', handleOffline)
    }
  }, [])

  return { isOnline, wasOffline }
}

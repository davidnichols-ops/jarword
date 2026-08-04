/** OfflineIndicator — a small banner shown when the browser is offline.
 *
 * Renders a fixed-position status banner with the message
 * "You're offline — changes will sync when reconnected" while offline,
 * and auto-hides the moment connectivity is restored. Uses proper ARIA
 * attributes (role="status" + aria-live="polite") so screen readers
 * announce the connectivity change.
 */

import { useOnlineStatus } from '../hooks/useOnlineStatus'

export function OfflineIndicator() {
  const { isOnline } = useOnlineStatus()

  if (isOnline) return null

  return (
    <div
      className="offline-indicator"
      role="status"
      aria-live="polite"
      aria-atomic="true"
      data-testid="offline-indicator"
    >
      <span className="offline-indicator-dot" aria-hidden="true" />
      <span className="offline-indicator-text">
        You're offline — changes will sync when reconnected
      </span>
    </div>
  )
}

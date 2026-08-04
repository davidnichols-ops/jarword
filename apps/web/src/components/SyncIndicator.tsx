/** SyncIndicator — shows the sync status between a document and its graph.
 *
 * Displays one of four states:
 * - "Synced" (green check) — last sync succeeded with no conflicts
 * - "Syncing..." (spinner) — a sync operation is in progress
 * - "Conflicts" (yellow warning) — sync detected conflicts
 * - "Never synced" (gray) — no sync has been performed yet
 *
 * Clicking the indicator opens a popover with sync details: last synced
 * time, conflict count, and a list of conflicts (if any).
 */

import { useEffect, useRef, useState, useCallback } from 'react'
import { CheckCircle2, Loader2, AlertTriangle, Circle, RefreshCw } from 'lucide-react'
import type { SyncStatus } from '../api/client'

export type SyncState = 'synced' | 'syncing' | 'conflicts' | 'never'

export interface SyncIndicatorProps {
  /** Current sync status from the API. */
  status: SyncStatus | null
  /** Whether a sync operation is currently in progress. */
  syncing?: boolean
  /** Called when the user clicks the "Sync now" button in the popover. */
  onSync?: () => void
  /** Called when the user clicks "Resolve conflicts" in the popover. */
  onResolveConflicts?: () => void
}

/** Derive the display state from status + syncing flag. */
export function deriveSyncState(status: SyncStatus | null, syncing: boolean): SyncState {
  if (syncing) return 'syncing'
  if (!status || status.last_synced === null) return 'never'
  if (status.has_conflicts) return 'conflicts'
  return 'synced'
}

const STATE_CONFIG: Record<SyncState, {
  icon: typeof CheckCircle2
  label: string
  className: string
}> = {
  synced: { icon: CheckCircle2, label: 'Synced', className: 'sync-indicator-synced' },
  syncing: { icon: Loader2, label: 'Syncing...', className: 'sync-indicator-syncing' },
  conflicts: { icon: AlertTriangle, label: 'Conflicts', className: 'sync-indicator-conflicts' },
  never: { icon: Circle, label: 'Never synced', className: 'sync-indicator-never' },
}

export function SyncIndicator({ status, syncing = false, onSync, onResolveConflicts }: SyncIndicatorProps) {
  const [popoverOpen, setPopoverOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  const state = deriveSyncState(status, syncing)
  const config = STATE_CONFIG[state]
  const Icon = config.icon

  // Close popover on outside click
  useEffect(() => {
    if (!popoverOpen) return
    const handler = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setPopoverOpen(false)
      }
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [popoverOpen])

  // Close popover on Escape
  useEffect(() => {
    if (!popoverOpen) return
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        setPopoverOpen(false)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [popoverOpen])

  const handleClick = useCallback(() => {
    setPopoverOpen((prev) => !prev)
  }, [])

  const handleSync = useCallback(() => {
    onSync?.()
    setPopoverOpen(false)
  }, [onSync])

  const handleResolve = useCallback(() => {
    onResolveConflicts?.()
    setPopoverOpen(false)
  }, [onResolveConflicts])

  const lastSynced = status?.last_synced
  const formattedTime = lastSynced
    ? new Date(lastSynced).toLocaleString()
    : 'Never'

  return (
    <div className="sync-indicator-wrapper" ref={containerRef}>
      <button
        type="button"
        className={`sync-indicator ${config.className}`}
        onClick={handleClick}
        aria-label={`Sync status: ${config.label}`}
        aria-expanded={popoverOpen}
        aria-haspopup="dialog"
      >
        <Icon
          size={14}
          className={state === 'syncing' ? 'spin' : undefined}
          aria-hidden="true"
        />
        <span className="sync-indicator-label">{config.label}</span>
      </button>

      {popoverOpen && (
        <div
          className="sync-popover"
          role="dialog"
          aria-label="Sync details"
        >
          <div className="sync-popover-header">
            <strong>Sync Status</strong>
          </div>
          <div className="sync-popover-body">
            <div className="sync-popover-row">
              <span className="sync-popover-key">Last synced</span>
              <span className="sync-popover-value">{formattedTime}</span>
            </div>
            <div className="sync-popover-row">
              <span className="sync-popover-key">Conflicts</span>
              <span className="sync-popover-value">
                {status?.conflict_count ?? 0}
              </span>
            </div>
            {status && status.conflicts.length > 0 && (
              <div className="sync-popover-conflicts">
                {status.conflicts.map((c, i) => (
                  <div key={i} className="sync-popover-conflict">
                    <span className="sync-popover-conflict-desc">{c.description}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="sync-popover-actions">
            <button
              type="button"
              className="btn btn-sm"
              onClick={handleSync}
              aria-label="Sync now"
            >
              <RefreshCw size={12} aria-hidden="true" /> Sync now
            </button>
            {state === 'conflicts' && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={handleResolve}
                aria-label="Resolve conflicts"
              >
                <AlertTriangle size={12} aria-hidden="true" /> Resolve
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export default SyncIndicator

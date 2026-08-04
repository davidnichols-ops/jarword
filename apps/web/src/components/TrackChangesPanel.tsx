/**
 * TrackChangesPanel — displays tracked changes with accept/reject controls.
 *
 * Shows a list of pending changes (insertions in green, deletions in red)
 * with accept/reject buttons for each change, plus accept-all/reject-all
 * bulk actions.
 */

import { useCallback, useEffect, useState } from 'react'
import { api, type TrackChange } from '../api/client'

interface TrackChangesPanelProps {
  projectId: string | null
  documentId: string | null
}

export function TrackChangesPanel({ projectId, documentId }: TrackChangesPanelProps) {
  const [changes, setChanges] = useState<TrackChange[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [suggestingMode, setSuggestingMode] = useState(false)

  const reload = useCallback(async () => {
    if (!projectId || !documentId) return
    setLoading(true)
    setError(null)
    try {
      const resp = await api.listTrackChanges(projectId, documentId, 'pending')
      setChanges(resp.changes)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load changes')
      setChanges([])
    } finally {
      setLoading(false)
    }
  }, [projectId, documentId])

  useEffect(() => {
    void reload()
  }, [reload])

  const handleAccept = useCallback(
    async (changeId: string) => {
      if (!projectId || !documentId) return
      try {
        await api.acceptTrackChange(projectId, documentId, changeId)
        await reload()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to accept change')
      }
    },
    [projectId, documentId, reload],
  )

  const handleReject = useCallback(
    async (changeId: string) => {
      if (!projectId || !documentId) return
      try {
        await api.rejectTrackChange(projectId, documentId, changeId)
        await reload()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to reject change')
      }
    },
    [projectId, documentId, reload],
  )

  const handleAcceptAll = useCallback(async () => {
    if (!projectId || !documentId) return
    try {
      await api.acceptAllTrackChanges(projectId, documentId)
      await reload()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to accept all')
    }
  }, [projectId, documentId, reload])

  const handleRejectAll = useCallback(async () => {
    if (!projectId || !documentId) return
    try {
      await api.rejectAllTrackChanges(projectId, documentId)
      await reload()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to reject all')
    }
  }, [projectId, documentId, reload])

  if (!projectId || !documentId) {
    return (
      <div className="track-changes-panel empty" data-testid="track-changes-empty">
        <p>Select a document to view tracked changes.</p>
      </div>
    )
  }

  return (
    <div className="track-changes-panel" data-testid="track-changes-panel">
      <div className="track-changes-header">
        <h3>Track Changes</h3>
        <label className="suggesting-mode-toggle">
          <input
            type="checkbox"
            checked={suggestingMode}
            onChange={(e) => setSuggestingMode(e.target.checked)}
            data-testid="suggesting-mode-toggle"
          />
          Suggesting mode
        </label>
      </div>

      {error && (
        <div className="track-changes-error" role="alert">
          {error}
        </div>
      )}

      <div className="track-changes-actions">
        <button
          onClick={handleAcceptAll}
          disabled={loading || changes.length === 0}
          data-testid="accept-all-btn"
        >
          Accept All
        </button>
        <button
          onClick={handleRejectAll}
          disabled={loading || changes.length === 0}
          data-testid="reject-all-btn"
        >
          Reject All
        </button>
      </div>

      {loading && <p className="track-changes-loading">Loading…</p>}

      {!loading && changes.length === 0 && (
        <p className="track-changes-none" data-testid="no-changes">
          No pending changes.
        </p>
      )}

      <ul className="track-changes-list" role="list">
        {changes.map((change) => (
          <li
            key={change.id}
            className={`track-change-item track-change-${change.change_type}`}
            data-testid="track-change-item"
          >
            <div className="track-change-meta">
              <span className="track-change-author">{change.author}</span>
              <span className="track-change-type">
                {change.change_type === 'insert' ? 'Inserted' : 'Deleted'}
              </span>
              <span className="track-change-position">
                @{change.char_start}-{change.char_end}
              </span>
            </div>
            <div className="track-change-content">
              {change.change_type === 'insert' ? (
                <ins className="track-change-text">{change.new_text}</ins>
              ) : (
                <del className="track-change-text">{change.old_text}</del>
              )}
            </div>
            {change.note && <div className="track-change-note">{change.note}</div>}
            <div className="track-change-actions">
              <button
                onClick={() => handleAccept(change.id)}
                data-testid={`accept-${change.id}`}
              >
                Accept
              </button>
              <button
                onClick={() => handleReject(change.id)}
                data-testid={`reject-${change.id}`}
              >
                Reject
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

/**
 * VersionHistoryPanel — document version snapshots with restore.
 *
 * Displays a list of version snapshots ordered by version number (descending).
 * Each entry shows version number, timestamp, author, and a restore button.
 */

import { useCallback, useEffect, useState } from 'react'
import { api, type DocumentVersion } from '../api/client'

interface VersionHistoryPanelProps {
  projectId: string | null
  documentId: string | null
}

export function VersionHistoryPanel({ projectId, documentId }: VersionHistoryPanelProps) {
  const [versions, setVersions] = useState<DocumentVersion[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [restoring, setRestoring] = useState<number | null>(null)

  const reload = useCallback(async () => {
    if (!projectId || !documentId) return
    setLoading(true)
    setError(null)
    try {
      const resp = await api.listVersions(projectId, documentId)
      setVersions(resp.versions)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load versions')
      setVersions([])
    } finally {
      setLoading(false)
    }
  }, [projectId, documentId])

  useEffect(() => {
    void reload()
  }, [reload])

  const handleRestore = useCallback(
    async (version: number) => {
      if (!projectId || !documentId) return
      setRestoring(version)
      try {
        await api.restoreVersion(projectId, documentId, version)
        await reload()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to restore')
      } finally {
        setRestoring(null)
      }
    },
    [projectId, documentId, reload],
  )

  const handleDelete = useCallback(
    async (version: number) => {
      if (!projectId || !documentId) return
      try {
        await api.deleteVersion(projectId, documentId, version)
        await reload()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to delete')
      }
    },
    [projectId, documentId, reload],
  )

  if (!projectId || !documentId) {
    return (
      <div className="version-history-panel empty" data-testid="version-history-empty">
        <p>Select a document to view version history.</p>
      </div>
    )
  }

  return (
    <div className="version-history-panel" data-testid="version-history-panel">
      <div className="version-history-header">
        <h3>Version History</h3>
      </div>

      {error && (
        <div className="version-history-error" role="alert">
          {error}
        </div>
      )}

      {loading && <p className="version-history-loading">Loading…</p>}

      {!loading && versions.length === 0 && (
        <p className="version-history-none" data-testid="no-versions">
          No version snapshots.
        </p>
      )}

      <ul className="version-history-list" role="list">
        {versions.map((v) => (
          <li key={v.id} className="version-item" data-testid="version-item">
            <div className="version-item-header">
              <span className="version-number" data-testid={`version-${v.version}`}>
                v{v.version}
              </span>
              <span className="version-author">{v.author}</span>
              <span className="version-timestamp">
                {new Date(v.timestamp).toLocaleString()}
              </span>
            </div>
            {v.title && <div className="version-title">{v.title}</div>}
            <div className="version-preview">
              {v.content.slice(0, 100)}
              {v.content.length > 100 && '…'}
            </div>
            <div className="version-actions">
              <button
                onClick={() => handleRestore(v.version)}
                disabled={restoring === v.version}
                data-testid={`restore-${v.version}`}
              >
                {restoring === v.version ? 'Restoring…' : 'Restore'}
              </button>
              <button
                onClick={() => handleDelete(v.version)}
                data-testid={`delete-version-${v.version}`}
              >
                Delete
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

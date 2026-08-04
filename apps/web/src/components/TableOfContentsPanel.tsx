/**
 * TableOfContentsPanel — auto-generated TOC from graph structure.
 *
 * Displays a hierarchical table of contents generated from the CogGraph.
 * Each entry is clickable and links to the document position via provenance.
 */

import { useCallback, useEffect, useState } from 'react'
import { api, type TOCEntry } from '../api/client'

interface TableOfContentsPanelProps {
  projectId: string | null
  documentId: string | null
  onNavigate?: (charStart: number, charEnd: number) => void
}

function TOCItem({
  entry,
  onNavigate,
}: {
  entry: TOCEntry
  onNavigate?: (charStart: number, charEnd: number) => void
}) {
  const handleClick = () => {
    if (onNavigate && entry.char_start !== null && entry.char_end !== null) {
      onNavigate(entry.char_start, entry.char_end)
    }
  }

  return (
    <li
      className={`toc-item toc-level-${entry.level}`}
      data-testid="toc-item"
      style={{ marginLeft: `${entry.level * 16}px` }}
    >
      <span
        className={`toc-label toc-kind-${entry.kind}`}
        onClick={handleClick}
        data-testid={`toc-link-${entry.node_id}`}
        role={onNavigate ? 'button' : undefined}
      >
        {entry.label}
      </span>
      <span className="toc-kind-badge">{entry.kind}</span>
      {entry.children.length > 0 && (
        <ul className="toc-children" role="list">
          {entry.children.map((child) => (
            <TOCItem key={child.node_id} entry={child} onNavigate={onNavigate} />
          ))}
        </ul>
      )}
    </li>
  )
}

export function TableOfContentsPanel({
  projectId,
  documentId,
  onNavigate,
}: TableOfContentsPanelProps) {
  const [entries, setEntries] = useState<TOCEntry[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const reload = useCallback(async () => {
    if (!projectId || !documentId) return
    setLoading(true)
    setError(null)
    try {
      const resp = await api.getTableOfContents(projectId, documentId)
      setEntries(resp.entries)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load TOC')
      setEntries([])
    } finally {
      setLoading(false)
    }
  }, [projectId, documentId])

  useEffect(() => {
    void reload()
  }, [reload])

  if (!projectId || !documentId) {
    return (
      <div className="toc-panel empty" data-testid="toc-empty">
        <p>Select a document to view the table of contents.</p>
      </div>
    )
  }

  return (
    <div className="toc-panel" data-testid="toc-panel">
      <div className="toc-header">
        <h3>Table of Contents</h3>
      </div>

      {error && (
        <div className="toc-error" role="alert">
          {error}
        </div>
      )}

      {loading && <p className="toc-loading">Loading…</p>}

      {!loading && entries.length === 0 && (
        <p className="toc-none" data-testid="no-toc">
          No table of contents available.
        </p>
      )}

      {!loading && entries.length > 0 && (
        <ul className="toc-list" role="list">
          {entries.map((entry) => (
            <TOCItem key={entry.node_id} entry={entry} onNavigate={onNavigate} />
          ))}
        </ul>
      )}
    </div>
  )
}

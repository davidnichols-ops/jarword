/** VersionDiffViewer — modal for comparing two graph versions.
 *
 * Shows a structural diff between an older (left) and newer (right) graph
 * version. Added nodes/edges are highlighted green, removed red, changed
 * yellow. A summary bar reports the counts ("+X nodes, -Y nodes, …").
 *
 * Opens via the "Compare versions" button in the UndoRedoBar, the
 * Cmd+D / Ctrl+D keyboard shortcut, or the command palette. Closes on
 * Escape, backdrop click, or the X button.
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { X, GitCompare } from 'lucide-react'
import { api, type TimelineVersion, type VersionDiffResult } from '../api/client'
import { useStore } from '../store'
import type { Edge, Node } from '../types'

interface VersionDiffViewerProps {
  open: boolean
  onClose: () => void
}

/** Format a version label for the dropdown: "#idx — timestamp (N nodes)". */
function versionLabel(version: TimelineVersion, idx: number): string {
  const ts = version.timestamp ? new Date(version.timestamp).toLocaleString() : 'unknown'
  return `#${idx + 1} — ${ts} (${version.node_count} nodes)`
}

/** A single node row in the diff list. */
function NodeRow({ node, status }: { node: Node; status: 'added' | 'removed' | 'changed' }) {
  return (
    <div className={`version-diff-row version-diff-row-${status}`} data-status={status}>
      <span className="version-diff-row-badge" aria-hidden="true">
        {status === 'added' ? '+' : status === 'removed' ? '−' : '~'}
      </span>
      <span className="version-diff-row-label">{node.label}</span>
      <span className="version-diff-row-kind">{node.kind}</span>
    </div>
  )
}

/** A single edge row in the diff list. */
function EdgeRow({ edge, status }: { edge: Edge; status: 'added' | 'removed' | 'changed' }) {
  return (
    <div className={`version-diff-row version-diff-row-${status}`} data-status={status}>
      <span className="version-diff-row-badge" aria-hidden="true">
        {status === 'added' ? '+' : status === 'removed' ? '−' : '~'}
      </span>
      <span className="version-diff-row-label">{edge.src} → {edge.dst}</span>
      <span className="version-diff-row-kind">{edge.kind}</span>
    </div>
  )
}

export function VersionDiffViewer({ open, onClose }: VersionDiffViewerProps) {
  const graphVersions = useStore((s) => s.graphVersions)
  const currentProject = useStore((s) => s.currentProject)

  const [fromId, setFromId] = useState('')
  const [toId, setToId] = useState('')
  const [diff, setDiff] = useState<VersionDiffResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [viewMode, setViewMode] = useState<'unified' | 'side-by-side'>('unified')

  const dialogRef = useRef<HTMLDivElement | null>(null)

  // ── Reset state when opening ──
  useEffect(() => {
    if (open) {
      setDiff(null)
      setError(null)
      setLoading(false)
      // Default: oldest version as "from", newest as "to".
      if (graphVersions.length >= 2) {
        setFromId(graphVersions[0].graph_id)
        setToId(graphVersions[graphVersions.length - 1].graph_id)
      } else if (graphVersions.length === 1) {
        setFromId(graphVersions[0].graph_id)
        setToId(graphVersions[0].graph_id)
      } else {
        setFromId('')
        setToId('')
      }
    }
  }, [open, graphVersions])

  // ── Fetch the diff whenever both ids are set and differ ──
  useEffect(() => {
    if (!open || !currentProject || !fromId || !toId) return
    // Same graph → empty diff, no need to fetch.
    if (fromId === toId) {
      setDiff(null)
      setLoading(false)
      return
    }

    let cancelled = false
    setLoading(true)
    setError(null)

    api
      .diffGraphVersions(currentProject.id, fromId, toId)
      .then((result) => {
        if (!cancelled) {
          setDiff(result)
          setLoading(false)
        }
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setError((e as Error).message || 'Failed to load diff')
          setLoading(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [open, currentProject, fromId, toId])

  // ── Escape to close ──
  useEffect(() => {
    if (!open) return
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        onClose()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open, onClose])

  const close = useCallback(() => onClose(), [onClose])

  if (!open) return null

  const hasVersions = graphVersions.length > 0
  const summary = diff?.summary
  const hasChanges = summary
    ? summary.node_additions + summary.node_removals + summary.node_changes +
      summary.edge_additions + summary.edge_removals + summary.edge_changes > 0
    : false

  return (
    <div
      className="version-diff-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Version diff"
      onClick={close}
    >
      <div
        ref={dialogRef}
        className="version-diff-modal"
        onClick={(e) => e.stopPropagation()}
      >
        {/* ── Header ── */}
        <div className="version-diff-header">
          <div className="version-diff-title">
            <GitCompare size={18} aria-hidden="true" />
            <span>Compare graph versions</span>
          </div>
          <button
            type="button"
            className="btn btn-sm version-diff-close"
            onClick={close}
            aria-label="Close version diff"
          >
            <X size={16} aria-hidden="true" />
          </button>
        </div>

        {/* ── Version selectors ── */}
        <div className="version-diff-selectors">
          <label className="version-diff-selector">
            <span className="version-diff-selector-label">Older version</span>
            <select
              className="version-diff-select"
              value={fromId}
              onChange={(e) => setFromId(e.target.value)}
              aria-label="Older version"
              disabled={!hasVersions}
            >
              {!hasVersions && <option value="">No versions</option>}
              {graphVersions.map((v, i) => (
                <option key={v.graph_id} value={v.graph_id}>
                  {versionLabel(v, i)}
                </option>
              ))}
            </select>
          </label>
          <span className="version-diff-arrow" aria-hidden="true">→</span>
          <label className="version-diff-selector">
            <span className="version-diff-selector-label">Newer version</span>
            <select
              className="version-diff-select"
              value={toId}
              onChange={(e) => setToId(e.target.value)}
              aria-label="Newer version"
              disabled={!hasVersions}
            >
              {!hasVersions && <option value="">No versions</option>}
              {graphVersions.map((v, i) => (
                <option key={v.graph_id} value={v.graph_id}>
                  {versionLabel(v, i)}
                </option>
              ))}
            </select>
          </label>
        </div>

        {/* ── View mode toggle ── */}
        <div className="version-diff-toolbar" role="group" aria-label="Diff view mode">
          <button
            type="button"
            className={`btn btn-sm version-diff-mode-btn ${viewMode === 'unified' ? 'active' : ''}`}
            onClick={() => setViewMode('unified')}
            aria-pressed={viewMode === 'unified'}
          >
            Unified
          </button>
          <button
            type="button"
            className={`btn btn-sm version-diff-mode-btn ${viewMode === 'side-by-side' ? 'active' : ''}`}
            onClick={() => setViewMode('side-by-side')}
            aria-pressed={viewMode === 'side-by-side'}
          >
            Side-by-side
          </button>
        </div>

        {/* ── Summary bar ── */}
        {summary && (
          <div className="version-diff-summary" role="status" aria-live="polite">
            <span className="version-diff-summary-add">+{summary.node_additions} nodes</span>
            <span className="version-diff-summary-rem">−{summary.node_removals} nodes</span>
            <span className="version-diff-summary-chg">~{summary.node_changes} nodes</span>
            <span className="version-diff-summary-add">+{summary.edge_additions} edges</span>
            <span className="version-diff-summary-rem">−{summary.edge_removals} edges</span>
          </div>
        )}

        {/* ── Body ── */}
        <div className="version-diff-body">
          {/* Empty state: no versions */}
          {!hasVersions && (
            <div className="version-diff-empty">
              No graph versions available. Ingest a document to create a graph.
            </div>
          )}

          {/* Empty state: no diff selected (same version) */}
          {hasVersions && fromId && toId && fromId === toId && (
            <div className="version-diff-empty">
              Select two different versions to see the diff.
            </div>
          )}

          {/* Loading state */}
          {loading && (
            <div className="version-diff-loading" role="status" aria-label="Loading diff">
              Loading diff…
            </div>
          )}

          {/* Error state */}
          {error && !loading && (
            <div className="version-diff-error" role="alert">
              {error}
            </div>
          )}

          {/* Diff results */}
          {diff && !loading && !error && (
            <>
              {!hasChanges && (
                <div className="version-diff-empty">
                  No changes between these versions.
                </div>
              )}

              {hasChanges && viewMode === 'unified' && (
                <div className="version-diff-unified">
                  {diff.added_nodes.length > 0 && (
                    <div className="version-diff-group">
                      <div className="version-diff-group-title">Added nodes</div>
                      {diff.added_nodes.map((n) => (
                        <NodeRow key={`add-${n.id}`} node={n} status="added" />
                      ))}
                    </div>
                  )}
                  {diff.removed_nodes.length > 0 && (
                    <div className="version-diff-group">
                      <div className="version-diff-group-title">Removed nodes</div>
                      {diff.removed_nodes.map((n) => (
                        <NodeRow key={`rem-${n.id}`} node={n} status="removed" />
                      ))}
                    </div>
                  )}
                  {diff.changed_nodes.length > 0 && (
                    <div className="version-diff-group">
                      <div className="version-diff-group-title">Changed nodes</div>
                      {diff.changed_nodes.map((n) => (
                        <NodeRow key={`chg-${n.id}`} node={n} status="changed" />
                      ))}
                    </div>
                  )}
                  {diff.added_edges.length > 0 && (
                    <div className="version-diff-group">
                      <div className="version-diff-group-title">Added edges</div>
                      {diff.added_edges.map((e) => (
                        <EdgeRow key={`add-e-${e.id}`} edge={e} status="added" />
                      ))}
                    </div>
                  )}
                  {diff.removed_edges.length > 0 && (
                    <div className="version-diff-group">
                      <div className="version-diff-group-title">Removed edges</div>
                      {diff.removed_edges.map((e) => (
                        <EdgeRow key={`rem-e-${e.id}`} edge={e} status="removed" />
                      ))}
                    </div>
                  )}
                  {diff.changed_edges.length > 0 && (
                    <div className="version-diff-group">
                      <div className="version-diff-group-title">Changed edges</div>
                      {diff.changed_edges.map((e) => (
                        <EdgeRow key={`chg-e-${e.id}`} edge={e} status="changed" />
                      ))}
                    </div>
                  )}
                </div>
              )}

              {hasChanges && viewMode === 'side-by-side' && (
                <div className="version-diff-side-by-side">
                  <div className="version-diff-side version-diff-side-removed">
                    <div className="version-diff-side-title">Removed</div>
                    {diff.removed_nodes.map((n) => (
                      <NodeRow key={`rem-${n.id}`} node={n} status="removed" />
                    ))}
                    {diff.removed_edges.map((e) => (
                      <EdgeRow key={`rem-e-${e.id}`} edge={e} status="removed" />
                    ))}
                    {diff.changed_nodes.map((n) => (
                      <NodeRow key={`chg-${n.id}`} node={n} status="changed" />
                    ))}
                    {diff.changed_edges.map((e) => (
                      <EdgeRow key={`chg-e-${e.id}`} edge={e} status="changed" />
                    ))}
                  </div>
                  <div className="version-diff-side version-diff-side-added">
                    <div className="version-diff-side-title">Added</div>
                    {diff.added_nodes.map((n) => (
                      <NodeRow key={`add-${n.id}`} node={n} status="added" />
                    ))}
                    {diff.added_edges.map((e) => (
                      <EdgeRow key={`add-e-${e.id}`} edge={e} status="added" />
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}

export default VersionDiffViewer

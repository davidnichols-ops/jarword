/** SyncConflictDialog — modal for resolving doc↔graph sync conflicts.
 *
 * When both the document and the graph have changed, this dialog lists
 * each conflict and lets the user choose how to resolve it:
 * - "Keep document version" — use the document text
 * - "Keep graph version" — use the graph label
 * - "Keep both" — keep both versions
 *
 * The user then clicks "Apply resolution" to confirm.
 */

import { useEffect, useRef, useState, useCallback } from 'react'
import { X, AlertTriangle, FileText, Network, Layers } from 'lucide-react'
import type { SyncConflictItem } from '../api/client'

export type ConflictResolution = 'document' | 'graph' | 'both'

export interface ResolvedConflict {
  node_id: string
  resolution: ConflictResolution
}

export interface SyncConflictDialogProps {
  /** Whether the dialog is open. */
  open: boolean
  /** The list of conflicts to display. */
  conflicts: SyncConflictItem[]
  /** Called when the user closes the dialog without applying. */
  onClose: () => void
  /** Called with the resolved conflicts when the user clicks "Apply". */
  onApply: (resolutions: ResolvedConflict[]) => void
}

const RESOLUTION_LABELS: Record<ConflictResolution, string> = {
  document: 'Keep document version',
  graph: 'Keep graph version',
  both: 'Keep both',
}

const RESOLUTION_ICONS: Record<ConflictResolution, typeof FileText> = {
  document: FileText,
  graph: Network,
  both: Layers,
}

export function SyncConflictDialog({ open, conflicts, onClose, onApply }: SyncConflictDialogProps) {
  const [resolutions, setResolutions] = useState<Map<string, ConflictResolution>>(new Map())
  const closeBtnRef = useRef<HTMLButtonElement>(null)

  // Reset resolutions when conflicts change or dialog opens
  useEffect(() => {
    if (open) {
      setResolutions(new Map())
      requestAnimationFrame(() => closeBtnRef.current?.focus())
    }
  }, [open, conflicts])

  // Close on Escape
  useEffect(() => {
    if (!open) return
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        e.stopPropagation()
        onClose()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open, onClose])

  // Lock body scroll while open
  useEffect(() => {
    if (!open) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = prev
    }
  }, [open])

  const handleResolve = useCallback((nodeId: string, resolution: ConflictResolution) => {
    setResolutions((prev) => {
      const next = new Map(prev)
      next.set(nodeId, resolution)
      return next
    })
  }, [])

  const handleApply = useCallback(() => {
    const resolved: ResolvedConflict[] = conflicts.map((c) => ({
      node_id: c.node_id,
      resolution: resolutions.get(c.node_id) ?? 'document',
    }))
    onApply(resolved)
  }, [conflicts, resolutions, onApply])

  const allResolved = conflicts.every((c) => resolutions.has(c.node_id))

  if (!open) return null

  return (
    <div
      className="sync-conflict-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Resolve sync conflicts"
      onClick={onClose}
    >
      <div
        className="sync-conflict-modal"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="sync-conflict-header">
          <h2 className="sync-conflict-title">
            <AlertTriangle size={18} aria-hidden="true" /> Resolve Sync Conflicts
          </h2>
          <button
            ref={closeBtnRef}
            type="button"
            className="sync-conflict-close"
            onClick={onClose}
            aria-label="Close conflict dialog"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <div className="sync-conflict-body">
          {conflicts.length === 0 ? (
            <p className="sync-conflict-empty">No conflicts to resolve.</p>
          ) : (
            <p className="sync-conflict-description">
              The document and the graph both changed. Choose how to resolve
              each conflict below.
            </p>
          )}

          <div className="sync-conflict-list">
            {conflicts.map((conflict, idx) => {
              const current = resolutions.get(conflict.node_id)
              return (
                <div key={conflict.node_id} className="sync-conflict-item">
                  <div className="sync-conflict-item-header">
                    <span className="sync-conflict-item-index">#{idx + 1}</span>
                    <span className="sync-conflict-item-desc">{conflict.description}</span>
                  </div>
                  <div className="sync-conflict-item-versions">
                    <div className="sync-conflict-version">
                      <span className="sync-conflict-version-label">Document</span>
                      <code className="sync-conflict-version-text">{conflict.doc_text}</code>
                    </div>
                    <div className="sync-conflict-version">
                      <span className="sync-conflict-version-label">Graph</span>
                      <code className="sync-conflict-version-text">{conflict.graph_label}</code>
                    </div>
                  </div>
                  <div
                    className="sync-conflict-resolutions"
                    role="radiogroup"
                    aria-label={`Resolution for conflict ${idx + 1}`}
                  >
                    {(Object.keys(RESOLUTION_LABELS) as ConflictResolution[]).map((key) => {
                      const ResIcon = RESOLUTION_ICONS[key]
                      const isActive = current === key
                      return (
                        <button
                          key={key}
                          type="button"
                          role="radio"
                          aria-checked={isActive}
                          className={`sync-conflict-resolve-btn ${isActive ? 'active' : ''}`}
                          onClick={() => handleResolve(conflict.node_id, key)}
                          aria-label={RESOLUTION_LABELS[key]}
                        >
                          <ResIcon size={12} aria-hidden="true" />
                          {RESOLUTION_LABELS[key]}
                        </button>
                      )
                    })}
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        <div className="sync-conflict-footer">
          <button
            type="button"
            className="btn btn-sm"
            onClick={onClose}
            aria-label="Cancel conflict resolution"
          >
            Cancel
          </button>
          <button
            type="button"
            className="btn btn-sm btn-primary"
            onClick={handleApply}
            disabled={!allResolved || conflicts.length === 0}
            aria-label="Apply conflict resolution"
          >
            Apply resolution
          </button>
        </div>
      </div>
    </div>
  )
}

export default SyncConflictDialog

/** UndoRedoBar — undo/redo buttons for graph version navigation.
 *
 * Uses the graphVersions timeline from the store. Undo navigates to the
 * parent (previous) graph version; redo navigates to the child (next).
 * The "Compare versions" button opens the VersionDiffViewer modal.
 *
 * Keyboard shortcuts: Cmd/Ctrl+Z (undo), Cmd/Ctrl+Shift+Z (redo).
 */

import { useEffect } from 'react'
import { Undo2, Redo2, GitCompare } from 'lucide-react'
import { useStore } from '../store'

interface UndoRedoBarProps {
  onCompareVersions?: () => void
}

export function UndoRedoBar({ onCompareVersions }: UndoRedoBarProps = {}) {
  const undo = useStore((s) => s.undo)
  const redo = useStore((s) => s.redo)
  const canUndo = useStore((s) => s.canUndo)
  const canRedo = useStore((s) => s.canRedo)
  const graphVersions = useStore((s) => s.graphVersions)
  const currentGraph = useStore((s) => s.currentGraph)

  // Keyboard shortcuts
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const active = document.activeElement
      const inInput =
        active &&
        (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA' || active.tagName === 'SELECT')
      if (inInput) return

      const mod = e.metaKey || e.ctrlKey
      if (!mod || e.key.toLowerCase() !== 'z') return

      if (e.shiftKey) {
        e.preventDefault()
        redo()
      } else {
        e.preventDefault()
        undo()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [undo, redo])

  // Compute current version index for display
  const currentIdx = currentGraph
    ? graphVersions.findIndex((v) => v.graph_id === currentGraph.id)
    : -1
  const versionLabel =
    graphVersions.length > 0 && currentIdx >= 0
      ? `${currentIdx + 1} / ${graphVersions.length}`
      : graphVersions.length > 0
        ? `— / ${graphVersions.length}`
        : ''

  return (
    <div className="undo-redo-bar" role="toolbar" aria-label="Undo and redo">
      <button
        className="btn btn-sm undo-redo-btn"
        onClick={undo}
        disabled={!canUndo}
        aria-label="Undo (Cmd+Z)"
        title="Undo (Cmd+Z)"
      >
        <Undo2 size={14} aria-hidden="true" />
      </button>
      <button
        className="btn btn-sm undo-redo-btn"
        onClick={redo}
        disabled={!canRedo}
        aria-label="Redo (Cmd+Shift+Z)"
        title="Redo (Cmd+Shift+Z)"
      >
        <Redo2 size={14} aria-hidden="true" />
      </button>
      {versionLabel && (
        <span className="undo-redo-version" aria-label={`Version ${currentIdx + 1} of ${graphVersions.length}`}>
          {versionLabel}
        </span>
      )}
      {onCompareVersions && (
        <button
          className="btn btn-sm undo-redo-compare-btn"
          onClick={onCompareVersions}
          aria-label="Compare versions (Cmd+D)"
          title="Compare versions (Cmd+D)"
        >
          <GitCompare size={14} aria-hidden="true" />
        </button>
      )}
    </div>
  )
}

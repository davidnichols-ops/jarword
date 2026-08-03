/** CanvasToolbar — actions for the free-form canvas surface.
 *
 * Add Node (with kind dropdown), Auto-layout (force-directed), Export PNG,
 * and Lock/unlock the canvas.
 */

import { useState } from 'react'
import { Plus, Zap, Download, Lock, Unlock, Maximize } from 'lucide-react'
import type { NodeKind } from '../../types'

const ADDABLE_KINDS: NodeKind[] = [
  'concept', 'claim', 'evidence', 'question', 'assumption', 'risk', 'decision',
]

export interface CanvasToolbarProps {
  onAddNode: (kind: NodeKind, label: string) => void
  onAutoLayout: () => void
  onExportPng: () => void
  onFitView: () => void
  locked: boolean
  onToggleLock: () => void
}

export function CanvasToolbar({
  onAddNode,
  onAutoLayout,
  onExportPng,
  onFitView,
  locked,
  onToggleLock,
}: CanvasToolbarProps) {
  const [kind, setKind] = useState<NodeKind>('concept')
  const [label, setLabel] = useState('')

  const handleAdd = () => {
    const text = label.trim() || `New ${kind}`
    onAddNode(kind, text)
    setLabel('')
  }

  return (
    <div className="canvas-toolbar" role="toolbar" aria-label="Canvas toolbar">
      <input
        type="text"
        className="input canvas-add-label"
        placeholder="Node label…"
        value={label}
        onChange={(e) => setLabel(e.target.value)}
        aria-label="New node label"
      />
      <select
        className="select canvas-add-kind"
        value={kind}
        onChange={(e) => setKind(e.target.value as NodeKind)}
        aria-label="New node kind"
      >
        {ADDABLE_KINDS.map((k) => (
          <option key={k} value={k}>{k}</option>
        ))}
      </select>
      <button
        className="btn btn-sm canvas-btn"
        onClick={handleAdd}
        aria-label="Add node to canvas"
        title="Add node"
      >
        <Plus size={14} /> Add
      </button>
      <button
        className="btn btn-sm canvas-btn"
        onClick={onAutoLayout}
        aria-label="Auto-layout nodes"
        title="Auto-layout (force-directed)"
      >
        <Zap size={14} /> Auto-layout
      </button>
      <button
        className="btn btn-sm canvas-btn"
        onClick={onFitView}
        aria-label="Zoom to fit canvas"
        title="Zoom to fit"
      >
        <Maximize size={14} /> Fit
      </button>
      <button
        className="btn btn-sm canvas-btn"
        onClick={onExportPng}
        aria-label="Export canvas as PNG"
        title="Export as PNG"
      >
        <Download size={14} /> Export PNG
      </button>
      <button
        className="btn btn-sm canvas-btn"
        onClick={onToggleLock}
        aria-label={locked ? 'Unlock canvas' : 'Lock canvas'}
        title={locked ? 'Unlock canvas' : 'Lock canvas'}
      >
        {locked ? <Lock size={14} /> : <Unlock size={14} />}
        {locked ? 'Locked' : 'Unlocked'}
      </button>
    </div>
  )
}

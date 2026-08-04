/** GraphOperations — toolbar/panel for merge, split, and extract operations.
 *
 * Shows when one or more nodes are selected in the graph. Provides:
 * - "Merge selected" — combines 2+ selected nodes into one (preserves edges)
 * - "Split node" — breaks the selected node into multiple nodes
 * - "Extract subgraph" — creates a new subgraph from selected nodes
 *
 * Destructive operations (merge, split) show a confirmation dialog before
 * executing. All operations call the backend and refresh the graph on
 * success.
 */

import { useCallback, useState } from 'react'
import { GitMerge, Split, Crop, Loader2, AlertTriangle } from 'lucide-react'
import { useStore } from '../store'
import { api } from '../api/client'
import { toast } from '../lib/toast'
import type { Node } from '../types'

type PendingOp = 'merge' | 'split' | 'extract' | null

export function GraphOperations() {
  const {
    currentGraph,
    currentProject,
    selectedNodes,
    selectedNode,
    setSelectedNodes,
    selectNode,
    loadHeadGraph,
  } = useStore()

  const [busy, setBusy] = useState<PendingOp>(null)
  const [pendingConfirm, setPendingConfirm] = useState<PendingOp>(null)
  const [splitCount, setSplitCount] = useState(2)

  // The node to split: use the single selected node, or if multiple are
  // selected, the first one.
  const splitTarget: Node | null = selectedNodes.length === 1
    ? selectedNodes[0]
    : selectedNode ?? null

  const canMerge = selectedNodes.length >= 2
  const canSplit = splitTarget !== null
  const canExtract = selectedNodes.length >= 1

  const handleMerge = useCallback(async () => {
    if (!currentProject || !currentGraph || selectedNodes.length < 2) return
    setBusy('merge')
    setPendingConfirm(null)
    try {
      const nodeIds = selectedNodes.map((n) => n.id)
      await api.mergeNodes(currentProject.id, currentGraph.id, nodeIds)
      setSelectedNodes([])
      selectNode(null)
      await loadHeadGraph()
      toast.success(`Merged ${nodeIds.length} nodes`)
    } catch (e) {
      const msg = (e as Error).message
      toast.error(`Merge failed: ${msg}`)
    } finally {
      setBusy(null)
    }
  }, [currentProject, currentGraph, selectedNodes, setSelectedNodes, selectNode, loadHeadGraph])

  const handleSplit = useCallback(async () => {
    if (!currentProject || !currentGraph || !splitTarget) return
    setBusy('split')
    setPendingConfirm(null)
    try {
      await api.splitNode(currentProject.id, currentGraph.id, splitTarget.id, splitCount)
      setSelectedNodes([])
      selectNode(null)
      await loadHeadGraph()
      toast.success(`Split "${splitTarget.label}" into ${splitCount} nodes`)
    } catch (e) {
      const msg = (e as Error).message
      toast.error(`Split failed: ${msg}`)
    } finally {
      setBusy(null)
    }
  }, [currentProject, currentGraph, splitTarget, splitCount, setSelectedNodes, selectNode, loadHeadGraph])

  const handleExtract = useCallback(async () => {
    if (!currentProject || !currentGraph || selectedNodes.length === 0) return
    setBusy('extract')
    setPendingConfirm(null)
    try {
      const nodeIds = selectedNodes.map((n) => n.id)
      await api.extractSubgraph(currentProject.id, currentGraph.id, nodeIds)
      toast.success(`Extracted subgraph with ${nodeIds.length} node${nodeIds.length !== 1 ? 's' : ''}`)
      await loadHeadGraph()
    } catch (e) {
      const msg = (e as Error).message
      toast.error(`Extract failed: ${msg}`)
    } finally {
      setBusy(null)
    }
  }, [currentProject, currentGraph, selectedNodes, loadHeadGraph])

  // Nothing selected → don't render the panel.
  if (selectedNodes.length === 0 && !selectedNode) return null

  const selectedCount = selectedNodes.length
  const confirmMessage = pendingConfirm === 'merge'
    ? `Merge ${selectedCount} nodes into one? External edges will be rewired; internal edges will be dropped.`
    : pendingConfirm === 'split'
      ? `Split "${splitTarget?.label}" into ${splitCount} nodes? Its edges will be distributed round-robin.`
      : pendingConfirm === 'extract'
        ? `Extract a subgraph with ${selectedCount} node${selectedCount !== 1 ? 's' : ''}? A new graph version will be created.`
        : ''

  return (
    <div className="graph-operations" role="region" aria-label="Graph operations">
      <div className="graph-operations-header">
        <span className="graph-operations-title">
          {selectedCount > 0
            ? `${selectedCount} node${selectedCount !== 1 ? 's' : ''} selected`
            : '1 node selected'}
        </span>
      </div>

      <div className="graph-operations-buttons">
        <button
          type="button"
          className="btn btn-sm graph-ops-merge"
          onClick={() => setPendingConfirm('merge')}
          disabled={!canMerge || busy !== null}
          aria-label="Merge selected nodes"
          title="Merge 2+ selected nodes into one"
        >
          {busy === 'merge' ? <Loader2 size={14} className="spin" /> : <GitMerge size={14} />}
          Merge
        </button>

        <button
          type="button"
          className="btn btn-sm graph-ops-split"
          onClick={() => setPendingConfirm('split')}
          disabled={!canSplit || busy !== null}
          aria-label="Split selected node"
          title="Split the selected node into multiple nodes"
        >
          {busy === 'split' ? <Loader2 size={14} className="spin" /> : <Split size={14} />}
          Split
        </button>

        <button
          type="button"
          className="btn btn-sm graph-ops-extract"
          onClick={() => setPendingConfirm('extract')}
          disabled={!canExtract || busy !== null}
          aria-label="Extract subgraph from selected nodes"
          title="Create a new subgraph from selected nodes"
        >
          {busy === 'extract' ? <Loader2 size={14} className="spin" /> : <Crop size={14} />}
          Extract
        </button>
      </div>

      {/* Split count selector — visible when a single node is selected */}
      {canSplit && selectedCount <= 1 && (
        <div className="graph-ops-split-count">
          <label htmlFor="split-count">Split into:</label>
          <select
            id="split-count"
            className="select select-sm"
            value={splitCount}
            onChange={(e) => setSplitCount(Number(e.target.value))}
            disabled={busy !== null}
            aria-label="Number of nodes to split into"
          >
            <option value={2}>2 nodes</option>
            <option value={3}>3 nodes</option>
            <option value={4}>4 nodes</option>
            <option value={5}>5 nodes</option>
          </select>
        </div>
      )}

      {/* Confirmation dialog for destructive operations */}
      {pendingConfirm && (
        <div className="graph-ops-confirm" role="alertdialog" aria-label="Confirm operation">
          <div className="graph-ops-confirm-body">
            <AlertTriangle size={16} className="graph-ops-warn" />
            <p>{confirmMessage}</p>
          </div>
          <div className="graph-ops-confirm-actions">
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setPendingConfirm(null)}
              disabled={busy !== null}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn btn-sm btn-primary"
              onClick={() => {
                if (pendingConfirm === 'merge') handleMerge()
                else if (pendingConfirm === 'split') handleSplit()
                else if (pendingConfirm === 'extract') handleExtract()
              }}
              disabled={busy !== null}
            >
              {busy ? <Loader2 size={14} className="spin" /> : 'Confirm'}
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

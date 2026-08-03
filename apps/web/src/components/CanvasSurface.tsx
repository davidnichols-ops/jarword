/** CanvasSurface — free-form spatial node arrangement view.
 *
 * Distinct from GraphPane (which auto-layouts with dagre-style columns):
 * the Canvas lets the user drag nodes to arbitrary positions on an infinite
 * surface, connect them manually, group-select, and export. It syncs FROM the
 * CogGraph store: the current graph seeds the canvas, and the user can add
 * ephemeral nodes/edges locally. (Persisting edits back to the graph goes
 * through GraphPatch — TD-11 — and is wired separately.)
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Panel,
  addEdge,
  applyEdgeChanges,
  applyNodeChanges,
  Handle,
  Position,
  type Node as FlowNode,
  type Edge as FlowEdge,
  type Connection,
  type NodeMouseHandler,
  type EdgeMouseHandler,
  type OnConnect,
  type ReactFlowInstance,
  type XYPosition,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useStore } from '../store'
import type { CogGraph, Node as CogNode, NodeKind, Edge as CogEdge } from '../types'
import { ConceptNode } from './canvas/ConceptNode'
import { ClaimNode } from './canvas/ClaimNode'
import { EvidenceNode } from './canvas/EvidenceNode'
import { GroupNode } from './canvas/GroupNode'
import { TypedEdge } from './canvas/TypedEdge'
import { CanvasToolbar } from './canvas/CanvasToolbar'
import { EmptyCanvas } from './empty-states/EmptyCanvas'
import {
  type CanvasNodeData,
  type CanvasEdgeData,
  type CanvasEdgeType,
  toCanvasNodeType,
  toCanvasEdgeType,
} from './canvas/types'

const nodeTypes = {
  conceptNode: ConceptNode,
  claimNode: ClaimNode,
  evidenceNode: EvidenceNode,
  groupNode: GroupNode,
}

const edgeTypes = {
  supportsEdge: TypedEdge,
  contradictsEdge: TypedEdge,
  dependsEdge: TypedEdge,
  relatesEdge: TypedEdge,
}

const ADDABLE_KINDS: NodeKind[] = [
  'concept', 'claim', 'evidence', 'question', 'assumption', 'risk', 'decision',
]

/** Default grid layout for freshly seeded nodes (no stored positions). */
function defaultLayout(nodes: CogNode[]): Map<string, XYPosition> {
  const out = new Map<string, XYPosition>()
  const cols = Math.ceil(Math.sqrt(Math.max(nodes.length, 1)))
  nodes.forEach((n, i) => {
    const col = i % cols
    const row = Math.floor(i / cols)
    out.set(n.id, { x: 80 + col * 220, y: 80 + row * 120 })
  })
  return out
}

/** Simple force-directed layout: repulsion + spring attraction along edges. */
function forceLayout(
  nodes: FlowNode[],
  edges: FlowEdge[],
  iterations = 160,
): Map<string, XYPosition> {
  const pos = new Map<string, { x: number; y: number; vx: number; vy: number }>()
  for (const n of nodes) {
    pos.set(n.id, { x: n.position.x, y: n.position.y, vx: 0, vy: 0 })
  }
  const ids = Array.from(pos.keys())
  if (ids.length === 0) return new Map()

  // Seed any overlapping nodes with a circular jitter so the simulation moves.
  ids.forEach((id, i) => {
    const p = pos.get(id)!
    if (p.x === 0 && p.y === 0) {
      const a = (i / ids.length) * Math.PI * 2
      p.x = Math.cos(a) * 200
      p.y = Math.sin(a) * 200
    }
  })

  const k = 180 // ideal spring length
  for (let iter = 0; iter < iterations; iter++) {
    const t = 1 - iter / iterations
    // Repulsion (O(n^2) — fine for canvas-sized graphs)
    for (let i = 0; i < ids.length; i++) {
      const a = pos.get(ids[i])!
      for (let j = i + 1; j < ids.length; j++) {
        const b = pos.get(ids[j])!
        const dx = a.x - b.x
        const dy = a.y - b.y
        const dist = Math.sqrt(dx * dx + dy * dy) || 0.01
        const rep = (k * k) / dist
        const fx = (dx / dist) * rep
        const fy = (dy / dist) * rep
        a.vx += fx
        a.vy += fy
        b.vx -= fx
        b.vy -= fy
      }
    }
    // Attraction along edges
    for (const e of edges) {
      const a = pos.get(e.source)
      const b = pos.get(e.target)
      if (!a || !b) continue
      const dx = b.x - a.x
      const dy = b.y - a.y
      const dist = Math.sqrt(dx * dx + dy * dy) || 0.01
      const attr = (dist * dist) / k
      const fx = (dx / dist) * attr
      const fy = (dy / dist) * attr
      a.vx += fx
      a.vy += fy
      b.vx -= fx
      b.vy -= fy
    }
    // Apply with cooling
    for (const id of ids) {
      const p = pos.get(id)!
      p.x += p.vx * t * 0.1
      p.y += p.vy * t * 0.1
      p.vx = 0
      p.vy = 0
    }
  }

  const out = new Map<string, XYPosition>()
  for (const id of ids) {
    const p = pos.get(id)!
    out.set(id, { x: p.x, y: p.y })
  }
  return out
}

/** Rasterize the current canvas to a PNG and trigger a download. */
function exportPng(instance: ReactFlowInstance, graphId: string) {
  const nodes = instance.getNodes()
  const edges = instance.getEdges()
  if (nodes.length === 0) return

  // Compute bounding box in flow coordinates.
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  for (const n of nodes) {
    const w = n.measured?.width ?? 160
    const h = n.measured?.height ?? 70
    minX = Math.min(minX, n.position.x)
    minY = Math.min(minY, n.position.y)
    maxX = Math.max(maxX, n.position.x + w)
    maxY = Math.max(maxY, n.position.y + h)
  }
  const pad = 40
  const w = Math.ceil(maxX - minX + pad * 2)
  const h = Math.ceil(maxY - minY + pad * 2)
  const canvas = document.createElement('canvas')
  const scale = 2
  canvas.width = w * scale
  canvas.height = h * scale
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  ctx.scale(scale, scale)
  ctx.fillStyle = '#0d1117'
  ctx.fillRect(0, 0, w, h)

  const tx = (x: number) => x - minX + pad
  const ty = (y: number) => y - minY + pad

  // Edges
  ctx.lineWidth = 2
  for (const e of edges) {
    const a = nodes.find((n) => n.id === e.source)
    const b = nodes.find((n) => n.id === e.target)
    if (!a || !b) continue
    const aw = a.measured?.width ?? 160
    const ah = a.measured?.height ?? 70
    const bw = b.measured?.width ?? 160
    const bh = b.measured?.height ?? 70
    const d = (e.data ?? {}) as CanvasEdgeData
    const et = (d as { __edgeType?: CanvasEdgeType }).__edgeType ?? 'relatesEdge'
    const colors: Record<CanvasEdgeType, string> = {
      supportsEdge: '#10b981',
      contradictsEdge: '#ef4444',
      dependsEdge: '#3b82f6',
      relatesEdge: '#94a3b8',
    }
    ctx.strokeStyle = colors[et]
    ctx.setLineDash(et === 'contradictsEdge' ? [8, 4] : et === 'relatesEdge' ? [2, 4] : [])
    ctx.beginPath()
    ctx.moveTo(tx(a.position.x + aw / 2), ty(a.position.y + ah / 2))
    ctx.lineTo(tx(b.position.x + bw / 2), ty(b.position.y + bh / 2))
    ctx.stroke()
  }
  ctx.setLineDash([])

  // Nodes
  for (const n of nodes) {
    const nw = n.measured?.width ?? 160
    const nh = n.measured?.height ?? 70
    const d = (n.data ?? {}) as CanvasNodeData
    const x = tx(n.position.x)
    const y = ty(n.position.y)
    ctx.fillStyle = '#1e293b'
    ctx.strokeStyle = '#6366f1'
    ctx.lineWidth = 2
    ctx.beginPath()
    ;(ctx as unknown as { roundRect: (x: number, y: number, w: number, h: number, r: number) => void }).roundRect(x, y, nw, nh, 8)
    ctx.fill()
    ctx.stroke()
    ctx.fillStyle = '#e2e8f0'
    ctx.font = '13px Inter, sans-serif'
    ctx.fillText(String(d.label ?? n.id), x + 10, y + 22)
  }

  canvas.toBlob((blob) => {
    if (!blob) return
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `canvas-${graphId.slice(0, 12)}-${nodes.length}n.png`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }, 'image/png')
}

interface AddPrompt {
  position: XYPosition
  kind: NodeKind
  label: string
}

export function CanvasSurface() {
  const { currentGraph, selectNode, setView } = useStore()

  const [nodes, setNodes] = useState<FlowNode[]>([])
  const [edges, setEdges] = useState<FlowEdge[]>([])
  const [locked, setLocked] = useState(false)
  const [addPrompt, setAddPrompt] = useState<AddPrompt | null>(null)
  const [ephemeralSeq, setEphemeralSeq] = useState(0)

  const instanceRef = useRef<ReactFlowInstance | null>(null)
  const seededGraphId = useRef<string | null>(null)

  /** Build flow nodes/edges from a CogGraph. */
  const seedFromGraph = useCallback((graph: CogGraph) => {
    const layout = defaultLayout(graph.nodes)
    const flowNodes: FlowNode[] = graph.nodes.map((n: CogNode) => {
      const ep = (n as unknown as { epistemic_state?: string }).epistemic_state ?? 'observed'
      const data: CanvasNodeData = {
        label: n.label,
        kind: n.kind,
        confidence: n.confidence,
        epistemicState: ep as CanvasNodeData['epistemicState'],
        node: n,
      }
      return {
        id: n.id,
        type: toCanvasNodeType(n.kind),
        position: layout.get(n.id) ?? { x: 0, y: 0 },
        data,
      }
    })
    const flowEdges: FlowEdge[] = graph.edges.map((e: CogEdge) => {
      const data: CanvasEdgeData & { __edgeType: CanvasEdgeType } = {
        kind: e.kind,
        confidence: e.confidence,
        __edgeType: toCanvasEdgeType(e.kind),
      }
      return {
        id: e.id,
        source: e.src,
        target: e.dst,
        type: toCanvasEdgeType(e.kind),
        data,
      }
    })
    setNodes(flowNodes)
    setEdges(flowEdges)
  }, [])

  // Sync from the store: seed whenever the loaded graph id changes.
  useEffect(() => {
    if (!currentGraph) {
      setNodes([])
      setEdges([])
      seededGraphId.current = null
      return
    }
    if (seededGraphId.current === currentGraph.id) return
    seededGraphId.current = currentGraph.id
    seedFromGraph(currentGraph)
  }, [currentGraph, seedFromGraph])

  const onNodesChange = useCallback(
    (changes: Parameters<typeof applyNodeChanges>[0]) =>
      setNodes((nds) => applyNodeChanges(changes, nds)),
    [],
  )
  const onEdgesChange = useCallback(
    (changes: Parameters<typeof applyEdgeChanges>[0]) =>
      setEdges((eds) => applyEdgeChanges(changes, eds)),
    [],
  )

  const onConnect: OnConnect = useCallback((connection: Connection) => {
    const kind = 'relates_to'
    const data: CanvasEdgeData & { __edgeType: CanvasEdgeType } = {
      kind,
      confidence: 0.5,
      __edgeType: toCanvasEdgeType(kind),
    }
    setEdges((eds) =>
      addEdge(
        {
          ...connection,
          id: `e-eph-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          type: toCanvasEdgeType(kind),
          data,
        },
        eds,
      ),
    )
  }, [])

  const onNodeClick: NodeMouseHandler = useCallback(
    (_e, node) => {
      const d = node.data as CanvasNodeData
      if (d.node) selectNode(d.node)
    },
    [selectNode],
  )

  const onEdgeClick: EdgeMouseHandler = useCallback(() => {}, [])

  /** Add an ephemeral node at a given flow position. */
  const addNodeAt = useCallback(
    (kind: NodeKind, label: string, position: XYPosition) => {
      setEphemeralSeq((s) => {
        const id = `n-eph-${Date.now()}-${s}`
        const data: CanvasNodeData = {
          label,
          kind,
          confidence: 0.5,
          epistemicState: 'inferred',
          ephemeral: true,
        }
        setNodes((nds) =>
          nds.concat({
            id,
            type: toCanvasNodeType(kind),
            position,
            data,
          }),
        )
        return s + 1
      })
    },
    [],
  )

  /** Toolbar "Add" — place near viewport center. */
  const handleToolbarAdd = useCallback(
    (kind: NodeKind, label: string) => {
      const inst = instanceRef.current
      let position: XYPosition = { x: 200, y: 200 }
      if (inst) {
        position = inst.screenToFlowPosition({
          x: window.innerWidth / 2,
          y: window.innerHeight / 2,
        })
      }
      addNodeAt(kind, label, position)
    },
    [addNodeAt],
  )

  /** Double-click the pane to open an inline add-node prompt. */
  const onCanvasDoubleClick = useCallback(
    (event: React.MouseEvent) => {
      const inst = instanceRef.current
      if (!inst || locked) return
      // Only trigger when the bare pane (not a node/handle) is double-clicked.
      const target = event.target as HTMLElement
      if (!target.classList.contains('react-flow__pane')) return
      const position = inst.screenToFlowPosition({ x: event.clientX, y: event.clientY })
      setAddPrompt({ position, kind: 'concept', label: '' })
    },
    [locked],
  )

  const confirmAddPrompt = useCallback(() => {
    if (!addPrompt) return
    const label = addPrompt.label.trim() || `New ${addPrompt.kind}`
    addNodeAt(addPrompt.kind, label, addPrompt.position)
    setAddPrompt(null)
  }, [addPrompt, addNodeAt])

  /** Force-directed auto-layout of the current nodes. */
  const handleAutoLayout = useCallback(() => {
    setNodes((nds) => {
      if (nds.length === 0) return nds
      const positions = forceLayout(nds, edges, 160)
      const next = nds.map((n) => ({
        ...n,
        position: positions.get(n.id) ?? n.position,
      }))
      setTimeout(() => instanceRef.current?.fitView({ padding: 0.2 }), 50)
      return next
    })
  }, [edges])

  const handleFitView = useCallback(() => {
    instanceRef.current?.fitView({ padding: 0.2 })
  }, [])

  const handleExportPng = useCallback(() => {
    if (instanceRef.current) {
      exportPng(instanceRef.current, currentGraph?.id ?? 'canvas')
    }
  }, [currentGraph])

  const handleToggleLock = useCallback(() => setLocked((l) => !l), [])

  // Theme-aware minimap/background color.
  const [bgColor, setBgColor] = useState('#0d1117')
  useEffect(() => {
    const update = () => {
      const c = getComputedStyle(document.documentElement)
        .getPropertyValue('--graph-bg')
        .trim()
      if (c) setBgColor(c)
    }
    update()
    const obs = new MutationObserver(update)
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    return () => obs.disconnect()
  }, [])

  const nodeColor = useCallback((n: FlowNode) => {
    const d = n.data as CanvasNodeData
    const colors: Record<string, string> = {
      concept: '#6366f1',
      claim: '#ec4899',
      evidence: '#84cc16',
    }
    return colors[d.kind] ?? '#64748b'
  }, [])

  const hasContent = nodes.length > 0

  const emptyState = useMemo(
    () => (
      <div className="canvas-empty">
        <EmptyCanvas onGoToGraph={() => setView('graph')} />
      </div>
    ),
    [setView],
  )

  return (
    <div className="pane canvas-pane">
      <div className="pane-header">
        <h2>Canvas</h2>
        <span className="badge">{`${nodes.length} nodes`}</span>
        <span className="badge">{`${edges.length} edges`}</span>
        {locked && <span className="badge warning">locked</span>}
      </div>

      <CanvasToolbar
        onAddNode={handleToolbarAdd}
        onAutoLayout={handleAutoLayout}
        onExportPng={handleExportPng}
        onFitView={handleFitView}
        locked={locked}
        onToggleLock={handleToggleLock}
      />

      <div
        className="pane-body canvas-body"
        role="region"
        aria-label="Canvas surface — double-click to add a node, drag to arrange"
        onDoubleClick={onCanvasDoubleClick}
      >
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onConnect={onConnect}
          onNodeClick={onNodeClick}
          onEdgeClick={onEdgeClick}
          nodeTypes={nodeTypes}
          edgeTypes={edgeTypes}
          nodesDraggable={!locked}
          nodesConnectable={!locked}
          edgesFocusable={!locked}
          fitView
          minZoom={0.1}
          maxZoom={3}
          selectionOnDrag
          panOnDrag={false}
          deleteKeyCode={['Delete', 'Backspace']}
          multiSelectionKeyCode={['Shift', 'Meta']}
          proOptions={{ hideAttribution: true }}
          onInit={(inst) => {
            instanceRef.current = inst
          }}
        >
          <Background color={bgColor} gap={20} />
          <Controls showInteractive={!locked} />
          <MiniMap
            nodeColor={nodeColor}
            maskColor="rgba(0,0,0,0.25)"
            pannable
            zoomable
          />
          <Panel position="top-right">
            <button
              className="btn btn-sm canvas-fit-btn"
              onClick={handleFitView}
              aria-label="Fit canvas to view"
              title="Zoom to fit"
            >
              Fit
            </button>
          </Panel>
        </ReactFlow>

        {!hasContent && emptyState}

        {addPrompt && (
          <div
            className="canvas-add-prompt"
            style={{ left: 0, top: 0 }}
            role="dialog"
            aria-label="Add node"
          >
            <input
              type="text"
              className="input"
              placeholder="Label…"
              autoFocus
              value={addPrompt.label}
              onChange={(e) =>
                setAddPrompt({ ...addPrompt, label: e.target.value })
              }
              onKeyDown={(e) => {
                if (e.key === 'Enter') confirmAddPrompt()
                if (e.key === 'Escape') setAddPrompt(null)
              }}
              aria-label="Node label"
            />
            <select
              className="select"
              value={addPrompt.kind}
              onChange={(e) =>
                setAddPrompt({ ...addPrompt, kind: e.target.value as NodeKind })
              }
              aria-label="Node kind"
            >
              {ADDABLE_KINDS.map((k) => (
                <option key={k} value={k}>{k}</option>
              ))}
            </select>
            <button className="btn btn-sm" onClick={confirmAddPrompt}>
              Add
            </button>
            <button
              className="btn btn-sm"
              onClick={() => setAddPrompt(null)}
              aria-label="Cancel add node"
            >
              Cancel
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

// Re-export Handle/Position so consumers can compose if needed.
export { Handle, Position }

/** Graph pane — interactive React Flow visualization of the CogGraph.
 *
 * Core truth: extraction quality is never ground truth. Nodes show
 * epistemic state (observed/inferred/superseded/retracted) and confidence
 * visually. Provenance is accessible via node selection.
 *
 * Search/filter: text search by label/content, filter by kind, epistemic
 * state, and confidence threshold. Non-matching nodes are dimmed, not
 * hidden, so graph structure remains visible.
 */

import { useCallback, useMemo, useState, useEffect, useRef } from 'react'
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  type Node as FlowNode,
  type Edge as FlowEdge,
  type NodeMouseHandler,
  type OnSelectionChangeParams,
  type Viewport as FlowViewport,
  Position,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { RefreshCw, Loader2 } from 'lucide-react'
import { useStore } from '../store'
import type { Node, NodeKind, EdgeKind } from '../types'
import { EmptyGraph } from './empty-states/EmptyGraph'
import { GraphOperations } from './GraphOperations'
import {
  useVirtualization,
  type VirtualizableNode,
  type ViewportBounds,
} from '../hooks/useVirtualization'

export const NODE_COLORS: Record<NodeKind, string> = {
  concept: '#6366f1',
  claim: '#ec4899',
  entity: '#14b8a6',
  system: '#f59e0b',
  component: '#f97316',
  metric: '#10b981',
  method: '#3b82f6',
  tool: '#8b5cf6',
  risk: '#ef4444',
  decision: '#06b6d4',
  question: '#a855f7',
  evidence: '#84cc16',
  assumption: '#f43f5e',
  tradeoff: '#eab308',
  topic: '#6366f1',
  other: '#64748b',
}

const EDGE_COLORS: Record<EdgeKind, string> = {
  depends_on: '#6366f1',
  implements: '#3b82f6',
  causes: '#f97316',
  requires: '#f59e0b',
  contradicts: '#ef4444',
  supports: '#10b981',
  relates_to: '#64748b',
  part_of: '#8b5cf6',
  derives_from: '#a855f7',
  produces: '#10b981',
  enables: '#06b6d4',
  hinders: '#f43f5e',
  alternative_to: '#eab308',
  precedes: '#94a3b8',
  evaluates: '#ec4899',
  answers: '#84cc16',
  assumes: '#f43f5e',
}

const ALL_KINDS: NodeKind[] = [
  'concept', 'claim', 'entity', 'system', 'component', 'metric',
  'method', 'tool', 'risk', 'decision', 'question', 'evidence',
  'assumption', 'tradeoff', 'topic', 'other',
]

const EPISTEMIC_STATES = ['observed', 'inferred', 'superseded', 'retracted'] as const

// Approximate rendered size of a cog-node, used for viewport culling. Kept
// slightly larger than the layout cell so the buffer catches nodes that are
// partially visible.
const VIRTUAL_NODE_WIDTH = 180
const VIRTUAL_NODE_HEIGHT = 70

function layoutNodes(nodes: Node[]): Map<string, { x: number; y: number }> {
  const positions = new Map<string, { x: number; y: number }>()
  if (nodes.length === 0) return positions

  // For large graphs (>500 nodes), use a dense grid — O(n) and fast
  if (nodes.length > 500) {
    const cols = Math.ceil(Math.sqrt(nodes.length))
    const cellW = 120
    const cellH = 60
    nodes.forEach((node, i) => {
      const col = i % cols
      const row = Math.floor(i / cols)
      positions.set(node.id, {
        x: col * cellW + 20,
        y: row * cellH + 20,
      })
    })
    return positions
  }

  // For normal graphs, group by kind in columns
  const groups = new Map<string, Node[]>()
  for (const node of nodes) {
    const group = groups.get(node.kind) || []
    group.push(node)
    groups.set(node.kind, group)
  }

  const colWidth = 220
  const rowHeight = 80
  const startY = 50
  let col = 0

  for (const [, groupNodes] of groups) {
    groupNodes.forEach((node, i) => {
      positions.set(node.id, {
        x: col * colWidth + 50,
        y: startY + i * rowHeight,
      })
    })
    col++
  }

  return positions
}

interface GraphPaneProps {
  loading?: boolean
}

export function GraphPane({ loading }: GraphPaneProps) {
  const { currentGraph, selectedNode, selectNode, setSelectedNodes, graphVersions, loadGraphVersion, focusedNodeId, searchNodeIds, setView, syncToDoc, syncing } = useStore()

  // Search/filter state
  const [searchText, setSearchText] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [kindFilter, setKindFilter] = useState<NodeKind | 'all'>('all')
  const [epistemicFilter, setEpistemicFilter] = useState<string>('all')
  const [minConfidence, setMinConfidence] = useState(0)
  const graphSearchRef = useRef<HTMLInputElement>(null)

  // Press g to focus graph search
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const active = document.activeElement
      if (active && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA' || active.tagName === 'SELECT')) {
        return
      }
      if (e.key === 'g' && currentGraph) {
        e.preventDefault()
        graphSearchRef.current?.focus()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [currentGraph])

  // Debounce search input to avoid re-rendering large graphs on every keystroke
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(searchText), 150)
    return () => clearTimeout(timer)
  }, [searchText])

  // Read graph background color from CSS variable (theme-aware)
  const [graphBgColor, setGraphBgColor] = useState('#0d1117')
  useEffect(() => {
    const updateColor = () => {
      const color = getComputedStyle(document.documentElement).getPropertyValue('--graph-bg').trim()
      if (color) setGraphBgColor(color)
    }
    updateColor()
    const observer = new MutationObserver(updateColor)
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    return () => observer.disconnect()
  }, [])

  // --- Viewport virtualization ---
  // Track the React Flow viewport (pan/zoom) and the canvas container size so
  // we can cull nodes that fall outside the visible region. Until a real
  // container size is measured, useVirtualization disables culling and
  // renders every node (safe default for first paint and for tests where
  // ResizeObserver is a no-op).
  const [flowViewport, setFlowViewport] = useState<FlowViewport>({ x: 0, y: 0, zoom: 1 })
  const [containerSize, setContainerSize] = useState({ width: 0, height: 0 })
  const graphBodyRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = graphBodyRef.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const measure = () => {
      const rect = el.getBoundingClientRect()
      setContainerSize({ width: rect.width, height: rect.height })
    }
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [currentGraph])

  // Filter logic — dim non-matching nodes, don't hide them
  const matchesFilter = useCallback((node: Node): boolean => {
    if (debouncedSearch) {
      const q = debouncedSearch.toLowerCase()
      if (!node.label.toLowerCase().includes(q) && !node.content.toLowerCase().includes(q)) {
        return false
      }
    }
    if (kindFilter !== 'all' && node.kind !== kindFilter) return false
    if (epistemicFilter !== 'all') {
      const ep = (node as any).epistemic_state || 'observed'
      if (ep !== epistemicFilter) return false
    }
    if (node.confidence < minConfidence) return false
    return true
  }, [debouncedSearch, kindFilter, epistemicFilter, minConfidence])

  const filteredNodeIds = useMemo(() => {
    if (!currentGraph) return new Set<string>()
    const ids = new Set<string>()
    for (const node of currentGraph.nodes) {
      if (matchesFilter(node)) ids.add(node.id)
    }
    return ids
  }, [currentGraph, matchesFilter, debouncedSearch, kindFilter, epistemicFilter, minConfidence])

  const hasActiveFilter = debouncedSearch || kindFilter !== 'all' || epistemicFilter !== 'all' || minConfidence > 0

  // Compute neighborhood set when focused on a node
  const neighborhoodIds = useMemo(() => {
    if (!focusedNodeId || !currentGraph) return null
    const ids = new Set<string>([focusedNodeId])
    for (const edge of currentGraph.edges) {
      if (edge.src === focusedNodeId) ids.add(edge.dst)
      if (edge.dst === focusedNodeId) ids.add(edge.src)
    }
    return ids
  }, [focusedNodeId, currentGraph])

  // Layout positions for every node (computed once per graph).
  const positions = useMemo(() => {
    if (!currentGraph) return new Map<string, { x: number; y: number }>()
    return layoutNodes(currentGraph.nodes)
  }, [currentGraph])

  // Convert the React Flow viewport (screen-space pan/zoom) into a
  // rectangle in graph coordinates: the visible region of the canvas.
  const viewportBounds: ViewportBounds = useMemo(() => {
    const zoom = flowViewport.zoom || 1
    return {
      scrollX: -flowViewport.x / zoom,
      scrollY: -flowViewport.y / zoom,
      width: containerSize.width / zoom,
      height: containerSize.height / zoom,
    }
  }, [flowViewport, containerSize])

  // Positioned nodes feed the virtualization hook. Node size is approximated
  // by the layout cell size so culling matches the rendered bounding boxes.
  const positionedNodes: VirtualizableNode[] = useMemo(() => {
    if (!currentGraph) return []
    return currentGraph.nodes.map((node) => ({
      id: node.id,
      position: positions.get(node.id) || { x: 0, y: 0 },
      width: VIRTUAL_NODE_WIDTH,
      height: VIRTUAL_NODE_HEIGHT,
    }))
  }, [currentGraph, positions])

  const { visibleNodes: virtualizedNodes, totalCount: virtualTotal, visibleCount: virtualVisible } =
    useVirtualization(positionedNodes, viewportBounds, {
      nodeWidth: VIRTUAL_NODE_WIDTH,
      nodeHeight: VIRTUAL_NODE_HEIGHT,
    })

  // Set of node ids currently within the buffered viewport (for edge culling).
  const visibleNodeIds = useMemo(
    () => new Set(virtualizedNodes.map((n) => n.id)),
    [virtualizedNodes],
  )

  const flowNodes: FlowNode[] = useMemo(() => {
    if (!currentGraph) return []
    return virtualizedNodes.map((vnode) => {
      const node = currentGraph.nodes.find((n) => n.id === vnode.id)!
      const epState = (node as any).epistemic_state || 'observed'
      const matchesFilter = !hasActiveFilter || filteredNodeIds.has(node.id)
      const matchesFocus = !neighborhoodIds || neighborhoodIds.has(node.id)
      const visible = matchesFilter && matchesFocus
      return {
        id: node.id,
        type: 'cogNode',
        position: vnode.position,
        data: {
          label: node.label,
          kind: node.kind,
          confidence: node.confidence,
          epistemic_state: epState,
          node,
          dimmed: !visible,
          searchMatch: searchNodeIds?.has(node.id) || false,
        },
        sourcePosition: Position.Right,
        targetPosition: Position.Left,
        selected: selectedNode?.id === node.id,
        hidden: false,
        style: { opacity: visible ? 1 : 0.15 },
      }
    })
  }, [currentGraph, virtualizedNodes, selectedNode, hasActiveFilter, filteredNodeIds, neighborhoodIds])

  const flowEdges: FlowEdge[] = useMemo(() => {
    if (!currentGraph) return []
    return currentGraph.edges.flatMap((edge) => {
      // Cull edges whose endpoints are outside the virtualized viewport.
      if (!visibleNodeIds.has(edge.src) || !visibleNodeIds.has(edge.dst)) return []
      const bothVisibleFilter = !hasActiveFilter || (filteredNodeIds.has(edge.src) && filteredNodeIds.has(edge.dst))
      const bothVisibleFocus = !neighborhoodIds || (neighborhoodIds.has(edge.src) && neighborhoodIds.has(edge.dst))
      const bothVisible = bothVisibleFilter && bothVisibleFocus
      return {
        id: edge.id,
        source: edge.src,
        target: edge.dst,
        label: edge.kind.replace(/_/g, ' '),
        animated: edge.kind === 'depends_on' || edge.kind === 'contradicts',
        type: edge.kind === 'contradicts' ? 'straight' : 'default',
        style: {
          stroke: EDGE_COLORS[edge.kind] || '#94a3b8',
          strokeWidth:
            edge.kind === 'contradicts' ? 3 :
            edge.kind === 'depends_on' ? 2.5 :
            edge.kind === 'supports' || edge.kind === 'implements' ? 2 :
            edge.kind === 'relates_to' ? 1 :
            1.5,
          opacity: bothVisible ? 1 : 0.05,
          strokeDasharray: edge.kind === 'relates_to' ? '4 4' : undefined,
        },
        labelStyle: {
          fontSize: 10,
          fill: 'var(--text-faint)',
          fontWeight: edge.kind === 'contradicts' ? 600 : 400,
        },
        labelBgStyle: {
          fill: 'var(--bg-panel)',
          fillOpacity: 0.8,
        },
      }
    })
  }, [currentGraph, visibleNodeIds, hasActiveFilter, filteredNodeIds, neighborhoodIds])

  const onNodeClick: NodeMouseHandler = useCallback(
    (_event, node) => {
      const cogNode = node.data?.node as Node | undefined
      if (cogNode) {
        selectNode(cogNode)
      }
    },
    [selectNode]
  )

  // Multi-select: React Flow reports selected nodes via onSelectionChange.
  // We map the selected Flow nodes back to CogGraph nodes and store them.
  const onSelectionChange = useCallback(
    (params: OnSelectionChangeParams) => {
      if (!currentGraph) {
        setSelectedNodes([])
        return
      }
      const selectedIds = new Set(params.nodes.map((n) => n.id))
      const cogNodes = currentGraph.nodes.filter((n) => selectedIds.has(n.id))
      setSelectedNodes(cogNodes)
    },
    [currentGraph, setSelectedNodes]
  )

  const clearFilters = useCallback(() => {
    setSearchText('')
    setDebouncedSearch('')
    setKindFilter('all')
    setEpistemicFilter('all')
    setMinConfidence(0)
  }, [])

  const handleExport = useCallback(() => {
    if (!currentGraph) return
    const json = JSON.stringify(currentGraph, null, 2)
    const blob = new Blob([json], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `graph-${currentGraph.id.slice(0, 12)}-${currentGraph.node_count}n.json`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }, [currentGraph])

  // Keyboard navigation: Escape deselects (global), Tab cycles nodes (only when graph body focused)
  useEffect(() => {
    if (!currentGraph || currentGraph.nodes.length === 0) return

    const handler = (e: KeyboardEvent) => {
      // Escape always works (deselects) unless typing in an input
      const active = document.activeElement
      const inInput = active && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA' || active.tagName === 'SELECT')

      if (e.key === 'Escape') {
        if (selectedNode && !inInput) {
          e.preventDefault()
          selectNode(null)
        }
        return
      }

      // Tab only cycles nodes when the graph body itself has focus
      // (not when an input, button, or other control is focused)
      if (e.key === 'Tab' && !inInput) {
        const graphBody = graphBodyRef.current
        if (!graphBody || !graphBody.contains(document.activeElement)) return
        e.preventDefault()
        const nodes = currentGraph.nodes
        if (nodes.length === 0) return
        if (!selectedNode) {
          selectNode(nodes[0])
          return
        }
        const currentIdx = nodes.findIndex((n) => n.id === selectedNode.id)
        const nextIdx = e.shiftKey
          ? (currentIdx - 1 + nodes.length) % nodes.length
          : (currentIdx + 1) % nodes.length
        selectNode(nodes[nextIdx])
      }
    }

    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [currentGraph, selectedNode, selectNode])

  // Collect kinds present in the graph for the legend (must be before early returns)
  const kindsInGraph = useMemo(() => {
    const kinds = new Set<NodeKind>()
    if (currentGraph) {
      for (const node of currentGraph.nodes) {
        kinds.add(node.kind)
      }
    }
    return kinds
  }, [currentGraph])

  // Graph statistics (must be before early returns)
  const stats = useMemo(() => {
    if (!currentGraph) return null
    const kindCounts = new Map<string, number>()
    const epCounts = new Map<string, number>()
    let confSum = 0
    let highConf = 0
    let midConf = 0
    let lowConf = 0
    for (const node of currentGraph.nodes) {
      kindCounts.set(node.kind, (kindCounts.get(node.kind) || 0) + 1)
      const ep = (node as any).epistemic_state || 'observed'
      epCounts.set(ep, (epCounts.get(ep) || 0) + 1)
      confSum += node.confidence
      if (node.confidence >= 0.7) highConf++
      else if (node.confidence >= 0.4) midConf++
      else lowConf++
    }
    return {
      kindCounts,
      epCounts,
      avgConfidence: currentGraph.nodes.length > 0 ? confSum / currentGraph.nodes.length : 0,
      highConf,
      midConf,
      lowConf,
    }
  }, [currentGraph])

  if (loading && !currentGraph) {
    return (
      <div className="pane graph-pane">
        <div className="pane-header">
          <h2>Cognitive Graph</h2>
        </div>
        <div className="pane-body loading" role="status" aria-live="polite">
          <div className="spinner" />
          <p>Loading graph…</p>
        </div>
      </div>
    )
  }

  if (!currentGraph || currentGraph.nodes.length === 0) {
    return (
      <div className="pane graph-pane">
        <div className="pane-header">
          <h2>Cognitive Graph</h2>
        </div>
        <div className="pane-body empty">
          <EmptyGraph onIngest={() => setView('document')} />
        </div>
      </div>
    )
  }

  const matchCount = hasActiveFilter ? filteredNodeIds.size : currentGraph.node_count

  return (
    <div className="pane graph-pane">
      <div className="pane-header">
        <h2>Cognitive Graph</h2>
        <span className="badge">{currentGraph.node_count} nodes</span>
        <span className="badge">{currentGraph.edge_count} edges</span>
        {currentGraph.meta?.model && <span className="badge">{currentGraph.meta.model}</span>}
        {currentGraph.node_count > 500 && (
          <span className="badge warning" title="Large graph — using grid layout for performance">
            large
          </span>
        )}
        {hasActiveFilter && (
          <span className="badge" style={{ background: 'rgba(99,102,241,0.2)', color: 'var(--primary)' }}>
            {matchCount} match{matchCount !== 1 ? 'es' : ''}
          </span>
        )}
        {virtualVisible < virtualTotal && (
          <span
            className="badge"
            title="Viewport virtualization — only nodes in the visible region are rendered"
          >
            Showing {virtualVisible} of {virtualTotal} nodes
          </span>
        )}
        {focusedNodeId && (
          <span className="badge" style={{ background: 'rgba(245,158,11,0.2)', color: 'var(--warning)' }}>
            focused
          </span>
        )}
        {graphVersions.length > 1 && (
          <select
            className="select version-selector"
            value={currentGraph.id}
            onChange={(e) => loadGraphVersion(e.target.value)}
            aria-label="Select graph version"
            title="Switch to a historical graph version"
          >
            {graphVersions.map((v) => (
              <option key={v.graph_id} value={v.graph_id}>
                {v.timestamp.slice(0, 19)} ({v.node_count}n, {v.edge_count}e)
              </option>
            ))}
          </select>
        )}
      </div>

      {/* Search/filter toolbar */}
      <div className="graph-toolbar">
        <input
          ref={graphSearchRef}
          type="text"
          className="input graph-search"
          placeholder="Search nodes…  (press g)"
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
          aria-label="Search nodes by label or content"
        />
        <select
          className="select graph-filter"
          value={kindFilter}
          onChange={(e) => setKindFilter(e.target.value as NodeKind | 'all')}
          aria-label="Filter by node kind"
        >
          <option value="all">All kinds</option>
          {ALL_KINDS.map((k) => (
            <option key={k} value={k}>{k}</option>
          ))}
        </select>
        <select
          className="select graph-filter"
          value={epistemicFilter}
          onChange={(e) => setEpistemicFilter(e.target.value)}
          aria-label="Filter by epistemic state"
        >
          <option value="all">All states</option>
          {EPISTEMIC_STATES.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
        <select
          className="select graph-filter"
          value={minConfidence}
          onChange={(e) => setMinConfidence(Number(e.target.value))}
          aria-label="Minimum confidence"
        >
          <option value={0}>Any confidence</option>
          <option value={0.3}>≥30%</option>
          <option value={0.5}>≥50%</option>
          <option value={0.7}>≥70%</option>
          <option value={0.9}>≥90%</option>
        </select>
        {hasActiveFilter && (
          <button className="btn btn-sm" onClick={clearFilters} aria-label="Clear filters">
            Clear
          </button>
        )}
        <button
          className="btn btn-sm"
          onClick={handleExport}
          aria-label="Export graph as JSON"
          title="Download graph as JSON"
        >
          Export
        </button>
        <button
          className="btn btn-sm"
          onClick={syncToDoc}
          disabled={syncing}
          aria-label="Sync to document"
          title="Sync graph back to document"
        >
          {syncing ? (
            <Loader2 size={12} className="spin" />
          ) : (
            <RefreshCw size={12} />
          )}{' '}
          Sync to doc
        </button>
      </div>

      <div className="pane-body graph-body" ref={graphBodyRef} tabIndex={0} role="region" aria-label="Cognitive graph canvas — press Tab to cycle nodes, Escape to deselect">
        <ReactFlow
          nodes={flowNodes}
          edges={flowEdges}
          onNodeClick={onNodeClick}
          onSelectionChange={onSelectionChange}
          onViewportChange={setFlowViewport}
          nodeTypes={nodeTypes}
          fitView
          minZoom={0.1}
          maxZoom={3}
          proOptions={{ hideAttribution: true }}
          multiSelectionKeyCode="shift"
        >
          <Background color={graphBgColor} gap={20} />
          <Controls />
          <MiniMap
            nodeColor={(node) => {
              const dimmed = node.data?.dimmed
              if (dimmed) return '#1e293b'
              return NODE_COLORS[node.data?.kind as NodeKind] || '#64748b'
            }}
            maskColor="rgba(0,0,0,0.2)"
            pannable
            zoomable
          />
        </ReactFlow>
        <GraphOperations />
        <GraphLegend kinds={kindsInGraph} stats={stats} nodeCount={currentGraph.node_count} />
      </div>
    </div>
  )
}

function GraphLegend({
  kinds,
  stats,
  nodeCount,
}: {
  kinds: Set<NodeKind>
  stats: {
    kindCounts: Map<string, number>
    epCounts: Map<string, number>
    avgConfidence: number
    highConf: number
    midConf: number
    lowConf: number
  } | null
  nodeCount: number
}) {
  const [expanded, setExpanded] = useState(false)
  if (kinds.size === 0) return null

  return (
    <div className={`graph-legend ${expanded ? 'expanded' : ''}`}>
      <button
        className="graph-legend-toggle"
        onClick={() => setExpanded(!expanded)}
        aria-label="Toggle legend and stats"
        aria-expanded={expanded}
      >
        Legend &amp; Stats <span aria-hidden="true">{expanded ? '▾' : '▸'}</span>
      </button>
      {expanded && (
        <div className="graph-legend-content">
          {stats && (
            <div className="legend-section">
              <div className="legend-title">Overview</div>
              <div className="legend-stat">
                <span>Avg confidence</span>
                <span className="legend-stat-value" style={{
                  color: stats.avgConfidence >= 0.7 ? 'var(--conf-high)' : stats.avgConfidence >= 0.4 ? 'var(--conf-mid)' : 'var(--conf-low)'
                }}>
                  {(stats.avgConfidence * 100).toFixed(0)}%
                </span>
              </div>
              {/* Confidence distribution bar */}
              <div className="conf-distribution">
                {stats.highConf > 0 && (
                  <div
                    className="conf-bar conf-high"
                    style={{ width: `${(stats.highConf / nodeCount) * 100}%` }}
                    title={`High confidence: ${stats.highConf}`}
                  />
                )}
                {stats.midConf > 0 && (
                  <div
                    className="conf-bar conf-mid"
                    style={{ width: `${(stats.midConf / nodeCount) * 100}%` }}
                    title={`Mid confidence: ${stats.midConf}`}
                  />
                )}
                {stats.lowConf > 0 && (
                  <div
                    className="conf-bar conf-low"
                    style={{ width: `${(stats.lowConf / nodeCount) * 100}%` }}
                    title={`Low confidence: ${stats.lowConf}`}
                  />
                )}
              </div>
              <div className="conf-distribution-labels">
                <span style={{ color: 'var(--conf-high)' }}>{stats.highConf}</span>
                <span style={{ color: 'var(--conf-mid)' }}>{stats.midConf}</span>
                <span style={{ color: 'var(--conf-low)' }}>{stats.lowConf}</span>
              </div>
            </div>
          )}
          <div className="legend-section">
            <div className="legend-title">Node Kinds</div>
            {Array.from(kinds).sort().map((kind) => (
              <div key={kind} className="legend-item">
                <span className="legend-swatch" style={{ background: NODE_COLORS[kind] }} />
                <span className="legend-label">{kind}</span>
                {stats && (
                  <span className="legend-count">{stats.kindCounts.get(kind) || 0}</span>
                )}
              </div>
            ))}
          </div>
          {stats && (
            <div className="legend-section">
              <div className="legend-title">Epistemic States</div>
              {['observed', 'inferred', 'superseded', 'retracted'].map((ep) => {
                const count = stats.epCounts.get(ep) || 0
                if (count === 0) return null
                return (
                  <div key={ep} className="legend-item">
                    <span className={`legend-dot ep-${ep}`} />
                    <span className="legend-label">{ep}</span>
                    <span className="legend-count">{count}</span>
                  </div>
                )
              })}
            </div>
          )}
          <div className="legend-section">
            <div className="legend-title">Confidence</div>
            <div className="legend-item">
              <span className="legend-bar" style={{ background: 'var(--conf-high)' }} />
              <span className="legend-label">≥70%</span>
            </div>
            <div className="legend-item">
              <span className="legend-bar" style={{ background: 'var(--conf-mid)' }} />
              <span className="legend-label">40–69%</span>
            </div>
            <div className="legend-item">
              <span className="legend-bar" style={{ background: 'var(--conf-low)' }} />
              <span className="legend-label">&lt;40%</span>
            </div>
          </div>
          <div className="legend-section">
            <div className="legend-title">Edge Kinds</div>
            <div className="legend-item">
              <span className="legend-line" style={{ background: EDGE_COLORS.contradicts, height: '3px' }} />
              <span className="legend-label">contradicts (thick)</span>
            </div>
            <div className="legend-item">
              <span className="legend-line" style={{ background: EDGE_COLORS.depends_on, height: '2.5px' }} />
              <span className="legend-label">depends on</span>
            </div>
            <div className="legend-item">
              <span className="legend-line" style={{ background: EDGE_COLORS.relates_to, height: '1px' }} />
              <span className="legend-label">relates to (dashed)</span>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

// Custom node type
const nodeTypes = {
  cogNode: CogNodeComponent,
}

function CogNodeComponent({ data }: { data: any }) {
  const node = data.node as Node
  const color = NODE_COLORS[node.kind] || '#64748b'
  const epState = data.epistemic_state || 'observed'
  const confidence = node.confidence
  const confClass = confidence >= 0.7 ? 'high' : confidence >= 0.4 ? 'mid' : 'low'
  const dimmed = data.dimmed
  const searchMatch = data.searchMatch

  return (
    <div
      className={`cog-node ${epState} ${dimmed ? 'dimmed' : ''} ${searchMatch ? 'search-match' : ''}`}
      style={{
        borderColor: color,
      }}
    >
      <div className="cog-node-label" style={{ color }}>
        {data.label}
        <span className={`cog-node-ep ${epState}`} title={`Epistemic state: ${epState}`} />
      </div>
      <div className="cog-node-kind">{node.kind}</div>
      <div className="cog-node-prov">
        {node.provenance.length > 0 ? `${node.provenance.length} source${node.provenance.length > 1 ? 's' : ''}` : 'no provenance'}
        {' · '}
        <span style={{ color: `var(--conf-${confClass})` }}>{(confidence * 100).toFixed(0)}%</span>
      </div>
    </div>
  )
}

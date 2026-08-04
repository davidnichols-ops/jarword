/** GraphFilters — collapsible filter bar for the cognitive graph view.
 *
 * Provides:
 * - Fuzzy text search by node label/content (debounced 200ms)
 * - Multi-select node-kind checkboxes
 * - Confidence threshold slider (0.0 – 1.0)
 * - Multi-select edge-kind checkboxes
 * - Reset button
 *
 * Filter state is persisted to localStorage per project under the key
 * `jarword-graph-filters-{projectId}`. Non-matching nodes/edges are reported
 * to the parent via `onFilteredChange` so the graph can dim them (structure
 * stays visible) rather than remove them entirely.
 *
 * Core truth: extraction quality is never ground truth. Filtering helps a
 * reader reason about subsets of the graph without losing structural context.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { Node, NodeKind, Edge, EdgeKind } from '../types'

// ─── Types ─────────────────────────────────────────────────────────────

export interface GraphFilterState {
  /** Fuzzy search query (label / content). */
  search: string
  /** Selected node kinds. Empty = all kinds. */
  kinds: NodeKind[]
  /** Minimum confidence threshold (0.0 – 1.0). 0 = any confidence. */
  minConfidence: number
  /** Selected edge kinds. Empty = all edge kinds. */
  edgeKinds: EdgeKind[]
}

export interface GraphFilterMatch {
  matchedNodeIds: Set<string>
  matchedEdgeIds: Set<string>
  hasActive: boolean
}

export interface GraphFiltersProps {
  /** Current project id — scopes localStorage persistence. */
  projectId?: string
  /** All nodes in the current graph. */
  nodes: Node[]
  /** All edges in the current graph. */
  edges: Edge[]
  /** Called whenever the filtered node/edge id sets change. */
  onFilteredChange: (match: GraphFilterMatch) => void
  /** Node kinds present in the graph (drives checkbox list). */
  availableKinds?: NodeKind[]
  /** Edge kinds present in the graph (drives checkbox list). */
  availableEdgeKinds?: EdgeKind[]
}

const DEFAULT_FILTERS: GraphFilterState = {
  search: '',
  kinds: [],
  minConfidence: 0,
  edgeKinds: [],
}

const ALL_NODE_KINDS: NodeKind[] = [
  'concept', 'claim', 'entity', 'system', 'component', 'metric',
  'method', 'tool', 'risk', 'decision', 'question', 'evidence',
  'assumption', 'tradeoff', 'topic', 'other',
]

const ALL_EDGE_KINDS: EdgeKind[] = [
  'depends_on', 'implements', 'causes', 'requires', 'contradicts',
  'supports', 'relates_to', 'part_of', 'derives_from', 'produces',
  'enables', 'hinders', 'alternative_to', 'precedes', 'evaluates',
  'answers', 'assumes',
]

const STORAGE_PREFIX = 'jarword-graph-filters-'
const DEBOUNCE_MS = 200

// ─── Fuzzy match ───────────────────────────────────────────────────────

/** Subsequence fuzzy match. A direct substring match short-circuits. */
export function fuzzyMatch(query: string, text: string): boolean {
  const q = query.trim().toLowerCase()
  const t = text.toLowerCase()
  if (!q) return true
  if (t.includes(q)) return true
  let qi = 0
  for (let i = 0; i < t.length && qi < q.length; i++) {
    if (t[i] === q[qi]) qi++
  }
  return qi === q.length
}

// ─── Filter application ────────────────────────────────────────────────

/** Apply filter state to a set of nodes/edges, returning matched id sets. */
export function applyGraphFilters(
  nodes: Node[],
  edges: Edge[],
  filters: GraphFilterState,
): GraphFilterMatch {
  const matchedNodeIds = new Set<string>()
  const hasSearch = filters.search.trim().length > 0
  const hasKinds = filters.kinds.length > 0
  const hasConfidence = filters.minConfidence > 0

  for (const n of nodes) {
    if (hasSearch && !fuzzyMatch(filters.search, n.label) && !fuzzyMatch(filters.search, n.content)) {
      continue
    }
    if (hasKinds && !filters.kinds.includes(n.kind)) continue
    if (hasConfidence && n.confidence < filters.minConfidence) continue
    matchedNodeIds.add(n.id)
  }

  const matchedEdgeIds = new Set<string>()
  const hasEdgeKinds = filters.edgeKinds.length > 0
  for (const e of edges) {
    if (hasEdgeKinds && !filters.edgeKinds.includes(e.kind)) continue
    // Edges are only matched if both endpoints survive the node filters.
    if (!matchedNodeIds.has(e.src) || !matchedNodeIds.has(e.dst)) continue
    matchedEdgeIds.add(e.id)
  }

  const hasActive = hasSearch || hasKinds || hasConfidence || hasEdgeKinds
  return { matchedNodeIds, matchedEdgeIds, hasActive }
}

// ─── Hook: persisted filter state ──────────────────────────────────────

/**
 * Manage graph filter state with per-project localStorage persistence.
 * Returns the current filters, a patch setter, a reset fn, and an active
 * filter count (number of active filter dimensions).
 */
export function useGraphFilters(projectId?: string) {
  const [filters, setFiltersState] = useState<GraphFilterState>(DEFAULT_FILTERS)
  const key = projectId ? `${STORAGE_PREFIX}${projectId}` : null

  // Load persisted filters when the project changes.
  useEffect(() => {
    if (!key) {
      setFiltersState(DEFAULT_FILTERS)
      return
    }
    try {
      const raw = localStorage.getItem(key)
      if (raw) {
        const parsed = JSON.parse(raw) as Partial<GraphFilterState>
        setFiltersState({ ...DEFAULT_FILTERS, ...parsed })
      } else {
        setFiltersState(DEFAULT_FILTERS)
      }
    } catch {
      setFiltersState(DEFAULT_FILTERS)
    }
  }, [key])

  // Persist on change.
  useEffect(() => {
    if (!key) return
    try {
      localStorage.setItem(key, JSON.stringify(filters))
    } catch {
      // Ignore quota / serialization errors.
    }
  }, [key, filters])

  const setFilters = useCallback((patch: Partial<GraphFilterState>) => {
    setFiltersState((prev) => ({ ...prev, ...patch }))
  }, [])

  const reset = useCallback(() => setFiltersState(DEFAULT_FILTERS), [])

  const activeCount = useMemo(() => {
    let n = 0
    if (filters.search.trim()) n++
    if (filters.kinds.length > 0) n++
    if (filters.minConfidence > 0) n++
    if (filters.edgeKinds.length > 0) n++
    return n
  }, [filters])

  const hasActive = activeCount > 0

  return { filters, setFilters, reset, activeCount, hasActive }
}

// ─── Component ─────────────────────────────────────────────────────────

export function GraphFilters({
  projectId,
  nodes,
  edges,
  onFilteredChange,
  availableKinds,
  availableEdgeKinds,
}: GraphFiltersProps) {
  const { filters, setFilters, reset, activeCount, hasActive } = useGraphFilters(projectId)

  // Local input state for the search box (debounced before committing).
  const [searchInput, setSearchInput] = useState(filters.search)
  const [collapsed, setCollapsed] = useState(false)

  // Keep the visible input in sync when filters.search changes externally
  // (e.g. reset). This runs after render; the debounce effect below will
  // no-op because the value is already equal.
  useEffect(() => {
    setSearchInput(filters.search)
  }, [filters.search])

  // Debounce search input → filters.search.
  useEffect(() => {
    const t = setTimeout(() => {
      if (filters.search !== searchInput) setFilters({ search: searchInput })
    }, DEBOUNCE_MS)
    return () => clearTimeout(t)
  }, [searchInput]) // eslint-disable-line react-hooks/exhaustive-deps

  // Compute matched id sets and bubble up to parent.
  const match = useMemo(
    () => applyGraphFilters(nodes, edges, filters),
    [nodes, edges, filters],
  )
  const lastReported = useRef<string>('')
  useEffect(() => {
    const sig = `${match.hasActive}|${[...match.matchedNodeIds].join(',')}|${[...match.matchedEdgeIds].join(',')}`
    if (sig !== lastReported.current) {
      lastReported.current = sig
      onFilteredChange(match)
    }
  }, [match, onFilteredChange])

  const kinds = availableKinds ?? ALL_NODE_KINDS
  const edgeKinds = availableEdgeKinds ?? ALL_EDGE_KINDS

  const toggleKind = useCallback((kind: NodeKind) => {
    setFilters({
      kinds: filters.kinds.includes(kind)
        ? filters.kinds.filter((k) => k !== kind)
        : [...filters.kinds, kind],
    })
  }, [filters.kinds, setFilters])

  const toggleEdgeKind = useCallback((kind: EdgeKind) => {
    setFilters({
      edgeKinds: filters.edgeKinds.includes(kind)
        ? filters.edgeKinds.filter((k) => k !== kind)
        : [...filters.edgeKinds, kind],
    })
  }, [filters.edgeKinds, setFilters])

  const handleReset = useCallback(() => {
    reset()
    setSearchInput('')
  }, [reset])

  return (
    <div className="graph-filters" role="region" aria-label="Graph filters">
      <button
        type="button"
        className="graph-filters-toggle"
        onClick={() => setCollapsed((c) => !c)}
        aria-expanded={!collapsed}
        aria-controls="graph-filters-bar"
        aria-label="Toggle graph filters"
      >
        <span className="graph-filters-toggle-label">Filters</span>
        <span aria-hidden="true">{collapsed ? '▸' : '▾'}</span>
        {activeCount > 0 && (
          <span className="graph-filters-badge" aria-label={`${activeCount} active filter${activeCount !== 1 ? 's' : ''}`}>
            {activeCount}
          </span>
        )}
      </button>

      <div id="graph-filters-bar" className={`graph-filters-bar${collapsed ? ' graph-filters-collapsed' : ''}`}>
        <input
          type="text"
          className="input graph-filters-search"
          placeholder="Fuzzy search nodes…"
          value={searchInput}
          onChange={(e) => setSearchInput(e.target.value)}
          aria-label="Fuzzy search nodes by label or content"
        />

        <fieldset className="graph-filters-kind">
          <legend>Kind</legend>
          {kinds.map((k) => (
            <label key={k} className="graph-filters-check">
              <input
                type="checkbox"
                value={k}
                checked={filters.kinds.includes(k)}
                onChange={() => toggleKind(k)}
                aria-label={`Filter by node kind ${k}`}
              />
              <span>{k}</span>
            </label>
          ))}
        </fieldset>

        <div className="graph-filters-confidence">
          <label htmlFor="graph-filters-confidence-slider">
            Min confidence: <span className="graph-filters-confidence-value">{Math.round(filters.minConfidence * 100)}%</span>
          </label>
          <input
            id="graph-filters-confidence-slider"
            type="range"
            min={0}
            max={1}
            step={0.05}
            value={filters.minConfidence}
            onChange={(e) => setFilters({ minConfidence: Number(e.target.value) })}
            aria-label="Minimum confidence threshold"
          />
        </div>

        <fieldset className="graph-filters-edges">
          <legend>Edge kind</legend>
          {edgeKinds.map((k) => (
            <label key={k} className="graph-filters-check">
              <input
                type="checkbox"
                value={k}
                checked={filters.edgeKinds.includes(k)}
                onChange={() => toggleEdgeKind(k)}
                aria-label={`Filter by edge kind ${k}`}
              />
              <span>{k.replace(/_/g, ' ')}</span>
            </label>
          ))}
        </fieldset>

        <button
          type="button"
          className="btn btn-sm graph-filters-reset"
          onClick={handleReset}
          disabled={!hasActive}
          aria-label="Reset graph filters"
        >
          Reset
        </button>
      </div>
    </div>
  )
}

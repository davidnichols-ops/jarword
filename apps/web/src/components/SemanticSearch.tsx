/**
 * SemanticSearch — semantic search panel for the CogGraph.
 *
 * Lets the user search graph nodes by meaning (not just keyword). Uses
 * the server's embedding index (hash-based fallback by default) to rank
 * nodes by cosine similarity to the query text.
 *
 * Features:
 * - Query input with a search button (Enter also triggers search)
 * - Results list ranked by similarity score, each with a score bar
 * - Filters: node-kind dropdown, min-score slider
 * - Index status indicator (indexed / not indexed) with a Build button
 * - Clicking a result navigates to that graph node (selects + focuses it)
 *
 * The component is designed to live inside the right panel's "Semantic"
 * tab but is self-contained and can be rendered anywhere a projectId +
 * graphId are available.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Search, Sparkles, Database, Loader2 } from 'lucide-react'
import { api, type SemanticSearchResultItem } from '../api/client'
import { useStore } from '../store'
import type { NodeKind } from '../types'

/** All node kinds available as filter options. */
const NODE_KINDS: NodeKind[] = [
  'concept', 'claim', 'entity', 'system', 'component',
  'metric', 'method', 'tool', 'risk', 'decision',
  'question', 'evidence', 'assumption', 'tradeoff',
  'topic', 'other',
]

/** Default top_k returned per search. */
const DEFAULT_TOP_K = 10

/** Convert a raw similarity score (-1..1) to a 0..100 percentage. */
export function scoreToPercent(score: number): number {
  // Cosine similarity ranges from -1 to 1; clamp and rescale to 0–100.
  const clamped = Math.max(0, Math.min(1, score))
  return Math.round(clamped * 100)
}

interface SemanticSearchProps {
  projectId: string | null
  graphId: string | null
}

export function SemanticSearch({ projectId, graphId }: SemanticSearchProps) {
  const currentGraph = useStore((s) => s.currentGraph)
  const selectNode = useStore((s) => s.selectNode)
  const setView = useStore((s) => s.setView)
  const setFocus = useStore((s) => s.setFocus)

  const [query, setQuery] = useState('')
  const [results, setResults] = useState<SemanticSearchResultItem[]>([])
  const [indexed, setIndexed] = useState(false)
  const [loading, setLoading] = useState(false)
  const [building, setBuilding] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [hasSearched, setHasSearched] = useState(false)
  const [kindFilter, setKindFilter] = useState<string>('all')
  const [minScore, setMinScore] = useState(0)

  // Keep a ref to the latest results so the kind filter can re-derive
  // without a refetch.
  const resultsRef = useRef<SemanticSearchResultItem[]>([])
  resultsRef.current = results

  // Reset state when the graph changes.
  useEffect(() => {
    setResults([])
    setIndexed(false)
    setHasSearched(false)
    setError(null)
    setQuery('')
    setKindFilter('all')
    setMinScore(0)
  }, [graphId])

  /** Run a semantic search against the server. */
  const runSearch = useCallback(async () => {
    if (!projectId || !graphId) return
    const trimmed = query.trim()
    if (!trimmed) return
    setLoading(true)
    setError(null)
    setHasSearched(true)
    try {
      const resp = await api.semanticSearch(projectId, graphId, {
        query: trimmed,
        top_k: DEFAULT_TOP_K,
        min_score: 0,
      })
      setResults(resp.results)
      setIndexed(resp.indexed)
    } catch (e) {
      setError((e as Error).message)
      setResults([])
    } finally {
      setLoading(false)
    }
  }, [projectId, graphId, query])

  /** Build (or rebuild) the embedding index for the current graph. */
  const buildIndex = useCallback(async () => {
    if (!projectId || !graphId) return
    setBuilding(true)
    setError(null)
    try {
      await api.buildEmbeddings(projectId, graphId)
      setIndexed(true)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBuilding(false)
    }
  }, [projectId, graphId])

  /** Navigate to a result node in the graph view. */
  const navigateToNode = useCallback(
    (item: SemanticSearchResultItem) => {
      if (!currentGraph) return
      const node = currentGraph.nodes.find((n) => n.id === item.node_id)
      if (node) {
        selectNode(node)
        setView('graph')
        setFocus(item.node_id)
      }
    },
    [currentGraph, selectNode, setView, setFocus],
  )

  // Derive the available node kinds from the current graph so the
  // dropdown only shows kinds that actually exist.
  const availableKinds = useMemo(() => {
    if (!currentGraph) return NODE_KINDS
    const present = new Set(currentGraph.nodes.map((n) => n.kind))
    return NODE_KINDS.filter((k) => present.has(k))
  }, [currentGraph])

  // Client-side filtering on top of the server results: the kind
  // dropdown and min-score slider narrow the displayed list without a
  // round-trip.
  const filteredResults = useMemo(() => {
    return results.filter((r) => {
      if (kindFilter !== 'all' && r.kind !== kindFilter) return false
      if (r.score < minScore / 100) return false
      return true
    })
  }, [results, kindFilter, minScore])

  const canSearch = !!projectId && !!graphId && query.trim().length > 0 && !loading

  // ─── Render ──────────────────────────────────────────────────────────

  if (!projectId || !graphId) {
    return (
      <div className="semantic-search" role="region" aria-label="Semantic search">
        <div className="semantic-search-empty">
          <Sparkles className="semantic-search-empty-icon" size={24} aria-hidden="true" />
          <p>Open a project and graph to search semantically.</p>
        </div>
      </div>
    )
  }

  return (
    <div className="semantic-search" role="region" aria-label="Semantic search">
      {/* Index status indicator */}
      <div className="semantic-search-status" role="status" aria-live="polite">
        <span
          className={`semantic-search-status-dot${indexed ? ' semantic-search-status-dot-indexed' : ''}`}
          aria-hidden="true"
        />
        <span className="semantic-search-status-text">
          {indexed ? 'Index ready' : 'Not indexed'}
        </span>
        <button
          type="button"
          className="semantic-search-build-btn"
          onClick={buildIndex}
          disabled={building}
          aria-label={indexed ? 'Rebuild embedding index' : 'Build embedding index'}
        >
          {building ? (
            <Loader2 className="semantic-search-build-icon semantic-search-spin" size={14} aria-hidden="true" />
          ) : (
            <Database className="semantic-search-build-icon" size={14} aria-hidden="true" />
          )}
          {indexed ? 'Rebuild' : 'Build index'}
        </button>
      </div>

      {/* Query input */}
      <div className="semantic-search-input-row">
        <Search className="semantic-search-input-icon" size={16} aria-hidden="true" />
        <input
          type="text"
          className="semantic-search-input"
          placeholder="Search by meaning…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && canSearch) runSearch()
          }}
          aria-label="Semantic search query"
        />
        <button
          type="button"
          className="semantic-search-go-btn"
          onClick={runSearch}
          disabled={!canSearch}
          aria-label="Run semantic search"
        >
          {loading ? (
            <Loader2 className="semantic-search-spin" size={14} aria-hidden="true" />
          ) : (
            'Search'
          )}
        </button>
      </div>

      {/* Filters */}
      <div className="semantic-search-filters">
        <label className="semantic-search-filter">
          <span className="semantic-search-filter-label">Kind</span>
          <select
            className="semantic-search-kind-select"
            value={kindFilter}
            onChange={(e) => setKindFilter(e.target.value)}
            aria-label="Filter by node kind"
          >
            <option value="all">All kinds</option>
            {availableKinds.map((k) => (
              <option key={k} value={k}>
                {k}
              </option>
            ))}
          </select>
        </label>
        <label className="semantic-search-filter">
          <span className="semantic-search-filter-label">
            Min score: {minScore}%
          </span>
          <input
            type="range"
            className="semantic-search-score-slider"
            min={0}
            max={100}
            step={5}
            value={minScore}
            onChange={(e) => setMinScore(Number(e.target.value))}
            aria-label="Minimum similarity score"
          />
        </label>
      </div>

      {/* Error */}
      {error && (
        <div className="semantic-search-error" role="alert">
          {error}
        </div>
      )}

      {/* Results */}
      <div className="semantic-search-results" role="list" aria-label="Semantic search results">
        {loading && (
          <div className="semantic-search-loading">
            <Loader2 className="semantic-search-spin" size={20} aria-hidden="true" />
            <span>Searching…</span>
          </div>
        )}

        {!loading && hasSearched && filteredResults.length === 0 && (
          <div className="semantic-search-no-results">
            {results.length === 0
              ? 'No matching nodes found.'
              : 'No results match the current filters.'}
          </div>
        )}

        {!loading && !hasSearched && (
          <div className="semantic-search-hint">
            Type a query and press Search to find nodes by meaning.
          </div>
        )}

        {!loading &&
          filteredResults.map((item) => {
            const pct = scoreToPercent(item.score)
            return (
              <button
                key={item.node_id}
                type="button"
                className="semantic-search-result"
                role="listitem"
                onClick={() => navigateToNode(item)}
                aria-label={`Open node ${item.label} in graph (score ${pct}%)`}
              >
                <div className="semantic-search-result-header">
                  <span className="semantic-search-result-label">{item.label}</span>
                  <span className={`semantic-search-result-kind semantic-search-kind-${item.kind}`}>
                    {item.kind}
                  </span>
                </div>
                <div
                  className="semantic-search-score-bar"
                  role="progressbar"
                  aria-valuenow={pct}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label={`Similarity ${pct}%`}
                >
                  <div
                    className="semantic-search-score-fill"
                    style={{ width: `${pct}%` }}
                  />
                </div>
                <div className="semantic-search-result-meta">
                  <span className="semantic-search-result-score">{pct}% match</span>
                </div>
                {item.preview && (
                  <p className="semantic-search-result-preview">{item.preview}</p>
                )}
              </button>
            )
          })}
      </div>
    </div>
  )
}

export default SemanticSearch

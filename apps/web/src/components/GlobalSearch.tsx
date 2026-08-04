/** GlobalSearch — Cmd+Shift+F search across documents and graph.
 *
 * Searches document titles (from the store documents list), document
 * content (via the unified /search API endpoint), graph node labels
 * (from the current graph), and graph node content/excerpts (from the
 * current graph). Results are grouped by type (Documents, Graph Nodes),
 * with the search term highlighted via <mark>.
 *
 * Opens with Cmd+Shift+F (Mac) / Ctrl+Shift+F (Windows), closes with
 * Escape or click outside. Recent searches are persisted to
 * localStorage ('jarword-recent-searches', max 5) and shown when the
 * input is empty.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, type GlobalSearchDocument, type GlobalSearchNode } from '../api/client'
import { useStore } from '../store'
import type { Document, Node } from '../types'
import { useFocusTrap } from '../hooks/useFocusTrap'

/** localStorage key for recent search queries. */
const RECENT_KEY = 'jarword-recent-searches'
/** Maximum number of recent searches to retain. */
const RECENT_MAX = 5
/** Debounce delay (ms) before issuing a search. */
const DEBOUNCE_MS = 300

/** A unified document search result (merged from store + API). */
export interface DocResult {
  id: string
  filename: string
  snippet: string
}

/** A unified graph-node search result (merged from store + API). */
export interface NodeResult {
  id: string
  label: string
  snippet: string
}

/** Read recent searches from localStorage. */
export function loadRecentSearches(): string[] {
  try {
    const raw = localStorage.getItem(RECENT_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed.slice(0, RECENT_MAX) : []
  } catch {
    return []
  }
}

/** Persist recent searches to localStorage. */
function saveRecentSearches(items: string[]): void {
  try {
    localStorage.setItem(RECENT_KEY, JSON.stringify(items.slice(0, RECENT_MAX)))
  } catch {
    // Ignore storage errors (private mode, quota, etc.)
  }
}

/** Escape a string for safe use inside a RegExp. */
function escapeRegExp(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

/** Build a short snippet around the first match of `query` in `text`. */
export function makeSnippet(text: string, query: string, radius = 40): string {
  if (!text) return ''
  const q = query.trim()
  if (!q) return text.slice(0, radius * 2)
  const idx = text.toLowerCase().indexOf(q.toLowerCase())
  if (idx < 0) return text.slice(0, radius * 2)
  const start = Math.max(0, idx - radius)
  const end = Math.min(text.length, idx + q.length + radius)
  const prefix = start > 0 ? '…' : ''
  const suffix = end < text.length ? '…' : ''
  return prefix + text.slice(start, end) + suffix
}

interface HighlightProps {
  text: string
  query: string
}

/** Render `text` with all case-insensitive matches of `query` wrapped in <mark>. */
export function Highlight({ text, query }: HighlightProps) {
  const q = query.trim()
  if (!q) return <>{text}</>
  const parts = useMemo(() => {
    const re = new RegExp(`(${escapeRegExp(q)})`, 'gi')
    return text.split(re)
  }, [text, q])
  return (
    <>
      {parts.map((part, i) =>
        part.toLowerCase() === q.toLowerCase() ? (
          <mark key={i} className="global-search-highlight">
            {part}
          </mark>
        ) : (
          <span key={i}>{part}</span>
        ),
      )}
    </>
  )
}

export function GlobalSearch() {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')
  const [loading, setLoading] = useState(false)
  const [docResults, setDocResults] = useState<DocResult[]>([])
  const [nodeResults, setNodeResults] = useState<NodeResult[]>([])
  const [recent, setRecent] = useState<string[]>([])
  const [activeIndex, setActiveIndex] = useState(-1)

  const inputRef = useRef<HTMLInputElement | null>(null)
  const modalRef = useRef<HTMLDivElement>(null)
  const debounceTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const reqId = useRef(0)

  // Trap keyboard focus inside the search modal while open.
  useFocusTrap(modalRef, open)

  const documents = useStore((s) => s.documents)
  const currentGraph = useStore((s) => s.currentGraph)
  const currentProject = useStore((s) => s.currentProject)
  const loadDocument = useStore((s) => s.loadDocument)
  const selectNode = useStore((s) => s.selectNode)
  const setView = useStore((s) => s.setView)
  const setFocus = useStore((s) => s.setFocus)

  // ── Global Cmd+Shift+F / Ctrl+Shift+F listener ──
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.shiftKey && e.key.toLowerCase() === 'f') {
        e.preventDefault()
        setOpen(true)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [])

  // ── Open via custom event (from the command palette) ──
  useEffect(() => {
    const handler = () => setOpen(true)
    window.addEventListener('jarword:open-global-search', handler)
    return () => window.removeEventListener('jarword:open-global-search', handler)
  }, [])

  // ── Escape to close ──
  useEffect(() => {
    if (!open) return
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        setOpen(false)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open])

  // ── Reset + focus when opening ──
  useEffect(() => {
    if (open) {
      setQuery('')
      setDebouncedQuery('')
      setDocResults([])
      setNodeResults([])
      setLoading(false)
      setActiveIndex(-1)
      setRecent(loadRecentSearches())
      requestAnimationFrame(() => inputRef.current?.focus())
    }
  }, [open])

  // ── Debounce the query ──
  useEffect(() => {
    if (debounceTimer.current) clearTimeout(debounceTimer.current)
    if (!query.trim()) {
      setDebouncedQuery('')
      setLoading(false)
      return
    }
    setLoading(true)
    debounceTimer.current = setTimeout(() => {
      setDebouncedQuery(query.trim())
    }, DEBOUNCE_MS)
    return () => {
      if (debounceTimer.current) clearTimeout(debounceTimer.current)
    }
  }, [query])

  // ── Run the search whenever the debounced query changes ──
  useEffect(() => {
    const q = debouncedQuery
    if (!q) {
      setDocResults([])
      setNodeResults([])
      setLoading(false)
      return
    }
    const myReq = ++reqId.current

    const runSearch = async () => {
      // Client-side search over store documents (titles) + current graph nodes.
      const localDocs: DocResult[] = documents
        .filter((d) => d.filename.toLowerCase().includes(q.toLowerCase()))
        .map((d) => ({
          id: d.id,
          filename: d.filename,
          snippet: makeSnippet(d.content || '', q),
        }))

      const graphNodes: Node[] = currentGraph?.nodes ?? []
      const localNodes: NodeResult[] = graphNodes
        .filter((n) => {
          const hay = `${n.label} ${n.content}`.toLowerCase()
          return hay.includes(q.toLowerCase())
        })
        .map((n) => ({
          id: n.id,
          label: n.label,
          snippet: makeSnippet(n.content || n.label, q),
        }))

      // API search for document content + node content (full-text).
      let apiDocs: GlobalSearchDocument[] = []
      let apiNodes: GlobalSearchNode[] = []
      if (currentProject) {
        try {
          const res = await api.globalSearch(currentProject.id, q)
          apiDocs = res.documents ?? []
          apiNodes = res.nodes ?? []
        } catch {
          // Silent fail — fall back to client-side results only.
        }
      }

      // Guard against a newer search superseding this one.
      if (myReq !== reqId.current) return

      // Merge API document hits (by id) with local title hits.
      const docMap = new Map<string, DocResult>()
      for (const d of localDocs) docMap.set(d.id, d)
      for (const a of apiDocs) {
        if (!docMap.has(a.document_id)) {
          const storeDoc = documents.find((dd: Document) => dd.id === a.document_id)
          docMap.set(a.document_id, {
            id: a.document_id,
            filename: a.filename || storeDoc?.filename || a.document_id,
            snippet: makeSnippet(storeDoc?.content || '', q),
          })
        }
      }

      // Merge API node hits (by id) with local graph-node hits.
      const nodeMap = new Map<string, NodeResult>()
      for (const n of localNodes) nodeMap.set(n.id, n)
      for (const a of apiNodes) {
        if (!nodeMap.has(a.node_id)) {
          const gn = graphNodes.find((nn) => nn.id === a.node_id)
          nodeMap.set(a.node_id, {
            id: a.node_id,
            label: a.label || gn?.label || a.node_id,
            snippet: makeSnippet(a.content || gn?.content || a.label, q),
          })
        }
      }

      setDocResults(Array.from(docMap.values()))
      setNodeResults(Array.from(nodeMap.values()))
      setLoading(false)
    }

    runSearch()
  }, [debouncedQuery, documents, currentGraph, currentProject])

  const recordRecent = useCallback((q: string) => {
    setRecent((prev) => {
      const filtered = prev.filter((r) => r.toLowerCase() !== q.toLowerCase())
      const next = [q, ...filtered].slice(0, RECENT_MAX)
      saveRecentSearches(next)
      return next
    })
  }, [])

  const close = useCallback(() => setOpen(false), [])

  const handleDocClick = useCallback(
    (doc: DocResult) => {
      recordRecent(query.trim())
      loadDocument(doc.id)
      close()
    },
    [loadDocument, recordRecent, query, close],
  )

  const handleNodeClick = useCallback(
    (node: NodeResult) => {
      recordRecent(query.trim())
      const gn = currentGraph?.nodes.find((n) => n.id === node.id)
      if (gn) {
        selectNode(gn)
        setFocus(gn.id)
      }
      setView('graph')
      close()
    },
    [currentGraph, selectNode, setFocus, setView, recordRecent, query, close],
  )

  const handleRecentClick = useCallback((q: string) => {
    setQuery(q)
  }, [])

  const hasQuery = query.trim() !== ''
  const hasResults = docResults.length > 0 || nodeResults.length > 0
  const showRecent = !hasQuery && recent.length > 0

  // ── Flat list of navigable items for arrow-key navigation ──
  // Each entry is tagged so the keyboard handler can dispatch the right action.
  type NavItem =
    | { kind: 'doc'; doc: DocResult }
    | { kind: 'node'; node: NodeResult }
    | { kind: 'recent'; query: string }

  const navItems = useMemo<NavItem[]>(() => {
    if (hasQuery) {
      return [
        ...docResults.map((doc) => ({ kind: 'doc' as const, doc })),
        ...nodeResults.map((node) => ({ kind: 'node' as const, node })),
      ]
    }
    if (showRecent) {
      return recent.map((q) => ({ kind: 'recent' as const, query: q }))
    }
    return []
  }, [hasQuery, showRecent, docResults, nodeResults, recent])

  // Reset the active index whenever the navigable list changes.
  useEffect(() => {
    setActiveIndex(navItems.length > 0 ? 0 : -1)
  }, [navItems])

  /** Activate the navigable item at `index` (Enter / click). */
  const activateIndex = useCallback(
    (index: number) => {
      const item = navItems[index]
      if (!item) return
      if (item.kind === 'doc') handleDocClick(item.doc)
      else if (item.kind === 'node') handleNodeClick(item.node)
      else handleRecentClick(item.query)
    },
    [navItems, handleDocClick, handleNodeClick, handleRecentClick],
  )

  /** Arrow-key navigation on the search input. */
  const handleSearchKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLInputElement>) => {
      if (e.key === 'ArrowDown') {
        if (navItems.length === 0) return
        e.preventDefault()
        setActiveIndex((i) => (i + 1) % navItems.length)
      } else if (e.key === 'ArrowUp') {
        if (navItems.length === 0) return
        e.preventDefault()
        setActiveIndex((i) => (i - 1 + navItems.length) % navItems.length)
      } else if (e.key === 'Enter') {
        if (activeIndex >= 0 && activeIndex < navItems.length) {
          e.preventDefault()
          activateIndex(activeIndex)
        }
      }
    },
    [navItems, activeIndex, activateIndex],
  )

  if (!open) return null

  return (
    <div
      className="global-search-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Global search"
      onClick={close}
    >
      <div
        className="global-search-modal"
        ref={modalRef}
        onClick={(e) => e.stopPropagation()}
      >
        <input
          ref={inputRef}
          className="global-search-input"
          type="text"
          placeholder="Search documents and graph…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={handleSearchKeyDown}
          aria-label="Search query"
          role="combobox"
          aria-expanded={navItems.length > 0}
          aria-controls="global-search-results"
          aria-activedescendant={
            activeIndex >= 0 ? `global-search-item-${activeIndex}` : undefined
          }
        />

        <div className="global-search-results" id="global-search-results" aria-live="polite">
          {loading && <div className="global-search-loading">Searching…</div>}

          {!loading && !hasQuery && !showRecent && (
            <div className="global-search-empty">Start typing to search…</div>
          )}

          {!loading && showRecent && (
            <div className="global-search-group">
              <div className="global-search-group-title">Recent searches</div>
              <div className="global-search-recent">
                {recent.map((q, i) => (
                  <button
                    key={q}
                    id={`global-search-item-${i}`}
                    className={`global-search-item ${i === activeIndex ? 'active' : ''}`}
                    onClick={() => handleRecentClick(q)}
                  >
                    <span className="global-search-item-icon" aria-hidden="true">⏱</span>
                    <span className="global-search-item-title">{q}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {!loading && hasQuery && !hasResults && (
            <div className="global-search-empty">No results for “{query.trim()}”</div>
          )}

          {!loading && hasResults && (
            <>
              {docResults.length > 0 && (
                <div className="global-search-group">
                  <div className="global-search-group-title">Documents</div>
                  {docResults.map((doc, i) => (
                    <button
                      key={`doc-${doc.id}`}
                      id={`global-search-item-${i}`}
                      className={`global-search-item ${i === activeIndex ? 'active' : ''}`}
                      onClick={() => handleDocClick(doc)}
                    >
                      <span className="global-search-item-icon" aria-hidden="true">📄</span>
                      <span className="global-search-item-title">
                        <Highlight text={doc.filename} query={query} />
                      </span>
                      {doc.snippet && (
                        <span className="global-search-item-snippet">
                          <Highlight text={doc.snippet} query={query} />
                        </span>
                      )}
                    </button>
                  ))}
                </div>
              )}

              {nodeResults.length > 0 && (
                <div className="global-search-group">
                  <div className="global-search-group-title">Graph Nodes</div>
                  {nodeResults.map((node, i) => {
                    const idx = docResults.length + i
                    return (
                      <button
                        key={`node-${node.id}`}
                        id={`global-search-item-${idx}`}
                        className={`global-search-item ${idx === activeIndex ? 'active' : ''}`}
                        onClick={() => handleNodeClick(node)}
                      >
                        <span className="global-search-item-icon" aria-hidden="true">◉</span>
                        <span className="global-search-item-title">
                          <Highlight text={node.label} query={query} />
                        </span>
                        {node.snippet && (
                          <span className="global-search-item-snippet">
                            <Highlight text={node.snippet} query={query} />
                          </span>
                        )}
                      </button>
                    )
                  })}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}

export default GlobalSearch

/** Document pane — renders the source document with provenance highlighting.
 *
 * Core truth: provenance is mandatory. Source text remains readable;
 * highlights are precise and do not destroy reading flow.
 */

import { useMemo, useEffect, useRef, useState } from 'react'
import { useStore } from '../store'
import type { Document } from '../types'

export function DocumentPane() {
  const { currentDocument, highlightedSpans, selectedNode, currentGraph, setSearchNodes } = useStore()
  const scrollRef = useRef<HTMLDivElement>(null)
  const searchRef = useRef<HTMLInputElement>(null)
  const [searchText, setSearchText] = useState('')
  const [searchMatches, setSearchMatches] = useState<number[]>([])

  // Press / to focus document search
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const active = document.activeElement
      if (active && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA' || active.tagName === 'SELECT')) {
        return
      }
      if (e.key === '/' && currentDocument) {
        e.preventDefault()
        searchRef.current?.focus()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [currentDocument])

  // Scroll to first highlight when a node is selected
  useEffect(() => {
    if (!selectedNode || highlightedSpans.length === 0 || !scrollRef.current) return
    const highlightEl = scrollRef.current.querySelector('.highlight') as HTMLElement | null
    if (highlightEl) {
      const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
      highlightEl.scrollIntoView({
        behavior: prefersReducedMotion ? 'auto' : 'smooth',
        block: 'center',
      })
    }
  }, [selectedNode, highlightedSpans])

  // Compute search match positions
  const searchHighlights = useMemo(() => {
    if (!searchText || !currentDocument) return []
    const content = currentDocument.content.toLowerCase()
    const q = searchText.toLowerCase()
    const matches: { start: number; end: number }[] = []
    let idx = 0
    while ((idx = content.indexOf(q, idx)) !== -1) {
      matches.push({ start: idx, end: idx + q.length })
      idx += q.length
    }
    setSearchMatches(matches.map((m) => m.start))
    return matches
  }, [searchText, currentDocument])

  // Combine provenance highlights with search highlights
  const allHighlights = useMemo(() => {
    return [...highlightedSpans, ...searchHighlights]
  }, [highlightedSpans, searchHighlights])

  // Find nodes whose provenance overlaps with search matches
  const overlappingNodeIds = useMemo(() => {
    if (searchHighlights.length === 0 || !currentGraph) return new Set<string>()
    const searchRanges = searchHighlights
    const ids = new Set<string>()
    for (const node of currentGraph.nodes) {
      for (const prov of node.provenance) {
        for (const sr of searchRanges) {
          if (prov.char_start < sr.end && prov.char_end > sr.start) {
            ids.add(node.id)
            break
          }
        }
        if (ids.has(node.id)) break
      }
    }
    return ids
  }, [searchHighlights, currentGraph])

  // Push overlapping node IDs to store so GraphPane can highlight them
  useEffect(() => {
    setSearchNodes(overlappingNodeIds.size > 0 ? overlappingNodeIds : null)
    return () => setSearchNodes(null)
  }, [overlappingNodeIds, setSearchNodes])

  if (!currentDocument) {
    return (
      <div className="pane document-pane">
        <div className="pane-header">
          <h2>Document</h2>
        </div>
        <div className="pane-body empty">
          <div className="empty-icon">📄</div>
          <div className="empty-title">No document loaded</div>
          <div className="empty-hint">Ingest text to see it here with provenance highlights.</div>
        </div>
      </div>
    )
  }

  return (
    <div className="pane document-pane">
      <div className="pane-header">
        <h2 title={currentDocument.filename}>{currentDocument.filename}</h2>
        <span className="badge">{currentDocument.format}</span>
        {currentDocument.lossy && <span className="badge warning">lossy</span>}
        <span className="badge">{currentDocument.chunks.length} chunks</span>
      </div>
      <div className="document-toolbar">
        <input
          ref={searchRef}
          type="text"
          className="input document-search"
          placeholder="Find in document…  (press /)"
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
          aria-label="Search in document"
        />
        {searchText && (
          <span className="badge" style={{ background: 'rgba(99,102,241,0.2)', color: 'var(--primary)' }}>
            {searchMatches.length} match{searchMatches.length !== 1 ? 'es' : ''}
            {overlappingNodeIds.size > 0 && ` · ${overlappingNodeIds.size} node${overlappingNodeIds.size !== 1 ? 's' : ''}`}
          </span>
        )}
        {searchText && (
          <button
            className="btn btn-sm"
            onClick={() => setSearchText('')}
            aria-label="Clear document search"
          >
            Clear
          </button>
        )}
      </div>
      <div className="pane-body" ref={scrollRef}>
        <DocumentContent
          document={currentDocument}
          highlights={allHighlights}
          selectedLabel={selectedNode?.label}
          searchHighlights={searchHighlights}
        />
      </div>
    </div>
  )
}

function DocumentContent({
  document,
  highlights,
  selectedLabel,
  searchHighlights,
}: {
  document: Document
  highlights: { start: number; end: number }[]
  selectedLabel?: string
  searchHighlights?: { start: number; end: number }[]
}) {
  const segments = useMemo(() => {
    const content = document.content
    // Build a map of positions to highlight types
    const searchSet = new Set<number>()
    if (searchHighlights) {
      for (const h of searchHighlights) {
        for (let i = h.start; i < h.end; i++) searchSet.add(i)
      }
    }

    if (highlights.length === 0 && searchSet.size === 0) {
      return [{ text: content, type: 'none' as const }]
    }

    // Sort highlights by start position, merge overlaps
    const sorted = [...highlights].sort((a, b) => a.start - b.start)
    const merged: { start: number; end: number }[] = []
    for (const h of sorted) {
      const last = merged[merged.length - 1]
      if (last && h.start <= last.end) {
        last.end = Math.max(last.end, h.end)
      } else {
        merged.push({ start: h.start, end: h.end })
      }
    }

    const provSet = new Set<number>()
    for (const h of merged) {
      for (let i = h.start; i < h.end; i++) provSet.add(i)
    }

    const segments: { text: string; type: 'none' | 'provenance' | 'search' | 'both' }[] = []
    let pos = 0
    const totalLen = content.length

    while (pos < totalLen) {
      const inProv = provSet.has(pos)
      const inSearch = searchSet.has(pos)
      const type = inProv && inSearch ? 'both' : inProv ? 'provenance' : inSearch ? 'search' : 'none'

      // Extend segment while type stays the same
      let end = pos + 1
      while (end < totalLen) {
        const nextInProv = provSet.has(end)
        const nextInSearch = searchSet.has(end)
        const nextType = nextInProv && nextInSearch ? 'both' : nextInProv ? 'provenance' : nextInSearch ? 'search' : 'none'
        if (nextType !== type) break
        end++
      }

      segments.push({ text: content.slice(pos, end), type })
      pos = end
    }

    return segments
  }, [document.content, highlights, searchHighlights])

  return (
    <div className="document-content">
      {selectedLabel && (
        <div className="selection-info">
          Selected: <strong>{selectedLabel}</strong>
          {highlights.length > 0 && <span style={{ marginLeft: '8px', color: 'var(--text-faint)' }}>— {highlights.length} source span{highlights.length > 1 ? 's' : ''}</span>}
        </div>
      )}
      <pre>
        {segments.map((seg, i) => (
          <span
            key={i}
            className={
              seg.type === 'provenance' ? 'highlight' :
              seg.type === 'search' ? 'search-highlight' :
              seg.type === 'both' ? 'highlight search-highlight' :
              ''
            }
          >
            {seg.text}
          </span>
        ))}
      </pre>
    </div>
  )
}

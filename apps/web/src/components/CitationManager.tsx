/**
 * CitationManager — search, insert, save, and export bibliographic citations.
 *
 * A two-tab panel (Search / Saved) that lives in the right sidebar:
 *
 * Search tab:
 * - Search bar with a source filter (All, CrossRef, arXiv, Semantic Scholar).
 * - Results list showing title, authors, year, venue, and DOI.
 * - Insert button — inserts a formatted citation at the editor cursor.
 * - Save button — adds the citation to the project's saved collection.
 *
 * Saved tab:
 * - Lists all citations saved to the project.
 * - Per-row checkbox + delete button for management.
 * - Export dropdown (BibTeX, CSL-JSON, Formatted) with download.
 * - "Export selected" exports only the checked citations.
 *
 * The backend does the real work (CrossRef/arXiv/S2 search, BibTeX/CSL
 * export); this component is a thin UI shell over the API client.
 */

import { useCallback, useEffect, useState } from 'react'
import { BookOpen, Download, Library, Plus, Search as SearchIcon, Trash2 } from 'lucide-react'
import {
  api,
  type CitationData,
  type CitationExportFormat,
  type CitationSource,
  type SavedCitation,
} from '../api/client'
import { useStore } from '../store'
import { toast } from '../lib/toast'
import { ZoteroImport } from './ZoteroImport'

/** Internal sub-tab ids. */
type SubTab = 'search' | 'saved' | 'zotero'

/** Source filter options shown in the dropdown. */
const SOURCE_OPTIONS: { value: CitationSource; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'crossref', label: 'CrossRef' },
  { value: 'arxiv', label: 'arXiv' },
  { value: 'semantic_scholar', label: 'Semantic Scholar' },
]

/** Export format options shown in the dropdown. */
const EXPORT_OPTIONS: { value: CitationExportFormat; label: string; ext: string }[] = [
  { value: 'bibtex', label: 'BibTeX', ext: 'bib' },
  { value: 'csl-json', label: 'CSL-JSON', ext: 'json' },
  { value: 'formatted', label: 'Formatted (APA)', ext: 'txt' },
]

interface CitationManagerProps {
  /** The active project id. When null, the panel shows a placeholder. */
  projectId: string | null
}

export function CitationManager({ projectId }: CitationManagerProps) {
  const [subTab, setSubTab] = useState<SubTab>('search')

  // Search state
  const [query, setQuery] = useState('')
  const [source, setSource] = useState<CitationSource>('all')
  const [results, setResults] = useState<CitationData[]>([])
  const [searching, setSearching] = useState(false)
  const [searchError, setSearchError] = useState<string | null>(null)
  const [hasSearched, setHasSearched] = useState(false)

  // Saved state
  const [saved, setSaved] = useState<SavedCitation[]>([])
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set())
  const [exportFormat, setExportFormat] = useState<CitationExportFormat>('bibtex')
  const [exporting, setExporting] = useState(false)

  const editor = useStore((s) => s.editor)
  const currentDocument = useStore((s) => s.currentDocument)

  /** Reload the saved-citation collection from the server. */
  const reloadSaved = useCallback(async () => {
    if (!projectId) {
      setSaved([])
      return
    }
    try {
      const resp = await api.listCitations(projectId)
      setSaved(resp.citations)
    } catch (e) {
      // Keep the existing list on error; surface a toast.
      toast.error(`Failed to load citations: ${(e as Error).message}`)
    }
  }, [projectId])

  // Load saved citations whenever the project changes.
  useEffect(() => {
    reloadSaved()
  }, [reloadSaved])

  /** Run a citation search against the selected source. */
  const runSearch = useCallback(async () => {
    if (!projectId) return
    const q = query.trim()
    if (!q) return
    setSearching(true)
    setSearchError(null)
    setHasSearched(true)
    try {
      const resp = await api.searchCitations(projectId, q, source, 5)
      setResults(resp.results)
    } catch (e) {
      setSearchError((e as Error).message)
      setResults([])
    } finally {
      setSearching(false)
    }
  }, [projectId, query, source])

  /** Insert a citation at the editor cursor. */
  const handleInsert = useCallback(
    async (citation: CitationData) => {
      if (!projectId) return
      try {
        const resp = await api.insertCitation(
          projectId,
          citation,
          currentDocument?.id,
          'apa',
        )
        // Insert the formatted text at the cursor if an editor is available.
        if (editor && !editor.isDestroyed) {
          editor.chain().focus().insertContent(`\n\n${resp.text}\n`).run()
        }
        toast.success('Citation inserted')
        // The insert also saves — refresh the saved list.
        reloadSaved()
      } catch (e) {
        toast.error(`Insert failed: ${(e as Error).message}`)
      }
    },
    [projectId, editor, currentDocument, reloadSaved],
  )

  /** Save a citation to the project collection. */
  const handleSave = useCallback(
    async (citation: CitationData) => {
      if (!projectId) return
      try {
        await api.saveCitation(projectId, citation)
        toast.success('Citation saved')
        reloadSaved()
      } catch (e) {
        toast.error(`Save failed: ${(e as Error).message}`)
      }
    },
    [projectId, reloadSaved],
  )

  /** Delete a saved citation. */
  const handleDelete = useCallback(
    async (citationId: string) => {
      if (!projectId) return
      try {
        await api.deleteCitation(projectId, citationId)
        setSelectedIds((prev) => {
          const next = new Set(prev)
          next.delete(citationId)
          return next
        })
        reloadSaved()
      } catch (e) {
        toast.error(`Delete failed: ${(e as Error).message}`)
      }
    },
    [projectId, reloadSaved],
  )

  /** Trigger a browser download of the given text content. */
  const downloadText = useCallback((content: string, filename: string) => {
    const blob = new Blob([content], { type: 'text/plain' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }, [])

  /** Export the bibliography (all or only selected). */
  const handleExport = useCallback(
    async (onlySelected: boolean) => {
      if (!projectId) return
      const ids = onlySelected ? Array.from(selectedIds) : undefined
      if (onlySelected && ids && ids.length === 0) {
        toast.warning('No citations selected')
        return
      }
      setExporting(true)
      try {
        const content = await api.exportCitations(projectId, exportFormat, ids)
        const ext = EXPORT_OPTIONS.find((o) => o.value === exportFormat)?.ext ?? 'txt'
        downloadText(content, `bibliography.${ext}`)
        toast.success('Bibliography exported')
      } catch (e) {
        toast.error(`Export failed: ${(e as Error).message}`)
      } finally {
        setExporting(false)
      }
    },
    [projectId, exportFormat, selectedIds, downloadText],
  )

  /** Toggle selection of a saved citation. */
  const toggleSelected = useCallback((citationId: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev)
      if (next.has(citationId)) next.delete(citationId)
      else next.add(citationId)
      return next
    })
  }, [])

  if (!projectId) {
    return (
      <div className="citation-manager" role="region" aria-label="Citation manager">
        <div className="citation-manager-empty" data-testid="citation-no-project">
          <BookOpen size={24} aria-hidden="true" />
          <p>Open a project to manage citations</p>
        </div>
      </div>
    )
  }

  return (
    <div className="citation-manager" role="region" aria-label="Citation manager">
      {/* Sub-tab bar */}
      <div className="citation-subtabs" role="tablist" aria-label="Citation views">
        <button
          type="button"
          role="tab"
          aria-selected={subTab === 'search'}
          id="citation-tab-search"
          aria-controls="citation-panel-search"
          className={`citation-subtab${subTab === 'search' ? ' citation-subtab-active' : ''}`}
          onClick={() => setSubTab('search')}
        >
          <SearchIcon size={14} aria-hidden="true" />
          <span>Search</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={subTab === 'saved'}
          id="citation-tab-saved"
          aria-controls="citation-panel-saved"
          className={`citation-subtab${subTab === 'saved' ? ' citation-subtab-active' : ''}`}
          onClick={() => {
            setSubTab('saved')
            reloadSaved()
          }}
        >
          <BookOpen size={14} aria-hidden="true" />
          <span>Saved{saved.length > 0 ? ` (${saved.length})` : ''}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={subTab === 'zotero'}
          id="citation-tab-zotero"
          aria-controls="citation-panel-zotero"
          className={`citation-subtab${subTab === 'zotero' ? ' citation-subtab-active' : ''}`}
          onClick={() => setSubTab('zotero')}
        >
          <Library size={14} aria-hidden="true" />
          <span>Zotero</span>
        </button>
      </div>

      {subTab === 'search' && (
        <div
          id="citation-panel-search"
          role="tabpanel"
          aria-labelledby="citation-tab-search"
          className="citation-panel"
        >
          {/* Search bar */}
          <div className="citation-search-bar">
            <input
              type="text"
              aria-label="Citation search query"
              placeholder="Search citations…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') runSearch()
              }}
            />
            <select
              aria-label="Citation source"
              value={source}
              onChange={(e) => setSource(e.target.value as CitationSource)}
            >
              {SOURCE_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              aria-label="Search citations"
              onClick={runSearch}
              disabled={searching || !query.trim()}
            >
              <SearchIcon size={14} aria-hidden="true" />
              <span>{searching ? 'Searching…' : 'Search'}</span>
            </button>
          </div>

          {searchError && (
            <div className="citation-error" data-testid="citation-search-error" role="alert">
              {searchError}
            </div>
          )}

          {/* Results */}
          <ul className="citation-results" role="list" aria-label="Citation search results">
            {results.map((c) => (
              <li key={c.id} className="citation-result" data-testid="citation-result" role="listitem">
                <div className="citation-result-title">{c.title}</div>
                <div className="citation-result-meta">
                  {c.authors && c.authors.length > 0 && (
                    <span className="citation-result-authors">{c.authors.join(', ')}</span>
                  )}
                  {c.year != null && <span className="citation-result-year">({c.year})</span>}
                  {c.source && <span className="citation-result-venue">{c.source}</span>}
                </div>
                {c.doi && (
                  <div className="citation-result-doi" data-testid="citation-doi">
                    DOI: {c.doi}
                  </div>
                )}
                <div className="citation-result-actions">
                  <button
                    type="button"
                    aria-label="Insert citation"
                    onClick={() => handleInsert(c)}
                  >
                    <Plus size={12} aria-hidden="true" />
                    <span>Insert</span>
                  </button>
                  <button
                    type="button"
                    aria-label="Save citation"
                    onClick={() => handleSave(c)}
                  >
                    <BookOpen size={12} aria-hidden="true" />
                    <span>Save</span>
                  </button>
                </div>
              </li>
            ))}
          </ul>

          {!searching && hasSearched && results.length === 0 && !searchError && (
            <div className="citation-empty" data-testid="citation-no-results">
              No citations found
            </div>
          )}
          {!hasSearched && (
            <div className="citation-empty" data-testid="citation-search-prompt">
              Search CrossRef, arXiv, and Semantic Scholar
            </div>
          )}
        </div>
      )}

      {subTab === 'zotero' && (
        <div
          id="citation-panel-zotero"
          role="tabpanel"
          aria-labelledby="citation-tab-zotero"
          className="citation-panel"
        >
          <ZoteroImport
            projectId={projectId}
            onClose={() => setSubTab('search')}
            onImported={(result) => {
              toast.success(`Imported ${result.imported} Zotero reference(s)`)
              reloadSaved()
              setSubTab('saved')
            }}
          />
        </div>
      )}

      {subTab === 'saved' && (
        <div
          id="citation-panel-saved"
          role="tabpanel"
          aria-labelledby="citation-tab-saved"
          className="citation-panel"
        >
          {/* Export controls */}
          <div className="citation-export-bar">
            <select
              aria-label="Export format"
              value={exportFormat}
              onChange={(e) => setExportFormat(e.target.value as CitationExportFormat)}
            >
              {EXPORT_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              aria-label="Export bibliography"
              onClick={() => handleExport(false)}
              disabled={exporting || saved.length === 0}
            >
              <Download size={14} aria-hidden="true" />
              <span>Export all</span>
            </button>
            <button
              type="button"
              aria-label="Export selected"
              onClick={() => handleExport(true)}
              disabled={exporting || selectedIds.size === 0}
            >
              <Download size={14} aria-hidden="true" />
              <span>Export selected</span>
            </button>
          </div>

          {/* Saved list */}
          {saved.length === 0 ? (
            <div className="citation-empty" data-testid="citation-saved-empty">
              No saved citations yet
            </div>
          ) : (
            <ul className="citation-saved-list" role="list" aria-label="Saved citations">
              {saved.map((c) => (
                <li
                  key={c.citation_id}
                  className="citation-saved-item"
                  data-testid="saved-citation"
                  role="listitem"
                >
                  <input
                    type="checkbox"
                    aria-label="Select citation"
                    checked={selectedIds.has(c.citation_id)}
                    onChange={() => toggleSelected(c.citation_id)}
                  />
                  <div className="citation-saved-body">
                    <div className="citation-result-title">{c.title}</div>
                    <div className="citation-result-meta">
                      {c.authors && c.authors.length > 0 && (
                        <span className="citation-result-authors">{c.authors.join(', ')}</span>
                      )}
                      {c.year != null && <span className="citation-result-year">({c.year})</span>}
                    </div>
                  </div>
                  <button
                    type="button"
                    aria-label="Delete citation"
                    onClick={() => handleDelete(c.citation_id)}
                  >
                    <Trash2 size={12} aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}

export default CitationManager

/** ZoteroImport — panel for importing references from a Zotero library.
 *
 * Flow: enter API credentials → browse collections (tree) → select items
 * (checkboxes) → import as graph nodes. Includes a Sync button to pull
 * new references since the last sync. Settings (API key, library ID,
 * library type) are persisted to localStorage.
 */

import { useState, useCallback, useEffect, useRef, useMemo } from 'react'
import { X, BookOpen, ChevronRight, ChevronDown, RefreshCw, Download, CheckCircle2, AlertCircle } from 'lucide-react'
import { api, type ZoteroCollection, type ZoteroItem, type ZoteroImportResult } from '../api/client'
import { useFocusTrap } from '../hooks/useFocusTrap'

/** localStorage keys for Zotero settings. */
const ZOTERO_KEYS = {
  apiKey: 'jarword-zotero-api-key',
  libraryId: 'jarword-zotero-library-id',
  libraryType: 'jarword-zotero-library-type',
  lastSync: 'jarword-zotero-last-sync',
} as const

/** Read a string from localStorage with a fallback. */
function readSetting(key: string, fallback = ''): string {
  try {
    return localStorage.getItem(key) ?? fallback
  } catch {
    return fallback
  }
}

/** Write a string to localStorage (no-op on error). */
function writeSetting(key: string, value: string): void {
  try {
    localStorage.setItem(key, value)
  } catch {
    // Ignore storage errors
  }
}

export interface ZoteroImportProps {
  /** The current Jarword project ID. */
  projectId: string
  /** Called when the panel should close. */
  onClose?: () => void
  /** Called after a successful import (e.g. to refresh the graph). */
  onImported?: (result: ZoteroImportResult) => void
}

/** A node in the collection tree. */
interface CollectionNode {
  collection: ZoteroCollection
  children: CollectionNode[]
}

/** Build a tree from a flat list of collections (using the `parent` field). */
function buildTree(collections: ZoteroCollection[]): CollectionNode[] {
  const byKey = new Map<string, CollectionNode>()
  for (const c of collections) {
    byKey.set(c.key, { collection: c, children: [] })
  }
  const roots: CollectionNode[] = []
  for (const node of byKey.values()) {
    const parentKey = node.collection.parent
    if (parentKey && byKey.has(parentKey)) {
      byKey.get(parentKey)!.children.push(node)
    } else {
      roots.push(node)
    }
  }
  return roots
}

export function ZoteroImport({ projectId, onClose, onImported }: ZoteroImportProps) {
  // ── Credentials state ──────────────────────────────────────────────
  // Capture whether credentials existed in localStorage at mount time so
  // we only auto-connect for saved credentials (not while the user types).
  const hadSavedCredentials = useRef(false)
  const [apiKey, setApiKey] = useState(() => {
    const v = readSetting(ZOTERO_KEYS.apiKey)
    if (v) hadSavedCredentials.current = true
    return v
  })
  const [libraryId, setLibraryId] = useState(() => readSetting(ZOTERO_KEYS.libraryId))
  const [libraryType, setLibraryType] = useState(() => readSetting(ZOTERO_KEYS.libraryType, 'user'))
  const [connected, setConnected] = useState(false)

  // ── Data state ─────────────────────────────────────────────────────
  const [collections, setCollections] = useState<ZoteroCollection[]>([])
  const [items, setItems] = useState<ZoteroItem[]>([])
  const [selectedCollection, setSelectedCollection] = useState<string | null>(null)
  const [selectedItemKeys, setSelectedItemKeys] = useState<Set<string>>(new Set())
  const [expandedCollections, setExpandedCollections] = useState<Set<string>>(new Set())

  // ── UI state ───────────────────────────────────────────────────────
  const [loadingCollections, setLoadingCollections] = useState(false)
  const [collectionsLoaded, setCollectionsLoaded] = useState(false)
  const [loadingItems, setLoadingItems] = useState(false)
  const [importing, setImporting] = useState(false)
  const [importProgress, setImportProgress] = useState(0)
  const [importResult, setImportResult] = useState<ZoteroImportResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [syncing, setSyncing] = useState(false)
  const [syncMessage, setSyncMessage] = useState<string | null>(null)

  const dialogRef = useRef<HTMLDivElement>(null)
  useFocusTrap(dialogRef, true)

  // Close on Escape.
  useEffect(() => {
    if (!onClose) return
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        e.stopPropagation()
        onClose()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [onClose])

  // Auto-connect if credentials were already saved at mount time.
  useEffect(() => {
    if (hadSavedCredentials.current && apiKey && libraryId) {
      setConnected(true)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const collectionTree = useMemo(() => buildTree(collections), [collections])

  /** Save credentials to localStorage and mark as connected. */
  const handleSaveCredentials = useCallback(() => {
    if (!apiKey.trim() || !libraryId.trim()) {
      setError('API key and library ID are required.')
      return
    }
    writeSetting(ZOTERO_KEYS.apiKey, apiKey.trim())
    writeSetting(ZOTERO_KEYS.libraryId, libraryId.trim())
    writeSetting(ZOTERO_KEYS.libraryType, libraryType)
    setError(null)
    setConnected(true)
  }, [apiKey, libraryId, libraryType])

  /** Fetch collections from Zotero. */
  const loadCollections = useCallback(async () => {
    setLoadingCollections(true)
    setError(null)
    try {
      const resp = await api.getZoteroCollections(projectId, apiKey, libraryId, libraryType)
      setCollections(resp.collections)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load collections')
      setCollections([])
    } finally {
      setLoadingCollections(false)
      setCollectionsLoaded(true)
    }
  }, [projectId, apiKey, libraryId, libraryType])

  /** Fetch items for a collection (or the whole library if null). */
  const loadItems = useCallback(
    async (collectionId: string | null) => {
      setLoadingItems(true)
      setError(null)
      setSelectedCollection(collectionId)
      setSelectedItemKeys(new Set())
      try {
        const resp = await api.getZoteroItems(projectId, apiKey, libraryId, {
          collectionId: collectionId ?? undefined,
          libraryType,
        })
        setItems(resp.items)
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to load items')
        setItems([])
      } finally {
        setLoadingItems(false)
      }
    },
    [projectId, apiKey, libraryId, libraryType],
  )

  // Load collections when connected (once).
  useEffect(() => {
    if (connected && !collectionsLoaded && !loadingCollections) {
      loadCollections()
    }
  }, [connected, collectionsLoaded, loadingCollections, loadCollections])

  /** Toggle a collection's expanded state in the tree. */
  const toggleExpand = useCallback((key: string) => {
    setExpandedCollections((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }, [])

  /** Toggle an item's selection checkbox. */
  const toggleItem = useCallback((key: string) => {
    setSelectedItemKeys((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }, [])

  /** Select / deselect all items. */
  const toggleSelectAll = useCallback(() => {
    setSelectedItemKeys((prev) => {
      if (prev.size === items.length) return new Set()
      return new Set(items.map((i) => i.key))
    })
  }, [items])

  /** Import selected items (or all items in the current collection). */
  const handleImport = useCallback(async () => {
    const keysToImport =
      selectedItemKeys.size > 0 ? Array.from(selectedItemKeys) : undefined
    setImporting(true)
    setImportProgress(10)
    setImportResult(null)
    setError(null)
    try {
      setImportProgress(30)
      const result = await api.importZotero(projectId, {
        api_key: apiKey,
        library_id: libraryId,
        library_type: libraryType,
        collection_id: selectedCollection ?? undefined,
        item_keys: keysToImport,
      })
      setImportProgress(100)
      setImportResult(result)
      // Record sync timestamp.
      writeSetting(ZOTERO_KEYS.lastSync, new Date().toISOString())
      onImported?.(result)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Import failed')
      setImportProgress(0)
    } finally {
      setImporting(false)
    }
  }, [projectId, apiKey, libraryId, libraryType, selectedCollection, selectedItemKeys, onImported])

  /** Sync: pull new references since the last sync. */
  const handleSync = useCallback(async () => {
    setSyncing(true)
    setSyncMessage(null)
    setError(null)
    try {
      // Reload items for the current selection and re-import.
      const resp = await api.getZoteroItems(projectId, apiKey, libraryId, {
        collectionId: selectedCollection ?? undefined,
        libraryType,
      })
      const newItems = resp.items
      setItems(newItems)
      const lastSync = readSetting(ZOTERO_KEYS.lastSync)
      const result = await api.importZotero(projectId, {
        api_key: apiKey,
        library_id: libraryId,
        library_type: libraryType,
        collection_id: selectedCollection ?? undefined,
      })
      writeSetting(ZOTERO_KEYS.lastSync, new Date().toISOString())
      setImportResult(result)
      setSyncMessage(
        lastSync
          ? `Synced ${result.imported} reference(s) (last sync: ${new Date(lastSync).toLocaleString()}).`
          : `Synced ${result.imported} reference(s).`,
      )
      onImported?.(result)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Sync failed')
    } finally {
      setSyncing(false)
    }
  }, [projectId, apiKey, libraryId, libraryType, selectedCollection, onImported])

  // ── Render: credentials form ───────────────────────────────────────
  if (!connected) {
    return (
      <div className="zotero-import-overlay" onClick={onClose} role="dialog" aria-modal="true" aria-label="Import from Zotero">
        <div className="zotero-import-modal" ref={dialogRef} onClick={(e) => e.stopPropagation()}>
          <div className="zotero-import-header">
            <h3>
              <BookOpen size={18} aria-hidden="true" /> Import from Zotero
            </h3>
            {onClose && (
              <button className="zotero-close-btn" onClick={onClose} aria-label="Close">
                <X size={18} aria-hidden="true" />
              </button>
            )}
          </div>
          <div className="zotero-import-body">
            <p className="zotero-help">
              Enter your Zotero Web API credentials to browse and import references.
              You can find your API key at zotero.org/settings/keys.
            </p>
            <label className="zotero-field">
              <span>API Key</span>
              <input
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="Your Zotero API key"
                aria-label="Zotero API key"
                data-testid="zotero-api-key-input"
              />
            </label>
            <label className="zotero-field">
              <span>Library ID</span>
              <input
                type="text"
                value={libraryId}
                onChange={(e) => setLibraryId(e.target.value)}
                placeholder="e.g. 12345678"
                aria-label="Zotero library ID"
                data-testid="zotero-library-id-input"
              />
            </label>
            <label className="zotero-field">
              <span>Library type</span>
              <select
                value={libraryType}
                onChange={(e) => setLibraryType(e.target.value)}
                aria-label="Zotero library type"
                data-testid="zotero-library-type-select"
              >
                <option value="user">User</option>
                <option value="group">Group</option>
              </select>
            </label>
            {error && (
              <p className="zotero-error" data-testid="zotero-error">
                <AlertCircle size={14} aria-hidden="true" /> {error}
              </p>
            )}
            <button
              className="btn btn-primary zotero-connect-btn"
              onClick={handleSaveCredentials}
              data-testid="zotero-connect-btn"
            >
              <BookOpen size={14} aria-hidden="true" /> Connect
            </button>
          </div>
        </div>
      </div>
    )
  }

  // ── Render: browser ────────────────────────────────────────────────
  return (
    <div className="zotero-import-overlay" onClick={onClose} role="dialog" aria-modal="true" aria-label="Import from Zotero">
      <div className="zotero-import-modal zotero-import-modal-wide" ref={dialogRef} onClick={(e) => e.stopPropagation()}>
        <div className="zotero-import-header">
          <h3>
            <BookOpen size={18} aria-hidden="true" /> Zotero Library
          </h3>
          <div className="zotero-header-actions">
            <button
              className="btn btn-sm zotero-sync-btn"
              onClick={handleSync}
              disabled={syncing || importing}
              aria-label="Sync Zotero references"
              data-testid="zotero-sync-btn"
            >
              <RefreshCw size={14} aria-hidden="true" className={syncing ? 'spin' : ''} />
              {syncing ? 'Syncing…' : 'Sync'}
            </button>
            {onClose && (
              <button className="zotero-close-btn" onClick={onClose} aria-label="Close">
                <X size={18} aria-hidden="true" />
              </button>
            )}
          </div>
        </div>

        <div className="zotero-import-body zotero-browser">
          {/* Collections tree */}
          <div className="zotero-collections-pane" aria-label="Zotero collections">
            <div className="zotero-pane-header">Collections</div>
            {loadingCollections && <p className="zotero-loading" data-testid="zotero-collections-loading">Loading collections…</p>}
            {!loadingCollections && collections.length === 0 && (
              <p className="zotero-empty" data-testid="zotero-collections-empty">No collections found.</p>
            )}
            {!loadingCollections && collectionTree.length > 0 && (
              <ul className="zotero-tree" role="tree" data-testid="zotero-collection-tree">
                {collectionTree.map((node) => (
                  <CollectionTreeItem
                    key={node.collection.key}
                    node={node}
                    depth={0}
                    expanded={expandedCollections}
                    onToggleExpand={toggleExpand}
                    selectedKey={selectedCollection}
                    onSelect={loadItems}
                  />
                ))}
              </ul>
            )}
            {/* "All items" option */}
            <button
              className={`zotero-all-items-btn ${selectedCollection === null ? 'active' : ''}`}
              onClick={() => loadItems(null)}
              data-testid="zotero-all-items"
            >
              <BookOpen size={14} aria-hidden="true" /> All items
            </button>
          </div>

          {/* Items list */}
          <div className="zotero-items-pane" aria-label="Zotero items">
            <div className="zotero-pane-header">
              <span>Items</span>
              {items.length > 0 && (
                <button
                  className="btn btn-sm zotero-select-all-btn"
                  onClick={toggleSelectAll}
                  data-testid="zotero-select-all"
                >
                  {selectedItemKeys.size === items.length ? 'Deselect all' : 'Select all'}
                </button>
              )}
            </div>
            {loadingItems && <p className="zotero-loading" data-testid="zotero-items-loading">Loading items…</p>}
            {!loadingItems && items.length === 0 && (
              <p className="zotero-empty" data-testid="zotero-items-empty">
                Select a collection to browse items.
              </p>
            )}
            {!loadingItems && items.length > 0 && (
              <ul className="zotero-item-list" data-testid="zotero-item-list">
                {items.map((item) => {
                  const isSelected = selectedItemKeys.has(item.key)
                  return (
                    <li key={item.key} className={`zotero-item ${isSelected ? 'selected' : ''}`}>
                      <label className="zotero-item-label">
                        <input
                          type="checkbox"
                          checked={isSelected}
                          onChange={() => toggleItem(item.key)}
                          aria-label={`Select ${item.title}`}
                          data-testid={`zotero-item-checkbox-${item.key}`}
                        />
                        <span className="zotero-item-title">{item.title}</span>
                      </label>
                      <div className="zotero-item-meta">
                        {item.authors.length > 0 && <span className="zotero-item-authors">{item.authors.join(', ')}</span>}
                        {item.year && <span className="zotero-item-year">{item.year}</span>}
                        {item.publication && <span className="zotero-item-pub">{item.publication}</span>}
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        </div>

        {/* Import progress */}
        {importing && (
          <div className="zotero-progress" data-testid="zotero-progress">
            <div className="zotero-progress-bar" style={{ width: `${importProgress}%` }} />
            <span className="zotero-progress-text">Importing… {importProgress}%</span>
          </div>
        )}

        {/* Results */}
        {importResult && (
          <div className="zotero-results" data-testid="zotero-results">
            <div className="zotero-results-summary">
              <CheckCircle2 size={16} aria-hidden="true" />
              <span data-testid="zotero-results-count">
                Imported {importResult.imported} reference(s).
              </span>
              {importResult.errors.length > 0 && (
                <span className="zotero-results-errors" data-testid="zotero-results-errors">
                  {importResult.errors.length} error(s)
                </span>
              )}
            </div>
            {importResult.errors.length > 0 && (
              <ul className="zotero-error-list">
                {importResult.errors.map((err, i) => (
                  <li key={i}>{err}</li>
                ))}
              </ul>
            )}
          </div>
        )}

        {syncMessage && (
          <p className="zotero-sync-message" data-testid="zotero-sync-message">
            <RefreshCw size={14} aria-hidden="true" /> {syncMessage}
          </p>
        )}

        {error && (
          <p className="zotero-error" data-testid="zotero-error">
            <AlertCircle size={14} aria-hidden="true" /> {error}
          </p>
        )}

        {/* Actions */}
        <div className="zotero-import-actions">
          <span className="zotero-selected-count" data-testid="zotero-selected-count">
            {selectedItemKeys.size > 0
              ? `${selectedItemKeys.size} selected`
              : items.length > 0
                ? `${items.length} items (all will be imported)`
                : ''}
          </span>
          <button
            className="btn btn-primary zotero-import-btn"
            onClick={handleImport}
            disabled={importing || items.length === 0}
            data-testid="zotero-import-btn"
          >
            <Download size={14} aria-hidden="true" />
            {importing ? 'Importing…' : 'Import references'}
          </button>
        </div>
      </div>
    </div>
  )
}

/** Recursive collection tree item. */
function CollectionTreeItem({
  node,
  depth,
  expanded,
  onToggleExpand,
  selectedKey,
  onSelect,
}: {
  node: CollectionNode
  depth: number
  expanded: Set<string>
  onToggleExpand: (key: string) => void
  selectedKey: string | null
  onSelect: (key: string) => void
}) {
  const hasChildren = node.children.length > 0
  const isExpanded = expanded.has(node.collection.key)
  const isSelected = selectedKey === node.collection.key

  return (
    <li role="treeitem" aria-expanded={hasChildren ? isExpanded : undefined}>
      <div
        className={`zotero-tree-row ${isSelected ? 'active' : ''}`}
        style={{ paddingLeft: `${depth * 16 + 8}px` }}
      >
        {hasChildren ? (
          <button
            className="zotero-tree-toggle"
            onClick={() => onToggleExpand(node.collection.key)}
            aria-label={isExpanded ? 'Collapse' : 'Expand'}
          >
            {isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </button>
        ) : (
          <span className="zotero-tree-toggle-placeholder" />
        )}
        <button
          className="zotero-tree-label"
          onClick={() => onSelect(node.collection.key)}
          data-testid={`zotero-collection-${node.collection.key}`}
        >
          {node.collection.name}
        </button>
      </div>
      {hasChildren && isExpanded && (
        <ul role="group">
          {node.children.map((child) => (
            <CollectionTreeItem
              key={child.collection.key}
              node={child}
              depth={depth + 1}
              expanded={expanded}
              onToggleExpand={onToggleExpand}
              selectedKey={selectedKey}
              onSelect={onSelect}
            />
          ))}
        </ul>
      )}
    </li>
  )
}

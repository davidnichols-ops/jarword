/** CommandPalette — Cmd+K / Ctrl+K command palette.
 *
 * Linear/Notion-style fuzzy search across documents, commands, and settings.
 * Opens with Cmd+K (Mac) / Ctrl+K (Windows), closes with Escape or click
 * outside. Keyboard navigation (Arrow Up/Down, Enter) is handled by the
 * underlying cmdk primitives. Recent items are persisted to localStorage.
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { Command } from 'cmdk'
import { useStore, type ViewMode } from '../store'
import type { Document } from '../types'
import { exportDocumentToPdf } from '../lib/exportPdf'
import { useFocusTrap } from '../hooks/useFocusTrap'

/** localStorage key for recent command palette items. */
const RECENT_KEY = 'jarword-command-recent'
/** Maximum number of recent items to retain. */
const RECENT_MAX = 5

/** A recent item references a command id (or a document id) by its label. */
export interface RecentItem {
  id: string
  label: string
  /** The command id to re-run, or `doc:<documentId>` for documents. */
  commandId: string
}

/** A single command definition. */
interface CommandDef {
  id: string
  label: string
  group: 'Navigation' | 'Creation' | 'Actions' | 'Settings'
  shortcut?: string
  keywords?: string[]
  run: (ctx: CommandContext) => void
}

/** Context handed to each command's run() handler. */
interface CommandContext {
  setView: (view: ViewMode) => void
  toggleTheme: () => void
  undo: () => Promise<void>
  redo: () => Promise<void>
  setUserLevel: (level: 'beginner' | 'intermediate' | 'advanced') => void
  exportPdf: () => void
  openExportDialog: () => void
  close: () => void
  recordRecent: (item: RecentItem) => void
}

/** Read recent items from localStorage. */
export function loadRecent(): RecentItem[] {
  try {
    const raw = localStorage.getItem(RECENT_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed.slice(0, RECENT_MAX) : []
  } catch {
    return []
  }
}

/** Persist recent items to localStorage. */
function saveRecent(items: RecentItem[]): void {
  try {
    localStorage.setItem(RECENT_KEY, JSON.stringify(items.slice(0, RECENT_MAX)))
  } catch {
    // Ignore storage errors (private mode, quota, etc.)
  }
}

/** All available commands. */
const COMMANDS: CommandDef[] = [
  // Navigation
  { id: 'nav-document', label: 'Go to Document', group: 'Navigation', shortcut: 'G D', keywords: ['view', 'editor'], run: (c) => { c.setView('document'); c.recordRecent({ id: 'nav-document', label: 'Go to Document', commandId: 'nav-document' }) } },
  { id: 'nav-graph', label: 'Go to Graph', group: 'Navigation', shortcut: 'G G', keywords: ['view', 'coggraph'], run: (c) => { c.setView('graph'); c.recordRecent({ id: 'nav-graph', label: 'Go to Graph', commandId: 'nav-graph' }) } },
  { id: 'nav-grid', label: 'Go to Grid', group: 'Navigation', shortcut: 'G R', keywords: ['view', 'table', 'spreadsheet'], run: (c) => { c.setView('grid'); c.recordRecent({ id: 'nav-grid', label: 'Go to Grid', commandId: 'nav-grid' }) } },
  { id: 'nav-canvas', label: 'Go to Canvas', group: 'Navigation', shortcut: 'G C', keywords: ['view', 'infinite'], run: (c) => { c.setView('canvas'); c.recordRecent({ id: 'nav-canvas', label: 'Go to Canvas', commandId: 'nav-canvas' }) } },
  { id: 'nav-search', label: 'Search', group: 'Navigation', shortcut: '⌘⇧F', keywords: ['find', 'global', 'documents', 'graph', 'nodes'], run: (c) => { window.dispatchEvent(new CustomEvent('jarword:open-global-search')); c.recordRecent({ id: 'nav-search', label: 'Search', commandId: 'nav-search' }) } },

  // Creation
  { id: 'create-document', label: 'New Document', group: 'Creation', shortcut: 'N D', keywords: ['add', 'create', 'ingest'], run: (c) => { c.setView('document'); c.recordRecent({ id: 'create-document', label: 'New Document', commandId: 'create-document' }) } },
  { id: 'create-project', label: 'New Project', group: 'Creation', shortcut: 'N P', keywords: ['add', 'create', 'workspace'], run: (c) => { c.setView('document'); c.recordRecent({ id: 'create-project', label: 'New Project', commandId: 'create-project' }) } },

  // Actions
  { id: 'action-theme', label: 'Toggle Theme', group: 'Actions', shortcut: 'T T', keywords: ['dark', 'light', 'appearance'], run: (c) => { c.toggleTheme(); c.recordRecent({ id: 'action-theme', label: 'Toggle Theme', commandId: 'action-theme' }) } },
  { id: 'action-import', label: 'Import from Google Drive', group: 'Actions', keywords: ['upload', 'file', 'docs'], run: (c) => { window.dispatchEvent(new CustomEvent('jarword:open-google-drive')); c.recordRecent({ id: 'action-import', label: 'Import from Google Drive', commandId: 'action-import' }) } },
  { id: 'action-undo', label: 'Undo', group: 'Actions', shortcut: '⌘Z', keywords: ['revert', 'back'], run: (c) => { c.undo(); c.recordRecent({ id: 'action-undo', label: 'Undo', commandId: 'action-undo' }) } },
  { id: 'action-redo', label: 'Redo', group: 'Actions', shortcut: '⌘⇧Z', keywords: ['forward', 'repeat'], run: (c) => { c.redo(); c.recordRecent({ id: 'action-redo', label: 'Redo', commandId: 'action-redo' }) } },
  { id: 'action-export-pdf', label: 'Export PDF', group: 'Actions', keywords: ['pdf', 'print', 'save', 'download', 'document'], run: (c) => { c.exportPdf(); c.recordRecent({ id: 'action-export-pdf', label: 'Export PDF', commandId: 'action-export-pdf' }) } },
  { id: 'action-export-graph', label: 'Export graph…', group: 'Actions', keywords: ['export', 'graph', 'markdown', 'latex', 'html', 'json', 'mermaid', 'csv', 'download', 'save'], run: (c) => { c.openExportDialog(); c.recordRecent({ id: 'action-export-graph', label: 'Export graph…', commandId: 'action-export-graph' }) } },

  // Settings
  { id: 'settings-open', label: 'Open Settings', group: 'Settings', keywords: ['preferences', 'config'], run: (c) => { window.dispatchEvent(new CustomEvent('jarword:open-settings')); c.recordRecent({ id: 'settings-open', label: 'Open Settings', commandId: 'settings-open' }) } },
  { id: 'settings-shortcuts', label: 'Keyboard Shortcuts', group: 'Settings', shortcut: '?', keywords: ['help', 'hotkeys'], run: (c) => { window.dispatchEvent(new CustomEvent('jarword:open-keyboard-help')); c.recordRecent({ id: 'settings-shortcuts', label: 'Keyboard Shortcuts', commandId: 'settings-shortcuts' }) } },
]

const GROUP_ORDER: CommandDef['group'][] = ['Navigation', 'Creation', 'Actions', 'Settings']

export function CommandPalette() {
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')
  const [recent, setRecent] = useState<RecentItem[]>([])
  const inputRef = useRef<HTMLInputElement | null>(null)
  const modalRef = useRef<HTMLDivElement>(null)

  // Trap keyboard focus inside the palette while open.
  useFocusTrap(modalRef, open)

  const setView = useStore((s) => s.setView)
  const toggleTheme = useStore((s) => s.toggleTheme)
  const undo = useStore((s) => s.undo)
  const redo = useStore((s) => s.redo)
  const setUserLevel = useStore((s) => s.setUserLevel)
  const documents = useStore((s) => s.documents)
  const loadDocuments = useStore((s) => s.loadDocuments)
  const currentProject = useStore((s) => s.currentProject)
  const editor = useStore((s) => s.editor)
  const currentDocument = useStore((s) => s.currentDocument)

  // Global Cmd+K / Ctrl+K listener
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setOpen((v) => !v)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [])

  // Open via custom event (from the top-bar search trigger).
  useEffect(() => {
    const handler = () => setOpen(true)
    window.addEventListener('jarword:open-command-palette', handler)
    return () => window.removeEventListener('jarword:open-command-palette', handler)
  }, [])

  // Load recent items + documents when opening
  useEffect(() => {
    if (open) {
      setRecent(loadRecent())
      setSearch('')
      if (currentProject) loadDocuments()
      // Focus the input after render
      requestAnimationFrame(() => inputRef.current?.focus())
    }
  }, [open, currentProject, loadDocuments])

  // Escape to close (cmdk root handles arrow/enter; we handle escape here)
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

  const recordRecent = useCallback((item: RecentItem) => {
    setRecent((prev) => {
      const filtered = prev.filter((r) => r.commandId !== item.commandId)
      const next = [item, ...filtered].slice(0, RECENT_MAX)
      saveRecent(next)
      return next
    })
  }, [])

  const close = useCallback(() => setOpen(false), [])

  const exportPdf = useCallback(() => {
    if (!editor) return
    const editorEl = editor.view.dom as HTMLElement
    void exportDocumentToPdf(
      currentDocument?.filename ?? 'document',
      editorEl,
    ).catch(() => {
      // Ignore errors — the print dialog may be blocked in some environments
    })
  }, [editor, currentDocument])

  const openExportDialog = useCallback(() => {
    window.dispatchEvent(new CustomEvent('jarword:open-export-dialog'))
  }, [])

  const runCommand = useCallback(
    (def: CommandDef) => {
      const ctx: CommandContext = { setView, toggleTheme, undo, redo, setUserLevel, exportPdf, openExportDialog, close, recordRecent }
      def.run(ctx)
      close()
    },
    [setView, toggleTheme, undo, redo, setUserLevel, exportPdf, openExportDialog, close, recordRecent],
  )

  const runDocument = useCallback(
    (doc: Document) => {
      // Switch to document view and record recent
      setView('document')
      recordRecent({ id: `doc:${doc.id}`, label: doc.filename, commandId: `doc:${doc.id}` })
      close()
    },
    [setView, recordRecent, close],
  )

  const runRecent = useCallback(
    (item: RecentItem) => {
      if (item.commandId.startsWith('doc:')) {
        const doc = documents.find((d) => d.id === item.commandId.slice(4))
        if (doc) runDocument(doc)
        else close()
        return
      }
      const def = COMMANDS.find((c) => c.id === item.commandId)
      if (def) runCommand(def)
      else close()
    },
    [documents, runCommand, runDocument, close],
  )

  if (!open) return null

  const showRecent = search.trim() === '' && recent.length > 0

  return (
    <div
      className="command-palette-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Command palette"
      onClick={close}
    >
      <div
        className="command-palette"
        ref={modalRef}
        onClick={(e) => e.stopPropagation()}
      >
        <Command
          label="Command palette"
          loop
          shouldFilter
        >
          <Command.Input
            ref={inputRef}
            className="command-palette-input"
            placeholder="Type a command or search…"
            value={search}
            onValueChange={setSearch}
            aria-label="Search commands"
          />
          <Command.List className="command-palette-list" aria-label="Command results">
            <Command.Empty className="command-palette-empty">No results found.</Command.Empty>

            {showRecent && (
              <Command.Group heading="Recent" className="command-palette-group" aria-label="Recent items">
                {recent.map((item) => (
                  <Command.Item
                    key={`recent-${item.commandId}`}
                    value={`recent-${item.label}`}
                    className="command-palette-item"
                    onSelect={() => runRecent(item)}
                  >
                    <span>{item.label}</span>
                    <span className="command-palette-shortcut">Recent</span>
                  </Command.Item>
                ))}
              </Command.Group>
            )}

            {documents.length > 0 && (
              <Command.Group heading="Documents" className="command-palette-group" aria-label="Documents">
                {documents.map((doc) => (
                  <Command.Item
                    key={`doc-${doc.id}`}
                    value={`doc-${doc.filename}-${doc.id}`}
                    className="command-palette-item"
                    onSelect={() => runDocument(doc)}
                    keywords={[doc.format, doc.id]}
                  >
                    <span>{doc.filename}</span>
                    <span className="command-palette-shortcut">{doc.format}</span>
                  </Command.Item>
                ))}
              </Command.Group>
            )}

            {GROUP_ORDER.map((group) => {
              const items = COMMANDS.filter((c) => c.group === group)
              if (items.length === 0) return null
              return (
                <Command.Group
                  key={group}
                  heading={group}
                  className="command-palette-group"
                  aria-label={`${group} commands`}
                >
                  {items.map((cmd) => (
                    <Command.Item
                      key={cmd.id}
                      value={`${cmd.group}-${cmd.label}`}
                      className="command-palette-item"
                      onSelect={() => runCommand(cmd)}
                      keywords={cmd.keywords}
                    >
                      <span>{cmd.label}</span>
                      {cmd.shortcut && (
                        <span className="command-palette-shortcut">{cmd.shortcut}</span>
                      )}
                    </Command.Item>
                  ))}
                </Command.Group>
              )
            })}
          </Command.List>
        </Command>
      </div>
    </div>
  )
}

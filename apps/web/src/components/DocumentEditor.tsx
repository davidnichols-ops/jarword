/** DocumentEditor — TipTap-based rich text editor with KaTeX math.
 *
 * Features:
 * - StarterKit (paragraph, heading, bold, italic, code, lists, blockquote)
 * - Link extension for hyperlinks
 * - Placeholder extension
 * - CodeBlockLowlight for syntax highlighting
 * - TaskList/TaskItem for todo lists
 * - Custom math extensions (inline $...$ and block $$...$$) rendered with KaTeX
 * - Toolbar with formatting buttons
 * - Export to markdown
 * - Word count display
 * - Auto-save indicator (debounced save to store)
 * - Provenance highlighting preserved from DocumentPane
 * - Edit mode and read mode
 */

import { useEffect, useMemo, useRef, useState, useCallback } from 'react'
import { useEditor, EditorContent } from '@tiptap/react'
import StarterKit from '@tiptap/starter-kit'
import Link from '@tiptap/extension-link'
import Placeholder from '@tiptap/extension-placeholder'
import CodeBlockLowlight from '@tiptap/extension-code-block-lowlight'
import TaskList from '@tiptap/extension-task-list'
import TaskItem from '@tiptap/extension-task-item'
import { Table } from '@tiptap/extension-table'
import { TableRow } from '@tiptap/extension-table-row'
import { TableCell } from '@tiptap/extension-table-cell'
import { TableHeader } from '@tiptap/extension-table-header'
import Image from '@tiptap/extension-image'
import { createLowlight, common } from 'lowlight'
import { Download, Eye, Pencil, Check, Loader2, FileText, RefreshCw } from 'lucide-react'
import { useStore } from '../store'
import type { Document } from '../types'
import { EditorToolbar } from './EditorToolbar'
import { Math as MathInline, MathBlock } from '../extensions/math'
import { contentToMarkdown, contentToText, countWords } from '../utils/markdown'
import { SlashMenuExtension } from './document/SlashMenuExtension'
import { SlashMenu } from './document/SlashMenu'
import { exportDocumentToPdf } from '../lib/exportPdf'
import { SyncIndicator } from './SyncIndicator'
import { FindReplaceBar } from './FindReplaceBar'
import { SyncConflictDialog, type ResolvedConflict } from './SyncConflictDialog'

const lowlight = createLowlight(common)

type SaveStatus = 'idle' | 'saving' | 'saved'

interface DocumentEditorProps {
  /** Force read-only mode (no toolbar, no editing). */
  readOnly?: boolean
}

export function DocumentEditor({ readOnly = false }: DocumentEditorProps) {
  const {
    currentDocument,
    currentProject,
    highlightedSpans,
    selectedNode,
    currentGraph,
    setSearchNodes,
    setEditor,
    syncStatus,
    syncing,
    syncToGraph,
    loadSyncStatus,
  } = useStore()

  const [editMode, setEditMode] = useState(!readOnly)
  const [saveStatus, setSaveStatus] = useState<SaveStatus>('idle')
  const [wordCount, setWordCount] = useState(0)
  const [searchText, setSearchText] = useState('')
  const [searchMatches, setSearchMatches] = useState<number[]>([])
  const [pdfStatus, setPdfStatus] = useState<'idle' | 'preparing'>('idle')
  const [conflictDialogOpen, setConflictDialogOpen] = useState(false)
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const searchRef = useRef<HTMLInputElement>(null)

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        codeBlock: false, // replaced by CodeBlockLowlight
      }),
      Link.configure({
        openOnClick: false,
        HTMLAttributes: { class: 'editor-link' },
      }),
      Placeholder.configure({
        placeholder: 'Start writing or press / for commands…',
      }),
      CodeBlockLowlight.configure({
        lowlight,
      }),
      TaskList,
      TaskItem.configure({ nested: true }),
      Table.configure({ resizable: true }),
      TableRow,
      TableCell,
      TableHeader,
      Image.configure({ inline: false, allowBase64: true }),
      MathInline,
      MathBlock,
      SlashMenuExtension,
    ],
    content: '',
    editable: editMode,
    onUpdate: ({ editor }) => {
      const text = contentToText(editor.getJSON())
      setWordCount(countWords(text))
      setSaveStatus('saving')
      // Debounced auto-save (just updates status — real persistence is via store)
      if (saveTimer.current) clearTimeout(saveTimer.current)
      saveTimer.current = setTimeout(() => {
        setSaveStatus('saved')
        // Auto-save to store document content if a document is loaded.
        // Guard against the editor being destroyed before the timer fires
        // (e.g. component unmounted during the debounce window).
        if (editor.isDestroyed) return
        const doc = useStore.getState().currentDocument
        if (doc) {
          useStore.setState({
            currentDocument: { ...doc, content: editor.getText() },
          })
        }
      }, 800)
    },
  })

  // Sync edit mode with editor
  useEffect(() => {
    if (editor) {
      editor.setEditable(editMode && !readOnly)
    }
  }, [editor, editMode, readOnly])

  // Publish the editor instance to the global store so other components
  // (e.g. DocumentOutline) can read heading structure and scroll position.
  useEffect(() => {
    setEditor(editor)
    return () => setEditor(null)
  }, [editor, setEditor])

  // Load document content into editor
  useEffect(() => {
    if (!editor || !currentDocument) return
    // For now, load as plain text paragraphs
    const lines = currentDocument.content.split('\n')
    const content: unknown = {
      type: 'doc',
      content: lines.map((line) => ({
        type: 'paragraph',
        content: line ? [{ type: 'text', text: line }] : [],
      })),
    }
    editor.commands.setContent(content as never)
    const text = contentToText(editor.getJSON())
    setWordCount(countWords(text))
  }, [editor, currentDocument?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  // Load sync status when a document is loaded
  useEffect(() => {
    if (currentDocument) {
      loadSyncStatus()
    }
  }, [currentDocument?.id, loadSyncStatus]) // eslint-disable-line react-hooks/exhaustive-deps

  // Press / to focus document search (only in read mode)
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const active = document.activeElement
      if (
        active &&
        (active.tagName === 'INPUT' ||
          active.tagName === 'TEXTAREA' ||
          active.tagName === 'SELECT' ||
          (active as HTMLElement).isContentEditable)
      ) {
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
    const highlightEl = scrollRef.current.querySelector(
      '.provenance-highlight'
    ) as HTMLElement | null
    if (highlightEl) {
      const prefersReducedMotion = window.matchMedia(
        '(prefers-reduced-motion: reduce)'
      ).matches
      highlightEl.scrollIntoView({
        behavior: prefersReducedMotion ? 'auto' : 'smooth',
        block: 'center',
      })
    }
  }, [selectedNode, highlightedSpans])

  // Compute search match positions
  const searchHighlights = useMemo(() => {
    if (!searchText || !currentDocument) {
      setSearchMatches([])
      return []
    }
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
  const allHighlights = useMemo(
    () => [...highlightedSpans, ...searchHighlights],
    [highlightedSpans, searchHighlights]
  )

  // Find nodes whose provenance overlaps with search matches
  const overlappingNodeIds = useMemo(() => {
    if (searchHighlights.length === 0 || !currentGraph) return new Set<string>()
    const ids = new Set<string>()
    for (const node of currentGraph.nodes) {
      for (const prov of node.provenance) {
        for (const sr of searchHighlights) {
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

  const handleExportMarkdown = useCallback(() => {
    if (!editor) return
    const md = contentToMarkdown(editor.getJSON())
    const blob = new Blob([md], { type: 'text/markdown' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = (currentDocument?.filename ?? 'document') + '.md'
    a.click()
    URL.revokeObjectURL(url)
  }, [editor, currentDocument])

  const handleExportPdf = useCallback(() => {
    if (!editor) return
    const editorEl = editor.view.dom as HTMLElement
    setPdfStatus('preparing')
    exportDocumentToPdf(currentDocument?.filename ?? 'document', editorEl)
      .catch(() => {
        // Ignore errors — the print dialog may be blocked in some environments
      })
      .finally(() => {
        // Reset status after a short delay so the user sees the feedback
        setTimeout(() => setPdfStatus('idle'), 800)
      })
  }, [editor, currentDocument])

  const handleSyncToGraph = useCallback(() => {
    syncToGraph()
  }, [syncToGraph])

  const handleResolveConflicts = useCallback((_resolutions: ResolvedConflict[]) => {
    // For now, re-sync to graph after resolution. A full implementation
    // would apply per-conflict resolutions via a patch.
    setConflictDialogOpen(false)
    syncToGraph()
  }, [syncToGraph])

  // Build provenance overlay segments from the raw document content
  const provenanceSegments = useMemo(() => {
    if (!currentDocument) return []
    return buildSegments(currentDocument.content, allHighlights)
  }, [currentDocument, allHighlights])

  if (!currentDocument) {
    return (
      <div className="pane document-pane">
        <div className="pane-header">
          <h2>Document</h2>
        </div>
        <div className="pane-body empty">
          <div className="empty-icon">📄</div>
          <div className="empty-title">No document loaded</div>
          <div className="empty-hint">
            Ingest text to see it here with provenance highlights.
          </div>
        </div>
      </div>
    )
  }

  const isEditing = editMode && !readOnly

  return (
    <div className="pane document-pane">
      <div className="pane-header">
        <h2 title={currentDocument.filename}>{currentDocument.filename}</h2>
        <span className="badge">{currentDocument.format}</span>
        {currentDocument.lossy && <span className="badge warning">lossy</span>}
        <span className="badge">{currentDocument.chunks.length} chunks</span>
        <div className="pane-header-actions">
          <SyncIndicator
            status={syncStatus}
            syncing={syncing}
            onSync={handleSyncToGraph}
            onResolveConflicts={() => setConflictDialogOpen(true)}
          />
          {!readOnly && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={handleSyncToGraph}
              disabled={syncing}
              aria-label="Sync to graph"
              title="Sync document to graph"
            >
              {syncing ? (
                <Loader2 size={14} className="spin" />
              ) : (
                <RefreshCw size={14} />
              )}
            </button>
          )}
          {!readOnly && (
            <button
              type="button"
              className="btn btn-sm mode-toggle-btn"
              onClick={() => setEditMode((m) => !m)}
              aria-label={isEditing ? 'Switch to read mode' : 'Switch to edit mode'}
              title={isEditing ? 'Read mode' : 'Edit mode'}
            >
              {isEditing ? <Eye size={14} /> : <Pencil size={14} />}
            </button>
          )}
          <button
            type="button"
            className="btn btn-sm"
            onClick={handleExportMarkdown}
            aria-label="Export to markdown"
            title="Export to markdown"
          >
            <Download size={14} />
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={handleExportPdf}
            disabled={pdfStatus === 'preparing'}
            aria-label="Export to PDF"
            title="Export to PDF"
          >
            {pdfStatus === 'preparing' ? (
              <Loader2 size={14} className="spin" />
            ) : (
              <FileText size={14} />
            )}
          </button>
        </div>
      </div>

      {isEditing && <EditorToolbar editor={editor} />}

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
          <span
            className="badge"
            style={{ background: 'rgba(99,102,241,0.2)', color: 'var(--primary)' }}
          >
            {searchMatches.length} match{searchMatches.length !== 1 ? 'es' : ''}
            {overlappingNodeIds.size > 0 &&
              ` · ${overlappingNodeIds.size} node${overlappingNodeIds.size !== 1 ? 's' : ''}`}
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

      {currentProject && currentDocument && (
        <FindReplaceBar projectId={currentProject.id} documentId={currentDocument.id} />
      )}

      <div className="pane-body document-editor-body" ref={scrollRef}>
        {selectedNode && (
          <div className="selection-info">
            Selected: <strong>{selectedNode.label}</strong>
            {highlightedSpans.length > 0 && (
              <span style={{ marginLeft: '8px', color: 'var(--text-faint)' }}>
                {' '}
                — {highlightedSpans.length} source span
                {highlightedSpans.length > 1 ? 's' : ''}
              </span>
            )}
          </div>
        )}

        {/* Provenance overlay — shown when there are highlights (read mode) */}
        {!isEditing && provenanceSegments.length > 0 && (highlightedSpans.length > 0 || searchText) && (
          <div className="provenance-overlay" aria-label="Provenance highlights">
            <pre>
              {provenanceSegments.map((seg, i) => (
                <span
                  key={i}
                  className={
                    seg.type === 'provenance'
                      ? 'provenance-highlight'
                      : seg.type === 'search'
                      ? 'search-highlight'
                      : seg.type === 'both'
                      ? 'provenance-highlight search-highlight'
                      : ''
                  }
                >
                  {seg.text}
                </span>
              ))}
            </pre>
          </div>
        )}

        <EditorContent editor={editor} className="document-editor-content" />
        {isEditing && <SlashMenu editor={editor} />}
      </div>

      <div className="editor-status-bar">
        <span className="word-count">{wordCount} words</span>
        {pdfStatus === 'preparing' && (
          <span className="save-status save-saving">
            <Loader2 size={12} className="spin" /> Preparing PDF…
          </span>
        )}
        {isEditing && (
          <span
            className={`save-status save-${saveStatus}`}
            role="status"
            aria-live="polite"
          >
            {saveStatus === 'saving' && (
              <>
                <Loader2 size={12} className="spin" /> Saving…
              </>
            )}
            {saveStatus === 'saved' && (
              <>
                <Check size={12} /> Saved
              </>
            )}
            {saveStatus === 'idle' && 'Ready'}
          </span>
        )}
      </div>

      <SyncConflictDialog
        open={conflictDialogOpen}
        conflicts={syncStatus?.conflicts ?? []}
        onClose={() => setConflictDialogOpen(false)}
        onApply={handleResolveConflicts}
      />
    </div>
  )
}

/** Build text segments with highlight type classification. */
function buildSegments(
  content: string,
  highlights: { start: number; end: number }[]
): { text: string; type: 'none' | 'provenance' | 'search' | 'both' }[] {
  if (highlights.length === 0) {
    return [{ text: content, type: 'none' }]
  }
  // Sort and merge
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
    const type: 'provenance' | 'none' = inProv ? 'provenance' : 'none'
    let end = pos + 1
    while (end < totalLen) {
      const nextInProv = provSet.has(end)
      const nextType: 'provenance' | 'none' = nextInProv ? 'provenance' : 'none'
      if (nextType !== type) break
      end++
    }
    segments.push({ text: content.slice(pos, end), type })
    pos = end
  }
  return segments
}

export default DocumentEditor

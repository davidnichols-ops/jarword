/** ImportDialog — modal for importing PDF/DOCX/TXT/MD files.
 *
 * Features:
 *  - Drag & drop zone (also click-to-browse)
 *  - Supported-formats display (.pdf, .docx, .txt, .md)
 *  - File list with name, size, and type
 *  - Parsing progress indicator (per file)
 *  - Collapsible text preview before ingestion
 *  - Batch import for multiple files
 *  - File-size warning for files > 10 MB
 *
 * The dialog calls `api.ingestFile` for each queued file, showing
 * per-file progress and a cumulative result list. Closes on Escape,
 * backdrop click, or the X button.
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import {
  X,
  Upload,
  FileText,
  Loader2,
  CheckCircle2,
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  Trash2,
} from 'lucide-react'
import { api, type IngestFileResult } from '../api/client'
import { useStore } from '../store'
import { toast } from '../lib/toast'

/** Supported file extensions (lowercase, with leading dot). */
const SUPPORTED_FORMATS = ['.pdf', '.docx', '.doc', '.txt', '.md', '.json'] as const

/** Files larger than this trigger a size warning. */
const SIZE_WARN_BYTES = 10 * 1024 * 1024 // 10 MB

/** Maximum characters shown in the per-file text preview. */
const PREVIEW_LIMIT = 800

/** Per-file import state in the queue. */
interface FileEntry {
  file: File
  status: 'queued' | 'importing' | 'done' | 'error'
  result?: IngestFileResult
  error?: string
  preview?: string
  previewOpen: boolean
}

export interface ImportDialogProps {
  /** Whether the dialog is currently open. */
  open: boolean
  /** Called when the dialog should close (Escape, backdrop, X). */
  onClose: () => void
}

/** Human-readable file size. */
function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

/** Derive a short type label from a filename. */
function typeLabel(name: string): string {
  const i = name.lastIndexOf('.')
  return i >= 0 ? name.slice(i + 1).toLowerCase() : 'file'
}

/** True if the file extension is supported. */
function isSupported(file: File): boolean {
  const lower = file.name.toLowerCase()
  return SUPPORTED_FORMATS.some((ext) => lower.endsWith(ext))
}

export function ImportDialog({ open, onClose }: ImportDialogProps) {
  const [entries, setEntries] = useState<FileEntry[]>([])
  const [dragOver, setDragOver] = useState(false)
  const [importing, setImporting] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const closeBtnRef = useRef<HTMLButtonElement>(null)

  const currentProject = useStore((s) => s.currentProject)
  const loadHeadGraph = useStore((s) => s.loadHeadGraph)
  const loadDocuments = useStore((s) => s.loadDocuments)

  // Close on Escape.
  useEffect(() => {
    if (!open) return
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        e.stopPropagation()
        onClose()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open, onClose])

  // Lock body scroll while open.
  useEffect(() => {
    if (!open) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = prev
    }
  }, [open])

  // Reset state + focus the close button when the dialog opens.
  useEffect(() => {
    if (open) {
      setEntries([])
      setDragOver(false)
      setImporting(false)
      requestAnimationFrame(() => closeBtnRef.current?.focus())
    }
  }, [open])

  /** Add files (from drop or input) to the queue, filtering unsupported. */
  const addFiles = useCallback((files: FileList | File[]) => {
    const incoming = Array.from(files)
    const supported = incoming.filter(isSupported)
    const rejected = incoming.length - supported.length
    if (rejected > 0) {
      toast.warning(`${rejected} unsupported file(s) skipped`)
    }
    if (supported.length === 0) return
    setEntries((prev) => [
      ...prev,
      ...supported.map((file) => ({
        file,
        status: 'queued' as const,
        previewOpen: false,
      })),
    ])
  }, [])

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault()
      e.stopPropagation()
      setDragOver(false)
      if (e.dataTransfer.files.length > 0) {
        addFiles(e.dataTransfer.files)
      }
    },
    [addFiles],
  )

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setDragOver(true)
  }, [])

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setDragOver(false)
  }, [])

  const handleBrowse = useCallback(() => {
    fileInputRef.current?.click()
  }, [])

  const handleFileInput = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      if (e.target.files) addFiles(e.target.files)
      e.target.value = ''
    },
    [addFiles],
  )

  /** Remove a file from the queue. */
  const removeEntry = useCallback((index: number) => {
    setEntries((prev) => prev.filter((_, i) => i !== index))
  }, [])

  /** Toggle the collapsible preview for a file. */
  const togglePreview = useCallback((index: number) => {
    setEntries((prev) =>
      prev.map((entry, i) =>
        i === index ? { ...entry, previewOpen: !entry.previewOpen } : entry,
      ),
    )
  }, [])

  /** Import a single file, updating its entry as it progresses.
   * Returns true if the import succeeded. */
  const importOne = useCallback(
    async (projectId: string, index: number, file: File): Promise<boolean> => {
      setEntries((prev) =>
        prev.map((entry, i) =>
          i === index ? { ...entry, status: 'importing', error: undefined } : entry,
        ),
      )
      try {
        const result = await api.ingestFile(projectId, file)
        const preview = file.name.toLowerCase().endsWith('.md')
          ? await file.text().catch(() => '')
          : ''
        setEntries((prev) =>
          prev.map((entry, i) =>
            i === index
              ? { ...entry, status: 'done', result, preview: preview.slice(0, PREVIEW_LIMIT) }
              : entry,
          ),
        )
        return true
      } catch (e) {
        const msg = e instanceof Error ? e.message : 'Import failed'
        setEntries((prev) =>
          prev.map((entry, i) =>
            i === index ? { ...entry, status: 'error', error: msg } : entry,
          ),
        )
        return false
      }
    },
    [],
  )

  /** Import every queued file sequentially (batch import). */
  const handleImportAll = useCallback(async () => {
    const project = currentProject
    if (!project) {
      toast.error('No project selected')
      return
    }
    const queued = entries
      .map((entry, index) => ({ entry, index }))
      .filter(({ entry }) => entry.status === 'queued' || entry.status === 'error')
    if (queued.length === 0) return

    setImporting(true)
    let success = 0
    for (const { entry, index } of queued) {
      const ok = await importOne(project.id, index, entry.file)
      if (ok) success += 1
    }
    setImporting(false)
    if (success > 0) {
      toast.success(`Imported ${success} file(s)`)
      await loadHeadGraph()
      await loadDocuments()
    }
  }, [currentProject, entries, importOne, loadHeadGraph, loadDocuments])

  if (!open) return null

  const queuedCount = entries.filter((e) => e.status === 'queued' || e.status === 'error').length
  const doneCount = entries.filter((e) => e.status === 'done').length
  const hasLargeFile = entries.some((e) => e.file.size > SIZE_WARN_BYTES)

  return (
    <div
      className="export-dialog-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Import files"
      onClick={onClose}
    >
      <div
        className="export-dialog"
        onClick={(e) => e.stopPropagation()}
        style={{ maxWidth: 640 }}
      >
        <div className="export-dialog-header">
          <h2 className="export-dialog-title">Import Files</h2>
          <button
            ref={closeBtnRef}
            type="button"
            className="export-dialog-close"
            onClick={onClose}
            aria-label="Close import dialog"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <div className="export-dialog-body">
          {!currentProject && (
            <p className="export-dialog-empty" data-testid="import-no-project">
              No project selected. Open a project to import files.
            </p>
          )}

          {currentProject && (
            <>
              {/* Drop zone */}
              <div
                className={`import-dropzone ${dragOver ? 'drag-over' : ''}`}
                onDrop={handleDrop}
                onDragOver={handleDragOver}
                onDragLeave={handleDragLeave}
                onClick={handleBrowse}
                role="button"
                tabIndex={0}
                aria-label="Drop files here or click to browse"
                data-testid="import-dropzone"
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    handleBrowse()
                  }
                }}
              >
                <Upload size={28} aria-hidden="true" />
                <div className="import-dropzone-text">
                  <strong>Drop files here</strong> or click to browse
                </div>
                <div className="import-formats" data-testid="import-formats">
                  Supported: .pdf, .docx, .txt, .md, .json
                </div>
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  accept={SUPPORTED_FORMATS.join(',')}
                  onChange={handleFileInput}
                  style={{ display: 'none' }}
                  aria-label="File input"
                  data-testid="import-file-input"
                />
              </div>

              {/* Large file warning */}
              {hasLargeFile && (
                <div
                  className="import-warning"
                  role="alert"
                  data-testid="import-size-warning"
                >
                  <AlertTriangle size={14} aria-hidden="true" />
                  <span>One or more files exceed 10 MB — import may take a moment.</span>
                </div>
              )}

              {/* File list */}
              {entries.length > 0 && (
                <ul className="import-file-list" role="list" aria-label="Queued files">
                  {entries.map((entry, index) => (
                    <li key={`${entry.file.name}-${index}`} className="import-file-item">
                      <div className="import-file-row">
                        <FileText size={16} aria-hidden="true" />
                        <div className="import-file-info">
                          <span className="import-file-name">{entry.file.name}</span>
                          <span className="import-file-meta">
                            {formatSize(entry.file.size)} · {typeLabel(entry.file.name)}
                            {entry.file.size > SIZE_WARN_BYTES && (
                              <span className="import-file-warn" title="Large file">
                                {' '}· large
                              </span>
                            )}
                          </span>
                        </div>
                        <div className="import-file-status">
                          {entry.status === 'queued' && (
                            <button
                              type="button"
                              className="btn btn-sm import-remove-btn"
                              onClick={() => removeEntry(index)}
                              aria-label={`Remove ${entry.file.name}`}
                              disabled={importing}
                            >
                              <Trash2 size={14} aria-hidden="true" />
                            </button>
                          )}
                          {entry.status === 'importing' && (
                            <Loader2 size={16} className="spin" aria-label="Importing" />
                          )}
                          {entry.status === 'done' && (
                            <CheckCircle2
                              size={16}
                              aria-label="Imported"
                              data-testid={`import-done-${index}`}
                            />
                          )}
                          {entry.status === 'error' && (
                            <AlertTriangle
                              size={16}
                              aria-label="Import failed"
                              data-testid={`import-error-${index}`}
                            />
                          )}
                        </div>
                      </div>

                      {entry.status === 'done' && entry.result && (
                        <div className="import-file-result" data-testid={`import-result-${index}`}>
                          {entry.result.pages} page(s) · {entry.result.word_count} words
                        </div>
                      )}
                      {entry.status === 'error' && entry.error && (
                        <div className="import-file-error" role="alert">
                          {entry.error}
                        </div>
                      )}

                      {/* Collapsible preview (markdown files only) */}
                      {entry.status === 'done' && entry.preview && (
                        <button
                          type="button"
                          className="import-preview-toggle"
                          onClick={() => togglePreview(index)}
                          aria-label={`Toggle preview for ${entry.file.name}`}
                          aria-expanded={entry.previewOpen}
                        >
                          {entry.previewOpen ? (
                            <ChevronDown size={14} aria-hidden="true" />
                          ) : (
                            <ChevronRight size={14} aria-hidden="true" />
                          )}
                          <span>Preview</span>
                        </button>
                      )}
                      {entry.status === 'done' && entry.preview && entry.previewOpen && (
                        <pre className="import-preview" data-testid={`import-preview-${index}`}>
                          {entry.preview}
                        </pre>
                      )}
                    </li>
                  ))}
                </ul>
              )}

              {/* Progress / summary */}
              {(importing || doneCount > 0) && (
                <div className="import-progress" data-testid="import-progress">
                  {importing ? (
                    <>
                      <Loader2 size={14} className="spin" aria-hidden="true" />
                      <span>Importing…</span>
                    </>
                  ) : (
                    <span>{doneCount} of {entries.length} imported</span>
                  )}
                </div>
              )}

              {/* Actions */}
              <div className="export-dialog-actions">
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  onClick={handleImportAll}
                  disabled={importing || queuedCount === 0}
                  aria-label="Import queued files"
                  data-testid="import-button"
                >
                  <Upload size={14} aria-hidden="true" />
                  <span>
                    {importing
                      ? 'Importing…'
                      : queuedCount > 0
                        ? `Import ${queuedCount} file(s)`
                        : 'Import'}
                  </span>
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}

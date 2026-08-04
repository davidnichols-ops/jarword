/** ExportDialog — modal for exporting a CogGraph to multiple formats.
 *
 * Lets the user pick an export format (Markdown, LaTeX, HTML, JSON,
 * Mermaid, CSV) and an optional document template. Shows a live preview
 * of the first 500 characters of the exported content, with buttons to
 * download the file or copy the content to the clipboard.
 *
 * Closes on Escape, backdrop click, or the X button. The dialog is
 * marked aria-modal with role="dialog".
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { X, Download, Copy, Check, Loader2 } from 'lucide-react'
import { api, type ExportFormat, type TemplateInfo } from '../api/client'
import { useStore } from '../store'

/** Format option for the dropdown. */
interface FormatOption {
  value: ExportFormat
  label: string
}

const FORMAT_OPTIONS: FormatOption[] = [
  { value: 'markdown', label: 'Markdown' },
  { value: 'latex', label: 'LaTeX' },
  { value: 'html', label: 'HTML' },
  { value: 'json', label: 'JSON' },
  { value: 'mermaid', label: 'Mermaid' },
  { value: 'csv', label: 'CSV' },
  { value: 'obsidian', label: 'Obsidian Vault' },
]

/** File extension for each format (used when triggering a download). */
const FORMAT_EXTENSIONS: Record<ExportFormat, string> = {
  markdown: 'md',
  latex: 'tex',
  html: 'html',
  json: 'json',
  mermaid: 'mmd',
  csv: 'csv',
  obsidian: 'md',
}

/** Maximum number of characters shown in the preview area. */
const PREVIEW_LIMIT = 500

export interface ExportDialogProps {
  /** Whether the dialog is currently open. */
  open: boolean
  /** Called when the dialog should close (Escape, backdrop, X). */
  onClose: () => void
}

export function ExportDialog({ open, onClose }: ExportDialogProps) {
  const [format, setFormat] = useState<ExportFormat>('markdown')
  const [templateId, setTemplateId] = useState<string>('')
  const [templates, setTemplates] = useState<TemplateInfo[]>([])
  const [content, setContent] = useState<string>('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const [outputDir, setOutputDir] = useState<string>('')
  const [obsidianResult, setObsidianResult] = useState<string | null>(null)

  const dialogRef = useRef<HTMLDivElement>(null)
  const closeBtnRef = useRef<HTMLButtonElement>(null)

  const currentProject = useStore((s) => s.currentProject)
  const currentGraph = useStore((s) => s.currentGraph)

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

  // Load templates when the dialog opens.
  useEffect(() => {
    if (!open) return
    let cancelled = false
    api
      .getTemplates()
      .then((data) => {
        if (!cancelled) setTemplates(data.templates)
      })
      .catch(() => {
        // Templates are optional — silently ignore load failures.
      })
    return () => {
      cancelled = true
    }
  }, [open])

  // Reset state when the dialog opens.
  useEffect(() => {
    if (open) {
      setFormat('markdown')
      setTemplateId('')
      setContent('')
      setError(null)
      setCopied(false)
      setLoading(false)
      setOutputDir('')
      setObsidianResult(null)
      requestAnimationFrame(() => closeBtnRef.current?.focus())
    }
  }, [open])

  /** Fetch the exported content for the current format/template selection. */
  const fetchExport = useCallback(async () => {
    if (!currentProject || !currentGraph) return
    setLoading(true)
    setError(null)
    setCopied(false)
    try {
      const result = await api.exportToFormat(
        currentProject.id,
        currentGraph.id,
        format,
        templateId || undefined,
      )
      setContent(result)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Export failed')
      setContent('')
    } finally {
      setLoading(false)
    }
  }, [currentProject, currentGraph, format, templateId])

  // Auto-fetch when format or template changes (once a graph is available).
  // Skip for Obsidian — it writes files to disk server-side, no preview.
  useEffect(() => {
    if (!open || !currentProject || !currentGraph) return
    if (format === 'obsidian') return
    void fetchExport()
  }, [open, currentProject, currentGraph, format, templateId, fetchExport])

  /** Export the head graph to an Obsidian vault on disk. */
  const handleObsidianExport = useCallback(async () => {
    if (!currentProject || !outputDir) return
    setLoading(true)
    setError(null)
    setObsidianResult(null)
    try {
      const result = await api.exportToObsidian(currentProject.id, outputDir)
      setObsidianResult(
        `Exported ${result.nodes_exported} node(s) to ${result.path}`,
      )
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Obsidian export failed')
    } finally {
      setLoading(false)
    }
  }, [currentProject, outputDir])

  /** Trigger a browser download of the exported content. */
  const handleDownload = useCallback(() => {
    if (!content) return
    const ext = FORMAT_EXTENSIONS[format]
    const filename = `${currentGraph?.id ?? 'graph'}.${ext}`
    const mime =
      format === 'html'
        ? 'text/html'
        : format === 'json'
          ? 'application/json'
          : format === 'csv'
            ? 'text/csv'
            : 'text/plain'
    const blob = new Blob([content], { type: mime })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }, [content, format, currentGraph])

  /** Copy the exported content to the clipboard. */
  const handleCopy = useCallback(async () => {
    if (!content) return
    try {
      await navigator.clipboard.writeText(content)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      // Clipboard may be unavailable (permissions, non-secure context).
      setError('Could not copy to clipboard')
    }
  }, [content])

  if (!open) return null

  const preview = content.slice(0, PREVIEW_LIMIT)
  const truncated = content.length > PREVIEW_LIMIT

  return (
    <div
      className="export-dialog-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Export graph"
      onClick={onClose}
    >
      <div
        className="export-dialog"
        ref={dialogRef}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="export-dialog-header">
          <h2 className="export-dialog-title">Export Graph</h2>
          <button
            ref={closeBtnRef}
            type="button"
            className="export-dialog-close"
            onClick={onClose}
            aria-label="Close export dialog"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <div className="export-dialog-body">
          {!currentGraph && (
            <p className="export-dialog-empty" data-testid="export-no-graph">
              No graph is currently loaded. Open a project with a graph to export.
            </p>
          )}

          {currentGraph && (
            <>
              <div className="export-dialog-field">
                <label className="export-dialog-label" htmlFor="export-format">
                  Format
                </label>
                <select
                  id="export-format"
                  className="export-dialog-select"
                  value={format}
                  onChange={(e) => setFormat(e.target.value as ExportFormat)}
                  aria-label="Export format"
                >
                  {FORMAT_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>

              {format === 'obsidian' ? (
                <>
                  <div className="export-dialog-field">
                    <label className="export-dialog-label" htmlFor="export-output-dir">
                      Output directory
                    </label>
                    <input
                      id="export-output-dir"
                      className="export-dialog-input"
                      type="text"
                      value={outputDir}
                      onChange={(e) => setOutputDir(e.target.value)}
                      placeholder="/path/to/obsidian/vault"
                      aria-label="Obsidian output directory"
                    />
                  </div>

                  {error && (
                    <div className="export-dialog-error" role="alert" data-testid="export-error">
                      {error}
                    </div>
                  )}

                  {obsidianResult && !error && (
                    <div className="export-dialog-success" data-testid="export-obsidian-result">
                      {obsidianResult}
                    </div>
                  )}

                  <div className="export-dialog-actions">
                    <button
                      type="button"
                      className="btn btn-sm export-dialog-btn"
                      onClick={handleObsidianExport}
                      disabled={!outputDir || loading}
                      aria-label="Export to Obsidian vault"
                    >
                      {loading ? (
                        <>
                          <Loader2 size={14} className="spin" aria-hidden="true" />
                          <span>Exporting…</span>
                        </>
                      ) : (
                        <>
                          <Download size={14} aria-hidden="true" />
                          <span>Export to Vault</span>
                        </>
                      )}
                    </button>
                  </div>
                </>
              ) : (
                <>
                  <div className="export-dialog-field">
                    <label className="export-dialog-label" htmlFor="export-template">
                      Template
                    </label>
                    <select
                      id="export-template"
                      className="export-dialog-select"
                      value={templateId}
                      onChange={(e) => setTemplateId(e.target.value)}
                      aria-label="Export template"
                    >
                      <option value="">No template</option>
                      {templates.map((tmpl) => (
                        <option key={tmpl.id} value={tmpl.id}>
                          {tmpl.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  {error && (
                    <div className="export-dialog-error" role="alert" data-testid="export-error">
                      {error}
                    </div>
                  )}

                  <div className="export-dialog-preview-wrapper">
                    <div className="export-dialog-preview-label">Preview</div>
                    <pre
                      className="export-dialog-preview"
                      data-testid="export-preview"
                      aria-label="Export preview"
                    >
                      {loading ? (
                        <span className="export-dialog-loading">
                          <Loader2 size={16} className="spin" aria-hidden="true" /> Loading…
                        </span>
                      ) : preview ? (
                        preview
                      ) : (
                        <span className="export-dialog-preview-placeholder">
                          Select a format to preview the exported content.
                        </span>
                      )}
                      {truncated && !loading && (
                        <span className="export-dialog-preview-truncated">
                          {'\n'}… ({content.length - PREVIEW_LIMIT} more characters)
                        </span>
                      )}
                    </pre>
                  </div>

                  <div className="export-dialog-actions">
                    <button
                      type="button"
                      className="btn btn-sm export-dialog-btn"
                      onClick={handleDownload}
                      disabled={!content || loading}
                      aria-label="Download export"
                    >
                      <Download size={14} aria-hidden="true" />
                      <span>Download</span>
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm export-dialog-btn"
                      onClick={handleCopy}
                      disabled={!content || loading}
                      aria-label="Copy to clipboard"
                    >
                      {copied ? (
                        <>
                          <Check size={14} aria-hidden="true" />
                          <span>Copied!</span>
                        </>
                      ) : (
                        <>
                          <Copy size={14} aria-hidden="true" />
                          <span>Copy to clipboard</span>
                        </>
                      )}
                    </button>
                  </div>
                </>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}

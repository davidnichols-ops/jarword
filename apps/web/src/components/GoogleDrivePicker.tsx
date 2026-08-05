/** GoogleDrivePicker — modal file picker for Google Drive.
 *
 * Fetches the user's Drive files on open, supports search + file-type filter,
 * multi-select with checkboxes, and batch import with progress feedback.
 */

import { useState, useEffect, useCallback, useMemo, useRef } from 'react'
import { api, getClientId, type DriveFile } from '../api/client'
import { FileText, File, Sheet, Presentation, Search, Loader2, FileImage } from 'lucide-react'
import { ImportProgress, type ImportFileEntry } from './ImportProgress'

export interface GoogleDrivePickerProps {
  userId?: string
  projectId: string
  onClose?: () => void
  onImported?: (results: { document_id: string; graph_id: string }[]) => void
}

type FileTypeFilter = 'all' | 'documents' | 'pdfs' | 'spreadsheets'

const FILE_TYPE_MAP: Record<FileTypeFilter, string | undefined> = {
  all: undefined,
  documents: 'document',
  pdfs: 'pdf',
  spreadsheets: 'spreadsheet',
}

function fileIcon(mimeType: string) {
  if (mimeType.includes('spreadsheet')) return <Sheet size={18} aria-hidden="true" />
  if (mimeType.includes('presentation')) return <Presentation size={18} aria-hidden="true" />
  if (mimeType.includes('pdf')) return <FileText size={18} aria-hidden="true" />
  if (mimeType.startsWith('application/vnd.google-apps.document')) return <FileText size={18} aria-hidden="true" />
  if (mimeType.startsWith('image/')) return <FileImage size={18} aria-hidden="true" />
  if (mimeType.startsWith('text/') || mimeType.includes('markdown') || mimeType.includes('word'))
    return <FileText size={18} aria-hidden="true" />
  return <File size={18} aria-hidden="true" />
}

function formatDate(iso: string): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleDateString()
}

function formatSize(bytes?: string): string {
  if (!bytes) return ''
  const n = Number(bytes)
  if (!Number.isFinite(n)) return ''
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / (1024 * 1024)).toFixed(1)} MB`
}

export function GoogleDrivePicker({ userId = getClientId(), projectId, onClose, onImported }: GoogleDrivePickerProps) {
  const [files, setFiles] = useState<DriveFile[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [typeFilter, setTypeFilter] = useState<FileTypeFilter>('all')
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [importing, setImporting] = useState(false)
  const [importFiles, setImportFiles] = useState<ImportFileEntry[]>([])
  const [importResults, setImportResults] = useState<{ document_id: string; graph_id: string }[]>([])
  const cancelledRef = useRef(false)

  const fetchFiles = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const { files: fetched } = await api.listDriveFiles(userId, {
        file_type: FILE_TYPE_MAP[typeFilter],
        page_size: 100,
      })
      setFiles(fetched)
    } catch (e) {
      setError(`Failed to load files: ${(e as Error).message}`)
    } finally {
      setLoading(false)
    }
  }, [userId, typeFilter])

  useEffect(() => {
    fetchFiles()
  }, [fetchFiles])

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return files
    return files.filter((f) => f.name.toLowerCase().includes(q))
  }, [files, search])

  const toggleSelect = useCallback((id: string) => {
    setSelected((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }, [])

  const handleImport = useCallback(async () => {
    const targets = files.filter((f) => selected.has(f.id))
    if (targets.length === 0) return
    setImporting(true)
    const entries: ImportFileEntry[] = targets.map((f) => ({ name: f.name, status: 'pending' }))
    setImportFiles(entries)
    setImportResults([])
    cancelledRef.current = false

    const results: { document_id: string; graph_id: string }[] = []
    for (let i = 0; i < targets.length; i++) {
      if (cancelledRef.current) {
        // Mark remaining as error/cancelled.
        setImportFiles((prev) =>
          prev.map((f, idx) => (idx >= i ? { ...f, status: 'error', error: 'cancelled' } : f)),
        )
        break
      }
      const file = targets[i]
      setImportFiles((prev) =>
        prev.map((f, idx) => (idx === i ? { ...f, status: 'downloading' } : f)),
      )
      try {
        const res = await api.importDriveFile(userId, file.id, projectId)
        results.push(res)
        setImportFiles((prev) =>
          prev.map((f, idx) => (idx === i ? { ...f, status: 'done' } : f)),
        )
      } catch (e) {
        setImportFiles((prev) =>
          prev.map((f, idx) =>
            idx === i ? { ...f, status: 'error', error: (e as Error).message } : f,
          ),
        )
      }
    }
    setImportResults(results)
    onImported?.(results)
  }, [files, selected, userId, projectId, onImported])

  const handleCancelImport = useCallback(() => {
    cancelledRef.current = true
  }, [])

  const handleImportComplete = useCallback(() => {
    setImporting(false)
    onClose?.()
  }, [onClose])

  if (importing) {
    return (
      <div className="gdrive-modal-overlay" role="dialog" aria-label="Importing from Google Drive">
        <div className="gdrive-modal">
          <ImportProgress
            files={importFiles}
            onCancel={handleCancelImport}
            onComplete={handleImportComplete}
          />
        </div>
      </div>
    )
  }

  return (
    <div className="gdrive-modal-overlay" role="dialog" aria-modal="true" aria-label="Google Drive file picker">
      <div className="gdrive-modal gdrive-picker">
        <div className="gdrive-picker-header">
          <h3>Import from Google Drive</h3>
          <button className="gdrive-picker-close" onClick={onClose} aria-label="Close picker">×</button>
        </div>

        <div className="gdrive-picker-controls">
          <div className="gdrive-picker-search">
            <Search size={16} aria-hidden="true" />
            <input
              type="text"
              placeholder="Search files..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              aria-label="Search files"
            />
          </div>
          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value as FileTypeFilter)}
            className="select"
            aria-label="Filter file type"
          >
            <option value="all">All</option>
            <option value="documents">Documents</option>
            <option value="pdfs">PDFs</option>
            <option value="spreadsheets">Spreadsheets</option>
          </select>
        </div>

        {error && <div className="gdrive-error" role="alert">{error}</div>}

        <div className="gdrive-picker-list" role="list" aria-label="Drive files">
          {loading ? (
            <div className="gdrive-picker-loading" role="status">
              <Loader2 size={24} className="spin" aria-hidden="true" />
              <span>Loading files...</span>
            </div>
          ) : filtered.length === 0 ? (
            <div className="gdrive-picker-empty" role="status">
              No files found.
            </div>
          ) : (
            filtered.map((f) => {
              const isSel = selected.has(f.id)
              return (
                <label
                  key={f.id}
                  className={`gdrive-picker-item ${isSel ? 'selected' : ''}`}
                  role="listitem"
                >
                  <input
                    type="checkbox"
                    className="gdrive-picker-checkbox"
                    checked={isSel}
                    onChange={() => toggleSelect(f.id)}
                    aria-label={`Select ${f.name}`}
                  />
                  <span className="gdrive-picker-item-icon">{fileIcon(f.mimeType)}</span>
                  <span className="gdrive-picker-item-name">{f.name}</span>
                  <span className="gdrive-picker-item-meta">
                    <span className="gdrive-picker-item-date">{formatDate(f.modifiedTime)}</span>
                    {f.size && <span className="gdrive-picker-item-size">{formatSize(f.size)}</span>}
                  </span>
                </label>
              )
            })
          )}
        </div>

        <div className="gdrive-picker-actions">
          <span className="gdrive-picker-selected-count" aria-live="polite">
            {selected.size} selected
          </span>
          <button className="btn btn-sm" onClick={onClose} aria-label="Cancel">
            Cancel
          </button>
          <button
            className="btn btn-sm btn-primary"
            onClick={handleImport}
            disabled={selected.size === 0}
            aria-label="Import selected files"
          >
            Import Selected
          </button>
        </div>
      </div>
    </div>
  )
}

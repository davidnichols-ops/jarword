/** ImportProgress — batch import progress display.
 *
 * Shows an overall progress bar plus per-file status with icons. Auto-closes
 * 2s after all files reach a terminal state (done/error) unless cancelled.
 */

import { useEffect } from 'react'
import { Loader2, Check, X } from 'lucide-react'

export type FileStatus = 'pending' | 'downloading' | 'processing' | 'done' | 'error'

export interface ImportFileEntry {
  name: string
  status: FileStatus
  error?: string
}

export interface ImportProgressProps {
  files: ImportFileEntry[]
  onCancel?: () => void
  onComplete?: () => void
}

export function ImportProgress({ files, onCancel, onComplete }: ImportProgressProps) {
  const total = files.length
  const completed = files.filter((f) => f.status === 'done' || f.status === 'error').length
  const pct = total === 0 ? 0 : Math.round((completed / total) * 100)
  const allDone = total > 0 && completed === total
  const hasErrors = files.some((f) => f.status === 'error')

  useEffect(() => {
    if (!allDone) return
    const t = window.setTimeout(() => onComplete?.(), 2000)
    return () => window.clearTimeout(t)
  }, [allDone, onComplete])

  return (
    <div className="import-progress" role="status" aria-live="polite" aria-label="Import progress">
      <div className="import-progress-header">
        <span className="import-progress-title">
          Importing {completed} of {total} files
        </span>
        {!allDone && onCancel && (
          <button className="btn btn-sm btn-cancel" onClick={onCancel} aria-label="Cancel remaining imports">
            Cancel
          </button>
        )}
      </div>
      <div
        className="import-progress-bar"
        role="progressbar"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div className="import-progress-bar-fill" style={{ width: `${pct}%` }} />
      </div>
      {allDone && (
        <div className={`import-progress-summary ${hasErrors ? 'has-errors' : ''}`}>
          {hasErrors
            ? `Done with errors — ${files.filter((f) => f.status === 'done').length} imported, ${files.filter((f) => f.status === 'error').length} failed`
            : 'All files imported successfully.'}
        </div>
      )}
      <ul className="import-progress-list">
        {files.map((f, i) => (
          <li key={i} className="import-progress-file">
            <span className="import-progress-file-name">{f.name}</span>
            <span className={`import-progress-status is-${f.status}`} aria-label={f.status}>
              {f.status === 'pending' && <span className="status-dot" aria-hidden="true">•</span>}
              {(f.status === 'downloading' || f.status === 'processing') && (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              )}
              {f.status === 'done' && <Check size={14} aria-hidden="true" />}
              {f.status === 'error' && <X size={14} aria-hidden="true" />}
              <span className="status-label">{f.status === 'error' && f.error ? f.error : f.status}</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** File upload component — drag-and-drop or click to upload large files.

Supports megabyte-scale files via the async ingestion pipeline with
real-time progress tracking via SSE.
*/

import { useRef, useState, useCallback } from 'react'
import { useStore } from '../store'

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`
}

const ACCEPTED_EXTENSIONS = ['.txt', '.text', '.md', '.markdown', '.json']

export function FileUpload() {
  const { uploadFile, cancelIngestion, loading, ingestionJob, currentProject } = useStore()
  const [dragOver, setDragOver] = useState(false)
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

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

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setDragOver(false)

    const files = e.dataTransfer.files
    if (files && files.length > 0) {
      setSelectedFile(files[0])
    }
  }, [])

  const handleFileSelect = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files
    if (files && files.length > 0) {
      setSelectedFile(files[0])
    }
  }, [])

  const handleUpload = useCallback(async () => {
    if (!selectedFile) return
    await uploadFile(selectedFile)
    setSelectedFile(null)
  }, [selectedFile, uploadFile])

  const handleCancel = useCallback(async () => {
    await cancelIngestion()
    setSelectedFile(null)
  }, [cancelIngestion])

  if (!currentProject) return null

  const isJobRunning = ingestionJob && (ingestionJob.status === 'running' || ingestionJob.status === 'pending')
  const progressPct = ingestionJob?.progress_pct ?? 0
  const phaseLabel = ingestionJob?.phase ? ingestionJob.phase.charAt(0).toUpperCase() + ingestionJob.phase.slice(1) : ''

  return (
    <div className="file-upload" role="region" aria-label="File upload">
      <div className="file-upload-header">
        <h4>Upload File</h4>
      </div>

      {/* Drag-and-drop zone */}
      <div
        className={`drop-zone ${dragOver ? 'drag-over' : ''} ${isJobRunning ? 'disabled' : ''}`}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        onClick={() => !isJobRunning && inputRef.current?.click()}
        role="button"
        tabIndex={0}
        aria-label="Drop a file here or click to select. Supports txt, md, json"
        onKeyDown={(e) => {
          if ((e.key === 'Enter' || e.key === ' ') && !isJobRunning) {
            e.preventDefault()
            inputRef.current?.click()
          }
        }}
      >
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPTED_EXTENSIONS.join(',')}
          onChange={handleFileSelect}
          style={{ display: 'none' }}
          aria-label="File input"
        />
        {selectedFile ? (
          <div className="selected-file">
            <span className="file-icon" aria-hidden="true">📄</span>
            <span className="file-name">{selectedFile.name}</span>
            <span className="file-size">{formatBytes(selectedFile.size)}</span>
          </div>
        ) : (
          <div className="drop-zone-prompt">
            <span className="drop-icon" aria-hidden="true">📁</span>
            <span>Drop a file here or click to browse</span>
            <span className="drop-formats">Supports: {ACCEPTED_EXTENSIONS.join(', ')}</span>
          </div>
        )}
      </div>

      {/* Upload button */}
      {selectedFile && !isJobRunning && (
        <button
          onClick={handleUpload}
          disabled={loading}
          className="btn btn-primary upload-btn"
          aria-label="Upload and ingest file"
        >
          {loading ? 'Starting...' : `Upload ${formatBytes(selectedFile.size)}`}
        </button>
      )}

      {/* Progress bar */}
      {isJobRunning && (
        <div className="progress-container" role="status" aria-live="polite" aria-label="Ingestion progress">
          <div className="progress-header">
            <span className="progress-filename">{ingestionJob?.filename}</span>
            <span className="progress-phase">{phaseLabel}</span>
          </div>
          <div className="progress-bar-track" role="progressbar" aria-valuenow={Math.round(progressPct)} aria-valuemin={0} aria-valuemax={100}>
            <div className="progress-bar-fill" style={{ width: `${progressPct}%` }} />
          </div>
          <div className="progress-stats">
            <span>{progressPct.toFixed(1)}%</span>
            <span>{ingestionJob?.chunks_processed.toLocaleString()} chunks</span>
            <span>{ingestionJob?.nodes_extracted.toLocaleString()} nodes</span>
            <span>{ingestionJob?.edges_extracted.toLocaleString()} edges</span>
            {ingestionJob?.file_size ? (
              <span>{formatBytes(ingestionJob.bytes_processed)} / {formatBytes(ingestionJob.file_size)}</span>
            ) : null}
          </div>
          <button
            onClick={handleCancel}
            className="btn btn-cancel cancel-btn"
            aria-label="Cancel ingestion"
          >
            Cancel
          </button>
        </div>
      )}

      {/* Completion / error display */}
      {ingestionJob?.status === 'completed' && (
        <div className="job-complete" role="status">
          ✓ Ingested: {ingestionJob.nodes_extracted.toLocaleString()} nodes, {ingestionJob.edges_extracted.toLocaleString()} edges
        </div>
      )}
      {ingestionJob?.status === 'failed' && (
        <div className="job-error" role="alert">
          ✗ Failed: {ingestionJob.error}
        </div>
      )}
      {ingestionJob?.status === 'cancelled' && (
        <div className="job-cancelled" role="status">
          ⊘ Cancelled
        </div>
      )}
    </div>
  )
}

/** Ingest panel — paste text, upload a file, or extract a graph with an LLM. */

import { useState } from 'react'
import { useStore } from '../store'
import { FileUpload } from './FileUpload'
import { LLMExtractorDialog } from './LLMExtractorDialog'
import { ImportDialog } from './ImportDialog'

export function IngestPanel() {
  const { ingestText, currentProject, loading } = useStore()
  const [content, setContent] = useState('')
  const [filename, setFilename] = useState('untitled.md')
  const [format, setFormat] = useState('md')
  const [showLLMExtractor, setShowLLMExtractor] = useState(false)
  const [showImportDialog, setShowImportDialog] = useState(false)

  const handleIngest = async () => {
    if (!content.trim()) return
    await ingestText(content, filename, format)
  }

  if (!currentProject) return null

  return (
    <div className="ingest-panel" role="region" aria-label="Document ingestion">
      <div className="ingest-header">
        <h3>Ingest Document</h3>
      </div>

      {/* File upload section */}
      <FileUpload />

      <div className="ingest-divider" role="separator" aria-label="Or paste text below">
        <span>or paste text</span>
      </div>

      {/* Text paste section */}
      <div className="ingest-form" role="form" aria-label="Ingest document form">
        <div className="form-row">
          <input
            type="text"
            placeholder="filename"
            value={filename}
            onChange={(e) => setFilename(e.target.value)}
            className="input"
            aria-label="Filename"
          />
          <select
            value={format}
            onChange={(e) => setFormat(e.target.value)}
            className="select"
            aria-label="Document format"
          >
            <option value="md">Markdown</option>
            <option value="txt">Text</option>
            <option value="json">JSON</option>
          </select>
        </div>
        <textarea
          placeholder="Paste text here..."
          value={content}
          onChange={(e) => setContent(e.target.value)}
          className="textarea"
          rows={6}
          aria-label="Document content to ingest"
        />
        <button
          onClick={handleIngest}
          disabled={loading || !content.trim()}
          className="btn btn-primary"
          aria-label="Ingest document"
        >
          {loading ? 'Ingesting...' : 'Ingest'}
        </button>
      </div>

      <div className="ingest-divider" role="separator" aria-label="Or extract with AI below">
        <span>or extract with AI</span>
      </div>

      <button
        type="button"
        className="btn btn-secondary"
        onClick={() => setShowLLMExtractor(true)}
        aria-label="Open LLM extractor"
      >
        Extract with LLM
      </button>

      <LLMExtractorDialog
        open={showLLMExtractor}
        onClose={() => setShowLLMExtractor(false)}
      />

      <div className="ingest-divider" role="separator" aria-label="Or import files">
        <span>or import files</span>
      </div>

      <button
        type="button"
        className="btn btn-secondary"
        onClick={() => setShowImportDialog(true)}
        aria-label="Open file import dialog"
      >
        Import files
      </button>

      <ImportDialog
        open={showImportDialog}
        onClose={() => setShowImportDialog(false)}
      />
    </div>
  )
}

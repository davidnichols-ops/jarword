/** Ingest panel — the single place to add content to a project.
 *
 * Supports:
 * - Pasting text and saving it as a document.
 * - Importing files (PDF, DOCX, TXT, MD, JSON) via the import dialog.
 * - Importing from Google Drive.
 * - Extracting a graph from text with an LLM.
 */

import { useState } from 'react'
import { useStore } from '../store'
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

  const openGoogleDrive = () => {
    window.dispatchEvent(new CustomEvent('jarword:open-google-drive'))
  }

  if (!currentProject) return null

  return (
    <div className="ingest-panel" role="region" aria-label="Document ingestion">
      <div className="ingest-header">
        <h3>Ingest Document</h3>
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

      <div className="ingest-divider" role="separator" aria-label="Other ingestion options">
        <span>or import from other sources</span>
      </div>

      <div className="ingest-actions">
        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => setShowImportDialog(true)}
          aria-label="Open file import dialog"
        >
          Import files
        </button>

        <button
          type="button"
          className="btn btn-secondary"
          onClick={openGoogleDrive}
          aria-label="Import from Google Drive"
        >
          Google Drive
        </button>

        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => setShowLLMExtractor(true)}
          aria-label="Open LLM extractor"
        >
          Extract with LLM
        </button>
      </div>

      <LLMExtractorDialog
        open={showLLMExtractor}
        onClose={() => setShowLLMExtractor(false)}
      />

      <ImportDialog
        open={showImportDialog}
        onClose={() => setShowImportDialog(false)}
      />
    </div>
  )
}

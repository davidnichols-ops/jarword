/**
 * SpellCheckPanel — graph-aware spell and grammar checker panel.
 *
 * Features:
 * - Summary at top: "X spelling errors, Y grammar issues"
 * - Error list grouped by type (spelling, grammar)
 * - Each error shows: word, context (surrounding text), line number, suggestions
 * - Click suggestion to replace the error in the document
 * - Ignore / Ignore All / Add to dictionary buttons
 * - Re-check button
 *
 * Uses the graph-aware spellchecker on the backend so that domain terms
 * from the cognitive graph are not flagged as misspelled.
 */

import { useCallback, useEffect, useMemo, useState } from 'react'
import { RefreshCw, Loader2, SpellCheck as SpellCheckIcon, AlertCircle } from 'lucide-react'
import { api, type SpellcheckError, type SpellcheckResult } from '../api/client'
import { useStore } from '../store'

interface SpellCheckPanelProps {
  /** Optional override for the project id (defaults to store). */
  projectId?: string | null
  /** Optional override for the document id (defaults to store). */
  docId?: string | null
}

/** A unique key identifying a spellcheck error by word + position. */
function errorKey(err: SpellcheckError, index: number): string {
  return `${err.type}-${err.word}-${err.char_start}-${index}`
}

export function SpellCheckPanel({ projectId, docId }: SpellCheckPanelProps) {
  const storeProject = useStore((s) => s.currentProject)
  const storeDoc = useStore((s) => s.currentDocument)
  const editor = useStore((s) => s.editor)

  const pid = projectId ?? storeProject?.id ?? null
  const did = docId ?? storeDoc?.id ?? null

  const [result, setResult] = useState<SpellcheckResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [ignored, setIgnored] = useState<Set<string>>(new Set())
  const [ignoredAll, setIgnoredAll] = useState<Set<string>>(new Set())
  const [addedToDict, setAddedToDict] = useState<Set<string>>(new Set())
  const [hasChecked, setHasChecked] = useState(false)

  const runCheck = useCallback(async () => {
    if (!pid || !did) return
    setLoading(true)
    setError(null)
    try {
      // Use the live editor text if available, otherwise the stored content.
      let text: string | undefined
      if (editor && !editor.isDestroyed) {
        text = editor.getText()
      } else if (storeDoc) {
        text = storeDoc.content
      }
      const res = await api.spellcheck(pid, did, text)
      setResult(res)
      setHasChecked(true)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Spellcheck failed')
    } finally {
      setLoading(false)
    }
  }, [pid, did, editor, storeDoc])

  // Auto-run a check when a document is loaded.
  useEffect(() => {
    if (pid && did && !hasChecked) {
      runCheck()
    }
  }, [pid, did, hasChecked, runCheck])

  // Reset state when the document changes.
  useEffect(() => {
    setResult(null)
    setHasChecked(false)
    setIgnored(new Set())
    setIgnoredAll(new Set())
    setAddedToDict(new Set())
    setError(null)
  }, [did])

  /** Replace an error with a suggestion in the editor. */
  const handleReplace = useCallback(
    (err: SpellcheckError, suggestion: string) => {
      if (!editor || editor.isDestroyed) return
      // Search for the word in the editor and replace the first occurrence.
      // TipTap doesn't expose char offsets directly, so we use the search API.
      const { state, view } = editor
      const text = state.doc.textBetween(0, state.doc.content.size, '\n')
      // Find the word in the plain text.
      const idx = text.indexOf(err.word)
      if (idx === -1) return
      // Map flat-text index to ProseMirror positions is non-trivial; use
      // a simpler approach: search for the word via the editor's search.
      // We use the TextSelection approach — find the word and replace.
      const { tr } = state
      let pos = 0
      let found = false
      state.doc.descendants((node, nodePos) => {
        if (found || !node.isText) return
        const textContent = node.text ?? ''
        const relIdx = textContent.indexOf(err.word)
        if (relIdx !== -1) {
          pos = nodePos + relIdx
          tr.insertText(suggestion, pos, pos + err.word.length)
          found = true
        }
      })
      if (found) {
        view.dispatch(tr)
        editor.commands.focus()
      }
    },
    [editor],
  )

  const handleIgnore = useCallback((key: string) => {
    setIgnored((prev) => new Set(prev).add(key))
  }, [])

  const handleIgnoreAll = useCallback((word: string) => {
    setIgnoredAll((prev) => new Set(prev).add(word.toLowerCase()))
  }, [])

  const handleAddToDict = useCallback((word: string) => {
    setAddedToDict((prev) => new Set(prev).add(word.toLowerCase()))
    setIgnoredAll((prev) => new Set(prev).add(word.toLowerCase()))
  }, [])

  /** Filter out ignored errors. */
  const visibleErrors = useMemo(() => {
    if (!result) return []
    return result.errors
      .map((err, i) => ({ err, key: errorKey(err, i) }))
      .filter(({ err, key }) => {
        if (ignored.has(key)) return false
        if (ignoredAll.has(err.word.toLowerCase())) return false
        if (addedToDict.has(err.word.toLowerCase())) return false
        return true
      })
  }, [result, ignored, ignoredAll, addedToDict])

  const spellingErrors = visibleErrors.filter(({ err }) => err.type === 'spelling')
  const grammarErrors = visibleErrors.filter(({ err }) => err.type === 'grammar')

  const spellingCount = spellingErrors.length
  const grammarCount = grammarErrors.length

  if (!pid || !did) {
    return (
      <div className="spellcheck-panel empty" role="region" aria-label="Spell check">
        <div className="spellcheck-empty">
          <SpellCheckIcon size={28} aria-hidden="true" />
          <p>No document loaded</p>
          <p className="spellcheck-empty-hint">Open a document to check spelling.</p>
        </div>
      </div>
    )
  }

  return (
    <div className="spellcheck-panel" role="region" aria-label="Spell check">
      <div className="spellcheck-header">
        <h3>Spell Check</h3>
        <button
          type="button"
          className="btn btn-sm"
          onClick={runCheck}
          disabled={loading}
          aria-label="Re-run spell check"
          title="Re-check"
        >
          {loading ? (
            <Loader2 size={14} className="spin" />
          ) : (
            <RefreshCw size={14} />
          )}
        </button>
      </div>

      {/* Summary */}
      <div className="spellcheck-summary" role="status" aria-live="polite">
        {loading && !result ? (
          <span className="spellcheck-summary-loading">Checking…</span>
        ) : hasChecked ? (
          <span className="spellcheck-summary-text">
            <strong>{spellingCount}</strong> spelling error{spellingCount !== 1 ? 's' : ''},{' '}
            <strong>{grammarCount}</strong> grammar issue{grammarCount !== 1 ? 's' : ''}
          </span>
        ) : (
          <span className="spellcheck-summary-idle">Click re-check to run.</span>
        )}
      </div>

      {error && (
        <div className="spellcheck-error-banner" role="alert">
          <AlertCircle size={14} aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {/* Error list */}
      <div className="spellcheck-error-list">
        {hasChecked && !loading && visibleErrors.length === 0 && !error && (
          <div className="spellcheck-no-errors">
            <SpellCheckIcon size={24} aria-hidden="true" />
            <p>No errors found!</p>
          </div>
        )}

        {spellingErrors.length > 0 && (
          <div className="spellcheck-group" role="group" aria-label="Spelling errors">
            <h4 className="spellcheck-group-title">Spelling ({spellingCount})</h4>
            {spellingErrors.map(({ err, key }) => (
              <ErrorItem
                key={key}
                err={err}
                onReplace={handleReplace}
                onIgnore={() => handleIgnore(key)}
                onIgnoreAll={() => handleIgnoreAll(err.word)}
                onAddToDict={() => handleAddToDict(err.word)}
              />
            ))}
          </div>
        )}

        {grammarErrors.length > 0 && (
          <div className="spellcheck-group" role="group" aria-label="Grammar issues">
            <h4 className="spellcheck-group-title">Grammar ({grammarCount})</h4>
            {grammarErrors.map(({ err, key }) => (
              <ErrorItem
                key={key}
                err={err}
                onReplace={handleReplace}
                onIgnore={() => handleIgnore(key)}
                onIgnoreAll={() => handleIgnoreAll(err.word)}
                onAddToDict={() => handleAddToDict(err.word)}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

/** A single error item with suggestions and action buttons. */
function ErrorItem({
  err,
  onReplace,
  onIgnore,
  onIgnoreAll,
  onAddToDict,
}: {
  err: SpellcheckError
  onReplace: (err: SpellcheckError, suggestion: string) => void
  onIgnore: () => void
  onIgnoreAll: () => void
  onAddToDict: () => void
}) {
  return (
    <div className="spellcheck-error-item" data-type={err.type}>
      <div className="spellcheck-error-word-line">
        <span className="spellcheck-error-word" title={err.word}>
          {err.word}
        </span>
        <span className="spellcheck-error-location">
          Line {err.line}, Col {err.column}
        </span>
      </div>
      {err.context && (
        <div className="spellcheck-error-context" title={err.context}>
          {err.context}
        </div>
      )}
      {err.suggestions.length > 0 && (
        <div className="spellcheck-suggestions">
          {err.suggestions.map((sug, i) => (
            <button
              key={i}
              type="button"
              className="spellcheck-suggestion-btn"
              onClick={() => onReplace(err, sug)}
              title={`Replace with "${sug}"`}
            >
              {sug}
            </button>
          ))}
        </div>
      )}
      <div className="spellcheck-actions">
        <button type="button" className="btn btn-sm" onClick={onIgnore}>
          Ignore
        </button>
        <button type="button" className="btn btn-sm" onClick={onIgnoreAll}>
          Ignore All
        </button>
        <button type="button" className="btn btn-sm" onClick={onAddToDict}>
          Add to Dict
        </button>
      </div>
    </div>
  )
}

export default SpellCheckPanel

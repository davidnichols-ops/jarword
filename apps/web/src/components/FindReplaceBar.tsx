/**
 * FindReplaceBar — find/replace bar with regex, case-sensitive, whole word.
 *
 * Provides a find input, replace input, match count, and replace/replace-all
 * buttons. Supports toggles for case sensitivity, whole word, and regex.
 */

import { useCallback, useState } from 'react'
import { api, type FindReplaceResult } from '../api/client'

interface FindReplaceBarProps {
  projectId: string | null
  documentId: string | null
}

export function FindReplaceBar({ projectId, documentId }: FindReplaceBarProps) {
  const [query, setQuery] = useState('')
  const [replacement, setReplacement] = useState('')
  const [caseSensitive, setCaseSensitive] = useState(false)
  const [wholeWord, setWholeWord] = useState(false)
  const [regex, setRegex] = useState(false)
  const [result, setResult] = useState<FindReplaceResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showReplace, setShowReplace] = useState(false)

  const doFind = useCallback(async () => {
    if (!projectId || !documentId || !query) return
    setLoading(true)
    setError(null)
    try {
      const res = await api.findInDocument(projectId, documentId, query, {
        case_sensitive: caseSensitive,
        whole_word: wholeWord,
        regex,
      })
      setResult(res)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Find failed')
      setResult(null)
    } finally {
      setLoading(false)
    }
  }, [projectId, documentId, query, caseSensitive, wholeWord, regex])

  const doReplace = useCallback(
    async (all: boolean) => {
      if (!projectId || !documentId || !query) return
      setLoading(true)
      setError(null)
      try {
        const res = await api.replaceInDocument(projectId, documentId, query, replacement, {
          case_sensitive: caseSensitive,
          whole_word: wholeWord,
          regex,
          replace_all: all,
          apply: true,
        })
        setResult(res)
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Replace failed')
        setResult(null)
      } finally {
        setLoading(false)
      }
    },
    [projectId, documentId, query, replacement, caseSensitive, wholeWord, regex],
  )

  if (!projectId || !documentId) {
    return null
  }

  return (
    <div className="find-replace-bar" data-testid="find-replace-bar">
      <div className="find-row">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Find…"
          data-testid="find-input"
          onKeyDown={(e) => e.key === 'Enter' && doFind()}
        />
        <button onClick={doFind} disabled={loading || !query} data-testid="find-btn">
          Find
        </button>
        <button
          onClick={() => setShowReplace(!showReplace)}
          data-testid="toggle-replace"
        >
          {showReplace ? 'Hide Replace' : 'Replace'}
        </button>
      </div>

      {showReplace && (
        <div className="replace-row" data-testid="replace-row">
          <input
            type="text"
            value={replacement}
            onChange={(e) => setReplacement(e.target.value)}
            placeholder="Replace with…"
            data-testid="replace-input"
          />
          <button
            onClick={() => doReplace(false)}
            disabled={loading || !query}
            data-testid="replace-btn"
          >
            Replace
          </button>
          <button
            onClick={() => doReplace(true)}
            disabled={loading || !query}
            data-testid="replace-all-btn"
          >
            Replace All
          </button>
        </div>
      )}

      <div className="find-options">
        <label>
          <input
            type="checkbox"
            checked={caseSensitive}
            onChange={(e) => setCaseSensitive(e.target.checked)}
            data-testid="case-sensitive-toggle"
          />
          Aa
        </label>
        <label>
          <input
            type="checkbox"
            checked={wholeWord}
            onChange={(e) => setWholeWord(e.target.checked)}
            data-testid="whole-word-toggle"
          />
          Whole word
        </label>
        <label>
          <input
            type="checkbox"
            checked={regex}
            onChange={(e) => setRegex(e.target.checked)}
            data-testid="regex-toggle"
          />
          .*
        </label>
      </div>

      {error && (
        <div className="find-error" role="alert">
          {error}
        </div>
      )}

      {result && (
        <div className="find-results" data-testid="find-results">
          {result.replaced > 0 ? (
            <span data-testid="replace-count">
              Replaced {result.replaced} of {result.count} match{result.count !== 1 ? 'es' : ''}
            </span>
          ) : (
            <span data-testid="match-count">
              {result.count} match{result.count !== 1 ? 'es' : ''}
            </span>
          )}
        </div>
      )}
    </div>
  )
}

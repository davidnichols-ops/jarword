/** FormulaBar — a spreadsheet-style formula bar above the grid.
 *
 * Features:
 * - Cell reference display (e.g. "A1") on the left
 * - Formula input field (fx icon + text input)
 * - Function-name autocomplete dropdown (SUM, AVG, CONCAT, LLM, …)
 * - Cell-reference autocomplete (type "A" → shows A1, A2, A3…)
 * - Live result preview (debounced) via the backend FormulaEngine
 * - Error display (#ERROR, #VALUE, #REF)
 * - Formula help overlay with examples
 *
 * The bar is presentational + stateful: it calls `api.evaluateFormula` for
 * the live preview and `onCommit` when the user presses Enter.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { HelpCircle, X, Sigma } from 'lucide-react'
import { api, type FormulaResult } from '../api/client'
import { FORMULA_HELP, FORMULA_FUNCTIONS, parseCellId } from '../lib/gridData'

export interface FormulaBarProps {
  /** Active cell reference, e.g. "A1". */
  cellRef: string
  /** Current value/formula of the active cell. */
  value: string
  /** Project id — needed to call the evaluate endpoint. */
  projectId?: string
  /** Current grid cell values (cellId -> value) for reference resolution. */
  cells?: Record<string, unknown>
  /** Fired when the user commits a formula (Enter). */
  onCommit: (value: string) => void
  /** Fired when the cell reference input changes. */
  onCellRefChange?: (cellRef: string) => void
  /** Optional list of cell ids that exist in the grid (for cell autocomplete). */
  availableCellRefs?: string[]
}

/** Map a FormulaResult error/type into a spreadsheet-style error token. */
function errorToken(error: string | null): string | null {
  if (!error) return null
  const lower = error.toLowerCase()
  if (lower.includes('ref') || lower.includes('not found')) return '#REF'
  if (lower.includes('value') || lower.includes('arithmetic')) return '#VALUE'
  return '#ERROR'
}

/** Extract the partial token being typed at the cursor position. */
function currentToken(text: string, cursor: number): string {
  // Walk backwards from the cursor to find the start of the token.
  let start = cursor
  while (start > 0 && /[A-Za-z0-9_]/.test(text[start - 1])) start--
  return text.slice(start, cursor)
}

/** Where in the input the current token starts (for replacement). */
function tokenStart(text: string, cursor: number): number {
  let start = cursor
  while (start > 0 && /[A-Za-z0-9_]/.test(text[start - 1])) start--
  return start
}

export function FormulaBar({
  cellRef,
  value,
  projectId,
  cells,
  onCommit,
  onCellRefChange,
  availableCellRefs = [],
}: FormulaBarProps) {
  const [input, setInput] = useState(value)
  const [cellInput, setCellInput] = useState(cellRef)
  const [preview, setPreview] = useState<FormulaResult | null>(null)
  const [evaluating, setEvaluating] = useState(false)
  const [showHelp, setShowHelp] = useState(false)
  const [activeSuggestion, setActiveSuggestion] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  // Keep the input in sync when the active cell/value changes externally.
  useEffect(() => {
    setInput(value)
    setCellInput(cellRef)
    setPreview(null)
  }, [cellRef, value])

  // ─── Autocomplete suggestions ────────────────────────────────────────
  const suggestions = useMemo(() => {
    // Use the end of the input as the cursor position. This covers the
    // common case (typing at the end) and is deterministic in tests.
    const cursor = input.length
    const token = currentToken(input, cursor).toUpperCase()
    if (!token) return []
    const start = tokenStart(input, cursor)
    const isFormulaCtx = input.trimStart().startsWith('=')

    // A complete cell reference like "A1" needs no suggestions.
    const isCompleteCellRef = /^[A-Z]+\d+$/.test(token)
    if (isCompleteCellRef) return []

    const results: { kind: 'function' | 'cell'; name: string }[] = []

    // Function autocomplete: token looks like a function-name prefix
    // (starts with a letter, only letters/underscores). Only inside a
    // formula and when the preceding char allows a function call.
    if (isFormulaCtx && /^[A-Z][A-Z_]*$/.test(token)) {
      const before = input.slice(0, start)
      const prevChar = before.trimEnd().slice(-1)
      const ok =
        prevChar === '' || prevChar === '=' || prevChar === '(' || prevChar === ',' || prevChar === ' '
      if (ok) {
        for (const fn of FORMULA_FUNCTIONS) {
          if (fn.startsWith(token)) {
            results.push({ kind: 'function', name: fn })
          }
        }
      }
    }

    // Cell-reference autocomplete: token is a column-letter prefix
    // (e.g. "A", "B") optionally followed by digits. Synthesize cell
    // refs only for single-letter column prefixes (A-Z); for longer
    // tokens, only show actual cells from the available list so that
    // function-name prefixes like "SU" aren't drowned out.
    if (isFormulaCtx && /^[A-Z]+\d*$/.test(token)) {
      const letterPart = token.match(/^[A-Z]+/)![0]
      const isSingleLetter = letterPart.length === 1
      const candidates =
        availableCellRefs.length > 0
          ? availableCellRefs
          : isSingleLetter
            ? synthesizeCellRefs(letterPart, 8)
            : []
      for (const c of candidates) {
        if (c.toUpperCase().startsWith(token)) {
          results.push({ kind: 'cell', name: c })
        }
      }
    }

    // De-duplicate and limit. For single-letter pure-letter tokens,
    // put cell refs first (they're almost always column references).
    const seen = new Set<string>()
    const unique = results.filter((r) => {
      const key = `${r.kind}:${r.name}`
      if (seen.has(key)) return false
      seen.add(key)
      return true
    })
    if (/^[A-Z]$/.test(token)) {
      unique.sort((a, b) => (a.kind === 'cell' ? -1 : 1) - (b.kind === 'cell' ? -1 : 1))
    }
    return unique.slice(0, 8)
  }, [input, availableCellRefs])

  useEffect(() => {
    setActiveSuggestion(0)
  }, [suggestions])

  // ─── Live preview (debounced) ────────────────────────────────────────
  const evaluate = useCallback(
    (formula: string) => {
      if (debounceRef.current) clearTimeout(debounceRef.current)
      if (!projectId || !formula.trim()) {
        setPreview(null)
        return
      }
      debounceRef.current = setTimeout(async () => {
        setEvaluating(true)
        try {
          const result = await api.evaluateFormula(projectId, formula, undefined, cells)
          setPreview(result)
        } catch {
          setPreview({ result: null, error: 'Network error', type: 'error' })
        } finally {
          setEvaluating(false)
        }
      }, 350)
    },
    [projectId, cells],
  )

  useEffect(() => {
    evaluate(input)
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current)
    }
  }, [input, evaluate])

  // ─── Handlers ────────────────────────────────────────────────────────
  const applySuggestion = (suggestion: { kind: 'function' | 'cell'; name: string }) => {
    const cursor = input.length
    const start = tokenStart(input, cursor)
    const newText = input.slice(0, start) + suggestion.name + input.slice(cursor)
    setInput(newText)
    // Move cursor to just after the inserted text
    requestAnimationFrame(() => {
      const el = inputRef.current
      if (el) {
        const pos = start + suggestion.name.length
        el.setSelectionRange(pos, pos)
        el.focus()
      }
    })
  }

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (suggestions.length > 0) {
      if (e.key === 'ArrowDown') {
        e.preventDefault()
        setActiveSuggestion((i) => (i + 1) % suggestions.length)
        return
      }
      if (e.key === 'ArrowUp') {
        e.preventDefault()
        setActiveSuggestion((i) => (i - 1 + suggestions.length) % suggestions.length)
        return
      }
      if (e.key === 'Tab' || (e.key === 'Enter' && suggestions.length > 0)) {
        e.preventDefault()
        applySuggestion(suggestions[activeSuggestion])
        return
      }
      if (e.key === 'Escape') {
        e.preventDefault()
        return
      }
    }
    if (e.key === 'Enter') {
      e.preventDefault()
      onCommit(input)
    }
  }

  const handleCellRefKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      const parsed = parseCellId(cellInput.toUpperCase())
      if (parsed && onCellRefChange) {
        onCellRefChange(cellInput.toUpperCase())
      }
    }
  }

  const errToken = preview ? errorToken(preview.error) : null
  const isFormula = input.trimStart().startsWith('=')

  return (
    <div className="formula-bar" role="region" aria-label="Formula bar">
      {/* Cell reference display / input */}
      <input
        className="formula-bar-cellref"
        value={cellInput}
        onChange={(e) => setCellInput(e.target.value)}
        onKeyDown={handleCellRefKeyDown}
        aria-label="Cell reference"
        spellCheck={false}
      />

      <span className="formula-bar-divider" aria-hidden="true" />

      {/* fx icon */}
      <span className="formula-bar-fx" aria-hidden="true" title="Formula">
        <Sigma size={14} />
      </span>

      {/* Formula input + autocomplete */}
      <div className="formula-bar-input-wrap">
        <input
          ref={inputRef}
          className="formula-bar-input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Enter a value or =formula"
          aria-label="Formula input"
          spellCheck={false}
          role="combobox"
          aria-expanded={suggestions.length > 0}
          aria-autocomplete="list"
        />
        {suggestions.length > 0 && (
          <ul className="formula-bar-suggestions" role="listbox" aria-label="Formula suggestions">
            {suggestions.map((s, i) => (
              <li
                key={`${s.kind}-${s.name}`}
                role="option"
                aria-selected={i === activeSuggestion}
                className={
                  'formula-bar-suggestion' +
                  (i === activeSuggestion ? ' formula-bar-suggestion-active' : '')
                }
                onMouseDown={(e) => {
                  e.preventDefault()
                  applySuggestion(s)
                }}
                onMouseEnter={() => setActiveSuggestion(i)}
              >
                <span className="formula-bar-suggestion-kind">{s.kind === 'function' ? 'fx' : '#'}</span>
                {s.name}
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Result preview / error */}
      <div className="formula-bar-preview" aria-live="polite">
        {evaluating && <span className="formula-bar-evaluating">…</span>}
        {!evaluating && isFormula && preview && errToken && (
          <span className="formula-bar-error" title={preview.error ?? undefined}>
            {errToken}
          </span>
        )}
        {!evaluating && isFormula && preview && !errToken && preview.type !== 'error' && (
          <span className="formula-bar-result" title="Live preview">
            {formatPreview(preview.result)}
          </span>
        )}
      </div>

      {/* Help button */}
      <button
        className="btn btn-sm formula-bar-help"
        onClick={() => setShowHelp(true)}
        aria-label="Formula help"
        title="Show available formulas and examples"
      >
        <HelpCircle size={14} /> fx
      </button>

      {showHelp && (
        <div
          className="formula-help-overlay"
          role="dialog"
          aria-label="Formula help"
          onClick={() => setShowHelp(false)}
        >
          <div className="formula-help-modal" onClick={(e) => e.stopPropagation()}>
            <div className="formula-help-header">
              <h3>Formula Help</h3>
              <button
                className="formula-help-close"
                onClick={() => setShowHelp(false)}
                aria-label="Close formula help"
              >
                <X size={16} />
              </button>
            </div>
            <table className="formula-help-table">
              <thead>
                <tr>
                  <th>Function</th>
                  <th>Syntax</th>
                  <th>Description</th>
                </tr>
              </thead>
              <tbody>
                {FORMULA_HELP.map((f) => (
                  <tr key={f.name}>
                    <td className="formula-name">{f.name}</td>
                    <td className="formula-syntax">{f.syntax}</td>
                    <td className="formula-desc">{f.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

/** Format a preview value for display. */
function formatPreview(value: unknown): string {
  if (value === null || value === undefined) return ''
  if (Array.isArray(value)) return `[${value.join(', ')}]`
  if (typeof value === 'number') {
    return Number.isInteger(value) ? String(value) : value.toFixed(4).replace(/\.?0+$/, '')
  }
  return String(value)
}

/** Synthesize a few cell refs for a column-letter prefix when no list is given. */
function synthesizeCellRefs(letterPrefix: string, count: number): string[] {
  const out: string[] = []
  for (let r = 1; r <= count; r++) out.push(`${letterPrefix}${r}`)
  return out
}

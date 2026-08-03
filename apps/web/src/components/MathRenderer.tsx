/** MathRenderer — renders LaTeX expressions with KaTeX.
 *
 * Supports both inline (inline math) and display (block math) modes.
 * Handles invalid LaTeX gracefully by showing an error message.
 */

import { useMemo } from 'react'
import katex from 'katex'
import 'katex/dist/katex.min.css'

interface MathRendererProps {
  /** The LaTeX expression to render. */
  tex: string
  /** Render in display (block) mode vs inline mode. */
  displayMode?: boolean
  /** Optional className for the wrapper. */
  className?: string
}

export function MathRenderer({ tex, displayMode = false, className }: MathRendererProps) {
  const { html, error } = useMemo(() => {
    try {
      const rendered = katex.renderToString(tex, {
        displayMode,
        throwOnError: true,
        strict: 'ignore',
        trust: false,
      })
      return { html: rendered, error: null as string | null }
    } catch (e) {
      return { html: '', error: (e as Error).message }
    }
  }, [tex, displayMode])

  if (error) {
    return (
      <span
        className={`math-error ${displayMode ? 'math-error-block' : 'math-error-inline'} ${className ?? ''}`}
        title={error}
        role="alert"
      >
        <span className="math-error-prefix">Math error:</span>
        <code>{tex}</code>
      </span>
    )
  }

  return (
    <span
      className={`math-rendered ${displayMode ? 'math-display' : 'math-inline'} ${className ?? ''}`}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  )
}

export default MathRenderer

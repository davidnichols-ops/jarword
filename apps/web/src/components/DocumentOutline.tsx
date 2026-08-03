/**
 * DocumentOutline — heading-based outline of the current document.
 *
 * Shown in the right panel when the document view is active and no node is
 * selected. Extracts markdown headings (lines beginning with #) from the
 * current document and renders a navigable list.
 */

import { useMemo } from 'react'
import { useStore } from '../store'

interface OutlineEntry {
  level: number
  text: string
  index: number
}

export function DocumentOutline() {
  const currentDocument = useStore((s) => s.currentDocument)

  const entries = useMemo<OutlineEntry[]>(() => {
    if (!currentDocument?.content) return []
    const lines = currentDocument.content.split('\n')
    const out: OutlineEntry[] = []
    lines.forEach((line, i) => {
      const m = line.match(/^(#{1,6})\s+(.*)$/)
      if (m) {
        out.push({ level: m[1].length, text: m[2].trim(), index: i })
      }
    })
    return out
  }, [currentDocument])

  if (!currentDocument) {
    return (
      <div className="document-outline pane-body empty" role="region" aria-label="Document outline">
        <div className="empty-title">No document loaded</div>
        <div className="empty-hint">Ingest a document to see its outline</div>
      </div>
    )
  }

  if (entries.length === 0) {
    return (
      <div className="document-outline" role="region" aria-label="Document outline">
        <div className="pane-header">
          <h2>Outline</h2>
        </div>
        <div className="pane-body empty">
          <div className="empty-hint">No headings found in this document</div>
        </div>
      </div>
    )
  }

  return (
    <div className="document-outline" role="region" aria-label="Document outline">
      <div className="pane-header">
        <h2>Outline</h2>
      </div>
      <nav className="document-outline-list" aria-label="Document headings">
        {entries.map((e) => (
          <a
            key={`${e.index}-${e.text}`}
            className="document-outline-item"
            href="#"
            style={{ paddingLeft: 12 + (e.level - 1) * 12 }}
            onClick={(ev) => ev.preventDefault()}
            data-level={e.level}
          >
            {e.text}
          </a>
        ))}
      </nav>
    </div>
  )
}

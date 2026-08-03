/**
 * DocumentOutline — heading-based outline sidebar for the TipTap editor.
 *
 * Extracts the heading hierarchy from the editor's document JSON and renders
 * a navigable, collapsible outline. Clicking a heading scrolls to that
 * section in the editor. The current section is highlighted via an
 * IntersectionObserver watching the heading DOM nodes inside the editor.
 *
 * Keyboard shortcut: Cmd/Ctrl+Shift+O toggles the outline visibility.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { Editor } from '@tiptap/react'
import { ChevronRight, ChevronDown, Heading } from 'lucide-react'

/** A single heading extracted from the TipTap document JSON. */
interface OutlineHeading {
  /** Heading level (1–6). */
  level: number
  /** Concatenated text content of the heading. */
  text: string
  /** Positional index of the heading node within the doc's top-level content. */
  pos: number
  /** Stable unique id (pos + text). */
  id: string
}

interface DocumentOutlineProps {
  /** The TipTap editor instance, or null when no editor is active. */
  editor: Editor | null
}

/** Traverse a TipTap document JSON tree and collect heading nodes. */
function extractHeadings(doc: unknown): OutlineHeading[] {
  const out: OutlineHeading[] = []
  if (!doc || typeof doc !== 'object') return out
  const root = doc as { type?: string; content?: unknown[] }
  if (root.type !== 'doc' || !Array.isArray(root.content)) return out
  root.content.forEach((node, pos) => {
    if (!node || typeof node !== 'object') return
    const n = node as { type?: string; attrs?: Record<string, unknown>; content?: unknown[] }
    if (n.type !== 'heading') return
    const level = typeof n.attrs?.level === 'number' ? n.attrs.level : 1
    const text = collectText(n.content)
    out.push({
      level,
      text,
      pos,
      id: `${pos}-${text}`,
    })
  })
  return out
}

/** Recursively collect text from a node's content array. */
function collectText(content: unknown[] | undefined): string {
  if (!Array.isArray(content)) return ''
  let text = ''
  for (const child of content) {
    if (!child || typeof child !== 'object') continue
    const c = child as { type?: string; text?: string; content?: unknown[] }
    if (c.type === 'text' && typeof c.text === 'string') {
      text += c.text
    } else if (Array.isArray(c.content)) {
      text += collectText(c.content)
    }
  }
  return text
}

/** Collect the heading DOM elements rendered inside the editor. */
function getHeadingElements(editor: Editor | null): HTMLElement[] {
  if (!editor || !editor.view || !editor.view.dom) return []
  return Array.from(
    editor.view.dom.querySelectorAll<HTMLElement>('h1, h2, h3, h4, h5, h6')
  )
}

export function DocumentOutline({ editor }: DocumentOutlineProps) {
  const [headings, setHeadings] = useState<OutlineHeading[]>([])
  const [activePos, setActivePos] = useState<number | null>(null)
  const [collapsed, setCollapsed] = useState<Set<number>>(new Set())
  const [visible, setVisible] = useState(true)
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const observerRef = useRef<IntersectionObserver | null>(null)

  // Re-extract headings (debounced 300ms) whenever the editor content changes.
  const refreshHeadings = useCallback(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current)
    debounceRef.current = setTimeout(() => {
      if (!editor) {
        setHeadings([])
        return
      }
      setHeadings(extractHeadings(editor.getJSON()))
    }, 300)
  }, [editor])

  // Subscribe to editor updates for live heading extraction.
  useEffect(() => {
    if (!editor) {
      setHeadings([])
      return
    }
    // Initial extraction (immediate, not debounced).
    setHeadings(extractHeadings(editor.getJSON()))
    const onUpdate = () => refreshHeadings()
    editor.on('update', onUpdate)
    return () => {
      editor.off('update', onUpdate)
      if (debounceRef.current) clearTimeout(debounceRef.current)
    }
  }, [editor, refreshHeadings])

  // Track the currently visible heading via IntersectionObserver.
  useEffect(() => {
    if (observerRef.current) {
      observerRef.current.disconnect()
      observerRef.current = null
    }
    if (!editor || headings.length === 0) {
      setActivePos(null)
      return
    }
    const els = getHeadingElements(editor)
    if (els.length === 0) return
    // Map DOM heading index → outline heading pos. They should correspond 1:1
    // since both come from the document's top-level heading nodes in order.
    const visibleMap = new Map<number, number>()
    els.forEach((el, i) => {
      if (i < headings.length) visibleMap.set(i, headings[i].pos)
    })
    // Use a rootMargin so the "active" heading is the one near the top.
    const observer = new IntersectionObserver(
      (entries) => {
        // Find the topmost intersecting heading.
        let topmost: { index: number; ratio: number } | null = null
        for (const entry of entries) {
          if (!entry.isIntersecting) continue
          const idx = els.indexOf(entry.target as HTMLElement)
          if (idx < 0) continue
          if (
            !topmost ||
            idx < topmost.index ||
            (idx === topmost.index && entry.intersectionRatio > topmost.ratio)
          ) {
            topmost = { index: idx, ratio: entry.intersectionRatio }
          }
        }
        if (topmost) {
          const pos = visibleMap.get(topmost.index)
          if (pos !== undefined) setActivePos(pos)
        }
      },
      { rootMargin: '0px 0px -70% 0px', threshold: [0, 1] }
    )
    observerRef.current = observer
    els.forEach((el) => observer.observe(el))
    return () => {
      observer.disconnect()
      observerRef.current = null
    }
  }, [editor, headings])

  // Cmd/Ctrl+Shift+O toggles outline visibility.
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.shiftKey && (e.key === 'o' || e.key === 'O')) {
        e.preventDefault()
        setVisible((v) => !v)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [])

  /** Scroll the editor to the heading at the given positional index. */
  const scrollToHeading = useCallback(
    (pos: number) => {
      if (!editor) return
      const els = getHeadingElements(editor)
      // Find the DOM heading matching this outline heading by order.
      const idx = headings.findIndex((h) => h.pos === pos)
      if (idx >= 0 && idx < els.length) {
        const prefersReducedMotion = window.matchMedia(
          '(prefers-reduced-motion: reduce)'
        ).matches
        els[idx].scrollIntoView({
          behavior: prefersReducedMotion ? 'auto' : 'smooth',
          block: 'start',
        })
        setActivePos(pos)
      }
    },
    [editor, headings]
  )

  /** Toggle collapse of an H1 section (hides its children). */
  const toggleCollapse = useCallback((pos: number) => {
    setCollapsed((prev) => {
      const next = new Set(prev)
      if (next.has(pos)) next.delete(pos)
      else next.add(pos)
      return next
    })
  }, [])

  // Determine which headings are hidden because their parent H1 is collapsed.
  const visibleHeadings = useMemo(() => {
    if (collapsed.size === 0) return headings
    const result: OutlineHeading[] = []
    let hidden = false
    for (const h of headings) {
      if (h.level === 1) {
        hidden = collapsed.has(h.pos)
        result.push(h)
      } else if (!hidden) {
        result.push(h)
      }
    }
    return result
  }, [headings, collapsed])

  if (!editor) {
    return (
      <div
        className="document-outline"
        role="region"
        aria-label="Document outline"
      >
        <div className="document-outline-header">
          <h2>Outline</h2>
        </div>
        <div className="document-outline-empty">
          <Heading size={28} aria-hidden="true" />
          <p>Add headings to see outline</p>
        </div>
      </div>
    )
  }

  if (!visible) {
    return (
      <div
        className="document-outline"
        role="region"
        aria-label="Document outline"
      >
        <div className="document-outline-header">
          <h2>Outline</h2>
          <button
            type="button"
            className="btn btn-sm document-outline-toggle"
            onClick={() => setVisible(true)}
            aria-label="Show outline"
            title="Show outline (Cmd+Shift+O)"
          >
            <ChevronRight size={14} />
          </button>
        </div>
      </div>
    )
  }

  if (headings.length === 0) {
    return (
      <div
        className="document-outline"
        role="region"
        aria-label="Document outline"
      >
        <div className="document-outline-header">
          <h2>Outline</h2>
          <button
            type="button"
            className="btn btn-sm document-outline-toggle"
            onClick={() => setVisible(false)}
            aria-label="Hide outline"
            title="Hide outline (Cmd+Shift+O)"
          >
            <ChevronDown size={14} />
          </button>
        </div>
        <div className="document-outline-empty">
          <Heading size={28} aria-hidden="true" />
          <p>Add headings to see outline</p>
        </div>
      </div>
    )
  }

  return (
    <div
      className="document-outline"
      role="region"
      aria-label="Document outline"
    >
      <div className="document-outline-header">
        <h2>Outline</h2>
        <button
          type="button"
          className="btn btn-sm document-outline-toggle"
          onClick={() => setVisible(false)}
          aria-label="Hide outline"
          title="Hide outline (Cmd+Shift+O)"
        >
          <ChevronDown size={14} />
        </button>
      </div>
      <nav className="document-outline-list" aria-label="Document headings">
        {visibleHeadings.map((h) => {
          const isH1 = h.level === 1
          const isCollapsed = collapsed.has(h.pos)
          const isActive = activePos === h.pos
          const indentClass =
            h.level === 1
              ? 'document-outline-item-h1'
              : h.level === 2
              ? 'document-outline-item-h2'
              : 'document-outline-item-h3'
          return (
            <button
              key={h.id}
              type="button"
              className={`document-outline-item ${indentClass}${
                isActive ? ' document-outline-item-active' : ''
              }${isH1 && isCollapsed ? ' document-outline-item-collapsed' : ''}`}
              onClick={() => scrollToHeading(h.pos)}
              data-level={h.level}
              data-pos={h.pos}
              aria-current={isActive ? 'true' : undefined}
            >
              {isH1 && (
                <span
                  className="document-outline-chevron"
                  role="button"
                  tabIndex={-1}
                  aria-label={isCollapsed ? 'Expand section' : 'Collapse section'}
                  onClick={(e) => {
                    e.stopPropagation()
                    toggleCollapse(h.pos)
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      e.stopPropagation()
                      toggleCollapse(h.pos)
                    }
                  }}
                >
                  {isCollapsed ? <ChevronRight size={12} /> : <ChevronDown size={12} />}
                </span>
              )}
              <span className="document-outline-item-text">{h.text || 'Untitled'}</span>
            </button>
          )
        })}
      </nav>
    </div>
  )
}

export default DocumentOutline

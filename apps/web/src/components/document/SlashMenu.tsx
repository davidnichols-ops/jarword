/** SlashMenu — floating dropdown of block types shown when the user types `/`.
 *
 * Controlled by the SlashMenuExtension's storage store. The component subscribes
 * to the store and renders a positioned list of block-type options, filtered by
 * the current query. Keyboard navigation (Up/Down/Enter/Escape) is handled by
 * the extension's keymap; this component clamps the selected index against the
 * filtered list and performs the actual block insertion on Enter/select.
 */

import { useEffect, useState, useRef, useCallback } from 'react'
import type { Editor } from '@tiptap/react'
import {
  Heading1,
  Heading2,
  Heading3,
  Type,
  Code,
  Quote,
  Minus,
  List,
  ListOrdered,
  type LucideIcon,
} from 'lucide-react'
import { slashMenuStore, INITIAL_STATE, type SlashMenuState } from './SlashMenuExtension'

export interface SlashMenuItem {
  /** Unique identifier. */
  id: string
  /** Human-readable label shown in the menu. */
  label: string
  /** Icon component. */
  icon: LucideIcon
  /** Keywords used for fuzzy filtering (lowercase). */
  keywords: string[]
  /** Applies the block type to the editor, replacing the `/query` text. */
  apply: (editor: Editor, rangeStart: number) => void
}

/** Build the list of available slash menu items. */
export function createSlashMenuItems(): SlashMenuItem[] {
  return [
    {
      id: 'h1',
      label: 'Heading 1',
      icon: Heading1,
      keywords: ['heading 1', 'h1', 'title', 'big'],
      apply: (editor, rangeStart) => {
        editor
          .chain()
          .focus()
          .deleteRange({ from: rangeStart - 1, to: editor.state.selection.from })
          .setNode('heading', { level: 1 })
          .run()
      },
    },
    {
      id: 'h2',
      label: 'Heading 2',
      icon: Heading2,
      keywords: ['heading 2', 'h2', 'subtitle'],
      apply: (editor, rangeStart) => {
        editor
          .chain()
          .focus()
          .deleteRange({ from: rangeStart - 1, to: editor.state.selection.from })
          .setNode('heading', { level: 2 })
          .run()
      },
    },
    {
      id: 'h3',
      label: 'Heading 3',
      icon: Heading3,
      keywords: ['heading 3', 'h3', 'subsubtitle'],
      apply: (editor, rangeStart) => {
        editor
          .chain()
          .focus()
          .deleteRange({ from: rangeStart - 1, to: editor.state.selection.from })
          .setNode('heading', { level: 3 })
          .run()
      },
    },
    {
      id: 'paragraph',
      label: 'Paragraph',
      icon: Type,
      keywords: ['paragraph', 'text', 'p', 'normal'],
      apply: (editor, rangeStart) => {
        editor
          .chain()
          .focus()
          .deleteRange({ from: rangeStart - 1, to: editor.state.selection.from })
          .setNode('paragraph')
          .run()
      },
    },
    {
      id: 'code',
      label: 'Code block',
      icon: Code,
      keywords: ['code', 'codeblock', 'code block', 'pre', 'snippet'],
      apply: (editor, rangeStart) => {
        editor
          .chain()
          .focus()
          .deleteRange({ from: rangeStart - 1, to: editor.state.selection.from })
          .toggleCodeBlock()
          .run()
      },
    },
    {
      id: 'blockquote',
      label: 'Blockquote',
      icon: Quote,
      keywords: ['blockquote', 'quote', 'citation'],
      apply: (editor, rangeStart) => {
        editor
          .chain()
          .focus()
          .deleteRange({ from: rangeStart - 1, to: editor.state.selection.from })
          .toggleBlockquote()
          .run()
      },
    },
    {
      id: 'divider',
      label: 'Divider',
      icon: Minus,
      keywords: ['divider', 'horizontal rule', 'hr', 'separator', 'line'],
      apply: (editor, rangeStart) => {
        editor
          .chain()
          .focus()
          .deleteRange({ from: rangeStart - 1, to: editor.state.selection.from })
          .setHorizontalRule()
          .run()
      },
    },
    {
      id: 'bulletList',
      label: 'Bullet list',
      icon: List,
      keywords: ['bullet list', 'unordered list', 'ul', 'list', 'bullets'],
      apply: (editor, rangeStart) => {
        editor
          .chain()
          .focus()
          .deleteRange({ from: rangeStart - 1, to: editor.state.selection.from })
          .toggleBulletList()
          .run()
      },
    },
    {
      id: 'orderedList',
      label: 'Numbered list',
      icon: ListOrdered,
      keywords: ['numbered list', 'ordered list', 'ol', 'list', 'numbers'],
      apply: (editor, rangeStart) => {
        editor
          .chain()
          .focus()
          .deleteRange({ from: rangeStart - 1, to: editor.state.selection.from })
          .toggleOrderedList()
          .run()
      },
    },
  ]
}

/** Fuzzy filter: an item matches if the query is a substring of the label or
 *  any keyword. Empty query matches everything. */
export function filterItems(
  items: SlashMenuItem[],
  query: string
): SlashMenuItem[] {
  const q = query.trim().toLowerCase()
  if (!q) return items
  return items.filter((item) => {
    if (item.label.toLowerCase().includes(q)) return true
    return item.keywords.some((kw) => kw.includes(q))
  })
}

interface SlashMenuProps {
  editor: Editor | null
}

export function SlashMenu({ editor }: SlashMenuProps) {
  const [state, setState] = useState<SlashMenuState>(slashMenuStore.getState())
  const items = useRef<SlashMenuItem[]>(createSlashMenuItems())
  const listRef = useRef<HTMLDivElement>(null)

  // Subscribe to the store.
  useEffect(() => {
    return slashMenuStore.subscribe(setState)
  }, [])

  const filtered = filterItems(items.current, state.query)

  // Clamp the selected index to the filtered list bounds (with wrap-around).
  const clampedIndex =
    filtered.length > 0
      ? ((state.selectedIndex % filtered.length) + filtered.length) % filtered.length
      : 0

  // Keep the selected item in view when navigating.
  useEffect(() => {
    if (!state.open || !listRef.current) return
    const el = listRef.current.querySelector<HTMLElement>(
      `[data-index="${clampedIndex}"]`
    )
    el?.scrollIntoView({ block: 'nearest' })
  }, [state.open, clampedIndex])

  const selectItem = useCallback(
    (item: SlashMenuItem) => {
      if (!editor) return
      item.apply(editor, state.rangeStart)
      slashMenuStore.setState({ ...INITIAL_STATE })
    },
    [editor, state.rangeStart]
  )

  // Listen for the Enter "select" signal dispatched by the extension keymap.
  useEffect(() => {
    if (!state.open) return
    const handler = () => {
      if (filtered.length === 0) return
      selectItem(filtered[clampedIndex])
    }
    window.addEventListener('slashmenu:select', handler)
    return () => window.removeEventListener('slashmenu:select', handler)
  }, [state.open, filtered, clampedIndex, selectItem])

  if (!state.open || !editor) return null

  const style: React.CSSProperties = state.coords
    ? { top: state.coords.top + 6, left: state.coords.left }
    : { top: 0, left: 0 }

  return (
    <div
      className="slash-menu"
      style={style}
      role="listbox"
      aria-label="Block type menu"
      data-testid="slash-menu"
    >
      {filtered.length === 0 ? (
        <div className="slash-menu-empty" data-testid="slash-menu-empty">
          No results
        </div>
      ) : (
        <div className="slash-menu-list" ref={listRef}>
          {filtered.map((item, index) => {
            const Icon = item.icon
            const selected = index === clampedIndex
            return (
              <button
                key={item.id}
                type="button"
                className={`slash-menu-item${selected ? ' slash-menu-item-selected' : ''}`}
                data-index={index}
                role="option"
                aria-selected={selected}
                onMouseEnter={() => {
                  if (index !== clampedIndex) {
                    slashMenuStore.setState({ selectedIndex: index })
                  }
                }}
                onClick={() => selectItem(item)}
              >
                <span className="slash-menu-item-icon">
                  <Icon size={16} />
                </span>
                <span className="slash-menu-item-label">{item.label}</span>
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

export default SlashMenu

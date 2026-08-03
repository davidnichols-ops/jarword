/** Tests for the SlashMenu — TipTap slash command menu.
 *
 * The menu component is driven by a pub/sub store (slashMenuStore). We test it
 * in isolation by pushing state into the store and asserting on the rendered
 * output. The fuzzy-filter and item-list helpers are pure functions tested
 * directly. A lightweight fake editor is used to verify block insertion.
 */

import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import { render, screen, cleanup, fireEvent, waitFor } from '@testing-library/react'
import type { Editor } from '@tiptap/react'
import {
  SlashMenu,
  createSlashMenuItems,
  filterItems,
} from './SlashMenu'
import { slashMenuStore, INITIAL_STATE } from './SlashMenuExtension'

/** Minimal fake editor chain that records the last command applied. */
function makeFakeEditor(): Editor & {
  __applied: string[]
  __range: { from: number; to: number } | null
} {
  const applied: string[] = []
  let range: { from: number; to: number } | null = null
  const chain = {
    focus: () => chain,
    deleteRange: (r: { from: number; to: number }) => {
      range = r
      applied.push('deleteRange')
      return chain
    },
    setNode: (type: string, attrs?: Record<string, unknown>) => {
      applied.push(`setNode:${type}${attrs ? JSON.stringify(attrs) : ''}`)
      return chain
    },
    toggleCodeBlock: () => {
      applied.push('toggleCodeBlock')
      return chain
    },
    toggleBlockquote: () => {
      applied.push('toggleBlockquote')
      return chain
    },
    setHorizontalRule: () => {
      applied.push('setHorizontalRule')
      return chain
    },
    toggleBulletList: () => {
      applied.push('toggleBulletList')
      return chain
    },
    toggleOrderedList: () => {
      applied.push('toggleOrderedList')
      return chain
    },
    run: () => {
      applied.push('run')
    },
  }
  const editor = {
    chain: () => chain,
    state: { selection: { from: 5 } },
    __applied: applied,
    __range: range,
  } as unknown as Editor & { __applied: string[]; __range: { from: number; to: number } | null }
  return editor
}

describe('SlashMenu', () => {
  beforeEach(() => {
    slashMenuStore.setState({ ...INITIAL_STATE })
  })

  afterEach(() => {
    slashMenuStore.setState({ ...INITIAL_STATE })
    cleanup()
  })

  it('does not appear by default (menu closed)', () => {
    const editor = makeFakeEditor()
    render(<SlashMenu editor={editor} />)
    expect(screen.queryByTestId('slash-menu')).not.toBeInTheDocument()
  })

  it('appears when the store is opened', () => {
    const editor = makeFakeEditor()
    slashMenuStore.setState({
      open: true,
      query: '',
      selectedIndex: 0,
      coords: { top: 100, left: 100 },
      rangeStart: 2,
    })
    render(<SlashMenu editor={editor} />)
    expect(screen.getByTestId('slash-menu')).toBeInTheDocument()
  })

  it('shows all block type options when query is empty', () => {
    const editor = makeFakeEditor()
    slashMenuStore.setState({
      open: true,
      query: '',
      selectedIndex: 0,
      coords: { top: 100, left: 100 },
      rangeStart: 2,
    })
    render(<SlashMenu editor={editor} />)
    expect(screen.getByText('Heading 1')).toBeInTheDocument()
    expect(screen.getByText('Heading 2')).toBeInTheDocument()
    expect(screen.getByText('Heading 3')).toBeInTheDocument()
    expect(screen.getByText('Paragraph')).toBeInTheDocument()
    expect(screen.getByText('Code block')).toBeInTheDocument()
    expect(screen.getByText('Blockquote')).toBeInTheDocument()
    expect(screen.getByText('Divider')).toBeInTheDocument()
    expect(screen.getByText('Bullet list')).toBeInTheDocument()
    expect(screen.getByText('Numbered list')).toBeInTheDocument()
  })

  it('fuzzy filter narrows options (query "h1" shows Heading 1)', () => {
    const editor = makeFakeEditor()
    slashMenuStore.setState({
      open: true,
      query: 'h1',
      selectedIndex: 0,
      coords: { top: 100, left: 100 },
      rangeStart: 2,
    })
    render(<SlashMenu editor={editor} />)
    expect(screen.getByText('Heading 1')).toBeInTheDocument()
    expect(screen.queryByText('Heading 2')).not.toBeInTheDocument()
    expect(screen.queryByText('Paragraph')).not.toBeInTheDocument()
  })

  it('fuzzy filter matches keywords (query "quote" shows Blockquote)', () => {
    const editor = makeFakeEditor()
    slashMenuStore.setState({
      open: true,
      query: 'quote',
      selectedIndex: 0,
      coords: { top: 100, left: 100 },
      rangeStart: 2,
    })
    render(<SlashMenu editor={editor} />)
    expect(screen.getByText('Blockquote')).toBeInTheDocument()
    expect(screen.queryByText('Heading 1')).not.toBeInTheDocument()
  })

  it('shows empty state when no items match', () => {
    const editor = makeFakeEditor()
    slashMenuStore.setState({
      open: true,
      query: 'zzzzz',
      selectedIndex: 0,
      coords: { top: 100, left: 100 },
      rangeStart: 2,
    })
    render(<SlashMenu editor={editor} />)
    expect(screen.getByTestId('slash-menu-empty')).toBeInTheDocument()
    expect(screen.getByText('No results')).toBeInTheDocument()
  })

  it('clicking an item applies the block type and closes the menu', () => {
    const editor = makeFakeEditor()
    slashMenuStore.setState({
      open: true,
      query: '',
      selectedIndex: 0,
      coords: { top: 100, left: 100 },
      rangeStart: 2,
    })
    render(<SlashMenu editor={editor} />)
    fireEvent.click(screen.getByText('Heading 1'))
    expect(editor.__applied).toContain('setNode:heading{"level":1}')
    expect(editor.__applied).toContain('run')
    // Menu should be closed after selection.
    expect(slashMenuStore.getState().open).toBe(false)
  })

  it('Enter selects the highlighted item (via custom event)', () => {
    const editor = makeFakeEditor()
    slashMenuStore.setState({
      open: true,
      query: '',
      selectedIndex: 0,
      coords: { top: 100, left: 100 },
      rangeStart: 2,
    })
    render(<SlashMenu editor={editor} />)
    // First item is Heading 1.
    window.dispatchEvent(new CustomEvent('slashmenu:select'))
    expect(editor.__applied).toContain('setNode:heading{"level":1}')
    expect(slashMenuStore.getState().open).toBe(false)
  })

  it('Escape closes the menu (via store reset)', async () => {
    const editor = makeFakeEditor()
    slashMenuStore.setState({
      open: true,
      query: '',
      selectedIndex: 0,
      coords: { top: 100, left: 100 },
      rangeStart: 2,
    })
    render(<SlashMenu editor={editor} />)
    // Simulate the extension's Escape handler which resets the store.
    slashMenuStore.setState({ ...INITIAL_STATE })
    await waitFor(() => {
      expect(screen.queryByTestId('slash-menu')).not.toBeInTheDocument()
    })
  })

  it('ArrowDown then Enter selects the second item', () => {
    const editor = makeFakeEditor()
    slashMenuStore.setState({
      open: true,
      query: '',
      selectedIndex: 1, // simulates ArrowDown from 0 -> 1
      coords: { top: 100, left: 100 },
      rangeStart: 2,
    })
    render(<SlashMenu editor={editor} />)
    // Second item is Heading 2.
    window.dispatchEvent(new CustomEvent('slashmenu:select'))
    expect(editor.__applied).toContain('setNode:heading{"level":2}')
  })

  it('menu items have correct icons (renders an svg for each)', () => {
    const editor = makeFakeEditor()
    slashMenuStore.setState({
      open: true,
      query: '',
      selectedIndex: 0,
      coords: { top: 100, left: 100 },
      rangeStart: 2,
    })
    const { container } = render(<SlashMenu editor={editor} />)
    const items = container.querySelectorAll('.slash-menu-item')
    expect(items.length).toBe(9)
    // Each item should contain an svg icon.
    items.forEach((item) => {
      expect(item.querySelector('svg')).toBeTruthy()
    })
  })

  it('hovering an item updates the selected index', () => {
    const editor = makeFakeEditor()
    slashMenuStore.setState({
      open: true,
      query: '',
      selectedIndex: 0,
      coords: { top: 100, left: 100 },
      rangeStart: 2,
    })
    render(<SlashMenu editor={editor} />)
    fireEvent.mouseEnter(screen.getByText('Code block'))
    expect(slashMenuStore.getState().selectedIndex).toBe(
      createSlashMenuItems().findIndex((i) => i.label === 'Code block')
    )
  })

  it('renders nothing when editor is null', () => {
    slashMenuStore.setState({
      open: true,
      query: '',
      selectedIndex: 0,
      coords: { top: 100, left: 100 },
      rangeStart: 2,
    })
    render(<SlashMenu editor={null} />)
    expect(screen.queryByTestId('slash-menu')).not.toBeInTheDocument()
  })

  it('selected item has the selected class', () => {
    const editor = makeFakeEditor()
    slashMenuStore.setState({
      open: true,
      query: '',
      selectedIndex: 2,
      coords: { top: 100, left: 100 },
      rangeStart: 2,
    })
    const { container } = render(<SlashMenu editor={editor} />)
    const selected = container.querySelector('.slash-menu-item-selected')
    expect(selected).toBeTruthy()
    expect(selected?.textContent).toContain('Heading 3')
  })
})

describe('filterItems', () => {
  const items = createSlashMenuItems()

  it('returns all items for empty query', () => {
    expect(filterItems(items, '').length).toBe(items.length)
  })

  it('filters case-insensitively', () => {
    expect(filterItems(items, 'H1').map((i) => i.id)).toEqual(['h1'])
  })

  it('matches keyword "list" to both list types', () => {
    const result = filterItems(items, 'list')
    expect(result.map((i) => i.id)).toContain('bulletList')
    expect(result.map((i) => i.id)).toContain('orderedList')
  })

  it('returns empty for nonsense query', () => {
    expect(filterItems(items, 'qwerty').length).toBe(0)
  })
})

describe('createSlashMenuItems', () => {
  it('returns 9 items with unique ids', () => {
    const items = createSlashMenuItems()
    expect(items.length).toBe(9)
    const ids = items.map((i) => i.id)
    expect(new Set(ids).size).toBe(ids.length)
  })

  it('every item has label, icon, keywords, and apply', () => {
    for (const item of createSlashMenuItems()) {
      expect(typeof item.label).toBe('string')
      expect(item.icon).toBeTruthy()
      expect(Array.isArray(item.keywords)).toBe(true)
      expect(typeof item.apply).toBe('function')
    }
  })
})

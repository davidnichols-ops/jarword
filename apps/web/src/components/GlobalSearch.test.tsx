/** Tests for GlobalSearch — Cmd+Shift+F global search overlay. */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { render, screen, fireEvent, act } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useStore } from '../store'
import { GlobalSearch, loadRecentSearches, makeSnippet } from './GlobalSearch'
import type { CogGraph, Document, Node } from '../types'

vi.mock('../api/client', () => ({
  api: {
    globalSearch: vi.fn().mockResolvedValue({ documents: [], nodes: [], query: '' }),
  },
}))

/** Helper: fire a Cmd+Shift+F keydown on window. */
function pressCmdShiftF() {
  fireEvent.keyDown(window, { key: 'f', metaKey: true, shiftKey: true })
}

/** Helper: fire a Ctrl+Shift+F keydown on window. */
function pressCtrlShiftF() {
  fireEvent.keyDown(window, { key: 'f', ctrlKey: true, shiftKey: true })
}

function pressEscape() {
  fireEvent.keyDown(window, { key: 'Escape' })
}

function makeDoc(overrides: Partial<Document> = {}): Document {
  return {
    id: 'd1',
    project_id: 'p1',
    filename: 'notes.md',
    format: 'markdown',
    content: 'hello world from the test document',
    chunks: [],
    created_at: '2026-01-01',
    lossy: false,
    ...overrides,
  }
}

function makeNode(overrides: Partial<Node> = {}): Node {
  return {
    id: 'n1',
    label: 'YOLO11',
    kind: 'tool',
    content: 'YOLO11 is used for object detection',
    provenance: [],
    confidence: 0.9,
    attributes: {},
    created_at: '2026-01-01',
    updated_at: '2026-01-01',
    ...overrides,
  }
}

function makeGraph(nodes: Node[]): CogGraph {
  return {
    id: 'g1',
    project_id: 'p1',
    parent_id: null,
    document_ids: ['d1'],
    nodes,
    edges: [],
    meta: { model: 'test', prompt_id: 'p', extracted_at: '2026-01-01', provider: 'test', method: 'rule' },
    created_at: '2026-01-01',
    node_count: nodes.length,
    edge_count: 0,
  }
}

describe('GlobalSearch', () => {
  beforeEach(async () => {
    localStorage.clear()
    vi.mocked((await import('../api/client')).api.globalSearch).mockResolvedValue({
      documents: [],
      nodes: [],
      query: '',
    })
    useStore.setState({
      view: 'document',
      documents: [],
      currentProject: { id: 'p1', name: 'Test', path: '/tmp/test', created_at: '2026-01-01' },
      currentGraph: null,
      currentDocument: null,
      selectedNode: null,
      focusedNodeId: null,
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    vi.useRealTimers()
  })

  it('is closed by default', () => {
    render(<GlobalSearch />)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('opens when Cmd+Shift+F is pressed', () => {
    render(<GlobalSearch />)
    pressCmdShiftF()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-label', 'Global search')
  })

  it('opens when Ctrl+Shift+F is pressed (Windows)', () => {
    render(<GlobalSearch />)
    pressCtrlShiftF()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('renders the search input', () => {
    render(<GlobalSearch />)
    pressCmdShiftF()
    expect(screen.getByRole('combobox', { name: 'Search query' })).toBeInTheDocument()
  })

  it('shows the empty state when input is empty and no recent searches', () => {
    render(<GlobalSearch />)
    pressCmdShiftF()
    expect(screen.getByText('Start typing to search…')).toBeInTheDocument()
  })

  it('typing triggers a debounced search and shows loading state', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    render(<GlobalSearch />)
    pressCmdShiftF()
    const input = screen.getByRole('combobox', { name: 'Search query' })
    await user.type(input, 'YOLO')
    // While debouncing, loading should be shown
    expect(screen.getByText('Searching…')).toBeInTheDocument()
  })

  it('shows document results matching the query (client-side title match)', async () => {
    useStore.setState({
      documents: [
        makeDoc({ id: 'd1', filename: 'architecture.md', content: 'about YOLO11' }),
        makeDoc({ id: 'd2', filename: 'roadmap.md', content: 'future plans' }),
      ],
    })
    const user = userEvent.setup()
    render(<GlobalSearch />)
    pressCmdShiftF()
    const input = screen.getByRole('combobox', { name: 'Search query' })
    await user.type(input, 'roadmap')
    // Wait for debounce (300ms) + async search to settle
    // Highlight splits text into <mark> + <span>, so match partial text
    expect(await screen.findByText('Documents', {}, { timeout: 3000 })).toBeInTheDocument()
    expect(screen.getByText('roadmap')).toBeInTheDocument() // inside <mark>
    expect(screen.queryByText('architecture')).not.toBeInTheDocument()
  })

  it('shows graph node results matching the query (client-side label/content match)', async () => {
    useStore.setState({
      currentGraph: makeGraph([
        makeNode({ id: 'n1', label: 'YOLO11', content: 'object detection model' }),
        makeNode({ id: 'n2', label: 'CoreML', content: 'inference engine' }),
      ]),
    })
    const user = userEvent.setup()
    render(<GlobalSearch />)
    pressCmdShiftF()
    const input = screen.getByRole('combobox', { name: 'Search query' })
    await user.type(input, 'CoreML')
    expect(await screen.findByText('CoreML', {}, { timeout: 3000 })).toBeInTheDocument()
    expect(screen.getByText('Graph Nodes')).toBeInTheDocument()
    expect(screen.queryByText('YOLO11')).not.toBeInTheDocument()
  })

  it('clicking a document result opens the document (calls loadDocument)', async () => {
    const loadDocSpy = vi.fn().mockResolvedValue(undefined)
    useStore.setState({
      view: 'graph',
      documents: [makeDoc({ id: 'd1', filename: 'notes.md', content: 'hello world' })],
      loadDocument: loadDocSpy,
    })
    const user = userEvent.setup()
    render(<GlobalSearch />)
    pressCmdShiftF()
    const input = screen.getByRole('combobox', { name: 'Search query' })
    await user.type(input, 'notes')
    // Wait for the Documents group to appear, then click the result button
    await screen.findByText('Documents', {}, { timeout: 3000 })
    const docBtn = screen.getByText('notes').closest('button')!
    fireEvent.click(docBtn)
    expect(loadDocSpy).toHaveBeenCalledWith('d1')
  })

  it('clicking a graph node result selects the node and switches to graph view', async () => {
    const selectNodeSpy = vi.fn()
    const setViewSpy = vi.fn()
    const setFocusSpy = vi.fn()
    const node = makeNode({ id: 'n1', label: 'YOLO11', content: 'detection model' })
    useStore.setState({
      view: 'document',
      currentGraph: makeGraph([node]),
      selectNode: selectNodeSpy,
      setView: setViewSpy,
      setFocus: setFocusSpy,
    })
    const user = userEvent.setup()
    render(<GlobalSearch />)
    pressCmdShiftF()
    const input = screen.getByRole('combobox', { name: 'Search query' })
    await user.type(input, 'YOLO')
    // Wait for Graph Nodes group, then click the result button
    await screen.findByText('Graph Nodes', {}, { timeout: 3000 })
    const nodeBtn = screen.getByText('YOLO').closest('button')!
    fireEvent.click(nodeBtn)
    expect(selectNodeSpy).toHaveBeenCalledWith(node)
    expect(setViewSpy).toHaveBeenCalledWith('graph')
    expect(setFocusSpy).toHaveBeenCalledWith('n1')
  })

  it('highlights the search term in results (wraps in <mark>)', async () => {
    useStore.setState({
      documents: [makeDoc({ id: 'd1', filename: 'architecture.md', content: 'about YOLO11' })],
    })
    const user = userEvent.setup()
    render(<GlobalSearch />)
    pressCmdShiftF()
    const input = screen.getByRole('combobox', { name: 'Search query' })
    await user.type(input, 'arch')
    const mark = await screen.findByText('arch', {}, { timeout: 3000 })
    expect(mark.tagName).toBe('MARK')
    expect(mark).toHaveClass('global-search-highlight')
  })

  it('shows recent searches when input is empty', () => {
    localStorage.setItem('jarword-recent-searches', JSON.stringify(['YOLO', 'CoreML']))
    render(<GlobalSearch />)
    pressCmdShiftF()
    expect(screen.getByText('Recent searches')).toBeInTheDocument()
    expect(screen.getByText('YOLO')).toBeInTheDocument()
    expect(screen.getByText('CoreML')).toBeInTheDocument()
  })

  it('clicking a recent search fills the input', () => {
    localStorage.setItem('jarword-recent-searches', JSON.stringify(['YOLO']))
    const user = userEvent.setup()
    render(<GlobalSearch />)
    pressCmdShiftF()
    fireEvent.click(screen.getByText('YOLO'))
    expect(screen.getByRole('combobox', { name: 'Search query' })).toHaveValue('YOLO')
  })

  it('shows no-results state when nothing matches', async () => {
    useStore.setState({
      documents: [makeDoc({ id: 'd1', filename: 'notes.md' })],
      currentGraph: makeGraph([makeNode({ id: 'n1', label: 'YOLO11' })]),
    })
    const user = userEvent.setup()
    render(<GlobalSearch />)
    pressCmdShiftF()
    const input = screen.getByRole('combobox', { name: 'Search query' })
    await user.type(input, 'zzzzzzzz')
    expect(await screen.findByText(/No results for/, {}, { timeout: 3000 })).toBeInTheDocument()
  })

  it('Escape closes the overlay', () => {
    render(<GlobalSearch />)
    pressCmdShiftF()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    pressEscape()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('closes when clicking the overlay (outside the modal)', () => {
    render(<GlobalSearch />)
    pressCmdShiftF()
    const overlay = screen.getByRole('dialog')
    fireEvent.click(overlay)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('records a search query in recent searches after clicking a result', async () => {
    useStore.setState({
      documents: [makeDoc({ id: 'd1', filename: 'notes.md', content: 'hello world' })],
    })
    const user = userEvent.setup()
    render(<GlobalSearch />)
    pressCmdShiftF()
    const input = screen.getByRole('combobox', { name: 'Search query' })
    await user.type(input, 'notes')
    await screen.findByText('Documents', {}, { timeout: 3000 })
    const docBtn = screen.getByText('notes').closest('button')!
    fireEvent.click(docBtn)
    const recent = loadRecentSearches()
    expect(recent).toContain('notes')
  })

  it('opens via the jarword:open-global-search custom event', async () => {
    render(<GlobalSearch />)
    // Wait for useEffect to attach the event listener
    await act(async () => {
      window.dispatchEvent(new CustomEvent('jarword:open-global-search'))
    })
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('the dialog is marked aria-modal', () => {
    render(<GlobalSearch />)
    pressCmdShiftF()
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-modal', 'true')
  })

  it('makeSnippet builds a snippet around the first match', () => {
    const text = 'The quick brown fox jumps over the lazy dog'
    const snippet = makeSnippet(text, 'brown', 5)
    expect(snippet).toContain('brown')
    expect(snippet.length).toBeLessThan(text.length)
  })

  it('makeSnippet returns a prefix when there is no match', () => {
    const text = 'The quick brown fox'
    const snippet = makeSnippet(text, 'zzz', 5)
    expect(snippet).toBe(text.slice(0, 10))
  })
})

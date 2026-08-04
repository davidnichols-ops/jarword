/** Tests for SemanticSearch — semantic search panel. */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { SemanticSearch, scoreToPercent } from './SemanticSearch'
import { useStore } from '../store'
import { api } from '../api/client'
import type { CogGraph, Node } from '../types'

vi.mock('../api/client', () => ({
  api: {
    semanticSearch: vi.fn().mockResolvedValue({ results: [], indexed: false }),
    buildEmbeddings: vi.fn().mockResolvedValue({
      built: true,
      graph_id: 'g1',
      indexed_nodes: 3,
      provider: 'hash',
      model: 'hash:sha256',
    }),
  },
}))

function makeNode(overrides: Partial<Node> = {}): Node {
  return {
    id: 'n1',
    label: 'YOLO11',
    kind: 'tool',
    content: 'YOLO11 is a tool for object detection.',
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

describe('SemanticSearch', () => {
  beforeEach(() => {
    vi.mocked(api.semanticSearch).mockResolvedValue({ results: [], indexed: false })
    vi.mocked(api.buildEmbeddings).mockResolvedValue({
      built: true,
      graph_id: 'g1',
      indexed_nodes: 3,
      provider: 'hash',
      model: 'hash:sha256',
    })
    useStore.setState({
      currentGraph: null,
      currentProject: { id: 'p1', name: 'Test', path: '/tmp/test', created_at: '2026-01-01' },
      selectedNode: null,
      view: 'graph',
      focusedNodeId: null,
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('shows the empty state when no project or graph is available', () => {
    useStore.setState({ currentProject: null, currentGraph: null })
    render(<SemanticSearch projectId={null} graphId={null} />)
    expect(screen.getByText('Open a project and graph to search semantically.')).toBeInTheDocument()
  })

  it('renders the query input and search button', () => {
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    expect(screen.getByRole('textbox', { name: 'Semantic search query' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Run semantic search' })).toBeInTheDocument()
  })

  it('shows the index status indicator as "Not indexed" initially', () => {
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    expect(screen.getByText('Not indexed')).toBeInTheDocument()
  })

  it('shows the hint message before any search is performed', () => {
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    expect(screen.getByText('Type a query and press Search to find nodes by meaning.')).toBeInTheDocument()
  })

  it('clicking Search calls the API and displays results', async () => {
    const user = userEvent.setup()
    vi.mocked(api.semanticSearch).mockResolvedValue({
      results: [
        { node_id: 'n1', label: 'YOLO11', kind: 'tool', score: 0.85, preview: 'object detection' },
        { node_id: 'n2', label: 'ResNet', kind: 'method', score: 0.42, preview: 'backbone model' },
      ],
      indexed: false,
    })
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    const input = screen.getByRole('textbox', { name: 'Semantic search query' })
    await user.type(input, 'detection')
    fireEvent.click(screen.getByRole('button', { name: 'Run semantic search' }))
    expect(await screen.findByText('YOLO11')).toBeInTheDocument()
    expect(screen.getByText('ResNet')).toBeInTheDocument()
    expect(api.semanticSearch).toHaveBeenCalledWith('p1', 'g1', expect.objectContaining({ query: 'detection' }))
  })

  it('pressing Enter triggers a search', async () => {
    const user = userEvent.setup()
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    const input = screen.getByRole('textbox', { name: 'Semantic search query' })
    await user.type(input, 'inference{Enter}')
    await waitFor(() => {
      expect(api.semanticSearch).toHaveBeenCalled()
    })
  })

  it('shows a score bar for each result with the correct percentage', async () => {
    const user = userEvent.setup()
    vi.mocked(api.semanticSearch).mockResolvedValue({
      results: [
        { node_id: 'n1', label: 'YOLO11', kind: 'tool', score: 0.8, preview: 'detection' },
      ],
      indexed: false,
    })
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    const input = screen.getByRole('textbox', { name: 'Semantic search query' })
    await user.type(input, 'detection')
    fireEvent.click(screen.getByRole('button', { name: 'Run semantic search' }))
    const bar = await screen.findByRole('progressbar', { name: 'Similarity 80%' })
    expect(bar).toBeInTheDocument()
    expect(screen.getByText('80% match')).toBeInTheDocument()
  })

  it('shows a kind badge for each result', async () => {
    const user = userEvent.setup()
    vi.mocked(api.semanticSearch).mockResolvedValue({
      results: [
        { node_id: 'n1', label: 'YOLO11', kind: 'tool', score: 0.8, preview: 'detection' },
        { node_id: 'n2', label: 'ResNet', kind: 'method', score: 0.5, preview: 'backbone' },
      ],
      indexed: false,
    })
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    const input = screen.getByRole('textbox', { name: 'Semantic search query' })
    await user.type(input, 'model')
    fireEvent.click(screen.getByRole('button', { name: 'Run semantic search' }))
    await screen.findByText('YOLO11')
    // The kind badges have a class starting with semantic-search-kind-.
    const kindBadges = document.querySelectorAll('[class*="semantic-search-result-kind"]')
    expect(kindBadges.length).toBe(2)
    expect(kindBadges[0].textContent).toBe('tool')
    expect(kindBadges[1].textContent).toBe('method')
  })

  it('shows the preview text for each result', async () => {
    const user = userEvent.setup()
    vi.mocked(api.semanticSearch).mockResolvedValue({
      results: [
        { node_id: 'n1', label: 'YOLO11', kind: 'tool', score: 0.8, preview: 'A model for object detection' },
      ],
      indexed: false,
    })
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    const input = screen.getByRole('textbox', { name: 'Semantic search query' })
    await user.type(input, 'detection')
    fireEvent.click(screen.getByRole('button', { name: 'Run semantic search' }))
    expect(await screen.findByText('A model for object detection')).toBeInTheDocument()
  })

  it('clicking the Build index button calls buildEmbeddings and updates status', async () => {
    const user = userEvent.setup()
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    const buildBtn = screen.getByRole('button', { name: 'Build embedding index' })
    await user.click(buildBtn)
    await waitFor(() => {
      expect(api.buildEmbeddings).toHaveBeenCalledWith('p1', 'g1')
    })
    expect(await screen.findByText('Index ready')).toBeInTheDocument()
  })

  it('updates the build button label to "Rebuild" after indexing', async () => {
    const user = userEvent.setup()
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    const buildBtn = screen.getByRole('button', { name: 'Build embedding index' })
    await user.click(buildBtn)
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Rebuild embedding index' })).toBeInTheDocument()
    })
  })

  it('clicking a result navigates to the graph node', async () => {
    const user = userEvent.setup()
    const selectNodeSpy = vi.fn()
    const setViewSpy = vi.fn()
    const setFocusSpy = vi.fn()
    const node = makeNode({ id: 'n1', label: 'YOLO11' })
    useStore.setState({
      currentGraph: makeGraph([node]),
      selectNode: selectNodeSpy,
      setView: setViewSpy,
      setFocus: setFocusSpy,
    })
    vi.mocked(api.semanticSearch).mockResolvedValue({
      results: [
        { node_id: 'n1', label: 'YOLO11', kind: 'tool', score: 0.9, preview: 'detection' },
      ],
      indexed: false,
    })
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    const input = screen.getByRole('textbox', { name: 'Semantic search query' })
    await user.type(input, 'detection')
    fireEvent.click(screen.getByRole('button', { name: 'Run semantic search' }))
    // Wait for the result label to appear, then click the result button.
    const label = await screen.findByText('YOLO11')
    const resultBtn = label.closest('button')!
    fireEvent.click(resultBtn)
    expect(selectNodeSpy).toHaveBeenCalledWith(node)
    expect(setViewSpy).toHaveBeenCalledWith('graph')
    expect(setFocusSpy).toHaveBeenCalledWith('n1')
  })

  it('the node-kind dropdown filters displayed results', async () => {
    const user = userEvent.setup()
    vi.mocked(api.semanticSearch).mockResolvedValue({
      results: [
        { node_id: 'n1', label: 'YOLO11', kind: 'tool', score: 0.9, preview: 'detection' },
        { node_id: 'n2', label: 'ResNet', kind: 'method', score: 0.7, preview: 'backbone' },
      ],
      indexed: false,
    })
    useStore.setState({
      currentGraph: makeGraph([
        makeNode({ id: 'n1', label: 'YOLO11', kind: 'tool' }),
        makeNode({ id: 'n2', label: 'ResNet', kind: 'method' }),
      ]),
    })
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    const input = screen.getByRole('textbox', { name: 'Semantic search query' })
    await user.type(input, 'model')
    fireEvent.click(screen.getByRole('button', { name: 'Run semantic search' }))
    await screen.findByText('YOLO11')
    // Both visible before filtering.
    expect(screen.getByText('ResNet')).toBeInTheDocument()
    // Select "tool" in the kind dropdown.
    const select = screen.getByRole('combobox', { name: 'Filter by node kind' })
    await user.selectOptions(select, 'tool')
    // Only the tool node remains.
    expect(screen.getByText('YOLO11')).toBeInTheDocument()
    expect(screen.queryByText('ResNet')).not.toBeInTheDocument()
  })

  it('the min-score slider filters out low-scoring results', async () => {
    const user = userEvent.setup()
    vi.mocked(api.semanticSearch).mockResolvedValue({
      results: [
        { node_id: 'n1', label: 'YOLO11', kind: 'tool', score: 0.9, preview: 'detection' },
        { node_id: 'n2', label: 'ResNet', kind: 'method', score: 0.2, preview: 'backbone' },
      ],
      indexed: false,
    })
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    const input = screen.getByRole('textbox', { name: 'Semantic search query' })
    await user.type(input, 'model')
    fireEvent.click(screen.getByRole('button', { name: 'Run semantic search' }))
    await screen.findByText('YOLO11')
    expect(screen.getByText('ResNet')).toBeInTheDocument()
    // Raise min score to 50% — ResNet (20%) should disappear.
    const slider = screen.getByRole('slider', { name: 'Minimum similarity score' })
    fireEvent.change(slider, { target: { value: '50' } })
    expect(screen.getByText('YOLO11')).toBeInTheDocument()
    expect(screen.queryByText('ResNet')).not.toBeInTheDocument()
  })

  it('shows a no-results message when the search returns nothing', async () => {
    const user = userEvent.setup()
    vi.mocked(api.semanticSearch).mockResolvedValue({ results: [], indexed: false })
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    const input = screen.getByRole('textbox', { name: 'Semantic search query' })
    await user.type(input, 'zzzzz')
    fireEvent.click(screen.getByRole('button', { name: 'Run semantic search' }))
    expect(await screen.findByText('No matching nodes found.')).toBeInTheDocument()
  })

  it('shows an error message when the API call fails', async () => {
    const user = userEvent.setup()
    vi.mocked(api.semanticSearch).mockRejectedValue(new Error('Server down'))
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    const input = screen.getByRole('textbox', { name: 'Semantic search query' })
    await user.type(input, 'detection')
    fireEvent.click(screen.getByRole('button', { name: 'Run semantic search' }))
    expect(await screen.findByText('Server down')).toBeInTheDocument()
  })

  it('disables the Search button when the query is empty', () => {
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    expect(screen.getByRole('button', { name: 'Run semantic search' })).toBeDisabled()
  })

  it('scoreToPercent converts a 0..1 score to a 0..100 percentage', () => {
    expect(scoreToPercent(0)).toBe(0)
    expect(scoreToPercent(1)).toBe(100)
    expect(scoreToPercent(0.5)).toBe(50)
    expect(scoreToPercent(-0.5)).toBe(0) // clamped
    expect(scoreToPercent(1.5)).toBe(100) // clamped
  })

  it('shows "No results match the current filters" when filters hide all', async () => {
    const user = userEvent.setup()
    vi.mocked(api.semanticSearch).mockResolvedValue({
      results: [
        { node_id: 'n1', label: 'YOLO11', kind: 'tool', score: 0.9, preview: 'detection' },
      ],
      indexed: false,
    })
    render(<SemanticSearch projectId="p1" graphId="g1" />)
    const input = screen.getByRole('textbox', { name: 'Semantic search query' })
    await user.type(input, 'model')
    fireEvent.click(screen.getByRole('button', { name: 'Run semantic search' }))
    await screen.findByText('YOLO11')
    // Raise min score to 100% — the 90% result disappears.
    const slider = screen.getByRole('slider', { name: 'Minimum similarity score' })
    fireEvent.change(slider, { target: { value: '100' } })
    expect(screen.getByText('No results match the current filters.')).toBeInTheDocument()
  })
})

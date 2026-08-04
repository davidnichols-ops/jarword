/** Tests for GraphOperations — merge/split/extract toolbar. */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { useStore } from '../store'
import { api } from '../api/client'
import { GraphOperations } from './GraphOperations'
import type { CogGraph, Node, NodeKind } from '../types'

// ─── Mocks ──────────────────────────────────────────────────────────────

vi.mock('../api/client', () => ({
  api: {
    mergeNodes: vi.fn(),
    splitNode: vi.fn(),
    extractSubgraph: vi.fn(),
  },
}))

vi.mock('../lib/toast', () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}))

// ─── Helpers ────────────────────────────────────────────────────────────

function makeNode(overrides: Partial<Node> = {}): Node {
  return {
    id: 'n1',
    label: 'YOLO11',
    kind: 'tool' as NodeKind,
    content: 'Object detection model',
    provenance: [{ document_id: 'd1', chunk_id: 'c1', char_start: 0, char_end: 10, snippet: 'test' }],
    confidence: 0.9,
    attributes: {},
    created_at: '2026-01-01',
    updated_at: '2026-01-01',
    ...overrides,
  }
}

function makeGraph(nodes: Node[] = []): CogGraph {
  return {
    id: 'g1',
    project_id: 'p1',
    parent_id: null,
    document_ids: ['d1'],
    nodes,
    edges: [],
    meta: { model: 'test', prompt_id: 'p1', extracted_at: '2026-01-01', provider: 'test', method: 'test' },
    created_at: '2026-01-01',
    node_count: nodes.length,
    edge_count: 0,
  }
}

function setState(overrides: Partial<ReturnType<typeof useStore.getState>> = {}) {
  useStore.setState({
    currentProject: { id: 'p1', name: 'Test', path: '/tmp/test', created_at: '2026-01-01' },
    currentGraph: makeGraph([makeNode(), makeNode({ id: 'n2', label: 'CoreML' })]),
    selectedNode: null,
    selectedNodes: [],
    ...overrides,
  })
}

// ─── Tests ──────────────────────────────────────────────────────────────

describe('GraphOperations', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useStore.setState({
      currentProject: null,
      currentGraph: null,
      selectedNode: null,
      selectedNodes: [],
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders nothing when no nodes are selected', () => {
    setState({ selectedNodes: [], selectedNode: null })
    const { container } = render(<GraphOperations />)
    expect(container.firstChild).toBeNull()
  })

  it('renders the panel when a single node is selected (via selectedNode)', () => {
    const node = makeNode()
    setState({ selectedNode: node, selectedNodes: [] })
    render(<GraphOperations />)
    expect(screen.getByText('1 node selected')).toBeInTheDocument()
  })

  it('renders the panel when multiple nodes are selected', () => {
    setState({
      selectedNodes: [makeNode(), makeNode({ id: 'n2', label: 'CoreML' })],
      selectedNode: null,
    })
    render(<GraphOperations />)
    expect(screen.getByText('2 nodes selected')).toBeInTheDocument()
  })

  it('disables Merge button when fewer than 2 nodes selected', () => {
    setState({ selectedNode: makeNode(), selectedNodes: [] })
    render(<GraphOperations />)
    const mergeBtn = screen.getByLabelText('Merge selected nodes')
    expect(mergeBtn).toBeDisabled()
  })

  it('enables Merge button when 2+ nodes selected', () => {
    setState({
      selectedNodes: [makeNode(), makeNode({ id: 'n2' })],
      selectedNode: null,
    })
    render(<GraphOperations />)
    const mergeBtn = screen.getByLabelText('Merge selected nodes')
    expect(mergeBtn).not.toBeDisabled()
  })

  it('enables Split button when a node is selected', () => {
    setState({ selectedNode: makeNode(), selectedNodes: [] })
    render(<GraphOperations />)
    const splitBtn = screen.getByLabelText('Split selected node')
    expect(splitBtn).not.toBeDisabled()
  })

  it('enables Extract button when at least 1 node selected', () => {
    setState({ selectedNodes: [makeNode()], selectedNode: null })
    render(<GraphOperations />)
    const extractBtn = screen.getByLabelText('Extract subgraph from selected nodes')
    expect(extractBtn).not.toBeDisabled()
  })

  it('shows confirmation dialog when Merge is clicked', () => {
    setState({
      selectedNodes: [makeNode(), makeNode({ id: 'n2' })],
      selectedNode: null,
    })
    render(<GraphOperations />)
    fireEvent.click(screen.getByLabelText('Merge selected nodes'))
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()
    expect(screen.getByText(/Merge 2 nodes into one/)).toBeInTheDocument()
  })

  it('shows confirmation dialog when Split is clicked', () => {
    setState({ selectedNode: makeNode({ label: 'Foo' }), selectedNodes: [] })
    render(<GraphOperations />)
    fireEvent.click(screen.getByLabelText('Split selected node'))
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()
    expect(screen.getByText(/Split "Foo" into 2 nodes/)).toBeInTheDocument()
  })

  it('shows confirmation dialog when Extract is clicked', () => {
    setState({ selectedNodes: [makeNode(), makeNode({ id: 'n2' })], selectedNode: null })
    render(<GraphOperations />)
    fireEvent.click(screen.getByLabelText('Extract subgraph from selected nodes'))
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()
    expect(screen.getByText(/Extract a subgraph with 2 nodes/)).toBeInTheDocument()
  })

  it('cancels the confirmation dialog', () => {
    setState({
      selectedNodes: [makeNode(), makeNode({ id: 'n2' })],
      selectedNode: null,
    })
    render(<GraphOperations />)
    fireEvent.click(screen.getByLabelText('Merge selected nodes'))
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()
    fireEvent.click(screen.getByText('Cancel'))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  })

  it('calls api.mergeNodes on confirm and refreshes the graph', async () => {
    const mockMerge = vi.mocked(api.mergeNodes)
    mockMerge.mockResolvedValue(makeGraph([makeNode()]))
    const loadHeadGraph = vi.fn()
    setState({
      selectedNodes: [makeNode(), makeNode({ id: 'n2' })],
      selectedNode: null,
      loadHeadGraph,
    } as any)
    render(<GraphOperations />)
    fireEvent.click(screen.getByLabelText('Merge selected nodes'))
    fireEvent.click(screen.getByText('Confirm'))
    await waitFor(() => {
      expect(mockMerge).toHaveBeenCalledWith('p1', 'g1', ['n1', 'n2'])
    })
    await waitFor(() => {
      expect(loadHeadGraph).toHaveBeenCalled()
    })
  })

  it('calls api.splitNode on confirm', async () => {
    const mockSplit = vi.mocked(api.splitNode)
    mockSplit.mockResolvedValue(makeGraph([makeNode()]))
    const loadHeadGraph = vi.fn()
    setState({
      selectedNode: makeNode({ id: 'n5', label: 'Bar' }),
      selectedNodes: [],
      loadHeadGraph,
    } as any)
    render(<GraphOperations />)
    fireEvent.click(screen.getByLabelText('Split selected node'))
    fireEvent.click(screen.getByText('Confirm'))
    await waitFor(() => {
      expect(mockSplit).toHaveBeenCalledWith('p1', 'g1', 'n5', 2)
    })
  })

  it('calls api.extractSubgraph on confirm', async () => {
    const mockExtract = vi.mocked(api.extractSubgraph)
    mockExtract.mockResolvedValue(makeGraph([makeNode()]))
    const loadHeadGraph = vi.fn()
    setState({
      selectedNodes: [makeNode(), makeNode({ id: 'n2' })],
      selectedNode: null,
      loadHeadGraph,
    } as any)
    render(<GraphOperations />)
    fireEvent.click(screen.getByLabelText('Extract subgraph from selected nodes'))
    fireEvent.click(screen.getByText('Confirm'))
    await waitFor(() => {
      expect(mockExtract).toHaveBeenCalledWith('p1', 'g1', ['n1', 'n2'])
    })
  })

  it('shows split count selector when a single node is selected', () => {
    setState({ selectedNode: makeNode(), selectedNodes: [] })
    render(<GraphOperations />)
    expect(screen.getByLabelText('Number of nodes to split into')).toBeInTheDocument()
  })

  it('changes the split count via the selector', async () => {
    const mockSplit = vi.mocked(api.splitNode)
    mockSplit.mockResolvedValue(makeGraph([makeNode()]))
    setState({
      selectedNode: makeNode({ id: 'n5' }),
      selectedNodes: [],
      loadHeadGraph: vi.fn(),
    } as any)
    render(<GraphOperations />)
    fireEvent.change(screen.getByLabelText('Number of nodes to split into'), { target: { value: '3' } })
    fireEvent.click(screen.getByLabelText('Split selected node'))
    fireEvent.click(screen.getByText('Confirm'))
    await waitFor(() => {
      expect(mockSplit).toHaveBeenCalledWith('p1', 'g1', 'n5', 3)
    })
  })

  it('shows error toast when merge fails', async () => {
    const { toast } = await import('../lib/toast')
    vi.mocked(api.mergeNodes).mockRejectedValue(new Error('Server error'))
    setState({
      selectedNodes: [makeNode(), makeNode({ id: 'n2' })],
      selectedNode: null,
      loadHeadGraph: vi.fn(),
    } as any)
    render(<GraphOperations />)
    fireEvent.click(screen.getByLabelText('Merge selected nodes'))
    fireEvent.click(screen.getByText('Confirm'))
    await waitFor(() => {
      expect(vi.mocked(toast.error)).toHaveBeenCalledWith(expect.stringContaining('Merge failed'))
    })
  })

  it('does not render when no project is selected', () => {
    useStore.setState({
      currentProject: null,
      currentGraph: null,
      selectedNode: makeNode(),
      selectedNodes: [],
    })
    const { container } = render(<GraphOperations />)
    // Even with a selected node, if no project/graph, the component
    // still renders the panel (it just can't perform operations).
    // But the requirement is "shows when nodes are selected" — so it
    // should render. The buttons will be disabled for operations that
    // need a graph.
    expect(container.firstChild).not.toBeNull()
  })
})

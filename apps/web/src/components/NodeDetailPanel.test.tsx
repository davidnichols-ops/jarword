/** Component tests for NodeDetailPanel — verifies detail rendering, actions,
 * collapsible sections, neighbor selection, and the empty state.
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useStore } from '../store'
import { api } from '../api/client'
import { NodeDetailPanel } from './NodeDetailPanel'
import type { Node, Edge, CogGraph, Document } from '../types'

function makeNode(overrides: Partial<Node> = {}): Node {
  return {
    id: 'n1',
    label: 'YOLO11',
    kind: 'tool',
    content: 'YOLO11 is a tool for object detection.',
    provenance: [
      {
        document_id: 'd1',
        chunk_id: 'c1',
        char_start: 0,
        char_end: 6,
        snippet: 'YOLO11',
      },
    ],
    confidence: 0.85,
    attributes: {},
    created_at: '2026-01-01',
    updated_at: '2026-01-01',
    ...overrides,
  }
}

function makeEdge(overrides: Partial<Edge> = {}): Edge {
  return {
    id: 'e1',
    src: 'n1',
    dst: 'n2',
    kind: 'depends_on',
    provenance: [],
    confidence: 0.9,
    attributes: {},
    created_at: '2026-01-01',
    updated_at: '2026-01-01',
    ...overrides,
  }
}

function makeGraph(nodes: Node[] = [], edges: Edge[] = []): CogGraph {
  return {
    id: 'g1',
    project_id: 'p1',
    parent_id: null,
    document_ids: ['d1'],
    nodes,
    edges,
    meta: {
      model: 'test',
      prompt_id: 'p',
      extracted_at: '2026-01-01',
      provider: 'test',
      method: 'regex',
    },
    created_at: '2026-01-01',
    node_count: nodes.length,
    edge_count: edges.length,
  }
}

function makeDoc(overrides: Partial<Document> = {}): Document {
  return {
    id: 'd1',
    project_id: 'p1',
    filename: 'paper.md',
    format: 'markdown',
    content: 'YOLO11 is a tool.',
    chunks: [],
    created_at: '2026-01-01',
    lossy: false,
    ...overrides,
  }
}

describe('NodeDetailPanel', () => {
  beforeEach(() => {
    useStore.setState({
      selectedNode: null,
      currentGraph: null,
      currentProject: { id: 'p1', name: 'P', path: '/p', created_at: '2026-01-01' },
      documents: [makeDoc()],
      focusedNodeId: null,
    })
    vi.restoreAllMocks()
  })

  it('renders empty state when nodeId is null', () => {
    render(<NodeDetailPanel nodeId={null} onClose={vi.fn()} />)
    expect(screen.getByText('Click a node to see details')).toBeInTheDocument()
  })

  it('shows node label when a node is selected', () => {
    const node = makeNode()
    useStore.setState({ currentGraph: makeGraph([node]) })
    render(<NodeDetailPanel nodeId="n1" onClose={vi.fn()} />)
    expect(screen.getByText('YOLO11')).toBeInTheDocument()
  })

  it('shows kind badge', () => {
    const node = makeNode()
    useStore.setState({ currentGraph: makeGraph([node]) })
    render(<NodeDetailPanel nodeId="n1" onClose={vi.fn()} />)
    expect(screen.getByText('tool')).toBeInTheDocument()
  })

  it('shows confidence bar with percentage', () => {
    const node = makeNode({ confidence: 0.72 })
    useStore.setState({ currentGraph: makeGraph([node]) })
    render(<NodeDetailPanel nodeId="n1" onClose={vi.fn()} />)
    expect(screen.getByText('72%')).toBeInTheDocument()
  })

  it('shows epistemic state badge', () => {
    const node = makeNode()
    useStore.setState({ currentGraph: makeGraph([node]) })
    render(
      <NodeDetailPanel
        nodeId="n1"
        onClose={vi.fn()}
      />,
    )
    // default epistemic state is 'observed'
    expect(screen.getByText('observed')).toBeInTheDocument()
  })

  it('shows provenance section with source document and snippet', () => {
    const node = makeNode()
    useStore.setState({ currentGraph: makeGraph([node]) })
    render(<NodeDetailPanel nodeId="n1" onClose={vi.fn()} />)
    expect(screen.getByText('Provenance')).toBeInTheDocument()
    expect(screen.getByText('paper.md')).toBeInTheDocument()
    // The provenance snippet is rendered with curly quotes around it.
    expect(screen.getByText(/“YOLO11”/)).toBeInTheDocument()
  })

  it('shows connection count', () => {
    const n1 = makeNode()
    const n2 = makeNode({ id: 'n2', label: 'ResNet' })
    const e1 = makeEdge({ src: 'n1', dst: 'n2' })
    const e2 = makeEdge({ id: 'e2', src: 'n2', dst: 'n1', kind: 'supports' })
    useStore.setState({ currentGraph: makeGraph([n1, n2], [e1, e2]) })
    render(<NodeDetailPanel nodeId="n1" onClose={vi.fn()} />)
    expect(screen.getByText('1 incoming, 1 outgoing')).toBeInTheDocument()
  })

  it('shows neighbor list with connected node labels', () => {
    const n1 = makeNode()
    const n2 = makeNode({ id: 'n2', label: 'ResNet' })
    const e1 = makeEdge({ src: 'n1', dst: 'n2' })
    useStore.setState({ currentGraph: makeGraph([n1, n2], [e1]) })
    render(<NodeDetailPanel nodeId="n1" onClose={vi.fn()} />)
    expect(screen.getByText('ResNet')).toBeInTheDocument()
  })

  it('clicking a neighbor selects that node', async () => {
    const user = userEvent.setup()
    const n1 = makeNode()
    const n2 = makeNode({ id: 'n2', label: 'ResNet' })
    const e1 = makeEdge({ src: 'n1', dst: 'n2' })
    useStore.setState({ currentGraph: makeGraph([n1, n2], [e1]) })
    render(<NodeDetailPanel nodeId="n1" onClose={vi.fn()} />)
    await user.click(screen.getByText('ResNet'))
    expect(useStore.getState().selectedNode?.id).toBe('n2')
  })

  it('close button calls onClose', async () => {
    const user = userEvent.setup()
    const node = makeNode()
    useStore.setState({ currentGraph: makeGraph([node]) })
    const onClose = vi.fn()
    render(<NodeDetailPanel nodeId="n1" onClose={onClose} />)
    await user.click(screen.getByLabelText('Close node details'))
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('Focus Here button sets focus on the node', async () => {
    const user = userEvent.setup()
    const node = makeNode()
    useStore.setState({ currentGraph: makeGraph([node]) })
    render(<NodeDetailPanel nodeId="n1" onClose={vi.fn()} />)
    await user.click(screen.getByText('Focus Here'))
    expect(useStore.getState().focusedNodeId).toBe('n1')
  })

  it('Delete button shows confirmation dialog', async () => {
    const user = userEvent.setup()
    const node = makeNode()
    useStore.setState({ currentGraph: makeGraph([node]) })
    render(<NodeDetailPanel nodeId="n1" onClose={vi.fn()} />)
    await user.click(screen.getByText('Delete'))
    expect(screen.getByText(/Delete this node/)).toBeInTheDocument()
    expect(screen.getByText('Confirm Delete')).toBeInTheDocument()
  })

  it('Copy Link copies node ID to clipboard', async () => {
    const user = userEvent.setup()
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText },
      configurable: true,
      writable: true,
    })
    const node = makeNode()
    useStore.setState({ currentGraph: makeGraph([node]) })
    render(<NodeDetailPanel nodeId="n1" onClose={vi.fn()} />)
    await user.click(screen.getByText('Copy Link'))
    expect(writeText).toHaveBeenCalledWith('n1')
  })

  it('collapsible sections toggle open/closed', async () => {
    const user = userEvent.setup()
    const node = makeNode()
    useStore.setState({ currentGraph: makeGraph([node]) })
    render(<NodeDetailPanel nodeId="n1" onClose={vi.fn()} />)
    // Provenance section is open by default — snippet visible
    expect(screen.getByText('paper.md')).toBeInTheDocument()
    // Collapse it
    const provHeader = screen.getByLabelText('Toggle Provenance section')
    await user.click(provHeader)
    expect(provHeader).toHaveAttribute('aria-expanded', 'false')
    // Reopen
    await user.click(provHeader)
    expect(provHeader).toHaveAttribute('aria-expanded', 'true')
  })

  it('Open Document loads the source document', async () => {
    const user = userEvent.setup()
    const node = makeNode()
    const doc = makeDoc()
    useStore.setState({ currentGraph: makeGraph([node]) })
    const getDocSpy = vi.spyOn(api, 'getDocument').mockResolvedValue(doc)
    render(<NodeDetailPanel nodeId="n1" onClose={vi.fn()} />)
    await user.click(screen.getByText('Open Document'))
    expect(getDocSpy).toHaveBeenCalledWith('p1', 'd1')
    expect(useStore.getState().currentDocument?.id).toBe('d1')
    expect(useStore.getState().view).toBe('document')
  })

  it('confirming delete submits a remove_node patch and deselects', async () => {
    const user = userEvent.setup()
    const node = makeNode()
    useStore.setState({
      currentGraph: makeGraph([node]),
      selectedNode: node,
    })
    const patchSpy = vi
      .spyOn(api, 'submitPatch')
      .mockResolvedValue({ accepted: true, patch_id: 'p1' })
    const refreshSpy = vi
      .spyOn(api, 'getHeadGraph')
      .mockResolvedValue(makeGraph([]))
    render(<NodeDetailPanel nodeId="n1" onClose={vi.fn()} />)
    await user.click(screen.getByText('Delete'))
    await user.click(screen.getByText('Confirm Delete'))
    expect(patchSpy).toHaveBeenCalledWith('p1', expect.objectContaining({ op: 'remove_node', node_id: 'n1' }))
    expect(refreshSpy).toHaveBeenCalled()
    expect(useStore.getState().selectedNode).toBeNull()
  })
})

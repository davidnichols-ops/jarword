/** Component tests for NodeInspector — verifies epistemic state, confidence, provenance.
 *
 * Core truth: provenance is mandatory. Tests verify that missing
 * provenance shows a warning, and that epistemic state is visible.
 */

import { describe, it, expect, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useStore } from '../store'
import { NodeInspector } from './NodeInspector'
import type { Node, CogGraph } from '../types'

function makeNode(overrides: Partial<Node> = {}): Node {
  return {
    id: 'n1',
    label: 'YOLO11',
    kind: 'tool',
    content: 'YOLO11 is a tool for object detection.',
    provenance: [{ document_id: 'd1', chunk_id: 'c1', char_start: 0, char_end: 6, snippet: 'YOLO11' }],
    confidence: 0.85,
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
    meta: { model: 'test', prompt_id: 'p', extracted_at: '2026-01-01', provider: 'test', method: 'regex' },
    created_at: '2026-01-01',
    node_count: nodes.length,
    edge_count: 0,
  }
}

describe('NodeInspector', () => {
  beforeEach(() => {
    useStore.setState({
      selectedNode: null,
      currentGraph: null,
    })
  })

  it('renders nothing when no node selected', () => {
    const { container } = render(<NodeInspector />)
    expect(container.firstChild).toBeNull()
  })

  it('shows node label and kind', () => {
    const node = makeNode()
    useStore.setState({ selectedNode: node, currentGraph: makeGraph([node]) })
    render(<NodeInspector />)
    expect(screen.getByText('YOLO11')).toBeInTheDocument()
    expect(screen.getByText('tool')).toBeInTheDocument()
  })

  it('shows confidence percentage', () => {
    const node = makeNode({ confidence: 0.85 })
    useStore.setState({ selectedNode: node, currentGraph: makeGraph([node]) })
    render(<NodeInspector />)
    expect(screen.getByText('85%')).toBeInTheDocument()
  })

  it('shows provenance snippets', () => {
    const node = makeNode()
    useStore.setState({ selectedNode: node, currentGraph: makeGraph([node]) })
    render(<NodeInspector />)
    expect(screen.getByText('"YOLO11"')).toBeInTheDocument()
    expect(screen.getByText('0–6')).toBeInTheDocument()
  })

  it('shows warning when provenance is missing', () => {
    const node = makeNode({ provenance: [] })
    useStore.setState({ selectedNode: node, currentGraph: makeGraph([node]) })
    render(<NodeInspector />)
    expect(screen.getByText(/No provenance/)).toBeInTheDocument()
  })

  it('shows epistemic state badge', () => {
    const node = makeNode()
    useStore.setState({ selectedNode: { ...node, epistemic_state: 'inferred' } as any, currentGraph: makeGraph([node]) })
    render(<NodeInspector />)
    expect(screen.getByText('inferred')).toBeInTheDocument()
  })

  it('closes on close button click', async () => {
    const user = userEvent.setup()
    const node = makeNode()
    useStore.setState({ selectedNode: node, currentGraph: makeGraph([node]) })
    render(<NodeInspector />)
    const closeBtn = screen.getByLabelText('Close inspector')
    await user.click(closeBtn)
    expect(useStore.getState().selectedNode).toBeNull()
  })

  it('shows Focus button', () => {
    const node = makeNode()
    useStore.setState({ selectedNode: node, currentGraph: makeGraph([node]) })
    render(<NodeInspector />)
    expect(screen.getByText('Focus')).toBeInTheDocument()
  })

  it('sets focus on Focus button click', async () => {
    const user = userEvent.setup()
    const node = makeNode()
    useStore.setState({ selectedNode: node, currentGraph: makeGraph([node]) })
    render(<NodeInspector />)
    await user.click(screen.getByText('Focus'))
    expect(useStore.getState().focusedNodeId).toBe('n1')
  })

  it('unfocuses on second click', async () => {
    const user = userEvent.setup()
    const node = makeNode()
    useStore.setState({ selectedNode: node, currentGraph: makeGraph([node]), focusedNodeId: 'n1' })
    render(<NodeInspector />)
    await user.click(screen.getByText('Unfocus'))
    expect(useStore.getState().focusedNodeId).toBeNull()
  })

  it('shows copy button for label', () => {
    const node = makeNode()
    useStore.setState({ selectedNode: node, currentGraph: makeGraph([node]) })
    render(<NodeInspector />)
    expect(screen.getByLabelText('Copy node label')).toBeInTheDocument()
  })

  it('shows copy button for content when content exists', () => {
    const node = makeNode({ content: 'Some content here' })
    useStore.setState({ selectedNode: node, currentGraph: makeGraph([node]) })
    render(<NodeInspector />)
    expect(screen.getByLabelText('Copy node content')).toBeInTheDocument()
  })
})

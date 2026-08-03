/** Component tests for CanvasSurface — free-form spatial canvas view.
 *
 * Verifies that the canvas renders, the toolbar buttons exist, and nodes
 * from the CogGraph store are rendered on the canvas.
 */

import { describe, it, expect, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { useStore } from '../store'
import { CanvasSurface } from './CanvasSurface'
import type { CogGraph, Node, Edge } from '../types'

function makeNode(overrides: Partial<Node> = {}): Node {
  return {
    id: 'n1',
    label: 'Concept A',
    kind: 'concept',
    content: 'a concept',
    provenance: [],
    confidence: 0.8,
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
    kind: 'supports',
    provenance: [],
    confidence: 0.7,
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
    meta: { model: 'test', prompt_id: 'p', extracted_at: '2026-01-01', provider: 'test', method: 'regex' },
    created_at: '2026-01-01',
    node_count: nodes.length,
    edge_count: edges.length,
  }
}

describe('CanvasSurface', () => {
  beforeEach(() => {
    useStore.setState({
      currentGraph: null,
      selectedNode: null,
      highlightedSpans: [],
    })
  })

  it('renders the canvas pane with header', () => {
    render(<CanvasSurface />)
    expect(screen.getByText('Canvas')).toBeInTheDocument()
  })

  it('shows empty state when no graph loaded', () => {
    render(<CanvasSurface />)
    expect(screen.getByText('Canvas is empty')).toBeInTheDocument()
    expect(screen.getByText('Add nodes from the graph or double-click to create one.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Go to Graph' })).toBeInTheDocument()
  })

  it('renders toolbar buttons', () => {
    render(<CanvasSurface />)
    expect(screen.getByLabelText('Add node to canvas')).toBeInTheDocument()
    expect(screen.getByLabelText('Auto-layout nodes')).toBeInTheDocument()
    expect(screen.getByLabelText('Zoom to fit canvas')).toBeInTheDocument()
    expect(screen.getByLabelText('Export canvas as PNG')).toBeInTheDocument()
    // Canvas starts unlocked, so the lock toggle offers to lock.
    expect(screen.getByLabelText('Lock canvas')).toBeInTheDocument()
  })

  it('renders new-node label and kind inputs in the toolbar', () => {
    render(<CanvasSurface />)
    expect(screen.getByLabelText('New node label')).toBeInTheDocument()
    expect(screen.getByLabelText('New node kind')).toBeInTheDocument()
  })

  it('renders nodes from the CogGraph store', async () => {
    const graph = makeGraph([
      makeNode({ id: 'n1', label: 'Alpha', kind: 'concept' }),
      makeNode({ id: 'n2', label: 'Beta', kind: 'claim' }),
      makeNode({ id: 'n3', label: 'Gamma', kind: 'evidence' }),
    ])
    useStore.setState({ currentGraph: graph })
    render(<CanvasSurface />)
    // Node labels render inside the custom node components.
    expect(screen.getByText('Alpha')).toBeInTheDocument()
    expect(screen.getByText('Beta')).toBeInTheDocument()
    expect(screen.getByText('Gamma')).toBeInTheDocument()
  })

  it('shows node and edge count badges from the seeded graph', async () => {
    const graph = makeGraph(
      [makeNode({ id: 'n1' }), makeNode({ id: 'n2' })],
      [makeEdge()],
    )
    useStore.setState({ currentGraph: graph })
    render(<CanvasSurface />)
    await waitFor(() => {
      expect(screen.getByText('2 nodes')).toBeInTheDocument()
      expect(screen.getByText('1 edges')).toBeInTheDocument()
    })
  })

  it('toggles lock state when the lock button is clicked', async () => {
    render(<CanvasSurface />)
    // Starts unlocked → button offers to lock.
    const lockBtn = screen.getByLabelText('Lock canvas')
    fireEvent.click(lockBtn)
    expect(screen.getByLabelText('Unlock canvas')).toBeInTheDocument()
    expect(screen.getByText('locked')).toBeInTheDocument()
  })

  it('adds an ephemeral node via the toolbar Add button', async () => {
    render(<CanvasSurface />)
    const labelInput = screen.getByLabelText('New node label')
    fireEvent.change(labelInput, { target: { value: 'Fresh Node' } })
    fireEvent.click(screen.getByLabelText('Add node to canvas'))
    await waitFor(() => {
      expect(screen.getByText('Fresh Node')).toBeInTheDocument()
    })
  })

  it('renders the canvas region with an accessible label', () => {
    render(<CanvasSurface />)
    expect(
      screen.getByRole('region', { name: /canvas surface/i }),
    ).toBeInTheDocument()
  })

  it('renders the canvas toolbar with a toolbar role', () => {
    render(<CanvasSurface />)
    expect(screen.getByRole('toolbar', { name: /canvas toolbar/i })).toBeInTheDocument()
  })
})

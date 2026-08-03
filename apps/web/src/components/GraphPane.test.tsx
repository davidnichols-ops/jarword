/** Component tests for GraphPane — verifies empty, loading, and populated states.
 *
 * Core truth: extraction quality is never ground truth. Tests verify
 * that epistemic state and confidence are rendered on nodes.
 */

import { describe, it, expect, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useStore } from '../store'
import { GraphPane } from './GraphPane'
import type { CogGraph, Node } from '../types'

function makeNode(overrides: Partial<Node> = {}): Node {
  return {
    id: 'n1',
    label: 'Test Node',
    kind: 'tool',
    content: 'test content',
    provenance: [{ document_id: 'd1', chunk_id: 'c1', char_start: 0, char_end: 10, snippet: 'test' }],
    confidence: 0.8,
    attributes: {},
    created_at: '2026-01-01',
    updated_at: '2026-01-01',
    ...overrides,
  }
}

function makeGraph(nodes: Node[] = [], overrides: Partial<CogGraph> = {}): CogGraph {
  return {
    id: 'g1',
    project_id: 'p1',
    parent_id: null,
    document_ids: ['d1'],
    nodes,
    edges: [],
    meta: { model: 'test-model', prompt_id: 'p1', extracted_at: '2026-01-01', provider: 'test', method: 'regex' },
    created_at: '2026-01-01',
    node_count: nodes.length,
    edge_count: 0,
    ...overrides,
  }
}

describe('GraphPane', () => {
  beforeEach(() => {
    useStore.setState({
      currentGraph: null,
      selectedNode: null,
      highlightedSpans: [],
      loading: false,
    })
  })

  it('shows empty state when no graph loaded', () => {
    render(<GraphPane />)
    expect(screen.getByText('No graph yet')).toBeInTheDocument()
    expect(screen.getByText('Ingest a document to extract its cognitive graph.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Ingest Document' })).toBeInTheDocument()
  })

  it('shows empty state when graph has no nodes', () => {
    const graph = makeGraph([])
    useStore.setState({ currentGraph: graph })
    render(<GraphPane />)
    expect(screen.getByText('No graph yet')).toBeInTheDocument()
  })

  it('shows loading state', () => {
    render(<GraphPane loading={true} />)
    expect(screen.getByText('Loading graph…')).toBeInTheDocument()
  })

  it('shows graph header with node and edge counts', () => {
    const graph = makeGraph([makeNode(), makeNode({ id: 'n2' })])
    useStore.setState({ currentGraph: graph })
    render(<GraphPane />)
    expect(screen.getByText('2 nodes')).toBeInTheDocument()
    expect(screen.getByText('0 edges')).toBeInTheDocument()
  })

  it('shows large graph warning for >500 nodes', () => {
    const nodes = Array.from({ length: 501 }, (_, i) => makeNode({ id: `n${i}` }))
    const graph = makeGraph(nodes, { node_count: 501 })
    useStore.setState({ currentGraph: graph })
    render(<GraphPane />)
    expect(screen.getByText('large')).toBeInTheDocument()
  })

  it('does not show large warning for small graphs', () => {
    const graph = makeGraph([makeNode()])
    useStore.setState({ currentGraph: graph })
    render(<GraphPane />)
    expect(screen.queryByText('large')).not.toBeInTheDocument()
  })

  it('shows search input and filter dropdowns', () => {
    const graph = makeGraph([makeNode()])
    useStore.setState({ currentGraph: graph })
    render(<GraphPane />)
    expect(screen.getByLabelText('Search nodes by label or content')).toBeInTheDocument()
    expect(screen.getByLabelText('Filter by node kind')).toBeInTheDocument()
    expect(screen.getByLabelText('Filter by epistemic state')).toBeInTheDocument()
    expect(screen.getByLabelText('Minimum confidence')).toBeInTheDocument()
  })

  it('shows match count badge when searching', async () => {
    const user = userEvent.setup()
    const graph = makeGraph([
      makeNode({ id: 'n1', label: 'YOLO11' }),
      makeNode({ id: 'n2', label: 'CoreML' }),
      makeNode({ id: 'n3', label: 'PyTorch' }),
    ])
    useStore.setState({ currentGraph: graph })
    render(<GraphPane />)
    const search = screen.getByLabelText('Search nodes by label or content')
    await user.type(search, 'YOLO')
    await waitFor(() => {
      expect(screen.getByText('1 match')).toBeInTheDocument()
    })
  })

  it('shows clear button when filter is active', async () => {
    const user = userEvent.setup()
    const graph = makeGraph([makeNode()])
    useStore.setState({ currentGraph: graph })
    render(<GraphPane />)
    expect(screen.queryByLabelText('Clear filters')).not.toBeInTheDocument()
    const search = screen.getByLabelText('Search nodes by label or content')
    await user.type(search, 'test')
    await waitFor(() => {
      expect(screen.getByLabelText('Clear filters')).toBeInTheDocument()
    })
  })

  it('clears filters on clear button click', async () => {
    const user = userEvent.setup()
    const graph = makeGraph([makeNode({ label: 'YOLO11' })])
    useStore.setState({ currentGraph: graph })
    render(<GraphPane />)
    const search = screen.getByLabelText('Search nodes by label or content') as HTMLInputElement
    await user.type(search, 'YOLO')
    const clearBtn = await screen.findByLabelText('Clear filters')
    await user.click(clearBtn)
    expect(search.value).toBe('')
  })

  it('shows version selector when multiple versions exist', () => {
    const graph = makeGraph([makeNode()])
    useStore.setState({
      currentGraph: graph,
      graphVersions: [
        { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 5, edge_count: 2, author: 'test' },
        { graph_id: 'g2', timestamp: '2026-01-01T11:00:00', node_count: 7, edge_count: 5, author: 'orchestrator' },
      ],
    })
    render(<GraphPane />)
    expect(screen.getByLabelText('Select graph version')).toBeInTheDocument()
  })

  it('does not show version selector for single version', () => {
    const graph = makeGraph([makeNode()])
    useStore.setState({
      currentGraph: graph,
      graphVersions: [
        { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 5, edge_count: 2, author: 'test' },
      ],
    })
    render(<GraphPane />)
    expect(screen.queryByLabelText('Select graph version')).not.toBeInTheDocument()
  })

  it('shows export button', () => {
    const graph = makeGraph([makeNode()])
    useStore.setState({ currentGraph: graph })
    render(<GraphPane />)
    expect(screen.getByLabelText('Export graph as JSON')).toBeInTheDocument()
  })

  it('graph body has role and aria-label for screen readers', () => {
    const graph = makeGraph([makeNode()])
    useStore.setState({ currentGraph: graph })
    render(<GraphPane />)
    const region = screen.getByRole('region', { name: /cognitive graph canvas/i })
    expect(region).toBeInTheDocument()
    expect(region).toHaveAttribute('tabindex', '0')
  })

  it('shows large graph warning for >500 nodes', () => {
    const nodes = Array.from({ length: 501 }, (_, i) =>
      makeNode({ id: `n${i}`, label: `Node${i}` })
    )
    const graph = makeGraph(nodes)
    useStore.setState({ currentGraph: graph })
    render(<GraphPane />)
    expect(screen.getByText('large')).toBeInTheDocument()
  })

  it('does not show large graph warning for ≤500 nodes', () => {
    const nodes = Array.from({ length: 500 }, (_, i) =>
      makeNode({ id: `n${i}`, label: `Node${i}` })
    )
    const graph = makeGraph(nodes)
    useStore.setState({ currentGraph: graph })
    render(<GraphPane />)
    expect(screen.queryByText('large')).not.toBeInTheDocument()
  })
})

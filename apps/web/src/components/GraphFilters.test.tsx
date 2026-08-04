/** Tests for GraphFilters — filter bar for the cognitive graph view. */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, act } from '@testing-library/react'
import {
  GraphFilters,
  fuzzyMatch,
  applyGraphFilters,
  useGraphFilters,
  type GraphFilterState,
} from './GraphFilters'
import type { Node, Edge, NodeKind, EdgeKind } from '../types'

function makeNode(overrides: Partial<Node> = {}): Node {
  return {
    id: 'n1',
    label: 'YOLO11',
    kind: 'tool' as NodeKind,
    content: 'Object detection model',
    provenance: [],
    confidence: 0.9,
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
    kind: 'depends_on' as EdgeKind,
    provenance: [],
    confidence: 0.8,
    attributes: {},
    created_at: '2026-01-01',
    updated_at: '2026-01-01',
    ...overrides,
  }
}

describe('fuzzyMatch', () => {
  it('returns true for empty query', () => {
    expect(fuzzyMatch('', 'anything')).toBe(true)
  })

  it('returns true for exact substring match', () => {
    expect(fuzzyMatch('yolo', 'YOLO11')).toBe(true)
  })

  it('returns true for subsequence match', () => {
    expect(fuzzyMatch('yl1', 'YOLO11')).toBe(true)
  })

  it('returns false when no match', () => {
    expect(fuzzyMatch('xyz', 'YOLO11')).toBe(false)
  })

  it('is case-insensitive', () => {
    expect(fuzzyMatch('Yolo', 'yOlO11')).toBe(true)
  })
})

describe('applyGraphFilters', () => {
  const nodes = [
    makeNode({ id: 'n1', label: 'YOLO11', kind: 'tool', confidence: 0.9 }),
    makeNode({ id: 'n2', label: 'CoreML', kind: 'method', confidence: 0.5 }),
    makeNode({ id: 'n3', label: 'ResNet', kind: 'method', confidence: 0.3 }),
  ]
  const edges = [
    makeEdge({ id: 'e1', src: 'n1', dst: 'n2', kind: 'depends_on' }),
    makeEdge({ id: 'e2', src: 'n2', dst: 'n3', kind: 'supports' }),
  ]

  it('matches all nodes when no filters active', () => {
    const result = applyGraphFilters(nodes, edges, {
      search: '',
      kinds: [],
      minConfidence: 0,
      edgeKinds: [],
    })
    expect(result.matchedNodeIds.size).toBe(3)
    expect(result.hasActive).toBe(false)
  })

  it('filters by search query', () => {
    const result = applyGraphFilters(nodes, edges, {
      ...{ search: 'yolo', kinds: [], minConfidence: 0, edgeKinds: [] },
    })
    expect(result.matchedNodeIds.has('n1')).toBe(true)
    expect(result.matchedNodeIds.has('n2')).toBe(false)
  })

  it('filters by node kind', () => {
    const result = applyGraphFilters(nodes, edges, {
      search: '',
      kinds: ['method'],
      minConfidence: 0,
      edgeKinds: [],
    })
    expect(result.matchedNodeIds.has('n2')).toBe(true)
    expect(result.matchedNodeIds.has('n3')).toBe(true)
    expect(result.matchedNodeIds.has('n1')).toBe(false)
  })

  it('filters by confidence threshold', () => {
    const result = applyGraphFilters(nodes, edges, {
      search: '',
      kinds: [],
      minConfidence: 0.6,
      edgeKinds: [],
    })
    expect(result.matchedNodeIds.has('n1')).toBe(true)
    expect(result.matchedNodeIds.has('n2')).toBe(false)
    expect(result.matchedNodeIds.has('n3')).toBe(false)
  })

  it('filters edges by kind', () => {
    const result = applyGraphFilters(nodes, edges, {
      search: '',
      kinds: [],
      minConfidence: 0,
      edgeKinds: ['supports'],
    })
    expect(result.matchedEdgeIds.has('e2')).toBe(true)
    expect(result.matchedEdgeIds.has('e1')).toBe(false)
  })

  it('edges only match if both endpoints survive node filters', () => {
    const result = applyGraphFilters(nodes, edges, {
      search: 'yolo',
      kinds: [],
      minConfidence: 0,
      edgeKinds: [],
    })
    // Only n1 survives, so no edges match (both need both endpoints)
    expect(result.matchedEdgeIds.size).toBe(0)
  })
})

describe('useGraphFilters hook', () => {
  function TestHook({ projectId }: { projectId?: string }) {
    const f = useGraphFilters(projectId)
    return (
      <div>
        <span data-testid="search">{f.filters.search}</span>
        <span data-testid="active-count">{f.activeCount}</span>
        <button onClick={() => f.setFilters({ search: 'test' })}>set-search</button>
        <button onClick={f.reset}>reset</button>
      </div>
    )
  }

  beforeEach(() => {
    localStorage.clear()
  })

  it('starts with default filters', () => {
    render(<TestHook />)
    expect(screen.getByTestId('search').textContent).toBe('')
    expect(screen.getByTestId('active-count').textContent).toBe('0')
  })

  it('persists filters to localStorage per project', () => {
    render(<TestHook projectId="proj1" />)
    fireEvent.click(screen.getByText('set-search'))
    expect(localStorage.getItem('jarword-graph-filters-proj1')).toContain('test')
  })

  it('loads persisted filters on mount', () => {
    localStorage.setItem(
      'jarword-graph-filters-proj1',
      JSON.stringify({ search: 'loaded', kinds: [], minConfidence: 0, edgeKinds: [] }),
    )
    render(<TestHook projectId="proj1" />)
    expect(screen.getByTestId('search').textContent).toBe('loaded')
  })

  it('reset clears filters back to defaults', () => {
    render(<TestHook projectId="proj1" />)
    fireEvent.click(screen.getByText('set-search'))
    expect(screen.getByTestId('search').textContent).toBe('test')
    fireEvent.click(screen.getByText('reset'))
    expect(screen.getByTestId('search').textContent).toBe('')
  })
})

describe('GraphFilters component', () => {
  const nodes = [
    makeNode({ id: 'n1', label: 'YOLO11', kind: 'tool', confidence: 0.9 }),
    makeNode({ id: 'n2', label: 'CoreML', kind: 'method', confidence: 0.5 }),
  ]
  const edges = [
    makeEdge({ id: 'e1', src: 'n1', dst: 'n2', kind: 'depends_on' }),
  ]

  beforeEach(() => {
    localStorage.clear()
  })

  it('renders a search input', () => {
    render(
      <GraphFilters
        nodes={nodes}
        edges={edges}
        onFilteredChange={() => {}}
      />,
    )
    expect(screen.getByPlaceholderText(/search/i)).toBeInTheDocument()
  })

  it('renders a reset button', () => {
    render(
      <GraphFilters
        nodes={nodes}
        edges={edges}
        onFilteredChange={() => {}}
      />,
    )
    expect(screen.getByText(/reset/i)).toBeInTheDocument()
  })

  it('renders kind checkboxes for available kinds', () => {
    render(
      <GraphFilters
        nodes={nodes}
        edges={edges}
        onFilteredChange={() => {}}
        availableKinds={['tool', 'method']}
      />,
    )
    expect(screen.getByText('tool')).toBeInTheDocument()
    expect(screen.getByText('method')).toBeInTheDocument()
  })

  it('renders a confidence slider', () => {
    render(
      <GraphFilters
        nodes={nodes}
        edges={edges}
        onFilteredChange={() => {}}
      />,
    )
    expect(screen.getByRole('slider')).toBeInTheDocument()
  })

  it('renders edge kind checkboxes', () => {
    render(
      <GraphFilters
        nodes={nodes}
        edges={edges}
        onFilteredChange={() => {}}
        availableEdgeKinds={['depends_on', 'supports']}
      />,
    )
    // Edge kinds are rendered with underscores replaced by spaces
    expect(screen.getByText('depends on')).toBeInTheDocument()
    expect(screen.getByText('supports')).toBeInTheDocument()
  })

  it('calls onFilteredChange when search changes', () => {
    vi.useFakeTimers()
    const onChange = vi.fn()
    render(
      <GraphFilters
        nodes={nodes}
        edges={edges}
        onFilteredChange={onChange}
      />,
    )
    const input = screen.getByPlaceholderText(/search/i)
    fireEvent.change(input, { target: { value: 'yolo' } })
    act(() => {
      vi.advanceTimersByTime(300)
    })
    expect(onChange).toHaveBeenCalled()
    vi.useRealTimers()
  })

  it('reset button clears all filters', () => {
    const onChange = vi.fn()
    render(
      <GraphFilters
        nodes={nodes}
        edges={edges}
        onFilteredChange={onChange}
      />,
    )
    const input = screen.getByPlaceholderText(/search/i)
    fireEvent.change(input, { target: { value: 'test' } })
    // Reset button is disabled when no filters are active, so we need to
    // first make a filter active by checking a kind checkbox
    const kindCheckbox = screen.getAllByRole('checkbox')[0]
    fireEvent.click(kindCheckbox)
    const resetBtn = screen.getByLabelText('Reset graph filters')
    expect(resetBtn).not.toBeDisabled()
    fireEvent.click(resetBtn)
    expect(input).toHaveValue('')
  })

  it('has a collapsible toggle', () => {
    render(
      <GraphFilters
        nodes={nodes}
        edges={edges}
        onFilteredChange={() => {}}
      />,
    )
    // The toggle button should exist
    const toggle = screen.getByRole('button', { name: /toggle graph filters/i })
    expect(toggle).toBeInTheDocument()
  })
})

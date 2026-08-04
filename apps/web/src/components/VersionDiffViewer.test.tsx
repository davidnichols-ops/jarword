/** Tests for VersionDiffViewer — modal for comparing two graph versions. */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { useStore } from '../store'
import { VersionDiffViewer } from './VersionDiffViewer'
import type { Edge, Node } from '../types'
import type { VersionDiffResult } from '../api/client'

// Mock the API client — diffGraphVersions is spied per-test.
const diffGraphVersionsMock = vi.fn()
vi.mock('../api/client', () => ({
  api: {
    diffGraphVersions: (...args: unknown[]) => diffGraphVersionsMock(...args),
  },
}))

function makeNode(overrides: Partial<Node> = {}): Node {
  return {
    id: 'n1',
    label: 'Concept A',
    kind: 'concept',
    content: '',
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
    kind: 'relates_to',
    provenance: [],
    confidence: 0.7,
    attributes: {},
    created_at: '2026-01-01',
    updated_at: '2026-01-01',
    ...overrides,
  }
}

function makeDiff(overrides: Partial<VersionDiffResult> = {}): VersionDiffResult {
  return {
    added_nodes: [],
    removed_nodes: [],
    changed_nodes: [],
    added_edges: [],
    removed_edges: [],
    changed_edges: [],
    summary: {
      node_additions: 0,
      node_removals: 0,
      node_changes: 0,
      edge_additions: 0,
      edge_removals: 0,
      edge_changes: 0,
    },
    ...overrides,
  }
}

const VERSIONS = [
  { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 1, edge_count: 0, author: 'test' },
  { graph_id: 'g2', timestamp: '2026-01-01T11:00:00', node_count: 2, edge_count: 1, author: 'test' },
  { graph_id: 'g3', timestamp: '2026-01-01T12:00:00', node_count: 3, edge_count: 2, author: 'test' },
]

describe('VersionDiffViewer', () => {
  beforeEach(() => {
    useStore.setState({
      currentProject: { id: 'p1', name: 'Test', path: '/tmp', created_at: '2026-01-01' },
      graphVersions: VERSIONS,
    })
    diffGraphVersionsMock.mockReset()
  })

  it('renders nothing when closed', () => {
    render(<VersionDiffViewer open={false} onClose={vi.fn()} />)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('renders a dialog with aria-label "Version diff" when open', () => {
    diffGraphVersionsMock.mockResolvedValue(makeDiff())
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    expect(screen.getByRole('dialog', { name: 'Version diff' })).toBeInTheDocument()
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-modal', 'true')
  })

  it('shows a close button', () => {
    diffGraphVersionsMock.mockResolvedValue(makeDiff())
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    expect(screen.getByLabelText('Close version diff')).toBeInTheDocument()
  })

  it('calls onClose when the close button is clicked', () => {
    diffGraphVersionsMock.mockResolvedValue(makeDiff())
    const onClose = vi.fn()
    render(<VersionDiffViewer open={true} onClose={onClose} />)
    fireEvent.click(screen.getByLabelText('Close version diff'))
    expect(onClose).toHaveBeenCalled()
  })

  it('calls onClose when the backdrop is clicked', () => {
    diffGraphVersionsMock.mockResolvedValue(makeDiff())
    const onClose = vi.fn()
    render(<VersionDiffViewer open={true} onClose={onClose} />)
    const overlay = screen.getByRole('dialog', { name: 'Version diff' })
    fireEvent.click(overlay)
    expect(onClose).toHaveBeenCalled()
  })

  it('calls onClose when Escape is pressed', () => {
    diffGraphVersionsMock.mockResolvedValue(makeDiff())
    const onClose = vi.fn()
    render(<VersionDiffViewer open={true} onClose={onClose} />)
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(onClose).toHaveBeenCalled()
  })

  it('does not close when clicking inside the modal body', () => {
    diffGraphVersionsMock.mockResolvedValue(makeDiff())
    const onClose = vi.fn()
    render(<VersionDiffViewer open={true} onClose={onClose} />)
    // Click on the title (inside the modal) — should not close.
    fireEvent.click(screen.getByText('Compare graph versions'))
    expect(onClose).not.toHaveBeenCalled()
  })

  it('renders two version selector dropdowns populated from graphVersions', () => {
    diffGraphVersionsMock.mockResolvedValue(makeDiff())
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    const older = screen.getByLabelText('Older version') as HTMLSelectElement
    const newer = screen.getByLabelText('Newer version') as HTMLSelectElement
    expect(older.options.length).toBe(3)
    expect(newer.options.length).toBe(3)
    // Default: oldest as "from", newest as "to".
    expect(older.value).toBe('g1')
    expect(newer.value).toBe('g3')
  })

  it('fetches the diff when two different versions are selected', async () => {
    diffGraphVersionsMock.mockResolvedValue(makeDiff())
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    await waitFor(() => {
      expect(diffGraphVersionsMock).toHaveBeenCalledWith('p1', 'g1', 'g3')
    })
  })

  it('shows a loading state while fetching', async () => {
    // Never resolves — keeps loading state visible.
    diffGraphVersionsMock.mockReturnValue(new Promise(() => {}))
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    await waitFor(() => {
      expect(screen.getByLabelText('Loading diff')).toBeInTheDocument()
    })
  })

  it('shows an error state when the API call fails', async () => {
    diffGraphVersionsMock.mockRejectedValue(new Error('Network error'))
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Network error')
    })
  })

  it('shows the diff summary bar with counts', async () => {
    diffGraphVersionsMock.mockResolvedValue(
      makeDiff({
        summary: {
          node_additions: 2,
          node_removals: 1,
          node_changes: 3,
          edge_additions: 4,
          edge_removals: 1,
          edge_changes: 0,
        },
      }),
    )
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    await waitFor(() => {
      expect(screen.getByText('+2 nodes')).toBeInTheDocument()
      expect(screen.getByText('−1 nodes')).toBeInTheDocument()
      expect(screen.getByText('~3 nodes')).toBeInTheDocument()
      expect(screen.getByText('+4 edges')).toBeInTheDocument()
      expect(screen.getByText('−1 edges')).toBeInTheDocument()
    })
  })

  it('highlights added nodes in the unified view', async () => {
    diffGraphVersionsMock.mockResolvedValue(
      makeDiff({
        added_nodes: [makeNode({ id: 'n_new', label: 'NewConcept' })],
        summary: { node_additions: 1, node_removals: 0, node_changes: 0, edge_additions: 0, edge_removals: 0, edge_changes: 0 },
      }),
    )
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    await waitFor(() => {
      expect(screen.getByText('NewConcept')).toBeInTheDocument()
    })
    const row = screen.getByText('NewConcept').closest('.version-diff-row')
    expect(row).toHaveClass('version-diff-row-added')
    expect(row).toHaveAttribute('data-status', 'added')
  })

  it('highlights removed nodes in the unified view', async () => {
    diffGraphVersionsMock.mockResolvedValue(
      makeDiff({
        removed_nodes: [makeNode({ id: 'n_old', label: 'OldConcept' })],
        summary: { node_additions: 0, node_removals: 1, node_changes: 0, edge_additions: 0, edge_removals: 0, edge_changes: 0 },
      }),
    )
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    await waitFor(() => {
      expect(screen.getByText('OldConcept')).toBeInTheDocument()
    })
    const row = screen.getByText('OldConcept').closest('.version-diff-row')
    expect(row).toHaveClass('version-diff-row-removed')
    expect(row).toHaveAttribute('data-status', 'removed')
  })

  it('highlights changed nodes in the unified view', async () => {
    diffGraphVersionsMock.mockResolvedValue(
      makeDiff({
        changed_nodes: [makeNode({ id: 'n_chg', label: 'ChangedConcept' })],
        summary: { node_additions: 0, node_removals: 0, node_changes: 1, edge_additions: 0, edge_removals: 0, edge_changes: 0 },
      }),
    )
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    await waitFor(() => {
      expect(screen.getByText('ChangedConcept')).toBeInTheDocument()
    })
    const row = screen.getByText('ChangedConcept').closest('.version-diff-row')
    expect(row).toHaveClass('version-diff-row-changed')
    expect(row).toHaveAttribute('data-status', 'changed')
  })

  it('shows added/removed/changed edges', async () => {
    diffGraphVersionsMock.mockResolvedValue(
      makeDiff({
        added_edges: [makeEdge({ id: 'e_add', src: 'n1', dst: 'n2', kind: 'supports' })],
        removed_edges: [makeEdge({ id: 'e_rem', src: 'n2', dst: 'n3', kind: 'contradicts' })],
        summary: { node_additions: 0, node_removals: 0, node_changes: 0, edge_additions: 1, edge_removals: 1, edge_changes: 0 },
      }),
    )
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    await waitFor(() => {
      expect(screen.getByText('n1 → n2')).toBeInTheDocument()
      expect(screen.getByText('n2 → n3')).toBeInTheDocument()
    })
  })

  it('shows an empty state when there are no graph versions', () => {
    useStore.setState({ graphVersions: [] })
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    expect(screen.getByText(/No graph versions available/)).toBeInTheDocument()
  })

  it('shows an empty state when the same version is selected for both', () => {
    diffGraphVersionsMock.mockResolvedValue(makeDiff())
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    const newer = screen.getByLabelText('Newer version') as HTMLSelectElement
    fireEvent.change(newer, { target: { value: 'g1' } })
    expect(screen.getByText(/Select two different versions/)).toBeInTheDocument()
  })

  it('shows an empty state when the diff has no changes', async () => {
    diffGraphVersionsMock.mockResolvedValue(makeDiff())
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    await waitFor(() => {
      expect(screen.getByText(/No changes between these versions/)).toBeInTheDocument()
    })
  })

  it('switches to side-by-side view when the toggle is clicked', async () => {
    diffGraphVersionsMock.mockResolvedValue(
      makeDiff({
        added_nodes: [makeNode({ id: 'n_new', label: 'SideAdded' })],
        removed_nodes: [makeNode({ id: 'n_old', label: 'SideRemoved' })],
        summary: { node_additions: 1, node_removals: 1, node_changes: 0, edge_additions: 0, edge_removals: 0, edge_changes: 0 },
      }),
    )
    render(<VersionDiffViewer open={true} onClose={vi.fn()} />)
    await waitFor(() => {
      expect(screen.getByText('SideAdded')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByText('Side-by-side'))
    // Side-by-side renders "Removed" and "Added" column titles.
    expect(screen.getByText('Removed')).toBeInTheDocument()
    expect(screen.getByText('Added')).toBeInTheDocument()
  })
})

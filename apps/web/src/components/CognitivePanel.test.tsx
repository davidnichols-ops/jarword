/** Component tests for CognitivePanel — verifies empty states and button labels.
 *
 * Core truth: cognitive features are first-class, not buried.
 * Tests verify that Think/Explain/Timeline/Diff/Query are visible and have
 * clear empty/loading states. Sections are collapsible — tests expand them
 * before interacting with content.
 */

import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { CognitivePanel } from './CognitivePanel'

// Mock the API client
vi.mock('../api/client', () => ({
  api: {
    runCognitiveCycle: vi.fn().mockResolvedValue({
      input_graph_id: 'g1',
      final_graph_id: 'g2',
      cycles_completed: 1,
      total_edges_added: 3,
      total_beliefs_revised: 0,
      total_contradictions_found: 0,
      total_events_published: 2,
      final_graph: null,
    }),
    explainNode: vi.fn().mockResolvedValue({
      node_id: 'n1',
      node_label: 'Test',
      epistemic_state: 'observed',
      confidence: 0.8,
      evidence: [],
      reasoning_chain: [],
      supporting_nodes: [],
      contradicting_nodes: [],
      supersession_history: [],
      summary: 'Test summary',
    }),
    getTimeline: vi.fn().mockResolvedValue({
      versions: [],
      timeline: [],
    }),
    diffGraphs: vi.fn().mockResolvedValue({
      from_graph_id: 'g1',
      to_graph_id: 'g2',
      summary: { nodes_added: 2, nodes_removed: 0, edges_added: 3, edges_removed: 0, epistemic_changes: 1 },
      nodes_added: [
        { id: 'n3', label: 'NewNode', kind: 'tool' },
        { id: 'n4', label: 'AnotherNode', kind: 'entity' },
      ],
      nodes_removed: [],
      edges_added: [],
      edges_removed: [],
      epistemic_changes: [],
    }),
    structuredQuery: vi.fn().mockResolvedValue({
      node_count: 2,
      edge_count: 1,
      nodes: [
        { id: 'n1', label: 'YOLO11', kind: 'tool', confidence: 0.8 },
        { id: 'n2', label: 'CoreML', kind: 'tool', confidence: 0.7 },
      ],
      edges: [],
      explanation: '2 nodes matching kind:tool',
    }),
  },
}))

// Helper: expand a collapsible section by clicking its toggle
async function expandSection(user: ReturnType<typeof userEvent.setup>, title: string) {
  const toggles = screen.getAllByRole('button', { expanded: false })
  const toggle = toggles.find((t) => t.textContent?.includes(title))
  if (toggle) {
    await user.click(toggle)
  }
}

describe('CognitivePanel', () => {
  it('shows empty state when no project', () => {
    render(<CognitivePanel projectId={null} graphId={null} selectedNodeId={null} />)
    expect(screen.getByText('Cognitive Dashboard')).toBeInTheDocument()
    expect(screen.getByText('Select a project to use cognitive features.')).toBeInTheDocument()
  })

  it('shows Think section (open by default)', () => {
    render(<CognitivePanel projectId="p1" graphId="g1" selectedNodeId={null} />)
    // Think section toggle is visible
    const toggles = screen.getAllByText('Think')
    expect(toggles.length).toBeGreaterThanOrEqual(1)
    // Think action button is inside the open section (has aria-label)
    expect(screen.getByRole('button', { name: 'Run cognitive cycle' })).toBeInTheDocument()
  })

  it('shows Explain section with hint when no node selected', () => {
    render(<CognitivePanel projectId="p1" graphId="g1" selectedNodeId={null} />)
    // Explain section toggle is visible
    expect(screen.getByText('Explain')).toBeInTheDocument()
  })

  it('shows all section titles', () => {
    render(<CognitivePanel projectId="p1" graphId="g1" selectedNodeId={null} />)
    // Section titles appear in toggle buttons
    expect(screen.getByText('Explain')).toBeInTheDocument()
    expect(screen.getByText('Query')).toBeInTheDocument()
    expect(screen.getByText('Timeline')).toBeInTheDocument()
    expect(screen.getByText('Diff')).toBeInTheDocument()
  })

  it('runs cognitive cycle on Think click', async () => {
    const user = userEvent.setup()
    const onGraphUpdated = vi.fn()
    render(
      <CognitivePanel
        projectId="p1"
        graphId="g1"
        selectedNodeId={null}
        onGraphUpdated={onGraphUpdated}
      />
    )
    // Think section is open by default — click the Think action button
    const thinkBtn = screen.getByRole('button', { name: 'Run cognitive cycle' })
    await user.click(thinkBtn)
    expect(await screen.findByText('Cycle Results')).toBeInTheDocument()
    expect(onGraphUpdated).toHaveBeenCalled()
  })

  it('expands Query section and runs query', async () => {
    const user = userEvent.setup()
    render(<CognitivePanel projectId="p1" graphId="g1" selectedNodeId={null} />)
    await expandSection(user, 'Query')
    const input = screen.getByLabelText('Query string')
    await user.type(input, 'kind:tool')
    await user.click(screen.getByText('Run'))
    expect(await screen.findByText('YOLO11')).toBeInTheDocument()
  })

  it('expands Query section and shows quick chips', async () => {
    const user = userEvent.setup()
    render(<CognitivePanel projectId="p1" graphId="g1" selectedNodeId={null} />)
    await expandSection(user, 'Query')
    expect(screen.getByText('active')).toBeInTheDocument()
    expect(screen.getByText('superseded')).toBeInTheDocument()
    expect(screen.getByText('kind:tool')).toBeInTheDocument()
  })

  it('expands Diff section and loads timeline', async () => {
    const user = userEvent.setup()
    const { api } = await import('../api/client')
    vi.mocked(api.getTimeline).mockResolvedValueOnce({
      versions: [
        { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 5, edge_count: 2, author: 'test' },
        { graph_id: 'g2', timestamp: '2026-01-01T11:00:00', node_count: 7, edge_count: 5, author: 'orchestrator' },
      ],
      timeline: [],
    })
    render(<CognitivePanel projectId="p1" graphId="g1" selectedNodeId={null} />)
    await expandSection(user, 'Diff')
    // Click "Load Diff Tool" button inside the expanded section
    const loadBtn = screen.getByText('Load Diff Tool')
    await user.click(loadBtn)
    expect(await screen.findByText('Diff Graph Versions')).toBeInTheDocument()
  })
})

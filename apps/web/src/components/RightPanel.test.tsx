/** Component tests for RightPanel — tabbed right sidebar container.
 *
 * Verifies: seventeen tabs render, default tab is chat, tab switching shows the
 * correct panel, localStorage persistence, node-selection auto-switch,
 * node-deselection return, Cmd+Shift+O cycling, and tab badges.
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, act, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { RightPanel } from './RightPanel'
import { useStore } from '../store'
import type { Node, Edge, CogGraph } from '../types'

// Mock the API client (CognitivePanel imports it).
vi.mock('../api/client', () => ({
  api: {
    runCognitiveCycle: vi.fn().mockResolvedValue({
      input_graph_id: 'g1',
      final_graph_id: 'g2',
      cycles_completed: 1,
      total_edges_added: 0,
      total_beliefs_revised: 0,
      total_contradictions_found: 0,
      total_events_published: 0,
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
    getTimeline: vi.fn().mockResolvedValue({ versions: [], timeline: [] }),
    diffGraphs: vi.fn().mockResolvedValue({
      from_graph_id: 'g1',
      to_graph_id: 'g2',
      summary: {},
      nodes_added: [],
      nodes_removed: [],
      edges_added: [],
      edges_removed: [],
      epistemic_changes: [],
    }),
    structuredQuery: vi.fn().mockResolvedValue({
      node_count: 0,
      edge_count: 0,
      nodes: [],
      edges: [],
      explanation: 'none',
    }),
    // Jupyter API mocks
    getJupyterStatus: vi.fn().mockResolvedValue({ available: false, kernels: [] }),
    startJupyterKernel: vi.fn().mockResolvedValue({ kernel_id: 'k1' }),
    listJupyterKernels: vi.fn().mockResolvedValue({ kernels: [] }),
    stopJupyterKernel: vi.fn().mockResolvedValue({ stopped: true }),
    restartJupyterKernel: vi.fn().mockResolvedValue({ restarted: true }),
    executeJupyterCode: vi.fn().mockResolvedValue({
      status: 'ok',
      stdout: '',
      stderr: '',
      result: null,
      execution_count: 0,
      error_name: null,
      error_value: null,
      traceback: [],
    }),
    // Collaboration API mocks
    listCollaborationSessions: vi.fn().mockResolvedValue({ sessions: [] }),
    createCollaborationSession: vi.fn().mockResolvedValue({}),
    addCollaborationParticipant: vi.fn().mockResolvedValue({}),
    removeCollaborationParticipant: vi.fn().mockResolvedValue({}),
    closeCollaborationSession: vi.fn().mockResolvedValue({}),
    // Wave 6 component API mocks
    listTrackChanges: vi.fn().mockResolvedValue({ changes: [] }),
    acceptTrackChange: vi.fn().mockResolvedValue({}),
    rejectTrackChange: vi.fn().mockResolvedValue({}),
    acceptAllTrackChanges: vi.fn().mockResolvedValue({ accepted: 0 }),
    rejectAllTrackChanges: vi.fn().mockResolvedValue({ rejected: 0 }),
    createTrackChange: vi.fn().mockResolvedValue({}),
    listComments: vi.fn().mockResolvedValue({ threads: [] }),
    createComment: vi.fn().mockResolvedValue({}),
    replyToComment: vi.fn().mockResolvedValue({}),
    resolveComment: vi.fn().mockResolvedValue({}),
    unresolveComment: vi.fn().mockResolvedValue({}),
    deleteComment: vi.fn().mockResolvedValue({}),
    deleteCommentThread: vi.fn().mockResolvedValue({}),
    listVersions: vi.fn().mockResolvedValue({ versions: [] }),
    getVersion: vi.fn().mockResolvedValue({}),
    createVersion: vi.fn().mockResolvedValue({}),
    restoreVersion: vi.fn().mockResolvedValue({}),
    deleteVersion: vi.fn().mockResolvedValue({}),
    getTableOfContents: vi.fn().mockResolvedValue({ entries: [] }),
    findInDocument: vi.fn().mockResolvedValue({ matches: [], count: 0 }),
    replaceInDocument: vi.fn().mockResolvedValue({ matches: [], replaced: 0, content: '' }),
  },
}))

function makeNode(overrides: Partial<Node> = {}): Node {
  return {
    id: 'n1',
    label: 'YOLO11',
    kind: 'tool',
    content: 'YOLO11 is a tool for object detection.',
    provenance: [
      { document_id: 'd1', chunk_id: 'c1', char_start: 0, char_end: 6, snippet: 'YOLO11' },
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

describe('RightPanel', () => {
  beforeEach(() => {
    localStorage.clear()
    useStore.setState({
      selectedNode: null,
      currentGraph: null,
      currentProject: null,
      editor: null,
      view: 'document',
      documents: [],
      focusedNodeId: null,
      userLevel: 'advanced',
    })
    vi.restoreAllMocks()
  })

  it('renders all 17 tabs: Outline, Chat, Cognitive, Details, Agents, Jupyter, Collaboration, Changes, Comments, History, TOC, Semantic, Spellcheck, Benchmark, Citations, Inspector, Filters', () => {
    render(<RightPanel />)
    expect(screen.getByRole('tab', { name: /outline/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /chat/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /cognitive/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /details/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /agents/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /jupyter/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /collaboration/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /changes/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /comments/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /history/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /toc/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /semantic/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /spellcheck/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /benchmark/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /citations/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /inspector/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /filters/i })).toBeInTheDocument()
  })

  it('default tab is chat', () => {
    render(<RightPanel />)
    const chatTab = screen.getByRole('tab', { name: /chat/i })
    expect(chatTab).toHaveAttribute('aria-selected', 'true')
    // ChatPanel empty state is visible.
    expect(screen.getByText('Chat with your graph')).toBeInTheDocument()
  })

  it('clicking the outline tab shows DocumentOutline', async () => {
    const user = userEvent.setup()
    render(<RightPanel />)
    await user.click(screen.getByRole('tab', { name: /outline/i }))
    // DocumentOutline with no editor shows the empty state.
    expect(screen.getByText('Add headings to see outline')).toBeInTheDocument()
  })

  it('clicking the chat tab shows ChatPanel', async () => {
    const user = userEvent.setup()
    render(<RightPanel />)
    // Switch away first.
    await user.click(screen.getByRole('tab', { name: /outline/i }))
    expect(screen.queryByText('Chat with your graph')).not.toBeInTheDocument()
    // Switch back to chat.
    await user.click(screen.getByRole('tab', { name: /chat/i }))
    expect(screen.getByText('Chat with your graph')).toBeInTheDocument()
  })

  it('clicking the cognitive tab shows CognitivePanel', async () => {
    const user = userEvent.setup()
    render(<RightPanel />)
    // Switch away first.
    await user.click(screen.getByRole('tab', { name: /outline/i }))
    expect(screen.queryByText('Start a conversation')).not.toBeInTheDocument()
    // Switch to cognitive.
    await user.click(screen.getByRole('tab', { name: /cognitive/i }))
    expect(screen.getByText('Start a conversation')).toBeInTheDocument()
  })

  it('clicking the details tab shows the empty state when no node is selected', async () => {
    const user = userEvent.setup()
    render(<RightPanel />)
    await user.click(screen.getByRole('tab', { name: /details/i }))
    expect(screen.getByText('Click a node to see details')).toBeInTheDocument()
  })

  it('details tab shows NodeDetailPanel when a node is selected', async () => {
    const user = userEvent.setup()
    const node = makeNode()
    useStore.setState({ currentGraph: makeGraph([node]), selectedNode: node })
    render(<RightPanel />)
    // Selecting a node auto-switches to details; click details tab explicitly
    // to be robust against auto-switch timing.
    await user.click(screen.getByRole('tab', { name: /details/i }))
    expect(screen.getByText('YOLO11')).toBeInTheDocument()
  })

  it('clicking the jupyter tab shows JupyterPanel', async () => {
    const user = userEvent.setup()
    render(<RightPanel />)
    await user.click(screen.getByRole('tab', { name: /jupyter/i }))
    // JupyterPanel with no project shows the empty state.
    expect(screen.getByTestId('jupyter-empty')).toBeInTheDocument()
  })

  it('tab state persists to localStorage', async () => {
    const user = userEvent.setup()
    render(<RightPanel />)
    await user.click(screen.getByRole('tab', { name: /outline/i }))
    await waitFor(() => {
      expect(localStorage.getItem('jarword-right-tab')).toBe('outline')
    })
  })

  it('selecting a node auto-switches to the details tab', async () => {
    render(<RightPanel />)
    // Initially on chat.
    expect(screen.getByRole('tab', { name: /chat/i })).toHaveAttribute('aria-selected', 'true')
    const node = makeNode()
    useStore.setState({ currentGraph: makeGraph([node]), selectedNode: node })
    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /details/i })).toHaveAttribute('aria-selected', 'true')
    })
    expect(screen.getByText('YOLO11')).toBeInTheDocument()
  })

  it('deselecting a node returns to the previous tab', async () => {
    render(<RightPanel />)
    // Start on chat (the default).
    expect(screen.getByRole('tab', { name: /chat/i })).toHaveAttribute('aria-selected', 'true')
    const node = makeNode()
    useStore.setState({ currentGraph: makeGraph([node]), selectedNode: node })
    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /details/i })).toHaveAttribute('aria-selected', 'true')
    })
    // Deselect.
    useStore.setState({ selectedNode: null })
    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /chat/i })).toHaveAttribute('aria-selected', 'true')
    })
  })

  it('Cmd+Shift+O cycles through tabs', () => {
    render(<RightPanel />)
    // Start on chat.
    expect(screen.getByRole('tab', { name: /chat/i })).toHaveAttribute('aria-selected', 'true')
    // TAB_ORDER: outline, chat, cognitive, details, agents, jupyter, collab,
    //            changes, comments, history, toc, semantic, spellcheck, benchmark,
    //            citations, inspector, filters
    // First cycle: chat → cognitive.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /cognitive/i })).toHaveAttribute('aria-selected', 'true')
    // Second cycle: cognitive → details.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /details/i })).toHaveAttribute('aria-selected', 'true')
    // Third cycle: details → agents.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /agents/i })).toHaveAttribute('aria-selected', 'true')
    // Fourth cycle: agents → jupyter.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /jupyter/i })).toHaveAttribute('aria-selected', 'true')
    // Fifth cycle: jupyter → collab.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /collaboration/i })).toHaveAttribute('aria-selected', 'true')
    // Sixth cycle: collab → changes.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /changes/i })).toHaveAttribute('aria-selected', 'true')
    // Seventh cycle: changes → comments.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /comments/i })).toHaveAttribute('aria-selected', 'true')
    // Eighth cycle: comments → history.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /history/i })).toHaveAttribute('aria-selected', 'true')
    // Ninth cycle: history → toc.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /toc/i })).toHaveAttribute('aria-selected', 'true')
    // Tenth cycle: toc → semantic.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /semantic/i })).toHaveAttribute('aria-selected', 'true')
    // Eleventh cycle: semantic → spellcheck.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /spellcheck/i })).toHaveAttribute('aria-selected', 'true')
    // Twelfth cycle: spellcheck → benchmark.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /benchmark/i })).toHaveAttribute('aria-selected', 'true')
    // Thirteenth cycle: benchmark → citations.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /citations/i })).toHaveAttribute('aria-selected', 'true')
    // Fourteenth cycle: citations → inspector.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /inspector/i })).toHaveAttribute('aria-selected', 'true')
    // Fifteenth cycle: inspector → filters.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /filters/i })).toHaveAttribute('aria-selected', 'true')
    // Sixteenth cycle: filters → outline.
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /outline/i })).toHaveAttribute('aria-selected', 'true')
    // Seventeenth cycle: outline → chat (wraps around).
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, metaKey: true })
    expect(screen.getByRole('tab', { name: /chat/i })).toHaveAttribute('aria-selected', 'true')
  })

  it('details tab badge shows connection count when a node is selected', () => {
    const n1 = makeNode()
    const n2 = makeNode({ id: 'n2', label: 'ResNet' })
    const e1 = makeEdge({ src: 'n1', dst: 'n2' })
    const e2 = makeEdge({ id: 'e2', src: 'n2', dst: 'n1', kind: 'supports' })
    useStore.setState({ currentGraph: makeGraph([n1, n2], [e1, e2]), selectedNode: n1 })
    render(<RightPanel />)
    // The details tab should show a badge with the total connection count (2).
    const detailsTab = screen.getByRole('tab', { name: /details/i })
    const badge = detailsTab.querySelector('.right-panel-tab-badge')
    expect(badge).toBeTruthy()
    expect(badge?.textContent).toBe('2')
  })

  it('chat tab badge shows unread count when provided', () => {
    render(<RightPanel unreadCount={3} />)
    const chatTab = screen.getByRole('tab', { name: /chat/i })
    const badge = chatTab.querySelector('.right-panel-tab-badge')
    expect(badge).toBeTruthy()
    expect(badge?.textContent).toBe('3')
  })

  it('restores the active tab from localStorage on mount', () => {
    localStorage.setItem('jarword-right-tab', 'outline')
    render(<RightPanel />)
    expect(screen.getByRole('tab', { name: /outline/i })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByText('Add headings to see outline')).toBeInTheDocument()
  })

  it('Ctrl+Shift+O also cycles tabs (non-mac shortcut)', () => {
    render(<RightPanel />)
    expect(screen.getByRole('tab', { name: /chat/i })).toHaveAttribute('aria-selected', 'true')
    fireEvent.keyDown(window, { key: 'o', shiftKey: true, ctrlKey: true })
    expect(screen.getByRole('tab', { name: /cognitive/i })).toHaveAttribute('aria-selected', 'true')
  })
})

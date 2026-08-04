/** Component tests for AgentPanel — verifies agent cards, run flow, patch
 * preview, approve/reject, reasoning display, and history log.
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AgentPanel } from './AgentPanel'

// ─── Mock API client ────────────────────────────────────────────────────

const mockRunAgent = vi.fn()
const mockGetAgentHistory = vi.fn()
const mockListAgents = vi.fn()

vi.mock('../api/client', () => ({
  api: {
    runAgent: (...args: unknown[]) => mockRunAgent(...args),
    getAgentHistory: (...args: unknown[]) => mockGetAgentHistory(...args),
    listAgents: (...args: unknown[]) => mockListAgents(...args),
  },
}))

// ─── Fixtures ───────────────────────────────────────────────────────────

const SAMPLE_RESULT = {
  agent_type: 'critic',
  status: 'completed',
  proposed_patches: [
    {
      intent: 'Add placeholder evidence for an unsupported claim.',
      reason: "Claim 'YOLO11' currently has no supporting evidence.",
      verification: 'Placeholder node carries agent provenance.',
      add_nodes: [
        {
          id: 'n_ev1',
          label: 'Evidence for YOLO11',
          kind: 'evidence',
          content: 'Placeholder evidence.',
          provenance: [
            { document_id: 'agent', chunk_id: 'agent', char_start: 0, char_end: 0, snippet: '[agent]' },
          ],
          confidence: 0,
          attributes: {},
          created_at: '2024-01-01T00:00:00Z',
          updated_at: '2024-01-01T00:00:00Z',
        },
      ],
      add_edges: [
        {
          id: 'e_ev1',
          src: 'n_ev1',
          dst: 'n_yolo',
          kind: 'supports',
          provenance: [
            { document_id: 'agent', chunk_id: 'agent', char_start: 0, char_end: 0, snippet: '[agent]' },
          ],
          confidence: 0,
          attributes: {},
          created_at: '2024-01-01T00:00:00Z',
          updated_at: '2024-01-01T00:00:00Z',
        },
      ],
    },
  ],
  reasoning: 'CriticAgent found 2 issue(s): 0 critical, 2 warning.',
  findings: [
    { severity: 'warning', description: "Claim 'YOLO11' has no supporting evidence.", node_ids: ['n_yolo'] },
  ],
  duration_ms: 12,
}

const EMPTY_RESULT = {
  agent_type: 'teacher',
  status: 'completed',
  proposed_patches: [],
  reasoning: 'TeacherAgent generated 0 learning material finding(s) from 0 node(s).',
  findings: [],
  duration_ms: 5,
}

const SAMPLE_HISTORY = {
  history: [
    {
      agent_type: 'critic',
      status: 'completed',
      proposed_patches: SAMPLE_RESULT.proposed_patches,
      reasoning: SAMPLE_RESULT.reasoning,
      findings: SAMPLE_RESULT.findings,
      duration_ms: 12,
      focus_area: null,
      depth: 1,
      model: null,
      graph_id: 'g1',
      run_at: '2024-01-01T00:00:00Z',
    },
  ],
}

// ─── Tests ──────────────────────────────────────────────────────────────

beforeEach(() => {
  vi.clearAllMocks()
  mockGetAgentHistory.mockResolvedValue({ history: [] })
  mockListAgents.mockResolvedValue({ agents: [] })
})

describe('AgentPanel', () => {
  it('shows empty state when no project is open', () => {
    render(<AgentPanel projectId={null} />)
    expect(screen.getByText('Open a project to run cognitive agents')).toBeInTheDocument()
  })

  it('renders all four agent cards with labels', () => {
    render(<AgentPanel projectId="proj-1" />)
    expect(screen.getByText('Critic')).toBeInTheDocument()
    expect(screen.getByText('Research')).toBeInTheDocument()
    expect(screen.getByText('Architecture')).toBeInTheDocument()
    expect(screen.getByText('Teacher')).toBeInTheDocument()
  })

  it('renders agent descriptions', () => {
    render(<AgentPanel projectId="proj-1" />)
    expect(
      screen.getByText(
        'Reviews the graph for contradictions, unsupported claims, low-confidence nodes, and missing provenance.',
      ),
    ).toBeInTheDocument()
  })

  it('renders a Run button for each agent', () => {
    render(<AgentPanel projectId="proj-1" />)
    const runButtons = screen.getAllByRole('button', { name: /Run .+ agent/ })
    expect(runButtons).toHaveLength(4)
  })

  it('renders focus area and depth configuration inputs', () => {
    render(<AgentPanel projectId="proj-1" />)
    expect(screen.getByLabelText('Focus area')).toBeInTheDocument()
    expect(screen.getByLabelText('Analysis depth')).toBeInTheDocument()
  })

  it('calls runAgent with correct agent type when Run is clicked', async () => {
    mockRunAgent.mockResolvedValue(SAMPLE_RESULT)
    const user = userEvent.setup()
    render(<AgentPanel projectId="proj-1" />)

    await user.click(screen.getByRole('button', { name: 'Run Critic agent' }))

    await waitFor(() => {
      expect(mockRunAgent).toHaveBeenCalledWith('proj-1', 'critic', expect.anything())
    })
  })

  it('shows running spinner while agent is running', async () => {
    let resolveRun: (v: unknown) => void = () => {}
    mockRunAgent.mockReturnValue(
      new Promise((resolve) => {
        resolveRun = resolve
      }),
    )
    const user = userEvent.setup()
    render(<AgentPanel projectId="proj-1" />)

    await user.click(screen.getByRole('button', { name: 'Run Critic agent' }))

    await waitFor(() => {
      expect(screen.getByText('Analyzing graph…')).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: 'Run Critic agent' })).toBeDisabled()

    resolveRun(SAMPLE_RESULT)
    await waitFor(() => {
      expect(screen.queryByText('Analyzing graph…')).not.toBeInTheDocument()
    })
  })

  it('displays agent reasoning after a run', async () => {
    mockRunAgent.mockResolvedValue(SAMPLE_RESULT)
    const user = userEvent.setup()
    render(<AgentPanel projectId="proj-1" />)

    await user.click(screen.getByRole('button', { name: 'Run Critic agent' }))

    await waitFor(() => {
      expect(screen.getByTestId('agent-reasoning-critic')).toBeInTheDocument()
    })
    expect(screen.getByText(SAMPLE_RESULT.reasoning)).toBeInTheDocument()
  })

  it('displays proposed patches as preview diffs after a run', async () => {
    mockRunAgent.mockResolvedValue(SAMPLE_RESULT)
    const user = userEvent.setup()
    render(<AgentPanel projectId="proj-1" />)

    await user.click(screen.getByRole('button', { name: 'Run Critic agent' }))

    await waitFor(() => {
      expect(screen.getByTestId('patch-preview-0')).toBeInTheDocument()
    })
    expect(screen.getByText('Evidence for YOLO11')).toBeInTheDocument()
    expect(screen.getByText(/n_ev1 → n_yolo/)).toBeInTheDocument()
  })

  it('shows Approve and Reject buttons for each proposed patch', async () => {
    mockRunAgent.mockResolvedValue(SAMPLE_RESULT)
    const user = userEvent.setup()
    render(<AgentPanel projectId="proj-1" />)

    await user.click(screen.getByRole('button', { name: 'Run Critic agent' }))

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Approve patch 1' })).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: 'Reject patch 1' })).toBeInTheDocument()
  })

  it('marks a patch as approved when Approve is clicked', async () => {
    mockRunAgent.mockResolvedValue(SAMPLE_RESULT)
    const user = userEvent.setup()
    render(<AgentPanel projectId="proj-1" />)

    await user.click(screen.getByRole('button', { name: 'Run Critic agent' }))
    await waitFor(() => screen.getByTestId('patch-preview-0'))

    await user.click(screen.getByRole('button', { name: 'Approve patch 1' }))

    expect(screen.getByText('approved')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Approve patch 1' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Reject patch 1' })).toBeDisabled()
  })

  it('marks a patch as rejected when Reject is clicked', async () => {
    mockRunAgent.mockResolvedValue(SAMPLE_RESULT)
    const user = userEvent.setup()
    render(<AgentPanel projectId="proj-1" />)

    await user.click(screen.getByRole('button', { name: 'Run Critic agent' }))
    await waitFor(() => screen.getByTestId('patch-preview-0'))

    await user.click(screen.getByRole('button', { name: 'Reject patch 1' }))

    expect(screen.getByText('rejected')).toBeInTheDocument()
  })

  it('calls onPatchApproved callback when a patch is approved', async () => {
    mockRunAgent.mockResolvedValue(SAMPLE_RESULT)
    const onPatchApproved = vi.fn()
    const user = userEvent.setup()
    render(<AgentPanel projectId="proj-1" onPatchApproved={onPatchApproved} />)

    await user.click(screen.getByRole('button', { name: 'Run Critic agent' }))
    await waitFor(() => screen.getByTestId('patch-preview-0'))

    await user.click(screen.getByRole('button', { name: 'Approve patch 1' }))

    expect(onPatchApproved).toHaveBeenCalledTimes(1)
  })

  it('shows "No patches proposed" when agent returns empty patches', async () => {
    mockRunAgent.mockResolvedValue(EMPTY_RESULT)
    const user = userEvent.setup()
    render(<AgentPanel projectId="proj-1" />)

    await user.click(screen.getByRole('button', { name: 'Run Teacher agent' }))

    await waitFor(() => {
      expect(screen.getByText('No patches proposed.')).toBeInTheDocument()
    })
  })

  it('displays error message when agent run fails', async () => {
    mockRunAgent.mockRejectedValue(new Error('Agent crashed'))
    const user = userEvent.setup()
    render(<AgentPanel projectId="proj-1" />)

    await user.click(screen.getByRole('button', { name: 'Run Critic agent' }))

    await waitFor(() => {
      expect(screen.getByText('Agent crashed')).toBeInTheDocument()
    })
  })

  it('loads and displays agent history in collapsible log', async () => {
    mockGetAgentHistory.mockResolvedValue(SAMPLE_HISTORY)
    const user = userEvent.setup()
    render(<AgentPanel projectId="proj-1" />)

    // History toggle is present
    const historyToggle = screen.getByRole('button', { name: /Agent History/ })
    expect(historyToggle).toBeInTheDocument()

    await user.click(historyToggle)

    await waitFor(() => {
      expect(screen.getByText('12ms')).toBeInTheDocument()
    })
    expect(screen.getByText('1 patch(es)')).toBeInTheDocument()
    expect(screen.getByText('2024-01-01T00:00:00Z')).toBeInTheDocument()
  })

  it('shows history count badge when history has entries', async () => {
    mockGetAgentHistory.mockResolvedValue(SAMPLE_HISTORY)
    render(<AgentPanel projectId="proj-1" />)

    await waitFor(() => {
      const badge = screen.getByRole('button', { name: /Agent History/ }).querySelector('.agent-history-count')
      expect(badge).not.toBeNull()
      expect(badge?.textContent).toBe('1')
    })
  })

  it('shows empty history message when no runs exist', async () => {
    mockGetAgentHistory.mockResolvedValue({ history: [] })
    const user = userEvent.setup()
    render(<AgentPanel projectId="proj-1" />)

    await user.click(screen.getByRole('button', { name: /Agent History/ }))

    expect(screen.getByText('No agent runs yet.')).toBeInTheDocument()
  })

  it('refreshes history after a successful agent run', async () => {
    mockRunAgent.mockResolvedValue(SAMPLE_RESULT)
    mockGetAgentHistory.mockResolvedValue({ history: [] })
    const user = userEvent.setup()
    render(<AgentPanel projectId="proj-1" />)

    await user.click(screen.getByRole('button', { name: 'Run Critic agent' }))

    await waitFor(() => {
      // Initial load + reload after run = at least 2 calls
      expect(mockGetAgentHistory.mock.calls.length).toBeGreaterThanOrEqual(2)
    })
  })

  it('expands per-card config when Configure is clicked', async () => {
    const user = userEvent.setup()
    render(<AgentPanel projectId="proj-1" />)

    const configToggles = screen.getAllByText('▸ Configure')
    expect(configToggles.length).toBeGreaterThan(0)

    await user.click(configToggles[0])

    expect(screen.getByText('Uses the shared focus area and depth settings above.')).toBeInTheDocument()
  })
})

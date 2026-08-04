/** Component tests for CollaborationPanel. */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { CollaborationPanel } from './CollaborationPanel'

vi.mock('../api/client', () => ({
  api: {
    listCollaborationSessions: vi.fn(),
    createCollaborationSession: vi.fn(),
    addCollaborationParticipant: vi.fn(),
    removeCollaborationParticipant: vi.fn(),
    closeCollaborationSession: vi.fn(),
  },
}))

import { api } from '../api/client'

function makeSession(overrides: Partial<Record<string, unknown>> = {}): any {
  return {
    session_id: 'sess_1',
    project_id: 'proj1',
    participants: [],
    document_state: {},
    created_at: '2026-01-01T00:00:00+00:00',
    closed: false,
    update_count: 0,
    ...overrides,
  }
}

describe('CollaborationPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders empty state when no project is selected', () => {
    render(<CollaborationPanel projectId={null} />)
    expect(screen.getByTestId('collab-empty')).toBeTruthy()
    expect(
      screen.getByText('Select a project to manage collaboration sessions.'),
    ).toBeTruthy()
  })

  it('shows the no-sessions empty state when the list is empty', async () => {
    vi.mocked(api.listCollaborationSessions).mockResolvedValue({ sessions: [] })
    render(<CollaborationPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('collab-none')).toBeTruthy()
    })
    expect(api.listCollaborationSessions).toHaveBeenCalledWith('proj1')
  })

  it('creates a session when the Create button is clicked', async () => {
    // First call returns empty, then after create returns one session.
    vi.mocked(api.listCollaborationSessions)
      .mockResolvedValueOnce({ sessions: [] })
      .mockResolvedValueOnce({ sessions: [makeSession()] })
    vi.mocked(api.createCollaborationSession).mockResolvedValue(makeSession())

    render(<CollaborationPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('collab-none')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('collab-create-btn'))

    await waitFor(() => {
      expect(api.createCollaborationSession).toHaveBeenCalledWith('proj1')
    })
    await waitFor(() => {
      expect(screen.getByTestId('collab-session-sess_1')).toBeTruthy()
    })
  })

  it('lists sessions with participant counts and status', async () => {
    vi.mocked(api.listCollaborationSessions).mockResolvedValue({
      sessions: [
        makeSession({ session_id: 'sess_a', participants: ['alice', 'bob'] }),
        makeSession({ session_id: 'sess_b', participants: ['carol'] }),
      ],
    })
    render(<CollaborationPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('collab-session-sess_a')).toBeTruthy()
    })

    expect(screen.getByTestId('collab-count-sess_a').textContent).toBe(
      '2 participants',
    )
    expect(screen.getByTestId('collab-count-sess_b').textContent).toBe(
      '1 participant',
    )
    expect(screen.getByTestId('collab-status-sess_a').textContent).toBe('active')
  })

  it('adds a participant via the Add button', async () => {
    vi.mocked(api.listCollaborationSessions)
      .mockResolvedValueOnce({ sessions: [makeSession()] })
      .mockResolvedValueOnce({
        sessions: [makeSession({ participants: ['alice'] })],
      })
    vi.mocked(api.addCollaborationParticipant).mockResolvedValue(
      makeSession({ participants: ['alice'] }),
    )

    render(<CollaborationPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('collab-input-sess_1')).toBeTruthy()
    })

    fireEvent.change(screen.getByTestId('collab-input-sess_1'), {
      target: { value: 'alice' },
    })
    fireEvent.click(screen.getByTestId('collab-add-sess_1'))

    await waitFor(() => {
      expect(api.addCollaborationParticipant).toHaveBeenCalledWith(
        'proj1',
        'sess_1',
        'alice',
      )
    })
    await waitFor(() => {
      expect(screen.getByText('alice')).toBeTruthy()
    })
  })

  it('closes a session when the Close button is clicked', async () => {
    vi.mocked(api.listCollaborationSessions)
      .mockResolvedValueOnce({ sessions: [makeSession()] })
      .mockResolvedValueOnce({ sessions: [] })
    vi.mocked(api.closeCollaborationSession).mockResolvedValue(
      makeSession({ closed: true }),
    )

    render(<CollaborationPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('collab-close-sess_1')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('collab-close-sess_1'))

    await waitFor(() => {
      expect(api.closeCollaborationSession).toHaveBeenCalledWith('proj1', 'sess_1')
    })
    await waitFor(() => {
      expect(screen.getByTestId('collab-none')).toBeTruthy()
    })
  })

  it('displays an error when loading sessions fails', async () => {
    vi.mocked(api.listCollaborationSessions).mockRejectedValue(
      new Error('Network down'),
    )
    render(<CollaborationPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('collab-error')).toBeTruthy()
    })
    expect(screen.getByText('Network down')).toBeTruthy()
  })

  it('removes a participant via the Remove button', async () => {
    vi.mocked(api.listCollaborationSessions)
      .mockResolvedValueOnce({
        sessions: [makeSession({ participants: ['alice'] })],
      })
      .mockResolvedValueOnce({ sessions: [makeSession()] })
    vi.mocked(api.removeCollaborationParticipant).mockResolvedValue(makeSession())

    render(<CollaborationPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('collab-remove-sess_1-alice')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('collab-remove-sess_1-alice'))

    await waitFor(() => {
      expect(api.removeCollaborationParticipant).toHaveBeenCalledWith(
        'proj1',
        'sess_1',
        'alice',
      )
    })
    await waitFor(() => {
      expect(screen.queryByText('alice')).not.toBeTruthy()
    })
  })
})

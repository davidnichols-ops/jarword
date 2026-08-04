import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { TrackChangesPanel } from './TrackChangesPanel'

vi.mock('../api/client', () => ({
  api: {
    listTrackChanges: vi.fn(),
    acceptTrackChange: vi.fn(),
    rejectTrackChange: vi.fn(),
    acceptAllTrackChanges: vi.fn(),
    rejectAllTrackChanges: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockChanges = [
  {
    id: 'ch1',
    document_id: 'doc1',
    author: 'alice',
    timestamp: '2024-01-01T00:00:00Z',
    change_type: 'insert' as const,
    char_start: 5,
    char_end: 5,
    old_text: '',
    new_text: ', world',
    status: 'pending' as const,
    note: '',
  },
  {
    id: 'ch2',
    document_id: 'doc1',
    author: 'bob',
    timestamp: '2024-01-01T01:00:00Z',
    change_type: 'delete' as const,
    char_start: 0,
    char_end: 5,
    old_text: 'Hello',
    new_text: '',
    status: 'pending' as const,
    note: 'remove greeting',
  },
]

describe('TrackChangesPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders empty state when no project/document selected', () => {
    render(<TrackChangesPanel projectId={null} documentId={null} />)
    expect(screen.getByTestId('track-changes-empty')).toBeTruthy()
  })

  it('loads and displays pending changes', async () => {
    vi.mocked(api.listTrackChanges).mockResolvedValue({ changes: mockChanges })
    render(<TrackChangesPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getAllByTestId('track-change-item')).toHaveLength(2)
    })

    const items = screen.getAllByTestId('track-change-item')
    expect(items).toHaveLength(2)
    expect(screen.getByText('alice')).toBeTruthy()
    expect(screen.getByText('bob')).toBeTruthy()
  })

  it('shows no changes message when list is empty', async () => {
    vi.mocked(api.listTrackChanges).mockResolvedValue({ changes: [] })
    render(<TrackChangesPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getByTestId('no-changes')).toBeTruthy()
    })
  })

  it('accepts a change on button click', async () => {
    vi.mocked(api.listTrackChanges).mockResolvedValue({ changes: mockChanges })
    vi.mocked(api.acceptTrackChange).mockResolvedValue({ ...mockChanges[0], status: 'accepted' })
    render(<TrackChangesPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.queryByTestId('accept-ch1')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('accept-ch1'))
    await waitFor(() => {
      expect(api.acceptTrackChange).toHaveBeenCalledWith('proj1', 'doc1', 'ch1')
    })
  })

  it('rejects a change on button click', async () => {
    vi.mocked(api.listTrackChanges).mockResolvedValue({ changes: mockChanges })
    vi.mocked(api.rejectTrackChange).mockResolvedValue({ ...mockChanges[1], status: 'rejected' })
    render(<TrackChangesPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.queryByTestId('reject-ch2')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('reject-ch2'))
    await waitFor(() => {
      expect(api.rejectTrackChange).toHaveBeenCalledWith('proj1', 'doc1', 'ch2')
    })
  })

  it('accepts all changes on button click', async () => {
    vi.mocked(api.listTrackChanges).mockResolvedValue({ changes: mockChanges })
    vi.mocked(api.acceptAllTrackChanges).mockResolvedValue({ accepted: 2 })
    render(<TrackChangesPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.queryByTestId('accept-all-btn')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('accept-all-btn'))
    await waitFor(() => {
      expect(api.acceptAllTrackChanges).toHaveBeenCalledWith('proj1', 'doc1')
    })
  })

  it('rejects all changes on button click', async () => {
    vi.mocked(api.listTrackChanges).mockResolvedValue({ changes: mockChanges })
    vi.mocked(api.rejectAllTrackChanges).mockResolvedValue({ rejected: 2 })
    render(<TrackChangesPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.queryByTestId('reject-all-btn')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('reject-all-btn'))
    await waitFor(() => {
      expect(api.rejectAllTrackChanges).toHaveBeenCalledWith('proj1', 'doc1')
    })
  })

  it('displays error on API failure', async () => {
    vi.mocked(api.listTrackChanges).mockRejectedValue(new Error('Network error'))
    render(<TrackChangesPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getByText('Network error')).toBeTruthy()
    })
  })

  it('has suggesting mode toggle', async () => {
    vi.mocked(api.listTrackChanges).mockResolvedValue({ changes: [] })
    render(<TrackChangesPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getByTestId('suggesting-mode-toggle')).toBeTruthy()
    })
  })
})

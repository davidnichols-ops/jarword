import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { VersionHistoryPanel } from './VersionHistoryPanel'

vi.mock('../api/client', () => ({
  api: {
    listVersions: vi.fn(),
    restoreVersion: vi.fn(),
    deleteVersion: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockVersions = [
  {
    id: 's2',
    document_id: 'doc1',
    version: 2,
    content: 'Second version content here',
    title: 'V2',
    graph_id: null,
    timestamp: '2024-01-02T00:00:00Z',
    author: 'bob',
  },
  {
    id: 's1',
    document_id: 'doc1',
    version: 1,
    content: 'First version',
    title: 'V1',
    graph_id: null,
    timestamp: '2024-01-01T00:00:00Z',
    author: 'alice',
  },
]

describe('VersionHistoryPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders empty state when no project/document', () => {
    render(<VersionHistoryPanel projectId={null} documentId={null} />)
    expect(screen.getByTestId('version-history-empty')).toBeTruthy()
  })

  it('loads and displays version snapshots', async () => {
    vi.mocked(api.listVersions).mockResolvedValue({ versions: mockVersions })
    render(<VersionHistoryPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getAllByTestId('version-item')).toHaveLength(2)
    })

    expect(screen.getByTestId('version-2')).toBeTruthy()
    expect(screen.getByTestId('version-1')).toBeTruthy()
  })

  it('shows no versions message when empty', async () => {
    vi.mocked(api.listVersions).mockResolvedValue({ versions: [] })
    render(<VersionHistoryPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getByTestId('no-versions')).toBeTruthy()
    })
  })

  it('restores a version on button click', async () => {
    vi.mocked(api.listVersions).mockResolvedValue({ versions: mockVersions })
    vi.mocked(api.restoreVersion).mockResolvedValue({
      restored: true,
      version: 1,
      content: 'First version',
    })
    render(<VersionHistoryPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.queryByTestId('restore-1')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('restore-1'))
    await waitFor(() => {
      expect(api.restoreVersion).toHaveBeenCalledWith('proj1', 'doc1', 1)
    })
  })

  it('deletes a version on button click', async () => {
    vi.mocked(api.listVersions).mockResolvedValue({ versions: mockVersions })
    vi.mocked(api.deleteVersion).mockResolvedValue({ deleted: true })
    render(<VersionHistoryPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.queryByTestId('delete-version-2')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('delete-version-2'))
    await waitFor(() => {
      expect(api.deleteVersion).toHaveBeenCalledWith('proj1', 'doc1', 2)
    })
  })

  it('displays error on API failure', async () => {
    vi.mocked(api.listVersions).mockRejectedValue(new Error('Network error'))
    render(<VersionHistoryPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getByText('Network error')).toBeTruthy()
    })
  })

  it('shows content preview', async () => {
    vi.mocked(api.listVersions).mockResolvedValue({ versions: mockVersions })
    render(<VersionHistoryPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getByText('First version')).toBeTruthy()
    })
  })
})

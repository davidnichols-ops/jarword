import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { CommentsPanel } from './CommentsPanel'

vi.mock('../api/client', () => ({
  api: {
    listComments: vi.fn(),
    replyToComment: vi.fn(),
    resolveComment: vi.fn(),
    deleteCommentThread: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockThreads = [
  {
    thread_id: 't1',
    char_start: 0,
    char_end: 10,
    resolved: false,
    author: 'alice',
    comments: [
      {
        id: 'c1',
        document_id: 'doc1',
        thread_id: 't1',
        author: 'alice',
        timestamp: '2024-01-01T00:00:00Z',
        char_start: 0,
        char_end: 10,
        text: 'This needs fixing',
        resolved: false,
        parent_id: null,
      },
    ],
  },
  {
    thread_id: 't2',
    char_start: 20,
    char_end: 30,
    resolved: true,
    author: 'bob',
    comments: [
      {
        id: 'c2',
        document_id: 'doc1',
        thread_id: 't2',
        author: 'bob',
        timestamp: '2024-01-01T01:00:00Z',
        char_start: 20,
        char_end: 30,
        text: 'Done',
        resolved: true,
        parent_id: null,
      },
    ],
  },
]

describe('CommentsPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders empty state when no project/document', () => {
    render(<CommentsPanel projectId={null} documentId={null} />)
    expect(screen.getByTestId('comments-empty')).toBeTruthy()
  })

  it('loads and displays comment threads', async () => {
    vi.mocked(api.listComments).mockResolvedValue({ threads: mockThreads })
    render(<CommentsPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getAllByTestId('comment-thread')).toHaveLength(2)
    })

    expect(screen.getAllByText('alice').length).toBeGreaterThan(0)
    expect(screen.getAllByText('bob').length).toBeGreaterThan(0)
  })

  it('shows no comments message when empty', async () => {
    vi.mocked(api.listComments).mockResolvedValue({ threads: [] })
    render(<CommentsPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getByTestId('no-comments')).toBeTruthy()
    })
  })

  it('shows resolved badge for resolved threads', async () => {
    vi.mocked(api.listComments).mockResolvedValue({ threads: mockThreads })
    render(<CommentsPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getByTestId('resolved-badge')).toBeTruthy()
    })
  })

  it('replies to a thread', async () => {
    vi.mocked(api.listComments).mockResolvedValue({ threads: [mockThreads[0]] })
    vi.mocked(api.replyToComment).mockResolvedValue({
      id: 'c2',
      document_id: 'doc1',
      thread_id: 't1',
      author: 'user',
      timestamp: '2024-01-01T02:00:00Z',
      char_start: 0,
      char_end: 10,
      text: 'Reply text',
      resolved: false,
      parent_id: 'c1',
    })
    render(<CommentsPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.queryByTestId('reply-input-t1')).toBeTruthy()
    })

    fireEvent.change(screen.getByTestId('reply-input-t1'), { target: { value: 'Reply text' } })
    fireEvent.click(screen.getByTestId('reply-btn-t1'))

    await waitFor(() => {
      expect(api.replyToComment).toHaveBeenCalledWith('proj1', 'doc1', 't1', {
        author: 'user',
        text: 'Reply text',
      })
    })
  })

  it('resolves a thread', async () => {
    vi.mocked(api.listComments).mockResolvedValue({ threads: [mockThreads[0]] })
    vi.mocked(api.resolveComment).mockResolvedValue({ resolved: 1 })
    render(<CommentsPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.queryByTestId('resolve-btn-t1')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('resolve-btn-t1'))
    await waitFor(() => {
      expect(api.resolveComment).toHaveBeenCalledWith('proj1', 'doc1', 't1')
    })
  })

  it('deletes a thread', async () => {
    vi.mocked(api.listComments).mockResolvedValue({ threads: [mockThreads[0]] })
    vi.mocked(api.deleteCommentThread).mockResolvedValue({ deleted: 1 })
    render(<CommentsPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.queryByTestId('delete-btn-t1')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('delete-btn-t1'))
    await waitFor(() => {
      expect(api.deleteCommentThread).toHaveBeenCalledWith('proj1', 'doc1', 't1')
    })
  })

  it('displays error on API failure', async () => {
    vi.mocked(api.listComments).mockRejectedValue(new Error('Network error'))
    render(<CommentsPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getByText('Network error')).toBeTruthy()
    })
  })
})

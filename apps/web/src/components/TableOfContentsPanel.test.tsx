import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { TableOfContentsPanel } from './TableOfContentsPanel'

vi.mock('../api/client', () => ({
  api: {
    getTableOfContents: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockEntries = [
  {
    node_id: 'n1',
    label: 'Introduction',
    kind: 'topic',
    level: 0,
    char_start: 0,
    char_end: 100,
    document_id: 'doc1',
    children: [
      {
        node_id: 'n2',
        label: 'Background',
        kind: 'concept',
        level: 1,
        char_start: 10,
        char_end: 50,
        document_id: 'doc1',
        children: [],
      },
    ],
  },
  {
    node_id: 'n3',
    label: 'Methods',
    kind: 'topic',
    level: 0,
    char_start: 100,
    char_end: 200,
    document_id: 'doc1',
    children: [],
  },
]

describe('TableOfContentsPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders empty state when no project/document', () => {
    render(<TableOfContentsPanel projectId={null} documentId={null} />)
    expect(screen.getByTestId('toc-empty')).toBeTruthy()
  })

  it('loads and displays TOC entries', async () => {
    vi.mocked(api.getTableOfContents).mockResolvedValue({ entries: mockEntries })
    render(<TableOfContentsPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getAllByTestId('toc-item')).toHaveLength(3)
    })

    expect(screen.getByText('Introduction')).toBeTruthy()
    expect(screen.getByText('Background')).toBeTruthy()
    expect(screen.getByText('Methods')).toBeTruthy()
  })

  it('shows no TOC message when empty', async () => {
    vi.mocked(api.getTableOfContents).mockResolvedValue({ entries: [] })
    render(<TableOfContentsPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getByTestId('no-toc')).toBeTruthy()
    })
  })

  it('calls onNavigate when entry is clicked', async () => {
    vi.mocked(api.getTableOfContents).mockResolvedValue({ entries: mockEntries })
    const onNavigate = vi.fn()
    render(
      <TableOfContentsPanel
        projectId="proj1"
        documentId="doc1"
        onNavigate={onNavigate}
      />,
    )

    await waitFor(() => {
      expect(screen.queryByTestId('toc-link-n1')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('toc-link-n1'))
    expect(onNavigate).toHaveBeenCalledWith(0, 100)
  })

  it('displays kind badges', async () => {
    vi.mocked(api.getTableOfContents).mockResolvedValue({ entries: mockEntries })
    render(<TableOfContentsPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getAllByText('topic').length).toBeGreaterThan(0)
      expect(screen.getAllByText('concept').length).toBeGreaterThan(0)
    })
  })

  it('displays error on API failure', async () => {
    vi.mocked(api.getTableOfContents).mockRejectedValue(new Error('Load failed'))
    render(<TableOfContentsPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.getByText('Load failed')).toBeTruthy()
    })
  })

  it('renders nested children', async () => {
    vi.mocked(api.getTableOfContents).mockResolvedValue({ entries: mockEntries })
    render(<TableOfContentsPanel projectId="proj1" documentId="doc1" />)

    await waitFor(() => {
      expect(screen.queryByTestId('toc-link-n2')).toBeTruthy()
    })
  })
})

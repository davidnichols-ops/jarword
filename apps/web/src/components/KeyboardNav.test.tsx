/** Tests for enhanced keyboard navigation in the Sidebar document list.
 *
 * Covers arrow-key (Up/Down) movement between document items, Enter to
 * open the focused document, wrapping at the edges, and that arrow keys
 * are ignored when the list is empty.
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useStore } from '../store'
import { Sidebar } from './Sidebar'
import type { Document, ProjectInfo } from '../types'

// ─── Mock API client ────────────────────────────────────────────────────

const { apiMock } = vi.hoisted(() => ({
  apiMock: {
    listProjects: vi.fn(),
    createProject: vi.fn(),
    listDocuments: vi.fn(),
    getDocument: vi.fn(),
    ingestText: vi.fn(),
    uploadFileAsync: vi.fn(),
    getHeadGraph: vi.fn(),
    getTimeline: vi.fn(),
  },
}))

vi.mock('../api/client', () => ({ api: apiMock }))

// ─── Fixtures ───────────────────────────────────────────────────────────

function makeProject(overrides: Partial<ProjectInfo> = {}): ProjectInfo {
  return {
    id: 'p1',
    name: 'Test Project',
    path: '~/Projects/test',
    created_at: '2026-01-01T00:00:00Z',
    ...overrides,
  }
}

function makeDoc(overrides: Partial<Document> = {}): Document {
  return {
    id: 'd1',
    project_id: 'p1',
    filename: 'doc1.md',
    format: 'md',
    content: 'Hello world',
    chunks: [],
    created_at: '2026-01-01T10:00:00Z',
    lossy: false,
    ...overrides,
  }
}

const project = makeProject()

// Documents sorted newest-first by the sidebar: doc2 → doc3 → doc1
const doc1 = makeDoc({ id: 'd1', filename: 'alpha.md', created_at: '2026-01-01T10:00:00Z' })
const doc2 = makeDoc({ id: 'd2', filename: 'beta.txt', created_at: '2026-01-03T10:00:00Z' })
const doc3 = makeDoc({ id: 'd3', filename: 'gamma.json', created_at: '2026-01-02T10:00:00Z' })

describe('Sidebar keyboard navigation', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiMock.listProjects.mockResolvedValue([project])
    apiMock.listDocuments.mockResolvedValue({ documents: [doc1, doc2, doc3] })
    apiMock.getDocument.mockResolvedValue(doc1)
    apiMock.ingestText.mockResolvedValue({ document: doc1, graph: { id: 'g1' } })
    apiMock.createProject.mockResolvedValue(project)
    apiMock.getHeadGraph.mockResolvedValue({ id: 'g1', nodes: [], edges: [] })
    apiMock.getTimeline.mockResolvedValue({ versions: [], timeline: [] })

    useStore.setState({
      projects: [project],
      currentProject: project,
      documents: [doc1, doc2, doc3],
      currentDocument: null,
      loading: false,
      error: null,
      view: 'document',
    })
  })

  it('ArrowDown moves focus to the next document item', async () => {
    const user = userEvent.setup()
    render(<Sidebar />)
    const items = document.querySelectorAll<HTMLButtonElement>('button.sidebar-doc-item')
    expect(items.length).toBe(3)
    // Focus the first item (beta.txt, newest first).
    items[0].focus()
    expect(items[0]).toHaveFocus()
    // ArrowDown → second item (gamma.json)
    await user.keyboard('{ArrowDown}')
    expect(items[1]).toHaveFocus()
    expect(items[1]).toHaveTextContent('gamma.json')
  })

  it('ArrowUp moves focus to the previous document item', async () => {
    const user = userEvent.setup()
    render(<Sidebar />)
    const items = document.querySelectorAll<HTMLButtonElement>('button.sidebar-doc-item')
    // Start on the last item.
    items[2].focus()
    expect(items[2]).toHaveFocus()
    // ArrowUp → middle item
    await user.keyboard('{ArrowUp}')
    expect(items[1]).toHaveFocus()
    expect(items[1]).toHaveTextContent('gamma.json')
  })

  it('ArrowDown wraps from the last item back to the first', async () => {
    const user = userEvent.setup()
    render(<Sidebar />)
    const items = document.querySelectorAll<HTMLButtonElement>('button.sidebar-doc-item')
    items[2].focus()
    expect(items[2]).toHaveFocus()
    // ArrowDown on the last item wraps to the first.
    await user.keyboard('{ArrowDown}')
    expect(items[0]).toHaveFocus()
    expect(items[0]).toHaveTextContent('beta.txt')
  })

  it('ArrowUp wraps from the first item back to the last', async () => {
    const user = userEvent.setup()
    render(<Sidebar />)
    const items = document.querySelectorAll<HTMLButtonElement>('button.sidebar-doc-item')
    items[0].focus()
    expect(items[0]).toHaveFocus()
    // ArrowUp on the first item wraps to the last.
    await user.keyboard('{ArrowUp}')
    expect(items[2]).toHaveFocus()
    expect(items[2]).toHaveTextContent('alpha.md')
  })

  it('Enter opens the focused document (calls selectDocument)', async () => {
    const user = userEvent.setup()
    const selectDocument = vi.fn().mockResolvedValue(undefined)
    useStore.setState({ selectDocument })
    render(<Sidebar />)
    const items = document.querySelectorAll<HTMLButtonElement>('button.sidebar-doc-item')
    // Focus the middle item (gamma.json → d3).
    items[1].focus()
    expect(items[1]).toHaveFocus()
    await user.keyboard('{Enter}')
    expect(selectDocument).toHaveBeenCalledWith('d3')
  })

  it('arrow keys do nothing when the document list is empty', async () => {
    const user = userEvent.setup()
    // Override loadDocuments so the sidebar effect doesn't repopulate.
    useStore.setState({ documents: [], loadDocuments: vi.fn().mockResolvedValue(undefined) })
    render(<Sidebar />)
    expect(screen.getByText('No documents yet')).toBeInTheDocument()
    // No document items to focus; pressing arrows should not throw.
    await user.keyboard('{ArrowDown}')
    await user.keyboard('{ArrowUp}')
    expect(screen.getByText('No documents yet')).toBeInTheDocument()
  })
})

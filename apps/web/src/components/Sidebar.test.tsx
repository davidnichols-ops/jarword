/** Component tests for the Sidebar — project selector, document tree, import.
 *
 * Covers: rendering, project switching, document selection, search filtering,
 * new project/document creation, import buttons, empty states, collapsed mode,
 * and sort order.
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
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

const project1 = makeProject({ id: 'p1', name: 'Alpha Project' })
const project2 = makeProject({ id: 'p2', name: 'Beta Project' })

const doc1 = makeDoc({ id: 'd1', filename: 'alpha.md', format: 'md', created_at: '2026-01-01T10:00:00Z' })
const doc2 = makeDoc({ id: 'd2', filename: 'beta.txt', format: 'txt', created_at: '2026-01-03T10:00:00Z' })
const doc3 = makeDoc({ id: 'd3', filename: 'gamma.json', format: 'json', created_at: '2026-01-02T10:00:00Z' })

// ─── Tests ──────────────────────────────────────────────────────────────

describe('Sidebar', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiMock.listProjects.mockResolvedValue([project1, project2])
    apiMock.listDocuments.mockResolvedValue({ documents: [doc1, doc2, doc3] })
    apiMock.getDocument.mockResolvedValue(doc1)
    apiMock.ingestText.mockResolvedValue({ document: doc1, graph: { id: 'g1' } })
    apiMock.createProject.mockResolvedValue(project1)
    apiMock.getHeadGraph.mockResolvedValue({ id: 'g1', nodes: [], edges: [] })
    apiMock.getTimeline.mockResolvedValue({ versions: [], timeline: [] })

    useStore.setState({
      projects: [project1, project2],
      currentProject: project1,
      documents: [doc1, doc2, doc3],
      currentDocument: null,
      loading: false,
      error: null,
      view: 'document',
    })
  })

  // ── Rendering ──

  it('renders the project selector with current project name', () => {
    render(<Sidebar />)
    expect(screen.getByRole('button', { name: 'Select project' })).toBeInTheDocument()
    expect(screen.getByText('Alpha Project')).toBeInTheDocument()
  })

  it('renders the document list with all documents', () => {
    render(<Sidebar />)
    expect(screen.getByText('alpha.md')).toBeInTheDocument()
    expect(screen.getByText('beta.txt')).toBeInTheDocument()
    expect(screen.getByText('gamma.json')).toBeInTheDocument()
  })

  it('renders import buttons in the footer', () => {
    render(<Sidebar />)
    expect(screen.getByRole('button', { name: 'Import from Google Drive' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Import file' })).toBeInTheDocument()
  })

  it('renders the search input', () => {
    render(<Sidebar />)
    expect(screen.getByLabelText('Search documents')).toBeInTheDocument()
  })

  it('renders the New document button', () => {
    render(<Sidebar />)
    expect(screen.getByRole('button', { name: 'New document' })).toBeInTheDocument()
  })

  // ── Interaction ──

  it('clicking a document calls selectDocument', async () => {
    const user = userEvent.setup()
    const selectDoc = vi.fn()
    useStore.setState({ selectDocument: selectDoc })
    render(<Sidebar />)
    await user.click(screen.getByText('beta.txt'))
    expect(selectDoc).toHaveBeenCalledWith('d2')
  })

  it('highlights the active document', () => {
    useStore.setState({ currentDocument: doc2 })
    render(<Sidebar />)
    // The doc item is a <button> containing the filename text.
    const docButton = screen.getByText('beta.txt').closest('button')
    expect(docButton).not.toBeNull()
    expect(docButton).toHaveAttribute('aria-current', 'true')
  })

  it('search filters documents by title', async () => {
    const user = userEvent.setup()
    render(<Sidebar />)
    const input = screen.getByLabelText('Search documents')
    await user.type(input, 'beta')
    expect(screen.getByText('beta.txt')).toBeInTheDocument()
    expect(screen.queryByText('alpha.md')).not.toBeInTheDocument()
    expect(screen.queryByText('gamma.json')).not.toBeInTheDocument()
  })

  it('New document button calls createDocument', async () => {
    const user = userEvent.setup()
    const createDocument = vi.fn().mockResolvedValue(undefined)
    useStore.setState({ createDocument })
    render(<Sidebar />)
    await user.click(screen.getByRole('button', { name: 'New document' }))
    expect(createDocument).toHaveBeenCalled()
  })

  it('New Project button shows the name input', async () => {
    const user = userEvent.setup()
    render(<Sidebar />)
    // Open the project dropdown
    await user.click(screen.getByRole('button', { name: 'Select project' }))
    // Click "New Project"
    await user.click(screen.getByText('New Project'))
    // Name input should appear
    expect(screen.getByLabelText('New project name')).toBeInTheDocument()
  })

  it('project switch calls selectProject', async () => {
    const user = userEvent.setup()
    const selectProject = vi.fn()
    useStore.setState({ selectProject })
    render(<Sidebar />)
    // Open dropdown
    await user.click(screen.getByRole('button', { name: 'Select project' }))
    // Click the second project
    await user.click(screen.getByText('Beta Project'))
    expect(selectProject).toHaveBeenCalledWith(project2)
  })

  // ── Empty states ──

  it('shows empty state when no project is selected', () => {
    useStore.setState({ currentProject: null, documents: [] })
    render(<Sidebar />)
    expect(screen.getByText('Select a project to view documents')).toBeInTheDocument()
  })

  it('shows empty state when project has no documents', () => {
    useStore.setState({ documents: [] })
    render(<Sidebar />)
    expect(screen.getByText('No documents yet')).toBeInTheDocument()
  })

  it('shows no-match message when search yields nothing', async () => {
    const user = userEvent.setup()
    render(<Sidebar />)
    await user.type(screen.getByLabelText('Search documents'), 'zzzzz')
    expect(screen.getByText('No documents match your search')).toBeInTheDocument()
  })

  // ── Import ──

  it('Import from Google Drive button calls onImportGoogleDrive', async () => {
    const user = userEvent.setup()
    const onImport = vi.fn()
    render(<Sidebar onImportGoogleDrive={onImport} />)
    await user.click(screen.getByRole('button', { name: 'Import from Google Drive' }))
    expect(onImport).toHaveBeenCalled()
  })

  // ── Collapsed mode ──

  it('renders icon-only buttons when collapsed', () => {
    render(<Sidebar collapsed />)
    expect(screen.getByRole('navigation', { name: 'Sidebar (collapsed)' })).toBeInTheDocument()
    expect(screen.queryByText('alpha.md')).not.toBeInTheDocument()
  })

  it('collapsed mode has New document icon button', () => {
    render(<Sidebar collapsed />)
    expect(screen.getByRole('button', { name: 'New document' })).toBeInTheDocument()
  })

  // ── Sort order ──

  it('sorts documents by modified time (newest first)', () => {
    render(<Sidebar />)
    // Doc items are buttons inside the doc-list container.
    const docList = document.querySelector('.sidebar-doc-list')
    expect(docList).not.toBeNull()
    const items = docList!.querySelectorAll('button.sidebar-doc-item')
    // doc2 (Jan 3) → doc3 (Jan 2) → doc1 (Jan 1)
    expect(items[0]).toHaveTextContent('beta.txt')
    expect(items[1]).toHaveTextContent('gamma.json')
    expect(items[2]).toHaveTextContent('alpha.md')
  })

  it('shows kind badge for each document', () => {
    render(<Sidebar />)
    expect(screen.getByText('md')).toBeInTheDocument()
    expect(screen.getByText('txt')).toBeInTheDocument()
    expect(screen.getByText('json')).toBeInTheDocument()
  })

  it('creating a project from the input calls createProject', async () => {
    const user = userEvent.setup()
    const createProject = vi.fn().mockResolvedValue(undefined)
    useStore.setState({ createProject })
    render(<Sidebar />)
    // Open dropdown
    await user.click(screen.getByRole('button', { name: 'Select project' }))
    // Click New Project
    await user.click(screen.getByText('New Project'))
    // Type a name and submit
    const input = screen.getByLabelText('New project name')
    await user.type(input, 'My New Project')
    await user.click(screen.getByRole('button', { name: 'Create project' }))
    expect(createProject).toHaveBeenCalledWith('My New Project', 'My New Project')
  })
})

/** Tests for ImportDialog — PDF/DOCX/TXT/MD file import modal. */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { ImportDialog } from './ImportDialog'
import { useStore } from '../store'
import { api } from '../api/client'

// Mock the API client.
vi.mock('../api/client', () => ({
  api: {
    ingestFile: vi.fn(),
  },
}))

// Mock store — keep the real hook so setState works.
vi.mock('../store', async () => {
  const actual = await vi.importActual<typeof import('../store')>('../store')
  return {
    ...actual,
    useStore: actual.useStore,
  }
})

const mockProject = { id: 'p1', name: 'Test', path: '/tmp/test', created_at: '2026-01-01' }

function makeFile(name: string, content: string, type = 'text/plain'): File {
  return new File([content], name, { type })
}

function makePdfFile(name = 'doc.pdf'): File {
  return new File(['%PDF-1.4 fake'], name, { type: 'application/pdf' })
}

function makeDocxFile(name = 'doc.docx'): File {
  return new File(['fake docx'], name, {
    type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  })
}

describe('ImportDialog', () => {
  beforeEach(() => {
    vi.mocked(api.ingestFile).mockResolvedValue({
      document_id: 'doc_abc',
      title: 'My Doc',
      pages: 2,
      word_count: 42,
      status: 'ingested',
    })
    useStore.setState({
      currentProject: mockProject,
      loadHeadGraph: vi.fn().mockResolvedValue(undefined),
      loadDocuments: vi.fn().mockResolvedValue(undefined),
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders nothing when open is false', () => {
    render(<ImportDialog open={false} onClose={() => {}} />)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('renders the dialog when open is true', () => {
    render(<ImportDialog open={true} onClose={() => {}} />)
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByText('Import Files')).toBeInTheDocument()
  })

  it('has aria-modal="true" on the dialog', () => {
    render(<ImportDialog open={true} onClose={() => {}} />)
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-modal', 'true')
  })

  it('closes on Escape key', () => {
    const onClose = vi.fn()
    render(<ImportDialog open={true} onClose={onClose} />)
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(onClose).toHaveBeenCalled()
  })

  it('closes on X button click', () => {
    const onClose = vi.fn()
    render(<ImportDialog open={true} onClose={onClose} />)
    fireEvent.click(screen.getByLabelText('Close import dialog'))
    expect(onClose).toHaveBeenCalled()
  })

  it('closes on backdrop click', () => {
    const onClose = vi.fn()
    render(<ImportDialog open={true} onClose={onClose} />)
    fireEvent.click(screen.getByRole('dialog'))
    expect(onClose).toHaveBeenCalled()
  })

  it('shows the supported formats list', () => {
    render(<ImportDialog open={true} onClose={() => {}} />)
    const formats = screen.getByTestId('import-formats')
    expect(formats.textContent).toContain('.pdf')
    expect(formats.textContent).toContain('.docx')
    expect(formats.textContent).toContain('.txt')
    expect(formats.textContent).toContain('.md')
  })

  it('shows a no-project message when no project is selected', () => {
    useStore.setState({ currentProject: null })
    render(<ImportDialog open={true} onClose={() => {}} />)
    expect(screen.getByTestId('import-no-project')).toBeInTheDocument()
    expect(screen.queryByTestId('import-dropzone')).not.toBeInTheDocument()
  })

  it('adds a file to the list when chosen via the hidden input', () => {
    render(<ImportDialog open={true} onClose={() => {}} />)
    const input = screen.getByTestId('import-file-input') as HTMLInputElement
    fireEvent.change(input, {
      target: { files: [makeFile('notes.txt', 'hello world')] },
    })
    expect(screen.getByText('notes.txt')).toBeInTheDocument()
    // The meta line shows the size and type ("· txt").
    expect(screen.getByText(/·\s*txt/)).toBeInTheDocument()
  })

  it('rejects unsupported file extensions', () => {
    render(<ImportDialog open={true} onClose={() => {}} />)
    const input = screen.getByTestId('import-file-input') as HTMLInputElement
    fireEvent.change(input, {
      target: { files: [makeFile('data.csv', 'a,b\n1,2')] },
    })
    expect(screen.queryByText('data.csv')).not.toBeInTheDocument()
  })

  it('imports a queued file and shows a done indicator', async () => {
    render(<ImportDialog open={true} onClose={() => {}} />)
    const input = screen.getByTestId('import-file-input') as HTMLInputElement
    fireEvent.change(input, {
      target: { files: [makeFile('notes.txt', 'hello world')] },
    })
    fireEvent.click(screen.getByTestId('import-button'))
    await waitFor(() => {
      expect(api.ingestFile).toHaveBeenCalledWith('p1', expect.any(File))
    })
    await waitFor(() => {
      expect(screen.getByTestId('import-done-0')).toBeInTheDocument()
    })
  })

  it('shows the result summary (pages + word count) after import', async () => {
    render(<ImportDialog open={true} onClose={() => {}} />)
    const input = screen.getByTestId('import-file-input') as HTMLInputElement
    fireEvent.change(input, {
      target: { files: [makeFile('notes.txt', 'hello world')] },
    })
    fireEvent.click(screen.getByTestId('import-button'))
    await waitFor(() => {
      expect(screen.getByTestId('import-result-0')).toHaveTextContent('2 page(s)')
    })
    expect(screen.getByTestId('import-result-0')).toHaveTextContent('42 words')
  })

  it('shows an error indicator when import fails', async () => {
    vi.mocked(api.ingestFile).mockRejectedValueOnce(new Error('Unsupported file type'))
    render(<ImportDialog open={true} onClose={() => {}} />)
    const input = screen.getByTestId('import-file-input') as HTMLInputElement
    fireEvent.change(input, {
      target: { files: [makeFile('bad.pdf', 'x', 'application/pdf')] },
    })
    fireEvent.click(screen.getByTestId('import-button'))
    await waitFor(() => {
      expect(screen.getByTestId('import-error-0')).toBeInTheDocument()
    })
    expect(screen.getByText('Unsupported file type')).toBeInTheDocument()
  })

  it('imports multiple files in batch', async () => {
    render(<ImportDialog open={true} onClose={() => {}} />)
    const input = screen.getByTestId('import-file-input') as HTMLInputElement
    fireEvent.change(input, {
      target: {
        files: [
          makeFile('a.txt', 'first'),
          makeFile('b.md', '# second'),
          makePdfFile('c.pdf'),
        ],
      },
    })
    expect(screen.getByText('a.txt')).toBeInTheDocument()
    expect(screen.getByText('b.md')).toBeInTheDocument()
    expect(screen.getByText('c.pdf')).toBeInTheDocument()

    fireEvent.click(screen.getByTestId('import-button'))
    await waitFor(() => {
      expect(api.ingestFile).toHaveBeenCalledTimes(3)
    })
    await waitFor(() => {
      expect(screen.getByTestId('import-done-0')).toBeInTheDocument()
      expect(screen.getByTestId('import-done-1')).toBeInTheDocument()
      expect(screen.getByTestId('import-done-2')).toBeInTheDocument()
    })
  })

  it('shows a size warning for files larger than 10 MB', () => {
    render(<ImportDialog open={true} onClose={() => {}} />)
    const input = screen.getByTestId('import-file-input') as HTMLInputElement
    const big = makeFile('big.pdf', 'x'.repeat(11 * 1024 * 1024), 'application/pdf')
    fireEvent.change(input, { target: { files: [big] } })
    expect(screen.getByTestId('import-size-warning')).toBeInTheDocument()
  })

  it('does not show a size warning for small files', () => {
    render(<ImportDialog open={true} onClose={() => {}} />)
    const input = screen.getByTestId('import-file-input') as HTMLInputElement
    fireEvent.change(input, {
      target: { files: [makeFile('small.txt', 'tiny')] },
    })
    expect(screen.queryByTestId('import-size-warning')).not.toBeInTheDocument()
  })

  it('removes a queued file from the list', () => {
    render(<ImportDialog open={true} onClose={() => {}} />)
    const input = screen.getByTestId('import-file-input') as HTMLInputElement
    fireEvent.change(input, {
      target: { files: [makeFile('remove-me.txt', 'x')] },
    })
    expect(screen.getByText('remove-me.txt')).toBeInTheDocument()
    fireEvent.click(screen.getByLabelText('Remove remove-me.txt'))
    expect(screen.queryByText('remove-me.txt')).not.toBeInTheDocument()
  })

  it('disables the import button when no files are queued', () => {
    render(<ImportDialog open={true} onClose={() => {}} />)
    expect(screen.getByTestId('import-button')).toBeDisabled()
  })

  it('toggles the collapsible text preview for an imported markdown file', async () => {
    render(<ImportDialog open={true} onClose={() => {}} />)
    const input = screen.getByTestId('import-file-input') as HTMLInputElement
    fireEvent.change(input, {
      target: { files: [makeFile('doc.md', '# Title\n\nbody text', 'text/markdown')] },
    })
    fireEvent.click(screen.getByTestId('import-button'))
    await waitFor(() => {
      expect(screen.getByTestId('import-done-0')).toBeInTheDocument()
    })
    // Preview hidden initially.
    expect(screen.queryByTestId('import-preview-0')).not.toBeInTheDocument()
    fireEvent.click(screen.getByLabelText('Toggle preview for doc.md'))
    expect(screen.getByTestId('import-preview-0')).toBeInTheDocument()
    expect(screen.getByTestId('import-preview-0').textContent).toContain('# Title')
  })

  it('accepts .docx files into the queue', () => {
    render(<ImportDialog open={true} onClose={() => {}} />)
    const input = screen.getByTestId('import-file-input') as HTMLInputElement
    fireEvent.change(input, {
      target: { files: [makeDocxFile('word.docx')] },
    })
    expect(screen.getByText('word.docx')).toBeInTheDocument()
    // The meta line shows the type ("· docx").
    expect(screen.getByText(/·\s*docx/)).toBeInTheDocument()
  })

  it('refreshes the graph and document list after a successful import', async () => {
    const loadHeadGraph = vi.fn().mockResolvedValue(undefined)
    const loadDocuments = vi.fn().mockResolvedValue(undefined)
    useStore.setState({ currentProject: mockProject, loadHeadGraph, loadDocuments })
    render(<ImportDialog open={true} onClose={() => {}} />)
    const input = screen.getByTestId('import-file-input') as HTMLInputElement
    fireEvent.change(input, {
      target: { files: [makeFile('a.txt', 'hi')] },
    })
    fireEvent.click(screen.getByTestId('import-button'))
    await waitFor(() => {
      expect(loadHeadGraph).toHaveBeenCalled()
    })
    expect(loadDocuments).toHaveBeenCalled()
  })
})

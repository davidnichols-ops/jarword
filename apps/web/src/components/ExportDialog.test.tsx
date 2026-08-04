/** Tests for ExportDialog — graph export modal. */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { ExportDialog } from './ExportDialog'
import { useStore } from '../store'
import { api } from '../api/client'

// Mock the API client.
vi.mock('../api/client', () => ({
  api: {
    getTemplates: vi.fn(),
    exportToFormat: vi.fn(),
    exportToObsidian: vi.fn(),
  },
}))

// Mock store
vi.mock('../store', async () => {
  const actual = await vi.importActual<typeof import('../store')>('../store')
  return {
    ...actual,
    useStore: actual.useStore,
  }
})

const TEMPLATES = [
  { id: 'academic', name: 'Academic Paper', description: '', sections: [], style: 'academic', export_format: 'latex', category: 'Academic', custom: false },
  { id: 'technical', name: 'Technical Report', description: '', sections: [], style: 'technical', export_format: 'markdown', category: 'Business', custom: false },
  { id: 'learning', name: 'Learning Notes', description: '', sections: [], style: 'learning', export_format: 'markdown', category: 'Academic', custom: false },
  { id: 'blog', name: 'Blog Post', description: '', sections: [], style: 'casual', export_format: 'html', category: 'Creative', custom: false },
  { id: 'blank', name: 'Blank', description: '', sections: [], style: 'casual', export_format: 'markdown', category: 'Minimal', custom: false },
]

const EXPORT_CONTENT = '# CogGraph: g1\n\n## concept\n\n**YOLO11**\n'

const mockProject = { id: 'p1', name: 'Test', path: '/tmp/test', created_at: '2026-01-01' }
const mockGraph = {
  id: 'g1',
  project_id: 'p1',
  parent_id: null,
  document_ids: [],
  nodes: [],
  edges: [],
  meta: { model: 'test', prompt_id: 'p', extracted_at: '2026-01-01', provider: 'test', method: 'rule' },
  created_at: '2026-01-01',
  node_count: 0,
  edge_count: 0,
}

describe('ExportDialog', () => {
  beforeEach(() => {
    vi.mocked(api.getTemplates).mockResolvedValue({ templates: TEMPLATES })
    vi.mocked(api.exportToFormat).mockResolvedValue(EXPORT_CONTENT)
    vi.mocked(api.exportToObsidian).mockResolvedValue({
      path: '/tmp/vault',
      nodes_exported: 3,
    })
    useStore.setState({
      currentProject: mockProject,
      currentGraph: mockGraph,
    })
    // Mock URL.createObjectURL for download tests
    if (!URL.createObjectURL) {
      Object.defineProperty(URL, 'createObjectURL', { value: vi.fn(() => 'blob:mock'), writable: true })
    }
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders nothing when open is false', () => {
    render(<ExportDialog open={false} onClose={() => {}} />)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('renders the dialog when open is true', () => {
    render(<ExportDialog open={true} onClose={() => {}} />)
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByText('Export Graph')).toBeInTheDocument()
  })

  it('has aria-modal="true" on the dialog', () => {
    render(<ExportDialog open={true} onClose={() => {}} />)
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-modal', 'true')
  })

  it('closes on Escape key', () => {
    const onClose = vi.fn()
    render(<ExportDialog open={true} onClose={onClose} />)
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(onClose).toHaveBeenCalled()
  })

  it('closes on X button click', () => {
    const onClose = vi.fn()
    render(<ExportDialog open={true} onClose={onClose} />)
    fireEvent.click(screen.getByLabelText('Close export dialog'))
    expect(onClose).toHaveBeenCalled()
  })

  it('closes on backdrop click', () => {
    const onClose = vi.fn()
    render(<ExportDialog open={true} onClose={onClose} />)
    fireEvent.click(screen.getByRole('dialog'))
    expect(onClose).toHaveBeenCalled()
  })

  it('shows all 7 format options in the dropdown', () => {
    render(<ExportDialog open={true} onClose={() => {}} />)
    const select = screen.getByLabelText('Export format') as HTMLSelectElement
    const options = Array.from(select.options)
    expect(options).toHaveLength(7)
    expect(options.map((o) => o.textContent)).toEqual([
      'Markdown', 'LaTeX', 'HTML', 'JSON', 'Mermaid', 'CSV', 'Obsidian Vault',
    ])
  })

  it('loads templates from the API and populates the template dropdown', async () => {
    render(<ExportDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      const select = screen.getByLabelText('Export template') as HTMLSelectElement
      // "No template" + 5 built-in templates
      expect(select.options.length).toBe(6)
    })
    expect(api.getTemplates).toHaveBeenCalled()
  })

  it('auto-fetches export content on open', async () => {
    render(<ExportDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.exportToFormat).toHaveBeenCalledWith('p1', 'g1', 'markdown', undefined)
    })
  })

  it('shows the preview content after fetching', async () => {
    render(<ExportDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('export-preview')).toHaveTextContent('CogGraph')
    })
  })

  it('re-fetches when the format changes', async () => {
    render(<ExportDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.exportToFormat).toHaveBeenCalledWith('p1', 'g1', 'markdown', undefined)
    })
    vi.mocked(api.exportToFormat).mockClear()
    fireEvent.change(screen.getByLabelText('Export format'), { target: { value: 'json' } })
    await waitFor(() => {
      expect(api.exportToFormat).toHaveBeenCalledWith('p1', 'g1', 'json', undefined)
    })
  })

  it('re-fetches when a template is selected', async () => {
    render(<ExportDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.exportToFormat).toHaveBeenCalledWith('p1', 'g1', 'markdown', undefined)
    })
    vi.mocked(api.exportToFormat).mockClear()
    fireEvent.change(screen.getByLabelText('Export template'), { target: { value: 'academic' } })
    await waitFor(() => {
      expect(api.exportToFormat).toHaveBeenCalledWith('p1', 'g1', 'markdown', 'academic')
    })
  })

  it('shows an error message when export fails', async () => {
    vi.mocked(api.exportToFormat).mockRejectedValueOnce(new Error('Graph not found'))
    render(<ExportDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('export-error')).toHaveTextContent('Graph not found')
    })
  })

  it('shows a no-graph message when no graph is loaded', () => {
    useStore.setState({ currentGraph: null })
    render(<ExportDialog open={true} onClose={() => {}} />)
    expect(screen.getByTestId('export-no-graph')).toBeInTheDocument()
    // The format dropdown should not be rendered.
    expect(screen.queryByLabelText('Export format')).not.toBeInTheDocument()
  })

  it('copy to clipboard button calls navigator.clipboard.writeText', async () => {
    const writeTextSpy = vi.fn().mockResolvedValue(undefined)
    Object.assign(navigator, { clipboard: { writeText: writeTextSpy } })
    render(<ExportDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('export-preview')).toHaveTextContent('CogGraph')
    })
    fireEvent.click(screen.getByLabelText('Copy to clipboard'))
    await waitFor(() => {
      expect(writeTextSpy).toHaveBeenCalledWith(expect.stringContaining('CogGraph'))
    })
  })

  it('download button creates an anchor element and triggers a click', async () => {
    const clickSpy = vi.fn()
    const originalCreate = document.createElement.bind(document)
    const createElementSpy = vi.spyOn(document, 'createElement').mockImplementation((tag: string) => {
      const el = originalCreate(tag)
      if (tag === 'a') {
        el.click = clickSpy
      }
      return el
    })
    render(<ExportDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('export-preview')).toHaveTextContent('CogGraph')
    })
    fireEvent.click(screen.getByLabelText('Download export'))
    expect(clickSpy).toHaveBeenCalled()
    createElementSpy.mockRestore()
  })

  it('truncates the preview to 500 characters', async () => {
    const longContent = 'A'.repeat(800)
    vi.mocked(api.exportToFormat).mockResolvedValueOnce(longContent)
    render(<ExportDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      const preview = screen.getByTestId('export-preview')
      // The preview should contain exactly 500 A's plus the truncation note.
      expect(preview.textContent?.startsWith('A'.repeat(500))).toBe(true)
      expect(preview.textContent).toContain('more characters')
    })
  })

  it('shows output directory input when Obsidian Vault is selected', async () => {
    render(<ExportDialog open={true} onClose={() => {}} />)
    // Initially the template dropdown (non-obsidian) should be visible.
    expect(screen.getByLabelText('Export template')).toBeInTheDocument()

    // Switch to Obsidian Vault.
    fireEvent.change(screen.getByLabelText('Export format'), { target: { value: 'obsidian' } })

    // The template dropdown should disappear and the output dir input appear.
    await waitFor(() => {
      expect(screen.queryByLabelText('Export template')).not.toBeInTheDocument()
      expect(screen.getByLabelText('Obsidian output directory')).toBeInTheDocument()
    })
  })

  it('calls exportToObsidian when the Export to Vault button is clicked', async () => {
    render(<ExportDialog open={true} onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Export format'), { target: { value: 'obsidian' } })

    const input = screen.getByLabelText('Obsidian output directory') as HTMLInputElement
    fireEvent.change(input, { target: { value: '/tmp/my-vault' } })

    await waitFor(() => {
      const btn = screen.getByLabelText('Export to Obsidian vault')
      expect(btn).not.toBeDisabled()
    })
    fireEvent.click(screen.getByLabelText('Export to Obsidian vault'))

    await waitFor(() => {
      expect(api.exportToObsidian).toHaveBeenCalledWith('p1', '/tmp/my-vault')
    })
    // The result message should appear.
    await waitFor(() => {
      expect(screen.getByTestId('export-obsidian-result')).toHaveTextContent(
        'Exported 3 node(s) to /tmp/vault',
      )
    })
  })

  it('disables the Export to Vault button when no output directory is entered', () => {
    render(<ExportDialog open={true} onClose={() => {}} />)
    fireEvent.change(screen.getByLabelText('Export format'), { target: { value: 'obsidian' } })
    const btn = screen.getByLabelText('Export to Obsidian vault')
    expect(btn).toBeDisabled()
  })
})

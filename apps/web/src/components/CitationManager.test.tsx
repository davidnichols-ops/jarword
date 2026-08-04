/** Tests for CitationManager — citation search, insert, save, export panel. */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { CitationManager } from './CitationManager'
import { useStore } from '../store'
import { api } from '../api/client'

// Mock the API client.
vi.mock('../api/client', () => ({
  api: {
    searchCitations: vi.fn(),
    insertCitation: vi.fn(),
    listCitations: vi.fn(),
    saveCitation: vi.fn(),
    deleteCitation: vi.fn(),
    exportCitations: vi.fn(),
  },
}))

// Mock store — keep the real zustand store but allow setState overrides.
vi.mock('../store', async () => {
  const actual = await vi.importActual<typeof import('../store')>('../store')
  return {
    ...actual,
    useStore: actual.useStore,
  }
})

// Mock toast so assertions don't depend on the toast UI.
vi.mock('../lib/toast', () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
    show: vi.fn(),
  },
}))

const SAMPLE_RESULT = {
  id: '10.1000/demo',
  title: 'Demonstration Paper on Graphs',
  authors: ['Alice Author', 'Bob Builder'],
  year: 2024,
  source: 'Journal of Demos',
  doi: '10.1000/demo',
  url: 'https://doi.org/10.1000/demo',
  abstract: 'An abstract.',
  relevance_score: 0.9,
  source_db: 'crossref',
}

const SAVED_CITATION = {
  ...SAMPLE_RESULT,
  citation_id: 'cite_0_10.1000.demo',
}

/** Build a chainable mock editor matching the TipTap chain() API. */
function makeMockEditor() {
  const chain = {
    focus: vi.fn().mockReturnThis(),
    insertContent: vi.fn().mockReturnThis(),
    run: vi.fn().mockReturnThis(),
  }
  return {
    isDestroyed: false,
    chain: vi.fn(() => chain),
    _chain: chain,
  }
}

describe('CitationManager', () => {
  beforeEach(() => {
    vi.mocked(api.searchCitations).mockResolvedValue({ query: '', source: 'all', results: [] })
    vi.mocked(api.insertCitation).mockResolvedValue({
      inserted: true,
      document_id: null,
      citation: SAVED_CITATION,
      text: 'Alice Author (2024). Demonstration Paper on Graphs.',
    })
    vi.mocked(api.listCitations).mockResolvedValue({ citations: [] })
    vi.mocked(api.saveCitation).mockResolvedValue({ saved: true, citation: SAVED_CITATION })
    vi.mocked(api.deleteCitation).mockResolvedValue({ deleted: true, citation_id: 'cite_0' })
    vi.mocked(api.exportCitations).mockResolvedValue('@article{...}')
    useStore.setState({ editor: null, currentDocument: null })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders the no-project placeholder when projectId is null', () => {
    render(<CitationManager projectId={null} />)
    expect(screen.getByTestId('citation-no-project')).toBeInTheDocument()
  })

  it('renders the search sub-tab by default', () => {
    render(<CitationManager projectId="p1" />)
    expect(screen.getByLabelText('Citation search query')).toBeInTheDocument()
    expect(screen.getByLabelText('Citation source')).toBeInTheDocument()
  })

  it('shows all 4 source options in the source dropdown', () => {
    render(<CitationManager projectId="p1" />)
    const select = screen.getByLabelText('Citation source') as HTMLSelectElement
    const labels = Array.from(select.options).map((o) => o.textContent)
    expect(labels).toEqual(['All', 'CrossRef', 'arXiv', 'Semantic Scholar'])
  })

  it('shows the search prompt before any search is performed', () => {
    render(<CitationManager projectId="p1" />)
    expect(screen.getByTestId('citation-search-prompt')).toBeInTheDocument()
  })

  it('search button calls api.searchCitations with query and source', async () => {
    render(<CitationManager projectId="p1" />)
    fireEvent.change(screen.getByLabelText('Citation search query'), { target: { value: 'graph neural' } })
    fireEvent.click(screen.getByLabelText('Search citations'))
    await waitFor(() => {
      expect(api.searchCitations).toHaveBeenCalledWith('p1', 'graph neural', 'all', 5)
    })
  })

  it('Enter key in the search box triggers a search', async () => {
    render(<CitationManager projectId="p1" />)
    fireEvent.change(screen.getByLabelText('Citation search query'), { target: { value: 'transformers' } })
    fireEvent.keyDown(screen.getByLabelText('Citation search query'), { key: 'Enter' })
    await waitFor(() => {
      expect(api.searchCitations).toHaveBeenCalledWith('p1', 'transformers', 'all', 5)
    })
  })

  it('displays search results with title, authors, year, venue, and DOI', async () => {
    vi.mocked(api.searchCitations).mockResolvedValue({
      query: 'demo',
      source: 'all',
      results: [SAMPLE_RESULT],
    })
    render(<CitationManager projectId="p1" />)
    fireEvent.change(screen.getByLabelText('Citation search query'), { target: { value: 'demo' } })
    fireEvent.click(screen.getByLabelText('Search citations'))
    await waitFor(() => {
      expect(screen.getByText('Demonstration Paper on Graphs')).toBeInTheDocument()
    })
    expect(screen.getByText(/Alice Author, Bob Builder/)).toBeInTheDocument()
    expect(screen.getByText('(2024)')).toBeInTheDocument()
    expect(screen.getByText('Journal of Demos')).toBeInTheDocument()
    expect(screen.getByTestId('citation-doi')).toHaveTextContent('10.1000/demo')
  })

  it('shows a no-results message when search returns empty', async () => {
    vi.mocked(api.searchCitations).mockResolvedValue({ query: 'xyz', source: 'all', results: [] })
    render(<CitationManager projectId="p1" />)
    fireEvent.change(screen.getByLabelText('Citation search query'), { target: { value: 'xyz' } })
    fireEvent.click(screen.getByLabelText('Search citations'))
    await waitFor(() => {
      expect(screen.getByTestId('citation-no-results')).toBeInTheDocument()
    })
  })

  it('shows an error message when search fails', async () => {
    vi.mocked(api.searchCitations).mockRejectedValueOnce(new Error('Network down'))
    render(<CitationManager projectId="p1" />)
    fireEvent.change(screen.getByLabelText('Citation search query'), { target: { value: 'x' } })
    fireEvent.click(screen.getByLabelText('Search citations'))
    await waitFor(() => {
      expect(screen.getByTestId('citation-search-error')).toHaveTextContent('Network down')
    })
  })

  it('insert button calls api.insertCitation and inserts text into the editor', async () => {
    const mockEditor = makeMockEditor()
    useStore.setState({ editor: mockEditor as never })
    vi.mocked(api.searchCitations).mockResolvedValue({
      query: 'demo',
      source: 'all',
      results: [SAMPLE_RESULT],
    })
    render(<CitationManager projectId="p1" />)
    fireEvent.change(screen.getByLabelText('Citation search query'), { target: { value: 'demo' } })
    fireEvent.click(screen.getByLabelText('Search citations'))
    await waitFor(() => {
      expect(screen.getByText('Demonstration Paper on Graphs')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByLabelText('Insert citation'))
    await waitFor(() => {
      expect(api.insertCitation).toHaveBeenCalledWith('p1', SAMPLE_RESULT, undefined, 'apa')
    })
    await waitFor(() => {
      expect(mockEditor._chain.insertContent).toHaveBeenCalledWith(
        expect.stringContaining('Demonstration Paper on Graphs'),
      )
    })
  })

  it('save button calls api.saveCitation', async () => {
    vi.mocked(api.searchCitations).mockResolvedValue({
      query: 'demo',
      source: 'all',
      results: [SAMPLE_RESULT],
    })
    render(<CitationManager projectId="p1" />)
    fireEvent.change(screen.getByLabelText('Citation search query'), { target: { value: 'demo' } })
    fireEvent.click(screen.getByLabelText('Search citations'))
    await waitFor(() => {
      expect(screen.getByText('Demonstration Paper on Graphs')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByLabelText('Save citation'))
    await waitFor(() => {
      expect(api.saveCitation).toHaveBeenCalledWith('p1', SAMPLE_RESULT)
    })
  })

  it('switching to the Saved tab calls api.listCitations', async () => {
    render(<CitationManager projectId="p1" />)
    fireEvent.click(screen.getByRole('tab', { name: /Saved/ }))
    await waitFor(() => {
      expect(api.listCitations).toHaveBeenCalledWith('p1')
    })
  })

  it('saved tab lists saved citations', async () => {
    vi.mocked(api.listCitations).mockResolvedValue({ citations: [SAVED_CITATION] })
    render(<CitationManager projectId="p1" />)
    fireEvent.click(screen.getByRole('tab', { name: /Saved/ }))
    await waitFor(() => {
      expect(screen.getByText('Demonstration Paper on Graphs')).toBeInTheDocument()
    })
    expect(screen.getByTestId('saved-citation')).toBeInTheDocument()
  })

  it('saved tab shows empty state when no citations are saved', async () => {
    vi.mocked(api.listCitations).mockResolvedValue({ citations: [] })
    render(<CitationManager projectId="p1" />)
    fireEvent.click(screen.getByRole('tab', { name: /Saved/ }))
    await waitFor(() => {
      expect(screen.getByTestId('citation-saved-empty')).toBeInTheDocument()
    })
  })

  it('delete button calls api.deleteCitation with the citation_id', async () => {
    vi.mocked(api.listCitations).mockResolvedValue({ citations: [SAVED_CITATION] })
    render(<CitationManager projectId="p1" />)
    fireEvent.click(screen.getByRole('tab', { name: /Saved/ }))
    await waitFor(() => {
      expect(screen.getByTestId('saved-citation')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByLabelText('Delete citation'))
    await waitFor(() => {
      expect(api.deleteCitation).toHaveBeenCalledWith('p1', SAVED_CITATION.citation_id)
    })
  })

  it('export format dropdown has 3 options', () => {
    render(<CitationManager projectId="p1" />)
    fireEvent.click(screen.getByRole('tab', { name: /Saved/ }))
    const select = screen.getByLabelText('Export format') as HTMLSelectElement
    const labels = Array.from(select.options).map((o) => o.textContent)
    expect(labels).toEqual(['BibTeX', 'CSL-JSON', 'Formatted (APA)'])
  })

  it('export all button calls api.exportCitations with the selected format', async () => {
    vi.mocked(api.listCitations).mockResolvedValue({ citations: [SAVED_CITATION] })
    const clickSpy = vi.fn()
    const originalCreate = document.createElement.bind(document)
    const spy = vi.spyOn(document, 'createElement').mockImplementation((tag: string) => {
      const el = originalCreate(tag)
      if (tag === 'a') el.click = clickSpy
      return el
    })
    render(<CitationManager projectId="p1" />)
    fireEvent.click(screen.getByRole('tab', { name: /Saved/ }))
    await waitFor(() => {
      expect(screen.getByTestId('saved-citation')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByLabelText('Export bibliography'))
    await waitFor(() => {
      expect(api.exportCitations).toHaveBeenCalledWith('p1', 'bibtex', undefined)
    })
    await waitFor(() => {
      expect(clickSpy).toHaveBeenCalled()
    })
    spy.mockRestore()
  })

  it('export selected button sends only the checked citation ids', async () => {
    vi.mocked(api.listCitations).mockResolvedValue({ citations: [SAVED_CITATION] })
    const clickSpy = vi.fn()
    const originalCreate = document.createElement.bind(document)
    const spy = vi.spyOn(document, 'createElement').mockImplementation((tag: string) => {
      const el = originalCreate(tag)
      if (tag === 'a') el.click = clickSpy
      return el
    })
    render(<CitationManager projectId="p1" />)
    fireEvent.click(screen.getByRole('tab', { name: /Saved/ }))
    await waitFor(() => {
      expect(screen.getByTestId('saved-citation')).toBeInTheDocument()
    })
    // Select the citation first.
    fireEvent.click(screen.getByLabelText('Select citation'))
    fireEvent.click(screen.getByLabelText('Export selected'))
    await waitFor(() => {
      expect(api.exportCitations).toHaveBeenCalledWith('p1', 'bibtex', [SAVED_CITATION.citation_id])
    })
    spy.mockRestore()
  })

  it('changing the export format updates the export call', async () => {
    vi.mocked(api.listCitations).mockResolvedValue({ citations: [SAVED_CITATION] })
    render(<CitationManager projectId="p1" />)
    fireEvent.click(screen.getByRole('tab', { name: /Saved/ }))
    await waitFor(() => {
      expect(screen.getByTestId('saved-citation')).toBeInTheDocument()
    })
    fireEvent.change(screen.getByLabelText('Export format'), { target: { value: 'csl-json' } })
    fireEvent.click(screen.getByLabelText('Export bibliography'))
    await waitFor(() => {
      expect(api.exportCitations).toHaveBeenCalledWith('p1', 'csl-json', undefined)
    })
  })
})

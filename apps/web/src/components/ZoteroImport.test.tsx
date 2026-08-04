/** Component tests for the Zotero import panel.
 *
 * Covers: credentials form, collection tree browsing, item list with
 * checkboxes, select-all, import flow, progress display, results
 * summary, sync button, error handling, and localStorage persistence.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor, act, fireEvent } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ZoteroImport } from './ZoteroImport'

// ─── Mock API client ────────────────────────────────────────────────────

const mockCollections = [
  { key: 'C1', name: 'My Collection', parent: '' },
  { key: 'C2', name: 'Sub Collection', parent: 'C1' },
]

const mockItems = [
  {
    key: 'I1',
    item_type: 'journalArticle',
    title: 'Neural Networks for Vision',
    authors: ['Smith, Alice'],
    year: '2023',
    publication: 'Nature',
    doi: '10.1/a',
    url: 'https://example.com/1',
    abstract: 'Abstract one',
    tags: ['AI'],
  },
  {
    key: 'I2',
    item_type: 'book',
    title: 'Deep Learning Fundamentals',
    authors: ['White, Carol'],
    year: '2022',
    publication: 'MIT Press',
    doi: '',
    url: '',
    abstract: '',
    tags: [],
  },
]

const { apiMock } = vi.hoisted(() => ({
  apiMock: {
    getZoteroCollections: vi.fn(),
    getZoteroItems: vi.fn(),
    importZotero: vi.fn(),
  },
}))

vi.mock('../api/client', () => ({
  api: apiMock,
}))

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
  apiMock.getZoteroCollections.mockResolvedValue({ collections: mockCollections })
  apiMock.getZoteroItems.mockResolvedValue({ items: mockItems })
  apiMock.importZotero.mockResolvedValue({ imported: 2, nodes_created: ['n1', 'n2'], errors: [] })
})

afterEach(() => {
  vi.useRealTimers()
})

// ─── Credentials form ───────────────────────────────────────────────────

describe('ZoteroImport — credentials form', () => {
  it('renders credential inputs when not connected', () => {
    render(<ZoteroImport projectId="p1" />)
    expect(screen.getByTestId('zotero-api-key-input')).toBeInTheDocument()
    expect(screen.getByTestId('zotero-library-id-input')).toBeInTheDocument()
    expect(screen.getByTestId('zotero-library-type-select')).toBeInTheDocument()
  })

  it('shows error when connecting without credentials', async () => {
    const user = userEvent.setup()
    render(<ZoteroImport projectId="p1" />)
    await user.click(screen.getByTestId('zotero-connect-btn'))
    expect(screen.getByTestId('zotero-error')).toHaveTextContent(/required/i)
  })

  it('connect button is enabled even when fields are empty (validation on click)', () => {
    render(<ZoteroImport projectId="p1" />)
    expect(screen.getByTestId('zotero-connect-btn')).toBeEnabled()
  })

  it('saves credentials to localStorage on connect', async () => {
    const user = userEvent.setup()
    render(<ZoteroImport projectId="p1" />)
    await user.type(screen.getByTestId('zotero-api-key-input'), 'my-api-key')
    await user.type(screen.getByTestId('zotero-library-id-input'), '12345')
    await user.click(screen.getByTestId('zotero-connect-btn'))
    expect(localStorage.getItem('jarword-zotero-api-key')).toBe('my-api-key')
    expect(localStorage.getItem('jarword-zotero-library-id')).toBe('12345')
  })

  it('auto-connects when credentials are already in localStorage', async () => {
    localStorage.setItem('jarword-zotero-api-key', 'saved-key')
    localStorage.setItem('jarword-zotero-library-id', '99999')
    render(<ZoteroImport projectId="p1" />)
    // Should not show the credentials form; should show the browser.
    await waitFor(() => {
      expect(screen.queryByTestId('zotero-api-key-input')).not.toBeInTheDocument()
    })
    expect(screen.getByText('Zotero Library')).toBeInTheDocument()
  })
})

// ─── Collection browser ─────────────────────────────────────────────────

describe('ZoteroImport — collection browser', () => {
  it('loads and displays collections after connecting', async () => {
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    render(<ZoteroImport projectId="p1" />)
    // Top-level collection is visible; child is hidden until expanded.
    expect(await screen.findByText('My Collection')).toBeInTheDocument()
    expect(screen.queryByText('Sub Collection')).not.toBeInTheDocument()
  })

  it('shows loading state while fetching collections', async () => {
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    let resolveCollections: (v: { collections: any[] }) => void = () => {}
    apiMock.getZoteroCollections.mockReturnValueOnce(
      new Promise((r) => {
        resolveCollections = r
      }),
    )
    render(<ZoteroImport projectId="p1" />)
    expect(screen.getByTestId('zotero-collections-loading')).toBeInTheDocument()
    await act(async () => {
      resolveCollections({ collections: mockCollections })
    })
  })

  it('expands a collection to show child collections', async () => {
    const user = userEvent.setup()
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    render(<ZoteroImport projectId="p1" />)
    await screen.findByText('My Collection')
    // Sub Collection is a child of C1 — initially hidden (C1 collapsed).
    expect(screen.queryByText('Sub Collection')).not.toBeInTheDocument()
    // Expand C1.
    const expandBtn = screen.getByLabelText('Expand')
    await user.click(expandBtn)
    await waitFor(() => {
      expect(screen.getByText('Sub Collection')).toBeInTheDocument()
    })
  })

  it('clicking a collection loads its items', async () => {
    const user = userEvent.setup()
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    render(<ZoteroImport projectId="p1" />)
    await screen.findByText('My Collection')
    await user.click(screen.getByTestId('zotero-collection-C1'))
    await waitFor(() => expect(apiMock.getZoteroItems).toHaveBeenCalled())
    expect(await screen.findByText('Neural Networks for Vision')).toBeInTheDocument()
  })

  it('shows empty state when no collections are found', async () => {
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    apiMock.getZoteroCollections.mockResolvedValueOnce({ collections: [] })
    render(<ZoteroImport projectId="p1" />)
    expect(await screen.findByTestId('zotero-collections-empty')).toBeInTheDocument()
  })
})

// ─── Item list ──────────────────────────────────────────────────────────

describe('ZoteroImport — item list', () => {
  it('selecting an item toggles its checkbox', async () => {
    const user = userEvent.setup()
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    render(<ZoteroImport projectId="p1" />)
    await screen.findByText('My Collection')
    await user.click(screen.getByTestId('zotero-collection-C1'))
    const checkbox = await screen.findByTestId('zotero-item-checkbox-I1')
    expect(checkbox).not.toBeChecked()
    await user.click(checkbox)
    expect(checkbox).toBeChecked()
    expect(screen.getByTestId('zotero-selected-count')).toHaveTextContent('1 selected')
  })

  it('select all selects then deselects all items', async () => {
    const user = userEvent.setup()
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    render(<ZoteroImport projectId="p1" />)
    await screen.findByText('My Collection')
    await user.click(screen.getByTestId('zotero-collection-C1'))
    await screen.findByText('Neural Networks for Vision')
    await user.click(screen.getByTestId('zotero-select-all'))
    expect(screen.getByTestId('zotero-item-checkbox-I1')).toBeChecked()
    expect(screen.getByTestId('zotero-item-checkbox-I2')).toBeChecked()
    expect(screen.getByTestId('zotero-selected-count')).toHaveTextContent('2 selected')
    await user.click(screen.getByTestId('zotero-select-all'))
    expect(screen.getByTestId('zotero-item-checkbox-I1')).not.toBeChecked()
  })

  it('All items button loads items without a collection filter', async () => {
    const user = userEvent.setup()
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    render(<ZoteroImport projectId="p1" />)
    await screen.findByText('My Collection')
    await user.click(screen.getByTestId('zotero-all-items'))
    await waitFor(() => {
      expect(apiMock.getZoteroItems).toHaveBeenCalledWith('p1', 'k', '1', expect.objectContaining({ collectionId: undefined }))
    })
  })
})

// ─── Import flow ────────────────────────────────────────────────────────

describe('ZoteroImport — import flow', () => {
  it('import button triggers importZotero and shows results', async () => {
    const user = userEvent.setup()
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    render(<ZoteroImport projectId="p1" />)
    await screen.findByText('My Collection')
    await user.click(screen.getByTestId('zotero-collection-C1'))
    await screen.findByText('Neural Networks for Vision')
    await user.click(screen.getByTestId('zotero-import-btn'))
    await waitFor(() => expect(apiMock.importZotero).toHaveBeenCalled())
    expect(await screen.findByTestId('zotero-results')).toBeInTheDocument()
    expect(screen.getByTestId('zotero-results-count')).toHaveTextContent('Imported 2')
  })

  it('import only selected items when checkboxes are checked', async () => {
    const user = userEvent.setup()
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    render(<ZoteroImport projectId="p1" />)
    await screen.findByText('My Collection')
    await user.click(screen.getByTestId('zotero-collection-C1'))
    await screen.findByText('Neural Networks for Vision')
    await user.click(screen.getByTestId('zotero-item-checkbox-I1'))
    await user.click(screen.getByTestId('zotero-import-btn'))
    await waitFor(() => {
      expect(apiMock.importZotero).toHaveBeenCalledWith(
        'p1',
        expect.objectContaining({ item_keys: ['I1'] }),
      )
    })
  })

  it('import button is disabled when no items are loaded', async () => {
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    render(<ZoteroImport projectId="p1" />)
    await screen.findByText('My Collection')
    expect(screen.getByTestId('zotero-import-btn')).toBeDisabled()
  })

  it('calls onImported callback after successful import', async () => {
    const user = userEvent.setup()
    const onImported = vi.fn()
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    render(<ZoteroImport projectId="p1" onImported={onImported} />)
    await screen.findByText('My Collection')
    await user.click(screen.getByTestId('zotero-collection-C1'))
    await screen.findByText('Neural Networks for Vision')
    await user.click(screen.getByTestId('zotero-import-btn'))
    await waitFor(() => expect(onImported).toHaveBeenCalled())
  })

  it('shows errors from the import result', async () => {
    const user = userEvent.setup()
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    apiMock.importZotero.mockResolvedValueOnce({
      imported: 1,
      nodes_created: ['n1'],
      errors: ['Item MISSING not found'],
    })
    render(<ZoteroImport projectId="p1" />)
    await screen.findByText('My Collection')
    await user.click(screen.getByTestId('zotero-collection-C1'))
    await screen.findByText('Neural Networks for Vision')
    await user.click(screen.getByTestId('zotero-import-btn'))
    expect(await screen.findByTestId('zotero-results-errors')).toHaveTextContent('1 error')
  })

  it('shows error message when import fails', async () => {
    const user = userEvent.setup()
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    apiMock.importZotero.mockRejectedValueOnce(new Error('server down'))
    render(<ZoteroImport projectId="p1" />)
    await screen.findByText('My Collection')
    await user.click(screen.getByTestId('zotero-collection-C1'))
    await screen.findByText('Neural Networks for Vision')
    await user.click(screen.getByTestId('zotero-import-btn'))
    expect(await screen.findByTestId('zotero-error')).toHaveTextContent('server down')
  })
})

// ─── Sync button ────────────────────────────────────────────────────────

describe('ZoteroImport — sync', () => {
  it('sync button triggers a re-import and shows sync message', async () => {
    const user = userEvent.setup()
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    render(<ZoteroImport projectId="p1" />)
    await screen.findByText('My Collection')
    await user.click(screen.getByTestId('zotero-sync-btn'))
    await waitFor(() => expect(apiMock.importZotero).toHaveBeenCalled())
    expect(await screen.findByTestId('zotero-sync-message')).toBeInTheDocument()
  })

  it('sync records last sync timestamp in localStorage', async () => {
    const user = userEvent.setup()
    localStorage.setItem('jarword-zotero-api-key', 'k')
    localStorage.setItem('jarword-zotero-library-id', '1')
    render(<ZoteroImport projectId="p1" />)
    await screen.findByText('My Collection')
    await user.click(screen.getByTestId('zotero-sync-btn'))
    await waitFor(() => expect(localStorage.getItem('jarword-zotero-last-sync')).not.toBeNull())
  })
})

// ─── Close behavior ─────────────────────────────────────────────────────

describe('ZoteroImport — close', () => {
  it('Escape key calls onClose', async () => {
    const onClose = vi.fn()
    render(<ZoteroImport projectId="p1" onClose={onClose} />)
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(onClose).toHaveBeenCalled()
  })

  it('close button calls onClose', async () => {
    const user = userEvent.setup()
    const onClose = vi.fn()
    render(<ZoteroImport projectId="p1" onClose={onClose} />)
    await user.click(screen.getByLabelText('Close'))
    expect(onClose).toHaveBeenCalled()
  })
})

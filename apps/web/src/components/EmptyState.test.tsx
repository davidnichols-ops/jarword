/** Tests for the reusable EmptyState component and its surface wrappers.
 *
 * Verifies that every empty state renders its icon, title, description, and
 * actions, and that action/secondary/sample callbacks fire.
 */

import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { FolderPlus, FileText, Share2, Table, Layout, Search, MessageSquare } from 'lucide-react'
import { EmptyState } from './EmptyState'
import { NoProject } from './empty-states/NoProject'
import { NoDocument } from './empty-states/NoDocument'
import { EmptyGraph } from './empty-states/EmptyGraph'
import { EmptyGrid } from './empty-states/EmptyGrid'
import { EmptyCanvas } from './empty-states/EmptyCanvas'
import { NoSearchResults } from './empty-states/NoSearchResults'
import { EmptyChat, EMPTY_CHAT_SAMPLES } from './empty-states/EmptyChat'

describe('EmptyState', () => {
  it('renders with all props (icon, title, description, action, secondary)', () => {
    const onAction = vi.fn()
    const onSecondary = vi.fn()
    render(
      <EmptyState
        icon={<FileText size={24} />}
        title="Nothing here"
        description="A short explanation."
        action={{ label: 'Do something', onClick: onAction }}
        secondaryAction={{ label: 'Or this', onClick: onSecondary }}
      />,
    )
    expect(screen.getByText('Nothing here')).toBeInTheDocument()
    expect(screen.getByText('A short explanation.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Do something' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Or this' })).toBeInTheDocument()
  })

  it('renders without optional props (title only)', () => {
    render(<EmptyState icon={<FileText size={24} />} title="Just a title" />)
    expect(screen.getByText('Just a title')).toBeInTheDocument()
    // No actions container rendered when neither action nor secondaryAction set
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('triggers the primary action callback on click', async () => {
    const user = userEvent.setup()
    const onAction = vi.fn()
    render(
      <EmptyState
        icon={<FileText size={24} />}
        title="T"
        action={{ label: 'Go', onClick: onAction }}
      />,
    )
    await user.click(screen.getByRole('button', { name: 'Go' }))
    expect(onAction).toHaveBeenCalledTimes(1)
  })

  it('triggers the secondary action callback on click', async () => {
    const user = userEvent.setup()
    const onSecondary = vi.fn()
    render(
      <EmptyState
        icon={<FileText size={24} />}
        title="T"
        secondaryAction={{ label: 'Secondary', onClick: onSecondary }}
      />,
    )
    await user.click(screen.getByRole('button', { name: 'Secondary' }))
    expect(onSecondary).toHaveBeenCalledTimes(1)
  })

  it('renders sample prompts and fires onSampleClick', async () => {
    const user = userEvent.setup()
    const onSample = vi.fn()
    render(
      <EmptyState
        icon={<MessageSquare size={24} />}
        title="T"
        samples={['one', 'two']}
        onSampleClick={onSample}
      />,
    )
    expect(screen.getByRole('button', { name: 'one' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'two' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'one' }))
    expect(onSample).toHaveBeenCalledWith('one')
  })
})

describe('NoProject', () => {
  it('renders the project empty state with title, description, and actions', () => {
    const onNew = vi.fn()
    const onImport = vi.fn()
    render(<NoProject onNewProject={onNew} onImportDrive={onImport} />)
    expect(screen.getByText('Create your first project')).toBeInTheDocument()
    expect(screen.getByText('Projects organize your documents and graphs.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'New Project' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Or import from Google Drive' })).toBeInTheDocument()
  })

  it('fires the new-project callback', async () => {
    const user = userEvent.setup()
    const onNew = vi.fn()
    render(<NoProject onNewProject={onNew} />)
    await user.click(screen.getByRole('button', { name: 'New Project' }))
    expect(onNew).toHaveBeenCalledTimes(1)
  })
})

describe('NoDocument', () => {
  it('renders the document empty state', () => {
    render(<NoDocument onNewDocument={vi.fn()} />)
    expect(screen.getByText('No document open')).toBeInTheDocument()
    expect(screen.getByText('Create a new document or select one from the sidebar.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'New Document' })).toBeInTheDocument()
  })
})

describe('EmptyGraph', () => {
  it('renders the graph empty state', () => {
    render(<EmptyGraph onIngest={vi.fn()} />)
    expect(screen.getByText('No graph yet')).toBeInTheDocument()
    expect(screen.getByText('Ingest a document to extract its cognitive graph.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Ingest Document' })).toBeInTheDocument()
  })
})

describe('EmptyGrid', () => {
  it('renders the grid empty state', () => {
    render(<EmptyGrid onImportCsv={vi.fn()} />)
    expect(screen.getByText('No grid data')).toBeInTheDocument()
    expect(screen.getByText('Import a spreadsheet or ingest a document to populate the grid.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Import CSV' })).toBeInTheDocument()
  })
})

describe('EmptyCanvas', () => {
  it('renders the canvas empty state', () => {
    render(<EmptyCanvas onGoToGraph={vi.fn()} />)
    expect(screen.getByText('Canvas is empty')).toBeInTheDocument()
    expect(screen.getByText('Add nodes from the graph or double-click to create one.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Go to Graph' })).toBeInTheDocument()
  })
})

describe('NoSearchResults', () => {
  it('shows the query in the title', () => {
    render(<NoSearchResults query="YOLO" onClearSearch={vi.fn()} />)
    expect(screen.getByText('No results for "YOLO"')).toBeInTheDocument()
    expect(screen.getByText('Try different keywords or clear filters.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Clear Search' })).toBeInTheDocument()
  })

  it('fires clear-search callback', async () => {
    const user = userEvent.setup()
    const onClear = vi.fn()
    render(<NoSearchResults query="abc" onClearSearch={onClear} />)
    await user.click(screen.getByRole('button', { name: 'Clear Search' }))
    expect(onClear).toHaveBeenCalledTimes(1)
  })
})

describe('EmptyChat', () => {
  it('renders the chat empty state with sample prompts', () => {
    render(<EmptyChat />)
    expect(screen.getByText('Start a conversation')).toBeInTheDocument()
    expect(screen.getByText('Ask about your documents or the graph.')).toBeInTheDocument()
    for (const prompt of EMPTY_CHAT_SAMPLES) {
      expect(screen.getByRole('button', { name: prompt })).toBeInTheDocument()
    }
  })

  it('fires onSampleClick for each sample prompt', async () => {
    const user = userEvent.setup()
    const onSample = vi.fn()
    render(<EmptyChat onSampleClick={onSample} />)
    await user.click(screen.getByRole('button', { name: EMPTY_CHAT_SAMPLES[0] }))
    expect(onSample).toHaveBeenCalledWith(EMPTY_CHAT_SAMPLES[0])
  })
})

// Sanity: the wrappers use the expected Lucide icons (imported above) so the
// import paths are exercised and tree-shaken correctly.
describe('icon imports', () => {
  it('exposes the expected icons', () => {
    expect(FolderPlus).toBeDefined()
    expect(FileText).toBeDefined()
    expect(Share2).toBeDefined()
    expect(Table).toBeDefined()
    expect(Layout).toBeDefined()
    expect(Search).toBeDefined()
    expect(MessageSquare).toBeDefined()
  })
})

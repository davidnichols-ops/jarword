/** Tests for CommandPalette — Cmd+K command palette. */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { render, screen, fireEvent, act } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useStore } from '../store'
import { CommandPalette, loadRecent } from './CommandPalette'
import type { Document } from '../types'

/** Helper: fire a Cmd+K / Ctrl+K keydown on window. */
function pressCmdK() {
  fireEvent.keyDown(window, { key: 'k', metaKey: true })
}

function pressCtrlK() {
  fireEvent.keyDown(window, { key: 'k', ctrlKey: true })
}

function pressEscape() {
  fireEvent.keyDown(window, { key: 'Escape' })
}

function makeDoc(overrides: Partial<Document> = {}): Document {
  return {
    id: 'd1',
    project_id: 'p1',
    filename: 'notes.md',
    format: 'markdown',
    content: 'hello world',
    chunks: [],
    created_at: '2026-01-01',
    lossy: false,
    ...overrides,
  }
}

describe('CommandPalette', () => {
  beforeEach(() => {
    localStorage.clear()
    useStore.setState({
      view: 'document',
      documents: [],
      currentProject: { id: 'p1', name: 'Test', path: '/tmp/test', created_at: '2026-01-01' },
      theme: 'dark',
      userLevel: 'intermediate',
      currentGraph: null,
      graphVersions: [],
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('is closed by default', () => {
    render(<CommandPalette />)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('opens when Cmd+K is pressed', () => {
    render(<CommandPalette />)
    pressCmdK()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-label', 'Command palette')
  })

  it('opens when Ctrl+K is pressed (Windows)', () => {
    render(<CommandPalette />)
    pressCtrlK()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('toggles closed when Cmd+K is pressed again', () => {
    render(<CommandPalette />)
    pressCmdK()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    pressCmdK()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('closes on Escape', () => {
    render(<CommandPalette />)
    pressCmdK()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    pressEscape()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('closes when clicking the overlay (outside the modal)', () => {
    render(<CommandPalette />)
    pressCmdK()
    const overlay = screen.getByRole('dialog')
    // Click the overlay itself (not a child)
    fireEvent.click(overlay)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('shows all command groups', () => {
    render(<CommandPalette />)
    pressCmdK()
    expect(screen.getByText('Navigation')).toBeInTheDocument()
    expect(screen.getByText('Creation')).toBeInTheDocument()
    expect(screen.getByText('Actions')).toBeInTheDocument()
    expect(screen.getByText('Settings')).toBeInTheDocument()
  })

  it('lists the navigation commands', () => {
    render(<CommandPalette />)
    pressCmdK()
    expect(screen.getByText('Go to Document')).toBeInTheDocument()
    expect(screen.getByText('Go to Graph')).toBeInTheDocument()
    expect(screen.getByText('Go to Grid')).toBeInTheDocument()
    expect(screen.getByText('Go to Canvas')).toBeInTheDocument()
  })

  it('fuzzy search filters results', async () => {
    const user = userEvent.setup()
    render(<CommandPalette />)
    pressCmdK()
    const input = screen.getByRole('combobox')
    await user.type(input, 'graph')
    // "Go to Graph" should still be present; "Go to Document" should be filtered out
    expect(screen.getByText('Go to Graph')).toBeInTheDocument()
    expect(screen.queryByText('Go to Document')).not.toBeInTheDocument()
  })

  it('shows an empty state when no results match', async () => {
    const user = userEvent.setup()
    render(<CommandPalette />)
    pressCmdK()
    const input = screen.getByRole('combobox')
    await user.type(input, 'zzzzzzzzzz')
    expect(screen.getByText('No results found.')).toBeInTheDocument()
  })

  it('Enter on the selected command executes it (switches view to graph)', async () => {
    const user = userEvent.setup()
    render(<CommandPalette />)
    pressCmdK()
    const input = screen.getByRole('combobox')
    await user.type(input, 'go to graph')
    // cmdk auto-selects the first matching item; Enter runs it
    fireEvent.keyDown(input, { key: 'Enter' })
    expect(useStore.getState().view).toBe('graph')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('Arrow Down then Enter executes the next command', async () => {
    const user = userEvent.setup()
    render(<CommandPalette />)
    pressCmdK()
    const input = screen.getByRole('combobox')
    // Clear search so all items are visible, starting at the first item
    await user.clear(input)
    // Move down a few times then Enter — should run whichever is selected
    fireEvent.keyDown(input, { key: 'ArrowDown' })
    fireEvent.keyDown(input, { key: 'ArrowDown' })
    fireEvent.keyDown(input, { key: 'Enter' })
    // Palette closes after executing (regardless of which command ran)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('Toggle Theme command changes the theme', async () => {
    const user = userEvent.setup()
    render(<CommandPalette />)
    pressCmdK()
    const input = screen.getByRole('combobox')
    await user.type(input, 'toggle theme')
    fireEvent.keyDown(input, { key: 'Enter' })
    expect(useStore.getState().theme).toBe('light')
  })

  it('records executed commands as recent items in localStorage', async () => {
    const user = userEvent.setup()
    render(<CommandPalette />)
    pressCmdK()
    const input = screen.getByRole('combobox')
    await user.type(input, 'go to graph')
    fireEvent.keyDown(input, { key: 'Enter' })
    const recent = loadRecent()
    expect(recent.length).toBeGreaterThan(0)
    expect(recent[0].label).toBe('Go to Graph')
  })

  it('shows the Recent group when there are recent items and search is empty', () => {
    // Seed recent items directly in localStorage
    localStorage.setItem(
      'jarword-command-recent',
      JSON.stringify([{ id: 'nav-graph', label: 'Go to Graph', commandId: 'nav-graph' }])
    )
    render(<CommandPalette />)
    pressCmdK()
    // The Recent group heading is rendered in a div with cmdk-group-heading
    const headings = screen.getAllByText('Recent')
    expect(headings.length).toBeGreaterThanOrEqual(1)
    expect(headings.some((el) => el.getAttribute('cmdk-group-heading') === '')).toBe(true)
  })

  it('does not show the Recent group when there are no recent items', () => {
    render(<CommandPalette />)
    pressCmdK()
    expect(screen.queryByText('Recent')).not.toBeInTheDocument()
  })

  it('document search shows matching documents from the store', () => {
    useStore.setState({
      documents: [
        makeDoc({ id: 'd1', filename: 'architecture.md' }),
        makeDoc({ id: 'd2', filename: 'roadmap.md' }),
      ],
    })
    render(<CommandPalette />)
    pressCmdK()
    expect(screen.getByText('architecture.md')).toBeInTheDocument()
    expect(screen.getByText('roadmap.md')).toBeInTheDocument()
    expect(screen.getByText('Documents')).toBeInTheDocument()
  })

  it('document fuzzy search filters by filename', async () => {
    const user = userEvent.setup()
    useStore.setState({
      documents: [
        makeDoc({ id: 'd1', filename: 'architecture.md' }),
        makeDoc({ id: 'd2', filename: 'roadmap.md' }),
      ],
    })
    render(<CommandPalette />)
    pressCmdK()
    const input = screen.getByRole('combobox')
    await user.type(input, 'roadmap')
    expect(screen.getByText('roadmap.md')).toBeInTheDocument()
    expect(screen.queryByText('architecture.md')).not.toBeInTheDocument()
  })

  it('selecting a document switches to the document view', async () => {
    useStore.setState({
      view: 'graph',
      documents: [makeDoc({ id: 'd1', filename: 'notes.md' })],
    })
    render(<CommandPalette />)
    pressCmdK()
    // Click the document item directly
    fireEvent.click(screen.getByText('notes.md'))
    expect(useStore.getState().view).toBe('document')
  })

  it('has ARIA roles: dialog, combobox, listbox, options', () => {
    render(<CommandPalette />)
    pressCmdK()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByRole('combobox')).toBeInTheDocument()
    expect(screen.getByRole('listbox')).toBeInTheDocument()
    // Each command item is an option
    expect(screen.getAllByRole('option').length).toBeGreaterThan(0)
  })

  it('the dialog is marked aria-modal', () => {
    render(<CommandPalette />)
    pressCmdK()
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-modal', 'true')
  })

  it('Keyboard Shortcuts command dispatches the open-help event', async () => {
    const user = userEvent.setup()
    const spy = vi.fn()
    window.addEventListener('jarword:open-keyboard-help', spy)
    render(<CommandPalette />)
    pressCmdK()
    const input = screen.getByRole('combobox')
    await user.type(input, 'keyboard shortcuts')
    fireEvent.keyDown(input, { key: 'Enter' })
    expect(spy).toHaveBeenCalled()
    window.removeEventListener('jarword:open-keyboard-help', spy)
  })

  it('Undo command calls the store undo action', async () => {
    const user = userEvent.setup()
    const undoSpy = vi.fn().mockResolvedValue(undefined)
    useStore.setState({ undo: undoSpy })
    render(<CommandPalette />)
    pressCmdK()
    const input = screen.getByRole('combobox')
    await user.type(input, 'undo')
    // Click the Undo option directly (cmdk fuzzy match may rank other items first)
    const undoOption = screen.getAllByRole('option').find((o) => o.textContent?.includes('Undo'))
    expect(undoOption).toBeTruthy()
    fireEvent.click(undoOption!)
    expect(undoSpy).toHaveBeenCalled()
  })

  it('Redo command calls the store redo action', async () => {
    const user = userEvent.setup()
    const redoSpy = vi.fn().mockResolvedValue(undefined)
    useStore.setState({ redo: redoSpy })
    render(<CommandPalette />)
    pressCmdK()
    const input = screen.getByRole('combobox')
    await user.type(input, 'redo')
    // Click the Redo option directly (cmdk fuzzy match may rank other items first)
    const redoOption = screen.getAllByRole('option').find((o) => o.textContent?.includes('Redo'))
    expect(redoOption).toBeTruthy()
    fireEvent.click(redoOption!)
    expect(redoSpy).toHaveBeenCalled()
  })
})

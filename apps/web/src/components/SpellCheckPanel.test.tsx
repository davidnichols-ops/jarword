/** Component tests for SpellCheckPanel — graph-aware spell/grammar checker.
 *
 * Verifies: empty state, summary display, error grouping by type, error
 * item rendering (word, context, line, suggestions), suggestion click
 * replacement, Ignore / Ignore All / Add to dictionary, re-check button,
 * and error states.
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { SpellCheckPanel } from './SpellCheckPanel'
import { useStore } from '../store'
import type { SpellcheckResult } from '../api/client'

// Mock the API client
const spellcheckMock = vi.fn()
vi.mock('../api/client', () => ({
  api: {
    spellcheck: (...args: unknown[]) => spellcheckMock(...args),
  },
}))

function makeResult(overrides: Partial<SpellcheckResult> = {}): SpellcheckResult {
  return {
    errors: [
      {
        word: 'teh',
        line: 1,
        column: 5,
        context: '…over teh lazy…',
        suggestions: ['the'],
        type: 'spelling',
        char_start: 4,
        char_end: 7,
      },
      {
        word: 'recieve',
        line: 2,
        column: 1,
        context: '…I recieve the…',
        suggestions: ['receive'],
        type: 'spelling',
        char_start: 10,
        char_end: 17,
      },
      {
        word: '  ',
        line: 3,
        column: 1,
        context: '…Hello  world…',
        suggestions: [' '],
        type: 'grammar',
        char_start: 20,
        char_end: 22,
      },
    ],
    summary: { errors: 2, grammar: 1 },
    ...overrides,
  }
}

describe('SpellCheckPanel', () => {
  beforeEach(() => {
    spellcheckMock.mockReset()
    spellcheckMock.mockResolvedValue(makeResult())
    useStore.setState({
      currentProject: { id: 'p1', name: 'Test', path: '/tmp', created_at: '2026-01-01' },
      currentDocument: {
        id: 'd1',
        project_id: 'p1',
        filename: 'test.md',
        format: 'md',
        content: 'some text',
        chunks: [],
        created_at: '2026-01-01',
      } as any,
      editor: null,
    })
  })

  it('renders the panel heading', async () => {
    render(<SpellCheckPanel />)
    expect(screen.getByText('Spell Check')).toBeInTheDocument()
  })

  it('shows empty state when no project/document is loaded', () => {
    useStore.setState({ currentProject: null, currentDocument: null })
    render(<SpellCheckPanel />)
    expect(screen.getByText('No document loaded')).toBeInTheDocument()
  })

  it('auto-runs a check on mount and shows the summary', async () => {
    render(<SpellCheckPanel />)
    await waitFor(() => {
      expect(spellcheckMock).toHaveBeenCalledWith('p1', 'd1', 'some text')
    })
    await waitFor(() => {
      expect(screen.getByText(/spelling error/i)).toBeInTheDocument()
    })
    expect(screen.getByText('2')).toBeInTheDocument() // spelling count
  })

  it('groups errors by type (Spelling and Grammar)', async () => {
    render(<SpellCheckPanel />)
    await waitFor(() => {
      expect(screen.getByText(/Spelling \(2\)/i)).toBeInTheDocument()
    })
    expect(screen.getByText(/Grammar \(1\)/i)).toBeInTheDocument()
  })

  it('renders each error word and line number', async () => {
    render(<SpellCheckPanel />)
    await waitFor(() => {
      expect(screen.getByText('teh')).toBeInTheDocument()
    })
    expect(screen.getByText('recieve')).toBeInTheDocument()
    expect(screen.getByText(/Line 1, Col 5/i)).toBeInTheDocument()
    expect(screen.getByText(/Line 2, Col 1/i)).toBeInTheDocument()
  })

  it('renders context text for errors', async () => {
    render(<SpellCheckPanel />)
    await waitFor(() => {
      expect(screen.getByText('…over teh lazy…')).toBeInTheDocument()
    })
  })

  it('renders suggestion buttons that are clickable', async () => {
    const user = userEvent.setup()
    render(<SpellCheckPanel />)
    await waitFor(() => {
      expect(screen.getByText('the')).toBeInTheDocument()
    })
    await user.click(screen.getByText('the'))
    // No crash — the editor is null so replace is a no-op.
    expect(spellcheckMock).toHaveBeenCalled()
  })

  it('Ignore button removes a single error from the list', async () => {
    const user = userEvent.setup()
    render(<SpellCheckPanel />)
    await waitFor(() => {
      expect(screen.getByText('teh', { selector: '.spellcheck-error-word' })).toBeInTheDocument()
    })
    const ignoreButtons = screen.getAllByRole('button', { name: 'Ignore' })
    await user.click(ignoreButtons[0])
    await waitFor(() => {
      expect(screen.queryByText('teh', { selector: '.spellcheck-error-word' })).not.toBeInTheDocument()
    })
    // Other errors remain.
    expect(screen.getByText('recieve')).toBeInTheDocument()
  })

  it('Ignore All button removes all errors with the same word', async () => {
    const user = userEvent.setup()
    spellcheckMock.mockResolvedValue({
      errors: [
        { word: 'teh', line: 1, column: 1, context: '…teh…', suggestions: ['the'], type: 'spelling', char_start: 0, char_end: 3 },
        { word: 'teh', line: 2, column: 1, context: '…teh…', suggestions: ['the'], type: 'spelling', char_start: 5, char_end: 8 },
        { word: 'recieve', line: 3, column: 1, context: '…recieve…', suggestions: ['receive'], type: 'spelling', char_start: 10, char_end: 17 },
      ],
      summary: { errors: 3, grammar: 0 },
    })
    render(<SpellCheckPanel />)
    await waitFor(() => {
      // Two error items with word "teh" (the word span, not the context).
      expect(screen.getAllByText('teh', { selector: '.spellcheck-error-word' }).length).toBe(2)
    })
    const ignoreAllButtons = screen.getAllByRole('button', { name: 'Ignore All' })
    await user.click(ignoreAllButtons[0])
    await waitFor(() => {
      expect(screen.queryAllByText('teh', { selector: '.spellcheck-error-word' }).length).toBe(0)
    })
    expect(screen.getByText('recieve')).toBeInTheDocument()
  })

  it('Add to Dict button removes the word from the list', async () => {
    const user = userEvent.setup()
    render(<SpellCheckPanel />)
    await waitFor(() => {
      expect(screen.getByText('teh', { selector: '.spellcheck-error-word' })).toBeInTheDocument()
    })
    const addButtons = screen.getAllByRole('button', { name: 'Add to Dict' })
    await user.click(addButtons[0])
    await waitFor(() => {
      expect(screen.queryByText('teh', { selector: '.spellcheck-error-word' })).not.toBeInTheDocument()
    })
  })

  it('Re-check button re-invokes the spellcheck API', async () => {
    const user = userEvent.setup()
    render(<SpellCheckPanel />)
    await waitFor(() => {
      expect(spellcheckMock).toHaveBeenCalledTimes(1)
    })
    await user.click(screen.getByRole('button', { name: 'Re-run spell check' }))
    await waitFor(() => {
      expect(spellcheckMock).toHaveBeenCalledTimes(2)
    })
  })

  it('shows "No errors found" when the result has no errors', async () => {
    spellcheckMock.mockResolvedValue({ errors: [], summary: { errors: 0, grammar: 0 } })
    render(<SpellCheckPanel />)
    await waitFor(() => {
      expect(screen.getByText('No errors found!')).toBeInTheDocument()
    })
  })

  it('shows an error banner when the API call fails', async () => {
    spellcheckMock.mockRejectedValue(new Error('Network down'))
    render(<SpellCheckPanel />)
    await waitFor(() => {
      expect(screen.getByText('Network down')).toBeInTheDocument()
    })
  })

  it('updates summary counts after ignoring errors', async () => {
    const user = userEvent.setup()
    render(<SpellCheckPanel />)
    await waitFor(() => {
      expect(screen.getByText(/Spelling \(2\)/i)).toBeInTheDocument()
    })
    // Ignore one spelling error.
    const ignoreButtons = screen.getAllByRole('button', { name: 'Ignore' })
    await user.click(ignoreButtons[0])
    await waitFor(() => {
      expect(screen.getByText(/Spelling \(1\)/i)).toBeInTheDocument()
    })
  })

  it('resets state when the document changes', async () => {
    const { rerender } = render(<SpellCheckPanel />)
    await waitFor(() => {
      expect(screen.getByText('teh', { selector: '.spellcheck-error-word' })).toBeInTheDocument()
    })
    // Change the document.
    useStore.setState({
      currentDocument: {
        id: 'd2',
        project_id: 'p1',
        filename: 'other.md',
        format: 'md',
        content: 'other',
        chunks: [],
        created_at: '2026-01-02',
      } as any,
    })
    spellcheckMock.mockResolvedValue({ errors: [], summary: { errors: 0, grammar: 0 } })
    rerender(<SpellCheckPanel />)
    await waitFor(() => {
      expect(spellcheckMock).toHaveBeenCalledWith('p1', 'd2', 'other')
    })
  })
})

/** Component tests for FormulaBar — verifies the cell reference display,
 * formula input, autocomplete (functions + cell refs), live preview, error
 * display, and help overlay.
 */

import { describe, it, expect, beforeEach, vi, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { FormulaBar } from './FormulaBar'

// Mock global.fetch so the real api client doesn't hit the network.
// This preserves all module exports (FORMULA_FUNCTIONS, parseCellId, etc.)
const fetchMock = vi.fn()

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

/** Helper: make fetch resolve to a JSON body. */
function mockFetchResponse(body: unknown) {
  fetchMock.mockResolvedValue({
    ok: true,
    headers: { get: () => 'application/json' },
    json: async () => body,
    text: async () => String(body),
  })
}

describe('FormulaBar — rendering', () => {
  it('renders the cell reference display with the provided cellRef', () => {
    render(
      <FormulaBar cellRef="A1" value="" onCommit={vi.fn()} projectId="p1" />,
    )
    const cellInput = screen.getByLabelText('Cell reference') as HTMLInputElement
    expect(cellInput.value).toBe('A1')
  })

  it('renders the formula input with the provided value', () => {
    render(
      <FormulaBar cellRef="A1" value="=SUM(A1:A3)" onCommit={vi.fn()} projectId="p1" />,
    )
    const input = screen.getByLabelText('Formula input') as HTMLInputElement
    expect(input.value).toBe('=SUM(A1:A3)')
  })

  it('renders the fx icon with a Formula title', () => {
    render(<FormulaBar cellRef="A1" value="" onCommit={vi.fn()} projectId="p1" />)
    expect(screen.getByTitle('Formula')).toBeInTheDocument()
  })

  it('renders the formula help button', () => {
    render(<FormulaBar cellRef="A1" value="" onCommit={vi.fn()} projectId="p1" />)
    expect(screen.getByLabelText('Formula help')).toBeInTheDocument()
  })
})

describe('FormulaBar — help overlay', () => {
  it('opens the help overlay when the help button is clicked', async () => {
    const user = userEvent.setup()
    render(<FormulaBar cellRef="A1" value="" onCommit={vi.fn()} projectId="p1" />)
    await user.click(screen.getByLabelText('Formula help'))
    expect(screen.getByRole('dialog', { name: 'Formula help' })).toBeInTheDocument()
  })

  it('shows formula function names in the help overlay', async () => {
    const user = userEvent.setup()
    render(<FormulaBar cellRef="A1" value="" onCommit={vi.fn()} projectId="p1" />)
    await user.click(screen.getByLabelText('Formula help'))
    expect(screen.getByText('SUM')).toBeInTheDocument()
    expect(screen.getByText('CONCAT')).toBeInTheDocument()
    expect(screen.getByText('LLM')).toBeInTheDocument()
  })

  it('closes the help overlay when the close button is clicked', async () => {
    const user = userEvent.setup()
    render(<FormulaBar cellRef="A1" value="" onCommit={vi.fn()} projectId="p1" />)
    await user.click(screen.getByLabelText('Formula help'))
    const closeBtn = screen.getByLabelText('Close formula help')
    await user.click(closeBtn)
    expect(screen.queryByRole('dialog', { name: 'Formula help' })).not.toBeInTheDocument()
  })
})

describe('FormulaBar — commit', () => {
  it('calls onCommit with the formula when Enter is pressed', () => {
    const onCommit = vi.fn()
    render(<FormulaBar cellRef="A1" value="" onCommit={onCommit} projectId="p1" />)
    const input = screen.getByLabelText('Formula input')
    fireEvent.change(input, { target: { value: '=1+2' } })
    fireEvent.keyDown(input, { key: 'Enter' })
    expect(onCommit).toHaveBeenCalledWith('=1+2')
  })
})

describe('FormulaBar — live preview', () => {
  it('shows a numeric result preview after debounce', async () => {
    mockFetchResponse({ result: 42, error: null, type: 'number' })
    render(<FormulaBar cellRef="A1" value="=6*7" onCommit={vi.fn()} projectId="p1" />)
    await waitFor(() => {
      expect(screen.getByText('42')).toBeInTheDocument()
    })
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('shows an error token when the result type is error', async () => {
    mockFetchResponse({
      result: null,
      error: 'Unknown function: BOGUS',
      type: 'error',
    })
    render(<FormulaBar cellRef="A1" value="=BOGUS(1)" onCommit={vi.fn()} projectId="p1" />)
    await waitFor(() => {
      expect(screen.getByText('#ERROR')).toBeInTheDocument()
    })
  })

  it('shows #VALUE for arithmetic errors', async () => {
    mockFetchResponse({
      result: null,
      error: 'Arithmetic error: division by zero',
      type: 'error',
    })
    render(<FormulaBar cellRef="A1" value="=1/0" onCommit={vi.fn()} projectId="p1" />)
    await waitFor(() => {
      expect(screen.getByText('#VALUE')).toBeInTheDocument()
    })
  })

  it('does not call the API when no projectId is provided', () => {
    render(<FormulaBar cellRef="A1" value="=1+1" onCommit={vi.fn()} />)
    // Give any pending timers a chance to fire (they shouldn't).
    expect(fetchMock).not.toHaveBeenCalled()
  })
})

describe('FormulaBar — autocomplete', () => {
  it('shows function suggestions when typing a function name', async () => {
    const user = userEvent.setup()
    render(<FormulaBar cellRef="A1" value="=" onCommit={vi.fn()} projectId="p1" />)
    const input = screen.getByLabelText('Formula input')
    await user.type(input, 'SU')
    const listbox = screen.getByRole('listbox')
    expect(listbox).toBeInTheDocument()
    expect(screen.getByText('SUM')).toBeInTheDocument()
  })

  it('shows cell-reference suggestions when typing a column letter', async () => {
    const user = userEvent.setup()
    render(
      <FormulaBar
        cellRef="A1"
        value="="
        onCommit={vi.fn()}
        projectId="p1"
        availableCellRefs={['A1', 'A2', 'A3', 'B1']}
      />,
    )
    const input = screen.getByLabelText('Formula input')
    await user.type(input, 'A')
    const listbox = screen.getByRole('listbox')
    expect(listbox).toBeInTheDocument()
    expect(screen.getByText('A1')).toBeInTheDocument()
    expect(screen.getByText('A2')).toBeInTheDocument()
    expect(screen.getByText('A3')).toBeInTheDocument()
  })

  it('applies a function suggestion on Tab', async () => {
    const user = userEvent.setup()
    render(<FormulaBar cellRef="A1" value="=" onCommit={vi.fn()} projectId="p1" />)
    const input = screen.getByLabelText('Formula input') as HTMLInputElement
    await user.type(input, 'SU')
    expect(screen.getByText('SUM')).toBeInTheDocument()
    await user.keyboard('{Tab}')
    expect(input.value).toContain('SUM')
  })

  it('applies a cell-ref suggestion on Enter', async () => {
    const user = userEvent.setup()
    render(
      <FormulaBar
        cellRef="A1"
        value="="
        onCommit={vi.fn()}
        projectId="p1"
        availableCellRefs={['A1', 'A2']}
      />,
    )
    const input = screen.getByLabelText('Formula input') as HTMLInputElement
    await user.type(input, 'A')
    expect(screen.getByText('A1')).toBeInTheDocument()
    await user.keyboard('{Enter}')
    expect(input.value).toContain('A1')
  })
})

describe('FormulaBar — cell reference navigation', () => {
  it('calls onCellRefChange when a valid cell ref is entered', () => {
    const onCellRefChange = vi.fn()
    render(
      <FormulaBar
        cellRef="A1"
        value=""
        onCommit={vi.fn()}
        projectId="p1"
        onCellRefChange={onCellRefChange}
      />,
    )
    const cellInput = screen.getByLabelText('Cell reference')
    fireEvent.change(cellInput, { target: { value: 'B3' } })
    fireEvent.keyDown(cellInput, { key: 'Enter' })
    expect(onCellRefChange).toHaveBeenCalledWith('B3')
  })

  it('does not call onCellRefChange for an invalid cell ref', () => {
    const onCellRefChange = vi.fn()
    render(
      <FormulaBar
        cellRef="A1"
        value=""
        onCommit={vi.fn()}
        projectId="p1"
        onCellRefChange={onCellRefChange}
      />,
    )
    const cellInput = screen.getByLabelText('Cell reference')
    fireEvent.change(cellInput, { target: { value: 'xyz' } })
    fireEvent.keyDown(cellInput, { key: 'Enter' })
    expect(onCellRefChange).not.toHaveBeenCalled()
  })
})

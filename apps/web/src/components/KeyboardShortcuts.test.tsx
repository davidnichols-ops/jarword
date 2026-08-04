/** Tests for KeyboardShortcuts — ? overlay with grouped, platform-aware shortcuts. */

import { describe, it, expect, afterEach, vi } from 'vitest'
import { render, screen, fireEvent, act } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { KeyboardShortcuts, isMacPlatform } from './KeyboardShortcuts'

/** Helper: fire a `?` keydown on window. */
function pressQuestionMark() {
  fireEvent.keyDown(window, { key: '?', shiftKey: true })
}

/** Helper: fire Shift+/ (some browsers report `/` with shiftKey). */
function pressShiftSlash() {
  fireEvent.keyDown(window, { key: '/', shiftKey: true })
}

function pressEscape() {
  fireEvent.keyDown(window, { key: 'Escape' })
}

describe('KeyboardShortcuts', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    // Ensure body is cleared of focused inputs between tests
    if (document.activeElement instanceof HTMLElement) {
      document.activeElement.blur()
    }
  })

  it('does not render by default', () => {
    render(<KeyboardShortcuts isMac />)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('opens when ? is pressed', () => {
    render(<KeyboardShortcuts isMac />)
    pressQuestionMark()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-label', 'Keyboard shortcuts')
  })

  it('opens when Shift+/ is pressed', () => {
    render(<KeyboardShortcuts isMac />)
    pressShiftSlash()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('closes on Escape', () => {
    render(<KeyboardShortcuts isMac />)
    pressQuestionMark()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    pressEscape()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('does not open when typing in an input', () => {
    render(<KeyboardShortcuts isMac />)
    const input = document.createElement('input')
    document.body.appendChild(input)
    input.focus()
    pressQuestionMark()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    document.body.removeChild(input)
  })

  it('does not open when typing in a textarea', () => {
    render(<KeyboardShortcuts isMac />)
    const ta = document.createElement('textarea')
    document.body.appendChild(ta)
    ta.focus()
    pressQuestionMark()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    document.body.removeChild(ta)
  })

  it('does not open when focus is in a contenteditable element', () => {
    render(<KeyboardShortcuts isMac />)
    const div = document.createElement('div')
    div.setAttribute('contenteditable', 'true')
    div.tabIndex = 0 // jsdom needs tabIndex to actually focus non-form elements
    document.body.appendChild(div)
    div.focus()
    expect(document.activeElement).toBe(div)
    pressQuestionMark()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    document.body.removeChild(div)
  })

  it('shows all category groups', () => {
    render(<KeyboardShortcuts isMac />)
    pressQuestionMark()
    expect(screen.getByText('Navigation')).toBeInTheDocument()
    expect(screen.getByText('Editor')).toBeInTheDocument()
    expect(screen.getByText('Graph')).toBeInTheDocument()
    expect(screen.getByText('View')).toBeInTheDocument()
    expect(screen.getByText('Actions')).toBeInTheDocument()
  })

  it('lists documented shortcuts', () => {
    render(<KeyboardShortcuts isMac />)
    pressQuestionMark()
    expect(screen.getByText('Command Palette')).toBeInTheDocument()
    expect(screen.getByText('Bold')).toBeInTheDocument()
    expect(screen.getByText('Focus selected node')).toBeInTheDocument()
    expect(screen.getByText('Toggle Sidebar')).toBeInTheDocument()
    expect(screen.getByText('Save')).toBeInTheDocument()
  })

  it('search filters shortcuts by description', async () => {
    const user = userEvent.setup()
    render(<KeyboardShortcuts isMac />)
    pressQuestionMark()
    const input = screen.getByRole('textbox', { name: 'Search shortcuts' })
    await user.type(input, 'bold')
    expect(screen.getByText('Bold')).toBeInTheDocument()
    // "Save" should be filtered out
    expect(screen.queryByText('Save')).not.toBeInTheDocument()
    // Only the Editor group should remain
    expect(screen.getByText('Editor')).toBeInTheDocument()
    expect(screen.queryByText('Actions')).not.toBeInTheDocument()
  })

  it('search filters shortcuts by key combo', async () => {
    const user = userEvent.setup()
    render(<KeyboardShortcuts isMac />)
    pressQuestionMark()
    const input = screen.getByRole('textbox', { name: 'Search shortcuts' })
    // "save" description contains "s"; search by the key token instead
    await user.type(input, 'ctrl')
    // On the Mac variant, no shortcut renders "ctrl", so nothing matches
    expect(screen.queryByText('Save')).not.toBeInTheDocument()
  })

  it('shows an empty state when no shortcuts match', async () => {
    const user = userEvent.setup()
    render(<KeyboardShortcuts isMac />)
    pressQuestionMark()
    const input = screen.getByRole('textbox', { name: 'Search shortcuts' })
    await user.type(input, 'zzzzzzzzzz')
    expect(screen.getByText(/No shortcuts match/)).toBeInTheDocument()
  })

  it('shows ⌘ on Mac for the platform modifier', () => {
    render(<KeyboardShortcuts isMac />)
    pressQuestionMark()
    expect(screen.getAllByText('⌘').length).toBeGreaterThan(0)
    expect(screen.queryAllByText('Ctrl')).toHaveLength(0)
  })

  it('shows Ctrl on Windows/Linux for the platform modifier', () => {
    render(<KeyboardShortcuts isMac={false} />)
    pressQuestionMark()
    expect(screen.getAllByText('Ctrl').length).toBeGreaterThan(0)
    expect(screen.queryAllByText('⌘')).toHaveLength(0)
  })

  it('closes when clicking the overlay (outside the modal)', () => {
    render(<KeyboardShortcuts isMac />)
    pressQuestionMark()
    const overlay = screen.getByRole('dialog')
    fireEvent.click(overlay)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('does not close when clicking inside the modal', () => {
    render(<KeyboardShortcuts isMac />)
    pressQuestionMark()
    const title = screen.getByText('Keyboard Shortcuts')
    fireEvent.click(title)
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('opens via the jarword:open-keyboard-help custom event', () => {
    render(<KeyboardShortcuts isMac />)
    act(() => {
      window.dispatchEvent(new CustomEvent('jarword:open-keyboard-help'))
    })
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('toggles closed when ? is pressed again', () => {
    render(<KeyboardShortcuts isMac />)
    pressQuestionMark()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    pressQuestionMark()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('isMacPlatform detects macOS via platform string', () => {
    expect(isMacPlatform({ platform: 'MacIntel', userAgent: '' })).toBe(true)
    expect(isMacPlatform({ platform: 'Win32', userAgent: '' })).toBe(false)
  })

  it('isMacPlatform detects macOS via userAgent fallback', () => {
    expect(isMacPlatform({ platform: '', userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15)' })).toBe(true)
    expect(isMacPlatform({ platform: '', userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)' })).toBe(false)
  })
})

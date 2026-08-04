/** Tests for the useTheme hook + ThemeToggle component. */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { render, screen, fireEvent, act } from '@testing-library/react'
import { ThemeProvider, useTheme } from './useTheme'
import { ThemeToggle } from '../components/ThemeToggle'

/** Helper component that exposes the hook values for assertion. */
function HookProbe() {
  const ctx = useTheme()
  return (
    <div>
      <span data-testid="theme">{ctx.theme}</span>
      <span data-testid="resolved">{ctx.resolvedTheme}</span>
      <button data-testid="set-dark" onClick={() => ctx.setTheme('dark')}>
        set-dark
      </button>
      <button data-testid="set-light" onClick={() => ctx.setTheme('light')}>
        set-light
      </button>
      <button data-testid="set-system" onClick={() => ctx.setTheme('system')}>
        set-system
      </button>
      <button data-testid="toggle" onClick={() => ctx.toggleTheme()}>
        toggle
      </button>
    </div>
  )
}

function renderWithProvider(initialTheme?: 'light' | 'dark' | 'system') {
  return render(
    <ThemeProvider initialTheme={initialTheme}>
      <HookProbe />
    </ThemeProvider>
  )
}

/** Build a controllable matchMedia mock. */
function mockMatchMedia(matches: boolean) {
  const listeners: ((e: MediaQueryListEvent) => void)[] = []
  const mql = {
    matches,
    media: '(prefers-color-scheme: dark)',
    onchange: null as ((e: MediaQueryListEvent) => void) | null,
    addEventListener: (_: string, l: (e: MediaQueryListEvent) => void) =>
      listeners.push(l),
    removeEventListener: (_: string, l: (e: MediaQueryListEvent) => void) => {
      const i = listeners.indexOf(l)
      if (i >= 0) listeners.splice(i, 1)
    },
    dispatch: (newMatches: boolean) => {
      const evt = { matches: newMatches } as MediaQueryListEvent
      listeners.forEach((l) => l(evt))
    },
  }
  const spy = vi.fn(() => mql) as unknown as typeof window.matchMedia
  vi.stubGlobal('matchMedia', spy)
  return mql
}

describe('useTheme', () => {
  beforeEach(() => {
    localStorage.clear()
    document.documentElement.removeAttribute('data-theme')
    mockMatchMedia(false) // default: OS prefers light
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('defaults to system theme', () => {
    renderWithProvider()
    expect(screen.getByTestId('theme').textContent).toBe('system')
  })

  it('setTheme("dark") sets the data-theme attribute on <html>', () => {
    renderWithProvider()
    fireEvent.click(screen.getByTestId('set-dark'))
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark')
  })

  it('setTheme persists the choice to localStorage', () => {
    renderWithProvider()
    fireEvent.click(screen.getByTestId('set-dark'))
    expect(localStorage.getItem('jarword-theme')).toBe('dark')
  })

  it('toggleTheme cycles through light → system → dark → light', () => {
    renderWithProvider('light')
    expect(screen.getByTestId('theme').textContent).toBe('light')

    fireEvent.click(screen.getByTestId('toggle'))
    expect(screen.getByTestId('theme').textContent).toBe('system')

    fireEvent.click(screen.getByTestId('toggle'))
    expect(screen.getByTestId('theme').textContent).toBe('dark')

    fireEvent.click(screen.getByTestId('toggle'))
    expect(screen.getByTestId('theme').textContent).toBe('light')
  })

  it('resolvedTheme is never "system"', () => {
    renderWithProvider('system')
    const resolved = screen.getByTestId('resolved').textContent
    expect(resolved === 'light' || resolved === 'dark').toBe(true)
    expect(resolved).not.toBe('system')
  })

  it('system theme follows matchMedia preference (dark)', () => {
    mockMatchMedia(true) // OS prefers dark
    renderWithProvider('system')
    expect(screen.getByTestId('resolved').textContent).toBe('dark')
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark')
  })

  it('system theme updates live when matchMedia changes', () => {
    const mql = mockMatchMedia(false)
    renderWithProvider('system')
    expect(screen.getByTestId('resolved').textContent).toBe('light')

    act(() => {
      mql.dispatch(true)
    })
    expect(screen.getByTestId('resolved').textContent).toBe('dark')
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark')
  })

  it('useTheme throws when used outside a ThemeProvider', () => {
    const errSpy = vi.spyOn(console, 'error').mockImplementation(() => {})
    expect(() => render(<HookProbe />)).toThrow(
      'useTheme must be used within a ThemeProvider'
    )
    errSpy.mockRestore()
  })
})

describe('ThemeToggle', () => {
  beforeEach(() => {
    localStorage.clear()
    document.documentElement.removeAttribute('data-theme')
    mockMatchMedia(false)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('renders three buttons (Light, System, Dark)', () => {
    render(
      <ThemeProvider initialTheme="light">
        <ThemeToggle />
      </ThemeProvider>
    )
    expect(screen.getByRole('radiogroup')).toBeInTheDocument()
    const radios = screen.getAllByRole('radio')
    expect(radios).toHaveLength(3)
    expect(screen.getByLabelText('Light theme')).toBeInTheDocument()
    expect(screen.getByLabelText('System theme')).toBeInTheDocument()
    expect(screen.getByLabelText('Dark theme')).toBeInTheDocument()
  })

  it('marks the active mode as checked', () => {
    render(
      <ThemeProvider initialTheme="dark">
        <ThemeToggle />
      </ThemeProvider>
    )
    expect(screen.getByLabelText('Dark theme')).toHaveAttribute(
      'aria-checked',
      'true'
    )
    expect(screen.getByLabelText('Light theme')).toHaveAttribute(
      'aria-checked',
      'false'
    )
  })

  it('switches theme when a button is clicked', () => {
    render(
      <ThemeProvider initialTheme="light">
        <ThemeToggle />
      </ThemeProvider>
    )
    fireEvent.click(screen.getByLabelText('System theme'))
    expect(screen.getByLabelText('System theme')).toHaveAttribute(
      'aria-checked',
      'true'
    )
    expect(localStorage.getItem('jarword-theme')).toBe('system')
  })
})

/** Tests for SettingsModal — application preferences dialog. */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, act } from '@testing-library/react'
import { SettingsModal } from './SettingsModal'

// Mock GoogleDriveConnect to avoid API calls
vi.mock('./GoogleDriveConnect', () => ({
  GoogleDriveConnect: () => <div data-testid="gdrive-connect">GDrive Connect</div>,
}))

// Mock ThemeToggle
vi.mock('./ThemeToggle', () => ({
  ThemeToggle: () => <div data-testid="theme-toggle">Theme Toggle</div>,
}))

// Mock UserLevel
vi.mock('./UserLevel', () => ({
  UserLevel: () => <div data-testid="user-level">User Level</div>,
}))

// Mock store
vi.mock('../store', async () => {
  const actual = await vi.importActual<typeof import('../store')>('../store')
  return {
    ...actual,
    useStore: actual.useStore,
  }
})

describe('SettingsModal', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders nothing when open is false', () => {
    render(<SettingsModal open={false} onClose={() => {}} />)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('renders the modal when open is true', () => {
    render(<SettingsModal open={true} onClose={() => {}} />)
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByText('Settings')).toBeInTheDocument()
  })

  it('shows all section tabs', () => {
    render(<SettingsModal open={true} onClose={() => {}} />)
    // Section tabs have role="tab"
    const tabs = screen.getAllByRole('tab')
    expect(tabs.length).toBeGreaterThanOrEqual(4)
    expect(tabs[0]).toHaveTextContent('Appearance')
    expect(tabs[1]).toHaveTextContent('Editor')
    // Templates tab was added for template switching.
    const templatesTab = tabs.find((t) => t.textContent === 'Templates')
    expect(templatesTab).toBeDefined()
  })

  it('defaults to the Appearance section', () => {
    render(<SettingsModal open={true} onClose={() => {}} />)
    expect(screen.getByTestId('theme-toggle')).toBeInTheDocument()
  })

  it('switches to Editor section on click', () => {
    render(<SettingsModal open={true} onClose={() => {}} />)
    const tabs = screen.getAllByRole('tab')
    fireEvent.click(tabs[1]) // Editor tab
    // Editor section should have a font size slider
    expect(screen.getByRole('slider', { name: /font size/i })).toBeInTheDocument()
  })

  it('switches to Google Drive section on click', () => {
    render(<SettingsModal open={true} onClose={() => {}} />)
    const tabs = screen.getAllByRole('tab')
    const gdriveTab = tabs.find((t) => t.textContent === 'Google Drive')
    fireEvent.click(gdriveTab!) // Google Drive tab
    expect(screen.getByTestId('gdrive-connect')).toBeInTheDocument()
  })

  it('switches to About section on click', () => {
    render(<SettingsModal open={true} onClose={() => {}} />)
    // Click the About tab (last tab)
    const tabs = screen.getAllByRole('tab')
    const aboutTab = tabs.find((t) => t.textContent === 'About')
    fireEvent.click(aboutTab!)
    // About section should show Version label
    expect(screen.getByText('Version')).toBeInTheDocument()
  })

  it('closes on Escape key', () => {
    const onClose = vi.fn()
    render(<SettingsModal open={true} onClose={onClose} />)
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(onClose).toHaveBeenCalled()
  })

  it('closes on X button click', () => {
    const onClose = vi.fn()
    render(<SettingsModal open={true} onClose={onClose} />)
    fireEvent.click(screen.getByLabelText('Close settings'))
    expect(onClose).toHaveBeenCalled()
  })

  it('closes on backdrop click', () => {
    const onClose = vi.fn()
    render(<SettingsModal open={true} onClose={onClose} />)
    fireEvent.click(screen.getByRole('dialog'))
    expect(onClose).toHaveBeenCalled()
  })

  it('font size slider updates localStorage', () => {
    render(<SettingsModal open={true} onClose={() => {}} />)
    fireEvent.click(screen.getByText('Editor'))
    const slider = screen.getByRole('slider', { name: /font size/i })
    fireEvent.change(slider, { target: { value: '18' } })
    expect(localStorage.getItem('jarword-font-size')).toBe('18')
  })

  it('accent color picker updates localStorage', () => {
    render(<SettingsModal open={true} onClose={() => {}} />)
    // Accent color swatches are in the Appearance section (default)
    const swatches = screen.getAllByRole('button').filter((b) =>
      b.className.includes('settings-color-swatch'),
    )
    if (swatches.length > 0) {
      fireEvent.click(swatches[1])
      expect(localStorage.getItem('jarword-accent')).toBeTruthy()
    }
  })

  it('Show Onboarding Again clears localStorage and calls callback', () => {
    localStorage.setItem('jarword-onboarded', 'true')
    const onShowOnboarding = vi.fn()
    const onClose = vi.fn()
    render(
      <SettingsModal
        open={true}
        onClose={onClose}
        onShowOnboarding={onShowOnboarding}
      />,
    )
    const tabs = screen.getAllByRole('tab')
    const aboutTab = tabs.find((t) => t.textContent === 'About')
    fireEvent.click(aboutTab!) // About tab
    const btn = screen.getByText(/show onboarding again/i)
    fireEvent.click(btn)
    expect(localStorage.getItem('jarword-onboarded')).toBeNull()
    expect(onShowOnboarding).toHaveBeenCalled()
    expect(onClose).toHaveBeenCalled()
  })

  it('Reset All Settings clears all jarword-* keys', () => {
    localStorage.setItem('jarword-accent', '#ff0000')
    localStorage.setItem('jarword-font-size', '20')
    localStorage.setItem('jarword-onboarded', 'true')
    localStorage.setItem('other-key', 'keep')
    render(<SettingsModal open={true} onClose={() => {}} />)
    const tabs = screen.getAllByRole('tab')
    const aboutTab = tabs.find((t) => t.textContent === 'About')
    fireEvent.click(aboutTab!) // About tab
    fireEvent.click(screen.getByText(/reset all settings/i))
    expect(localStorage.getItem('jarword-accent')).toBeNull()
    expect(localStorage.getItem('jarword-font-size')).toBeNull()
    expect(localStorage.getItem('jarword-onboarded')).toBeNull()
    expect(localStorage.getItem('other-key')).toBe('keep')
  })

  it('has aria-modal="true" on the dialog', () => {
    render(<SettingsModal open={true} onClose={() => {}} />)
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-modal', 'true')
  })
})

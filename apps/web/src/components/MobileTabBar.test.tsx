/** Tests for MobileTabBar — bottom tab bar for mobile. */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { MobileTabBar } from './MobileTabBar'
import { useStore } from '../store'

vi.mock('../store', () => ({
  useStore: vi.fn(),
}))

describe('MobileTabBar', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders 5 tab buttons', () => {
    ;(useStore as any).mockImplementation((selector: any) =>
      selector({
        view: 'document',
        setView: vi.fn(),
      }),
    )
    render(<MobileTabBar />)
    const tabs = screen.getAllByRole('tab')
    expect(tabs).toHaveLength(5)
  })

  it('shows Document, Graph, Grid, Chat, More labels', () => {
    ;(useStore as any).mockImplementation((selector: any) =>
      selector({
        view: 'document',
        setView: vi.fn(),
      }),
    )
    render(<MobileTabBar />)
    expect(screen.getByLabelText('Document')).toBeInTheDocument()
    expect(screen.getByLabelText('Graph')).toBeInTheDocument()
    expect(screen.getByLabelText('Grid')).toBeInTheDocument()
    expect(screen.getByLabelText('Chat')).toBeInTheDocument()
    expect(screen.getByLabelText('More')).toBeInTheDocument()
  })

  it('marks the active tab as aria-selected', () => {
    ;(useStore as any).mockImplementation((selector: any) =>
      selector({
        view: 'graph',
        setView: vi.fn(),
      }),
    )
    render(<MobileTabBar />)
    const graphTab = screen.getByLabelText('Graph')
    expect(graphTab).toHaveAttribute('aria-selected', 'true')
    const docTab = screen.getByLabelText('Document')
    expect(docTab).toHaveAttribute('aria-selected', 'false')
  })

  it('calls setView when a tab is clicked', () => {
    const setView = vi.fn()
    ;(useStore as any).mockImplementation((selector: any) =>
      selector({
        view: 'document',
        setView,
      }),
    )
    render(<MobileTabBar />)
    fireEvent.click(screen.getByLabelText('Graph'))
    expect(setView).toHaveBeenCalledWith('graph')
  })

  it('has role="tablist" on the nav', () => {
    ;(useStore as any).mockImplementation((selector: any) =>
      selector({
        view: 'document',
        setView: vi.fn(),
      }),
    )
    render(<MobileTabBar />)
    expect(screen.getByRole('tablist')).toBeInTheDocument()
  })

  it('has aria-label on the nav', () => {
    ;(useStore as any).mockImplementation((selector: any) =>
      selector({
        view: 'document',
        setView: vi.fn(),
      }),
    )
    render(<MobileTabBar />)
    expect(screen.getByRole('tablist')).toHaveAttribute('aria-label', 'Mobile navigation')
  })

  it('applies active class to the active tab', () => {
    ;(useStore as any).mockImplementation((selector: any) =>
      selector({
        view: 'grid',
        setView: vi.fn(),
      }),
    )
    render(<MobileTabBar />)
    const gridTab = screen.getByLabelText('Grid')
    expect(gridTab.className).toContain('mobile-tab-active')
  })

  it('each tab has a minimum 44px tap target (via CSS class)', () => {
    ;(useStore as any).mockImplementation((selector: any) =>
      selector({
        view: 'document',
        setView: vi.fn(),
      }),
    )
    render(<MobileTabBar />)
    const tabs = screen.getAllByRole('tab')
    for (const tab of tabs) {
      expect(tab.className).toContain('mobile-tab-item')
    }
  })
})

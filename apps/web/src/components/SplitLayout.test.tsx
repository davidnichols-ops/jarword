/** Tests for SplitLayout — three-pane resizable layout. */

import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { SplitLayout } from './SplitLayout'

describe('SplitLayout', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  afterEach(() => {
    localStorage.clear()
  })

  it('renders three panes', () => {
    render(
      <SplitLayout sidebar={<div>Sidebar</div>} main={<div>Main</div>} right={<div>Right</div>} />,
    )
    // react-resizable-panels v4 marks panels with data-panel attribute
    const panes = document.querySelectorAll('[data-panel]')
    expect(panes.length).toBe(3)
  })

  it('sidebar has content (ProjectBar)', () => {
    render(
      <SplitLayout
        sidebar={<div data-testid="project-bar">Jarword ProjectBar</div>}
        main={<div>Main</div>}
        right={<div>Right</div>}
      />,
    )
    const sidebarPane = document.querySelector('#jarword-sidebar')
    expect(sidebarPane).not.toBeNull()
    expect(within(sidebarPane as HTMLElement).getByTestId('project-bar')).toBeInTheDocument()
  })

  it('main pane shows active view content', () => {
    render(
      <SplitLayout
        sidebar={<div>Sidebar</div>}
        main={<div data-testid="active-view">DocumentEditor</div>}
        right={<div>Right</div>}
      />,
    )
    const mainPane = document.querySelector('#jarword-main')
    expect(mainPane).not.toBeNull()
    expect(within(mainPane as HTMLElement).getByTestId('active-view')).toBeInTheDocument()
  })

  it('right panel has content', () => {
    render(
      <SplitLayout
        sidebar={<div>Sidebar</div>}
        main={<div>Main</div>}
        right={<div data-testid="cognitive-panel">CognitivePanel</div>}
      />,
    )
    const rightPane = document.querySelector('#jarword-right')
    expect(rightPane).not.toBeNull()
    expect(within(rightPane as HTMLElement).getByTestId('cognitive-panel')).toBeInTheDocument()
  })

  it('collapse button toggles sidebar', async () => {
    const user = userEvent.setup()
    render(
      <SplitLayout sidebar={<div>Sidebar</div>} main={<div>Main</div>} right={<div>Right</div>} />,
    )
    const btn = screen.getByLabelText('Collapse sidebar')
    expect(btn).toBeInTheDocument()
    await user.click(btn)
    expect(screen.getByLabelText('Expand sidebar')).toBeInTheDocument()
    // Toggle back
    await user.click(screen.getByLabelText('Expand sidebar'))
    expect(screen.getByLabelText('Collapse sidebar')).toBeInTheDocument()
  })

  it('collapse button toggles right panel', async () => {
    const user = userEvent.setup()
    render(
      <SplitLayout sidebar={<div>Sidebar</div>} main={<div>Main</div>} right={<div>Right</div>} />,
    )
    const btn = screen.getByLabelText('Collapse right panel')
    expect(btn).toBeInTheDocument()
    await user.click(btn)
    expect(screen.getByLabelText('Expand right panel')).toBeInTheDocument()
    // Toggle back
    await user.click(screen.getByLabelText('Expand right panel'))
    expect(screen.getByLabelText('Collapse right panel')).toBeInTheDocument()
  })

  it('panel sizes persist to localStorage', () => {
    render(
      <SplitLayout sidebar={<div>Sidebar</div>} main={<div>Main</div>} right={<div>Right</div>} />,
    )
    // The library fires onLayoutChanged (including on mount); our handler
    // writes the layout map to localStorage.
    const raw = localStorage.getItem('jarword-split-layout')
    expect(raw).not.toBeNull()
    const parsed = JSON.parse(raw as string)
    expect(parsed).toHaveProperty('jarword-sidebar')
    expect(parsed).toHaveProperty('jarword-main')
    expect(parsed).toHaveProperty('jarword-right')
  })

  it('collapsed state persists to localStorage', async () => {
    const user = userEvent.setup()
    render(
      <SplitLayout sidebar={<div>Sidebar</div>} main={<div>Main</div>} right={<div>Right</div>} />,
    )
    await user.click(screen.getByLabelText('Collapse sidebar'))
    const raw = localStorage.getItem('jarword-split-collapsed')
    expect(raw).not.toBeNull()
    const parsed = JSON.parse(raw as string)
    expect(parsed.sidebar).toBe(true)
  })

  it('restores collapsed state from localStorage on mount', () => {
    localStorage.setItem(
      'jarword-split-collapsed',
      JSON.stringify({ sidebar: true, right: false }),
    )
    render(
      <SplitLayout sidebar={<div>Sidebar</div>} main={<div>Main</div>} right={<div>Right</div>} />,
    )
    // Initial state should reflect persisted collapsed sidebar
    expect(screen.getByLabelText('Expand sidebar')).toBeInTheDocument()
    expect(screen.getByLabelText('Collapse right panel')).toBeInTheDocument()
  })

  it('ARIA roles present on handles', () => {
    render(
      <SplitLayout sidebar={<div>Sidebar</div>} main={<div>Main</div>} right={<div>Right</div>} />,
    )
    // react-resizable-panels v4 Separator renders role="separator"
    const handles = screen.getAllByRole('separator')
    expect(handles.length).toBe(2)
    // Each handle has an accessible label
    handles.forEach((h) => expect(h).toHaveAttribute('aria-label'))
  })

  it('renders grip indicators on handles', () => {
    render(
      <SplitLayout sidebar={<div>Sidebar</div>} main={<div>Main</div>} right={<div>Right</div>} />,
    )
    const grips = document.querySelectorAll('.split-handle-grip')
    expect(grips.length).toBe(2)
  })
})

/** Tests for ViewSwitcher — verifies view switching and progressive disclosure. */

import { describe, it, expect, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useStore } from '../store'
import { ViewSwitcher } from './ViewSwitcher'

describe('ViewSwitcher', () => {
  beforeEach(() => {
    useStore.setState({
      view: 'document',
      userLevel: 'intermediate',
    })
  })

  it('renders all four view buttons for intermediate users', () => {
    render(<ViewSwitcher />)
    expect(screen.getByLabelText('Document view')).toBeInTheDocument()
    expect(screen.getByLabelText('Graph view')).toBeInTheDocument()
    expect(screen.getByLabelText('Grid view')).toBeInTheDocument()
    expect(screen.getByLabelText('Canvas view')).toBeInTheDocument()
  })

  it('renders only Document and Graph for beginner users', () => {
    useStore.setState({ userLevel: 'beginner' })
    render(<ViewSwitcher />)
    expect(screen.getByLabelText('Document view')).toBeInTheDocument()
    expect(screen.getByLabelText('Graph view')).toBeInTheDocument()
    expect(screen.queryByLabelText('Grid view')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Canvas view')).not.toBeInTheDocument()
  })

  it('marks the active view as selected', () => {
    useStore.setState({ view: 'graph' })
    render(<ViewSwitcher />)
    const graphBtn = screen.getByLabelText('Graph view')
    expect(graphBtn).toHaveAttribute('aria-selected', 'true')
    const docBtn = screen.getByLabelText('Document view')
    expect(docBtn).toHaveAttribute('aria-selected', 'false')
  })

  it('switches view when a button is clicked', async () => {
    const user = userEvent.setup()
    render(<ViewSwitcher />)
    await user.click(screen.getByLabelText('Graph view'))
    expect(useStore.getState().view).toBe('graph')
  })

  it('switches to grid view on click', async () => {
    const user = userEvent.setup()
    render(<ViewSwitcher />)
    await user.click(screen.getByLabelText('Grid view'))
    expect(useStore.getState().view).toBe('grid')
  })

  it('switches to canvas view on click', async () => {
    const user = userEvent.setup()
    render(<ViewSwitcher />)
    await user.click(screen.getByLabelText('Canvas view'))
    expect(useStore.getState().view).toBe('canvas')
  })

  it('has role tablist', () => {
    render(<ViewSwitcher />)
    expect(screen.getByRole('tablist')).toBeInTheDocument()
  })

  it('each button has role tab', () => {
    render(<ViewSwitcher />)
    expect(screen.getAllByRole('tab')).toHaveLength(4)
  })
})

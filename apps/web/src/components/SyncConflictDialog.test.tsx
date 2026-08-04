/** Tests for the SyncConflictDialog component. */

import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { SyncConflictDialog } from './SyncConflictDialog'
import type { SyncConflictItem } from '../api/client'

const CONFLICTS: SyncConflictItem[] = [
  { node_id: 'n1', doc_text: 'Old Label', graph_label: 'New Label', description: 'Node label changed' },
  { node_id: 'n2', doc_text: 'Removed Text', graph_label: 'Graph Node', description: 'Node removed from document' },
]

describe('SyncConflictDialog', () => {
  it('renders nothing when open is false', () => {
    const { container } = render(
      <SyncConflictDialog open={false} conflicts={CONFLICTS} onClose={vi.fn()} onApply={vi.fn()} />,
    )
    expect(container.firstChild).toBeNull()
  })

  it('renders the dialog with aria-modal and role=dialog when open', () => {
    render(
      <SyncConflictDialog open={true} conflicts={CONFLICTS} onClose={vi.fn()} onApply={vi.fn()} />,
    )
    const dialog = screen.getByRole('dialog')
    expect(dialog).toHaveAttribute('aria-modal', 'true')
    expect(dialog).toHaveAttribute('aria-label', 'Resolve sync conflicts')
  })

  it('lists all conflicts with their descriptions', () => {
    render(
      <SyncConflictDialog open={true} conflicts={CONFLICTS} onClose={vi.fn()} onApply={vi.fn()} />,
    )
    expect(screen.getByText('Node label changed')).toBeInTheDocument()
    expect(screen.getByText('Node removed from document')).toBeInTheDocument()
  })

  it('shows document and graph versions for each conflict', () => {
    render(
      <SyncConflictDialog open={true} conflicts={CONFLICTS} onClose={vi.fn()} onApply={vi.fn()} />,
    )
    expect(screen.getByText('Old Label')).toBeInTheDocument()
    expect(screen.getByText('New Label')).toBeInTheDocument()
    expect(screen.getByText('Removed Text')).toBeInTheDocument()
    expect(screen.getByText('Graph Node')).toBeInTheDocument()
  })

  it('shows three resolution buttons per conflict', () => {
    render(
      <SyncConflictDialog open={true} conflicts={CONFLICTS} onClose={vi.fn()} onApply={vi.fn()} />,
    )
    // Each conflict has 3 resolution buttons, so 2 conflicts = 6 buttons
    const docButtons = screen.getAllByLabelText('Keep document version')
    const graphButtons = screen.getAllByLabelText('Keep graph version')
    const bothButtons = screen.getAllByLabelText('Keep both')
    expect(docButtons).toHaveLength(2)
    expect(graphButtons).toHaveLength(2)
    expect(bothButtons).toHaveLength(2)
  })

  it('disables Apply button until all conflicts are resolved', () => {
    render(
      <SyncConflictDialog open={true} conflicts={CONFLICTS} onClose={vi.fn()} onApply={vi.fn()} />,
    )
    const applyBtn = screen.getByLabelText('Apply conflict resolution')
    expect(applyBtn).toBeDisabled()
  })

  it('enables Apply button after all conflicts are resolved', () => {
    render(
      <SyncConflictDialog open={true} conflicts={CONFLICTS} onClose={vi.fn()} onApply={vi.fn()} />,
    )
    // Resolve both conflicts
    const docButtons = screen.getAllByLabelText('Keep document version')
    fireEvent.click(docButtons[0])
    fireEvent.click(docButtons[1])
    const applyBtn = screen.getByLabelText('Apply conflict resolution')
    expect(applyBtn).not.toBeDisabled()
  })

  it('calls onApply with resolutions when Apply is clicked', () => {
    const onApply = vi.fn()
    render(
      <SyncConflictDialog open={true} conflicts={CONFLICTS} onClose={vi.fn()} onApply={onApply} />,
    )
    // Resolve both conflicts
    const graphButtons = screen.getAllByLabelText('Keep graph version')
    fireEvent.click(graphButtons[0])
    fireEvent.click(graphButtons[1])
    fireEvent.click(screen.getByLabelText('Apply conflict resolution'))
    expect(onApply).toHaveBeenCalledTimes(1)
    expect(onApply).toHaveBeenCalledWith([
      { node_id: 'n1', resolution: 'graph' },
      { node_id: 'n2', resolution: 'graph' },
    ])
  })

  it('calls onClose when Cancel is clicked', () => {
    const onClose = vi.fn()
    render(
      <SyncConflictDialog open={true} conflicts={CONFLICTS} onClose={onClose} onApply={vi.fn()} />,
    )
    fireEvent.click(screen.getByLabelText('Cancel conflict resolution'))
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('calls onClose when the X button is clicked', () => {
    const onClose = vi.fn()
    render(
      <SyncConflictDialog open={true} conflicts={CONFLICTS} onClose={onClose} onApply={vi.fn()} />,
    )
    fireEvent.click(screen.getByLabelText('Close conflict dialog'))
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('shows "No conflicts to resolve" when conflicts array is empty', () => {
    render(
      <SyncConflictDialog open={true} conflicts={[]} onClose={vi.fn()} onApply={vi.fn()} />,
    )
    expect(screen.getByText('No conflicts to resolve.')).toBeInTheDocument()
  })
})

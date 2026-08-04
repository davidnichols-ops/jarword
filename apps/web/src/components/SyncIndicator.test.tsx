/** Tests for the SyncIndicator component. */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, act } from '@testing-library/react'
import { SyncIndicator, deriveSyncState } from './SyncIndicator'
import type { SyncStatus } from '../api/client'

const SYNCED_STATUS: SyncStatus = {
  last_synced: '2024-01-01T00:00:00Z',
  has_conflicts: false,
  conflict_count: 0,
  conflicts: [],
}

const CONFLICT_STATUS: SyncStatus = {
  last_synced: '2024-01-01T00:00:00Z',
  has_conflicts: true,
  conflict_count: 2,
  conflicts: [
    { node_id: 'n1', doc_text: 'old', graph_label: 'new', description: 'Label changed' },
    { node_id: 'n2', doc_text: 'foo', graph_label: 'bar', description: 'Node removed' },
  ],
}

describe('SyncIndicator', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('shows "Synced" with green check when status has no conflicts', () => {
    render(<SyncIndicator status={SYNCED_STATUS} />)
    expect(screen.getByLabelText('Sync status: Synced')).toBeInTheDocument()
  })

  it('shows "Conflicts" with warning when status has conflicts', () => {
    render(<SyncIndicator status={CONFLICT_STATUS} />)
    expect(screen.getByLabelText('Sync status: Conflicts')).toBeInTheDocument()
  })

  it('shows "Syncing..." with spinner when syncing is true', () => {
    render(<SyncIndicator status={SYNCED_STATUS} syncing />)
    expect(screen.getByLabelText('Sync status: Syncing...')).toBeInTheDocument()
  })

  it('shows "Never synced" when status is null', () => {
    render(<SyncIndicator status={null} />)
    expect(screen.getByLabelText('Sync status: Never synced')).toBeInTheDocument()
  })

  it('opens a popover with sync details on click', () => {
    const onSync = vi.fn()
    render(<SyncIndicator status={SYNCED_STATUS} onSync={onSync} />)
    const btn = screen.getByLabelText('Sync status: Synced')
    fireEvent.click(btn)
    expect(screen.getByRole('dialog', { name: 'Sync details' })).toBeInTheDocument()
    expect(screen.getByText('Sync now')).toBeInTheDocument()
  })

  it('calls onSync when "Sync now" is clicked', () => {
    const onSync = vi.fn()
    render(<SyncIndicator status={SYNCED_STATUS} onSync={onSync} />)
    fireEvent.click(screen.getByLabelText('Sync status: Synced'))
    fireEvent.click(screen.getByLabelText('Sync now'))
    expect(onSync).toHaveBeenCalledTimes(1)
  })

  it('shows "Resolve" button in popover when there are conflicts', () => {
    const onResolve = vi.fn()
    render(<SyncIndicator status={CONFLICT_STATUS} onResolveConflicts={onResolve} />)
    fireEvent.click(screen.getByLabelText('Sync status: Conflicts'))
    expect(screen.getByLabelText('Resolve conflicts')).toBeInTheDocument()
  })

  it('calls onResolveConflicts when "Resolve" is clicked', () => {
    const onResolve = vi.fn()
    render(<SyncIndicator status={CONFLICT_STATUS} onResolveConflicts={onResolve} />)
    fireEvent.click(screen.getByLabelText('Sync status: Conflicts'))
    fireEvent.click(screen.getByLabelText('Resolve conflicts'))
    expect(onResolve).toHaveBeenCalledTimes(1)
  })

  it('lists conflict descriptions in the popover', () => {
    render(<SyncIndicator status={CONFLICT_STATUS} />)
    fireEvent.click(screen.getByLabelText('Sync status: Conflicts'))
    expect(screen.getByText('Label changed')).toBeInTheDocument()
    expect(screen.getByText('Node removed')).toBeInTheDocument()
  })

  it('closes the popover on Escape key', () => {
    render(<SyncIndicator status={SYNCED_STATUS} />)
    fireEvent.click(screen.getByLabelText('Sync status: Synced'))
    expect(screen.getByRole('dialog', { name: 'Sync details' })).toBeInTheDocument()
    act(() => {
      fireEvent.keyDown(window, { key: 'Escape' })
    })
    expect(screen.queryByRole('dialog', { name: 'Sync details' })).not.toBeInTheDocument()
  })
})

describe('deriveSyncState', () => {
  it('returns "syncing" when syncing is true regardless of status', () => {
    expect(deriveSyncState(SYNCED_STATUS, true)).toBe('syncing')
    expect(deriveSyncState(CONFLICT_STATUS, true)).toBe('syncing')
  })

  it('returns "never" when status is null', () => {
    expect(deriveSyncState(null, false)).toBe('never')
  })

  it('returns "never" when last_synced is null', () => {
    const status: SyncStatus = {
      last_synced: null,
      has_conflicts: false,
      conflict_count: 0,
      conflicts: [],
    }
    expect(deriveSyncState(status, false)).toBe('never')
  })

  it('returns "conflicts" when has_conflicts is true', () => {
    expect(deriveSyncState(CONFLICT_STATUS, false)).toBe('conflicts')
  })

  it('returns "synced" when no conflicts and has been synced', () => {
    expect(deriveSyncState(SYNCED_STATUS, false)).toBe('synced')
  })
})

/** Tests for OfflineIndicator banner component. */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { render, screen, act } from '@testing-library/react'
import { OfflineIndicator } from './OfflineIndicator'

/** Set navigator.onLine and dispatch the matching event. */
function setOnline(online: boolean) {
  Object.defineProperty(navigator, 'onLine', {
    configurable: true,
    writable: true,
    value: online,
  })
  window.dispatchEvent(new Event(online ? 'online' : 'offline'))
}

describe('OfflineIndicator', () => {
  beforeEach(() => {
    Object.defineProperty(navigator, 'onLine', {
      configurable: true,
      writable: true,
      value: true,
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    Object.defineProperty(navigator, 'onLine', {
      configurable: true,
      writable: true,
      value: true,
    })
  })

  it('renders nothing when online', () => {
    render(<OfflineIndicator />)
    expect(screen.queryByTestId('offline-indicator')).not.toBeInTheDocument()
  })

  it('renders the banner when offline', () => {
    render(<OfflineIndicator />)
    act(() => setOnline(false))
    expect(screen.getByTestId('offline-indicator')).toBeInTheDocument()
    expect(
      screen.getByText(/You're offline — changes will sync when reconnected/),
    ).toBeInTheDocument()
  })

  it('auto-hides when back online', () => {
    render(<OfflineIndicator />)
    act(() => setOnline(false))
    expect(screen.getByTestId('offline-indicator')).toBeInTheDocument()
    act(() => setOnline(true))
    expect(screen.queryByTestId('offline-indicator')).not.toBeInTheDocument()
  })

  it('has role="status" for screen readers', () => {
    render(<OfflineIndicator />)
    act(() => setOnline(false))
    const banner = screen.getByTestId('offline-indicator')
    expect(banner).toHaveAttribute('role', 'status')
  })

  it('has aria-live="polite" for screen readers', () => {
    render(<OfflineIndicator />)
    act(() => setOnline(false))
    const banner = screen.getByTestId('offline-indicator')
    expect(banner).toHaveAttribute('aria-live', 'polite')
  })
})

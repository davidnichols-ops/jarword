/** Tests for useOnlineStatus hook. */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { renderHook, act } from '@testing-library/react'
import { useOnlineStatus } from './useOnlineStatus'
import { toast } from '../lib/toast'

/** Set navigator.onLine and dispatch the matching event. */
function setOnline(online: boolean) {
  Object.defineProperty(navigator, 'onLine', {
    configurable: true,
    writable: true,
    value: online,
  })
  window.dispatchEvent(new Event(online ? 'online' : 'offline'))
}

describe('useOnlineStatus', () => {
  beforeEach(() => {
    Object.defineProperty(navigator, 'onLine', {
      configurable: true,
      writable: true,
      value: true,
    })
    vi.spyOn(toast, 'success').mockImplementation(() => 'id')
    vi.spyOn(toast, 'warning').mockImplementation(() => 'id')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    Object.defineProperty(navigator, 'onLine', {
      configurable: true,
      writable: true,
      value: true,
    })
  })

  it('reports isOnline=true when navigator.onLine is true', () => {
    const { result } = renderHook(() => useOnlineStatus())
    expect(result.current.isOnline).toBe(true)
    expect(result.current.wasOffline).toBe(false)
  })

  it('reports isOnline=false when navigator.onLine is false', () => {
    Object.defineProperty(navigator, 'onLine', {
      configurable: true,
      writable: true,
      value: false,
    })
    const { result } = renderHook(() => useOnlineStatus())
    expect(result.current.isOnline).toBe(false)
  })

  it('updates isOnline when the offline event fires', () => {
    const { result } = renderHook(() => useOnlineStatus())
    expect(result.current.isOnline).toBe(true)

    act(() => setOnline(false))
    expect(result.current.isOnline).toBe(false)
    expect(result.current.wasOffline).toBe(true)
  })

  it('updates isOnline when the online event fires', () => {
    Object.defineProperty(navigator, 'onLine', {
      configurable: true,
      writable: true,
      value: false,
    })
    const { result } = renderHook(() => useOnlineStatus())
    expect(result.current.isOnline).toBe(false)

    act(() => setOnline(true))
    expect(result.current.isOnline).toBe(true)
  })

  it('shows a warning toast when going offline', () => {
    const { result } = renderHook(() => useOnlineStatus())
    act(() => setOnline(false))
    expect(toast.warning).toHaveBeenCalledWith(
      "You're offline — changes will sync when reconnected",
    )
    expect(toast.success).not.toHaveBeenCalled()
  })

  it('shows a success toast when coming back online', () => {
    const { result } = renderHook(() => useOnlineStatus())
    act(() => setOnline(false))
    act(() => setOnline(true))
    expect(toast.success).toHaveBeenCalledWith(
      'Back online — changes will sync now',
    )
  })

  it('does not toast when already in that state', () => {
    const { result } = renderHook(() => useOnlineStatus())
    // Already online — dispatching online again should not toast.
    act(() => setOnline(true))
    expect(toast.success).not.toHaveBeenCalled()
  })

  it('wasOffline stays true after reconnecting', () => {
    const { result } = renderHook(() => useOnlineStatus())
    act(() => setOnline(false))
    expect(result.current.wasOffline).toBe(true)
    act(() => setOnline(true))
    expect(result.current.wasOffline).toBe(true)
  })

  it('removes event listeners on unmount', () => {
    const addSpy = vi.spyOn(window, 'addEventListener')
    const removeSpy = vi.spyOn(window, 'removeEventListener')
    const { unmount } = renderHook(() => useOnlineStatus())
    const added = addSpy.mock.calls.filter((c) => c[0] === 'online' || c[0] === 'offline')
    unmount()
    const removed = removeSpy.mock.calls.filter(
      (c) => c[0] === 'online' || c[0] === 'offline',
    )
    expect(removed).toHaveLength(added.length)
  })
})

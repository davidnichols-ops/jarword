/** Tests for useViewport hook. */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { renderHook, act } from '@testing-library/react'
import { useViewport } from './useViewport'

function setWindowWidth(width: number) {
  Object.defineProperty(window, 'innerWidth', {
    writable: true,
    configurable: true,
    value: width,
  })
}

describe('useViewport', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('returns "desktop" for wide screens', () => {
    setWindowWidth(1200)
    const { result } = renderHook(() => useViewport())
    expect(result.current).toBe('desktop')
  })

  it('returns "tablet" for medium screens', () => {
    setWindowWidth(800)
    const { result } = renderHook(() => useViewport())
    expect(result.current).toBe('tablet')
  })

  it('returns "mobile" for narrow screens', () => {
    setWindowWidth(500)
    const { result } = renderHook(() => useViewport())
    expect(result.current).toBe('mobile')
  })

  it('updates on resize (debounced)', () => {
    setWindowWidth(1200)
    const { result } = renderHook(() => useViewport())
    expect(result.current).toBe('desktop')

    setWindowWidth(500)
    act(() => {
      window.dispatchEvent(new Event('resize'))
    })
    // Before debounce completes, still desktop
    expect(result.current).toBe('desktop')

    act(() => {
      vi.advanceTimersByTime(150)
    })
    expect(result.current).toBe('mobile')
  })

  it('does not update for very small resize changes (debounce)', () => {
    setWindowWidth(1200)
    const { result } = renderHook(() => useViewport())
    setWindowWidth(1205)
    act(() => {
      window.dispatchEvent(new Event('resize'))
      vi.advanceTimersByTime(150)
    })
    expect(result.current).toBe('desktop')
  })
})

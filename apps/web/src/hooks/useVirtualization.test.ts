/** Tests for useVirtualization hook. */

import { describe, it, expect } from 'vitest'
import { renderHook } from '@testing-library/react'
import {
  useVirtualization,
  type VirtualizableNode,
  type ViewportBounds,
} from './useVirtualization'

function makeNode(id: string, x: number, y: number, w?: number, h?: number): VirtualizableNode {
  const node: VirtualizableNode = { id, position: { x, y } }
  if (w !== undefined) node.width = w
  if (h !== undefined) node.height = h
  return node
}

describe('useVirtualization', () => {
  it('returns no nodes for empty input', () => {
    const viewport: ViewportBounds = { width: 800, height: 600, scrollX: 0, scrollY: 0 }
    const { result } = renderHook(() => useVirtualization([], viewport))
    expect(result.current.visibleNodes).toEqual([])
    expect(result.current.totalCount).toBe(0)
    expect(result.current.visibleCount).toBe(0)
  })

  it('returns all nodes when all are within the viewport', () => {
    const nodes = [
      makeNode('a', 10, 10),
      makeNode('b', 100, 100),
      makeNode('c', 300, 200),
    ]
    const viewport: ViewportBounds = { width: 800, height: 600, scrollX: 0, scrollY: 0 }
    const { result } = renderHook(() => useVirtualization(nodes, viewport))
    expect(result.current.visibleCount).toBe(3)
    expect(result.current.totalCount).toBe(3)
    expect(result.current.visibleNodes.map((n) => n.id)).toEqual(['a', 'b', 'c'])
  })

  it('culls nodes outside the viewport (partial overlap)', () => {
    const nodes = [
      makeNode('inside', 50, 50),
      makeNode('outside-x', 5000, 50),
      makeNode('outside-y', 50, 5000),
    ]
    const viewport: ViewportBounds = { width: 400, height: 300, scrollX: 0, scrollY: 0 }
    const { result } = renderHook(() => useVirtualization(nodes, viewport))
    expect(result.current.visibleCount).toBe(1)
    expect(result.current.visibleNodes.map((n) => n.id)).toEqual(['inside'])
    expect(result.current.totalCount).toBe(3)
  })

  it('includes nodes within the buffer zone but outside the viewport', () => {
    // Viewport is 400x300 at origin. With default buffer 200, a node at
    // x=-150 (left of viewport by 150, within 200 buffer) should render.
    const nodes = [
      makeNode('left-buffer', -150, 100),
      makeNode('top-buffer', 100, -150),
      makeNode('right-buffer', 450, 100), // viewport right edge = 400, 50 past, within buffer
      makeNode('bottom-buffer', 100, 350), // viewport bottom = 300, 50 past, within buffer
      makeNode('too-far-left', -500, 100), // 500 past left edge, beyond buffer
    ]
    const viewport: ViewportBounds = { width: 400, height: 300, scrollX: 0, scrollY: 0 }
    const { result } = renderHook(() => useVirtualization(nodes, viewport))
    const ids = result.current.visibleNodes.map((n) => n.id)
    expect(ids).toContain('left-buffer')
    expect(ids).toContain('top-buffer')
    expect(ids).toContain('right-buffer')
    expect(ids).toContain('bottom-buffer')
    expect(ids).not.toContain('too-far-left')
  })

  it('respects a custom buffer size', () => {
    // Default node width is 180. With buffer 100 the buffered left edge is
    // at x=-100. A node whose right edge (x+180) falls at or before -100 is
    // culled — that requires x <= -280.
    const nodes = [
      makeNode('near', -50, 100), // spans [-50,130], overlaps viewport
      makeNode('far', -400, 100), // spans [-400,-220], right edge -220 < -100
    ]
    const viewport: ViewportBounds = { width: 400, height: 300, scrollX: 0, scrollY: 0 }
    // buffer of 100: 'near' included, 'far' excluded
    const { result } = renderHook(() =>
      useVirtualization(nodes, viewport, { buffer: 100 }),
    )
    const ids = result.current.visibleNodes.map((n) => n.id)
    expect(ids).toContain('near')
    expect(ids).not.toContain('far')
  })

  it('handles a scrolled viewport', () => {
    // Viewport scrolled to (1000, 800), size 400x300.
    // Visible region (no buffer): x [1000,1400], y [800,1100].
    const nodes = [
      makeNode('in-scrolled', 1100, 900),
      makeNode('origin', 10, 10), // far outside scrolled viewport
      makeNode('just-below', 1100, 1300), // below viewport + buffer(200) = 1300 boundary
    ]
    const viewport: ViewportBounds = { width: 400, height: 300, scrollX: 1000, scrollY: 800 }
    const { result } = renderHook(() => useVirtualization(nodes, viewport))
    const ids = result.current.visibleNodes.map((n) => n.id)
    expect(ids).toContain('in-scrolled')
    expect(ids).not.toContain('origin')
    // 'just-below' at y=1300: viewport bottom + buffer = 1100+200 = 1300.
    // Node top y=1300, viewport bottom (buffered) = 1300 -> y < viewBottom is
    // 1300 < 1300 = false, so excluded.
    expect(ids).not.toContain('just-below')
  })

  it('disables culling (returns all) when viewport dimensions are unknown', () => {
    const nodes = [makeNode('a', 10, 10), makeNode('b', 9999, 9999)]
    const viewport: ViewportBounds = { width: 0, height: 0, scrollX: 0, scrollY: 0 }
    const { result } = renderHook(() => useVirtualization(nodes, viewport))
    expect(result.current.visibleCount).toBe(2)
    expect(result.current.totalCount).toBe(2)
  })

  it('uses per-node size when provided', () => {
    // Both nodes start at x=-250 (left of the buffered viewport edge at -200).
    // The wide node reaches into the viewport via its width; the tiny one does not.
    const nodes = [
      makeNode('wide', -250, 100, 600, 50), // spans [-250,350], overlaps viewport
      makeNode('tiny', -250, 100, 10, 10), // spans [-250,-240], right edge -240 < -200
    ]
    const viewport: ViewportBounds = { width: 400, height: 300, scrollX: 0, scrollY: 0 }
    const { result } = renderHook(() => useVirtualization(nodes, viewport))
    const ids = result.current.visibleNodes.map((n) => n.id)
    expect(ids).toContain('wide')
    expect(ids).not.toContain('tiny')
  })

  it('memoizes results when inputs are unchanged', () => {
    const nodes = [makeNode('a', 10, 10)]
    const viewport: ViewportBounds = { width: 400, height: 300, scrollX: 0, scrollY: 0 }
    const { result, rerender } = renderHook(() => useVirtualization(nodes, viewport))
    const first = result.current.visibleNodes
    rerender()
    // Same array reference because useMemo returned the cached value.
    expect(result.current.visibleNodes).toBe(first)
  })
})

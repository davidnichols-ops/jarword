/** useVirtualization — viewport-based culling for large graphs.
 *
 * Given a set of positioned nodes and a viewport rectangle (expressed in the
 * same coordinate space as the node positions), returns only the nodes that
 * fall within the viewport expanded by a configurable buffer. This keeps the
 * number of rendered DOM nodes bounded for graphs with 1000+ nodes.
 *
 * The viewport is described by its top-left corner (scrollX, scrollY) and its
 * size (width, height), all in graph coordinates. A node is considered
 * visible when its bounding box intersects the buffered viewport rectangle.
 *
 * When the viewport dimensions are unknown (width or height <= 0) the hook
 * returns every node — virtualization is disabled until real viewport
 * geometry is available. This makes the hook safe to use before layout
 * measurement has completed (e.g. on first render).
 */

import { useMemo } from 'react'

/** A node that can be virtualized: it has an id and a position. */
export interface VirtualizableNode {
  id: string
  position: { x: number; y: number }
  /** Optional node size; falls back to the hook's default node size. */
  width?: number
  height?: number
}

/** Viewport rectangle in graph coordinates. */
export interface ViewportBounds {
  /** Viewport width in graph units. */
  width: number
  /** Viewport height in graph units. */
  height: number
  /** Viewport top-left X (scroll offset) in graph units. */
  scrollX: number
  /** Viewport top-left Y (scroll offset) in graph units. */
  scrollY: number
}

export interface UseVirtualizationOptions {
  /**
   * Render-ahead/behind buffer in graph units. Nodes within this many units
   * of the viewport edge are kept rendered so panning feels smooth. Defaults
   * to 200.
   */
  buffer?: number
  /** Default node width used when a node omits its own. Defaults to 180. */
  nodeWidth?: number
  /** Default node height used when a node omits its own. Defaults to 70. */
  nodeHeight?: number
}

export interface VirtualizationResult<T extends VirtualizableNode> {
  /** Nodes within the buffered viewport (culling applied). */
  visibleNodes: T[]
  /** Total number of nodes passed in (before culling). */
  totalCount: number
  /** Number of nodes currently visible. */
  visibleCount: number
}

const DEFAULT_BUFFER = 200
const DEFAULT_NODE_WIDTH = 180
const DEFAULT_NODE_HEIGHT = 70

/**
 * Pure visibility test: does the node's bounding box intersect the viewport
 * rectangle (already expanded by the buffer)?
 */
function isVisible(
  node: VirtualizableNode,
  viewLeft: number,
  viewTop: number,
  viewRight: number,
  viewBottom: number,
  defaultWidth: number,
  defaultHeight: number,
): boolean {
  const x = node.position.x
  const y = node.position.y
  const w = node.width ?? defaultWidth
  const h = node.height ?? defaultHeight
  // Node [x, x+w] x [y, y+h] intersects viewport rectangle.
  return (
    x < viewRight &&
    x + w > viewLeft &&
    y < viewBottom &&
    y + h > viewTop
  )
}

export function useVirtualization<T extends VirtualizableNode>(
  nodes: T[],
  viewport: ViewportBounds,
  options: UseVirtualizationOptions = {},
): VirtualizationResult<T> {
  const buffer = options.buffer ?? DEFAULT_BUFFER
  const defaultWidth = options.nodeWidth ?? DEFAULT_NODE_WIDTH
  const defaultHeight = options.nodeHeight ?? DEFAULT_NODE_HEIGHT

  const { visibleNodes, totalCount, visibleCount } = useMemo(() => {
    const total = nodes.length

    // When viewport geometry is unknown, disable culling and render
    // everything. This keeps the graph visible before measurement and
    // avoids hiding nodes during the first paint.
    if (viewport.width <= 0 || viewport.height <= 0) {
      return { visibleNodes: nodes, totalCount: total, visibleCount: total }
    }

    const viewLeft = viewport.scrollX - buffer
    const viewTop = viewport.scrollY - buffer
    const viewRight = viewport.scrollX + viewport.width + buffer
    const viewBottom = viewport.scrollY + viewport.height + buffer

    const out: T[] = []
    for (let i = 0; i < nodes.length; i++) {
      const node = nodes[i]
      if (isVisible(node, viewLeft, viewTop, viewRight, viewBottom, defaultWidth, defaultHeight)) {
        out.push(node)
      }
    }
    return { visibleNodes: out, totalCount: total, visibleCount: out.length }
  }, [nodes, viewport.width, viewport.height, viewport.scrollX, viewport.scrollY, buffer, defaultWidth, defaultHeight])

  return { visibleNodes, totalCount, visibleCount }
}

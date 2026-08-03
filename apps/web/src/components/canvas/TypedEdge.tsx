/** TypedEdge — renders different stroke styles based on edge kind.
 *
 *   supportsEdge    — green solid line
 *   contradictsEdge — red dashed line
 *   dependsEdge     — blue arrow
 *   relatesEdge     — gray dotted line
 *
 * Uses a smooth bezier path and an optional edge label.
 */

import { memo } from 'react'
import {
  BaseEdge,
  EdgeLabelRenderer,
  getBezierPath,
  type EdgeProps,
} from '@xyflow/react'
import type { CanvasEdgeData, CanvasEdgeType } from './types'

const EDGE_STYLE: Record<CanvasEdgeType, {
  stroke: string
  strokeWidth: number
  dash?: string
  label: string
}> = {
  supportsEdge: { stroke: '#10b981', strokeWidth: 2.5, label: 'supports' },
  contradictsEdge: { stroke: '#ef4444', strokeWidth: 2.5, dash: '8 4', label: 'contradicts' },
  dependsEdge: { stroke: '#3b82f6', strokeWidth: 2.5, label: 'depends on' },
  relatesEdge: { stroke: '#94a3b8', strokeWidth: 1.5, dash: '2 4', label: 'relates to' },
}

function TypedEdgeComponent({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  data,
  selected,
}: EdgeProps) {
  const d = (data ?? {}) as CanvasEdgeData
  const type = (d as { __edgeType?: CanvasEdgeType }).__edgeType ?? 'relatesEdge'
  const style = EDGE_STYLE[type] ?? EDGE_STYLE.relatesEdge

  const [path, labelX, labelY] = getBezierPath({
    sourceX,
    sourceY,
    sourcePosition,
    targetX,
    targetY,
    targetPosition,
  })

  return (
    <>
      <BaseEdge
        id={id}
        path={path}
        style={{
          stroke: style.stroke,
          strokeWidth: style.strokeWidth,
          strokeDasharray: style.dash,
          opacity: selected ? 1 : 0.9,
        }}
      />
      <EdgeLabelRenderer>
        <div
          className="canvas-edge-label"
          style={{
            position: 'absolute',
            transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)`,
            color: style.stroke,
            borderColor: style.stroke,
            pointerEvents: 'none',
          }}
        >
          {style.label}
        </div>
      </EdgeLabelRenderer>
    </>
  )
}

export const TypedEdge = memo(TypedEdgeComponent)

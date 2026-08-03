/** GroupNode — large container that other nodes can be placed inside.
 *
 * Renders as a wide, low-opacity panel. Child nodes are positioned by the
 * user inside the group's bounds; React Flow's grouping is visual here.
 */

import { memo } from 'react'
import { Handle, Position, type NodeProps } from '@xyflow/react'
import { Box } from 'lucide-react'
import type { CanvasNodeData } from './types'

function GroupNodeComponent({ data, selected }: NodeProps) {
  const d = data as CanvasNodeData
  return (
    <div
      className={`canvas-node canvas-group ${selected ? 'selected' : ''}`}
      data-kind={d.kind}
    >
      <Handle type="target" position={Position.Left} className="canvas-handle" />
      <div className="canvas-group-header">
        <Box size={16} />
        <span className="canvas-node-label" title={d.label}>{d.label}</span>
      </div>
      <Handle type="source" position={Position.Right} className="canvas-handle" />
    </div>
  )
}

export const GroupNode = memo(GroupNodeComponent)

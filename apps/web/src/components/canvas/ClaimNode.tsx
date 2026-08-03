/** ClaimNode — hexagon-shaped node for claims.
 *
 * Claims get a distinct diamond/hexagon silhouette so they stand apart
 * from concepts on the free-form canvas.
 */

import { memo } from 'react'
import { Handle, Position, type NodeProps } from '@xyflow/react'
import { Diamond } from 'lucide-react'
import type { CanvasNodeData } from './types'
import { confClass } from './types'

function ClaimNodeComponent({ data, selected }: NodeProps) {
  const d = data as CanvasNodeData
  const conf = d.confidence ?? 0
  const ep = d.epistemicState ?? 'observed'
  const cc = confClass(conf)

  return (
    <div
      className={`canvas-node canvas-claim ep-${ep} ${selected ? 'selected' : ''}`}
      data-kind={d.kind}
    >
      <Handle type="target" position={Position.Left} className="canvas-handle" />
      <Handle type="target" position={Position.Top} className="canvas-handle" />
      <div className="canvas-node-icon">
        <Diamond size={16} />
      </div>
      <div className="canvas-node-label" title={d.label}>{d.label}</div>
      <div className="canvas-node-kind">{d.kind}</div>
      <div className="canvas-conf-bar" title={`confidence ${(conf * 100).toFixed(0)}%`}>
        <div className={`canvas-conf-fill conf-${cc}`} style={{ width: `${Math.round(conf * 100)}%` }} />
      </div>
      <Handle type="source" position={Position.Right} className="canvas-handle" />
      <Handle type="source" position={Position.Bottom} className="canvas-handle" />
    </div>
  )
}

export const ClaimNode = memo(ClaimNodeComponent)

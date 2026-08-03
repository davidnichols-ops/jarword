/** ConceptNode — rounded rectangle with icon, label, confidence bar.
 *
 * Used for concept/topic/entity/system/component/metric/method/tool/risk/
 * decision/question/assumption/tradeoff/other nodes. Freely draggable on
 * the canvas, with connection handles on all four sides.
 */

import { memo } from 'react'
import { Handle, Position, type NodeProps } from '@xyflow/react'
import { Lightbulb } from 'lucide-react'
import type { CanvasNodeData } from './types'
import { confClass } from './types'

function ConceptNodeComponent({ data, selected }: NodeProps) {
  const d = data as CanvasNodeData
  const conf = d.confidence ?? 0
  const ep = d.epistemicState ?? 'observed'
  const cc = confClass(conf)

  return (
    <div
      className={`canvas-node canvas-concept ep-${ep} ${selected ? 'selected' : ''}`}
      data-kind={d.kind}
    >
      <Handle type="target" position={Position.Top} className="canvas-handle" />
      <Handle type="target" position={Position.Left} className="canvas-handle" />
      <div className="canvas-node-icon">
        <Lightbulb size={16} />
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

export const ConceptNode = memo(ConceptNodeComponent)

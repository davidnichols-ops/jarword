/** Shared types for the Canvas (free-form) surface.
 *
 * The Canvas is a manual-positioning view, distinct from GraphPane's
 * auto-layout. Nodes carry their own x/y positions and are freely draggable.
 */

import type { Node as CogNode, EdgeKind, NodeKind } from '../../types'

/** Visual node type registered with React Flow. */
export type CanvasNodeType = 'conceptNode' | 'claimNode' | 'evidenceNode' | 'groupNode'

/** Visual edge type registered with React Flow. */
export type CanvasEdgeType = 'supportsEdge' | 'contradictsEdge' | 'dependsEdge' | 'relatesEdge'

/** Data payload carried by every canvas flow node. */
export interface CanvasNodeData {
  label: string
  kind: NodeKind
  confidence: number
  epistemicState: 'observed' | 'inferred' | 'superseded' | 'retracted'
  /** The originating CogGraph node, when seeded from the store. */
  node?: CogNode
  /** True for user-created nodes not yet persisted to a CogGraph. */
  ephemeral?: boolean
  [key: string]: unknown
}

/** Data payload carried by every canvas flow edge. */
export interface CanvasEdgeData {
  kind: EdgeKind
  confidence: number
  [key: string]: unknown
}

/** Map a CogGraph NodeKind to a canvas visual node type. */
export function toCanvasNodeType(kind: NodeKind): CanvasNodeType {
  if (kind === 'claim') return 'claimNode'
  if (kind === 'evidence') return 'evidenceNode'
  return 'conceptNode'
}

/** Map a CogGraph EdgeKind to a canvas visual edge type. */
export function toCanvasEdgeType(kind: EdgeKind): CanvasEdgeType {
  if (kind === 'supports') return 'supportsEdge'
  if (kind === 'contradicts') return 'contradictsEdge'
  if (kind === 'depends_on') return 'dependsEdge'
  return 'relatesEdge'
}

/** Confidence bucket → CSS class suffix. */
export function confClass(confidence: number): 'high' | 'mid' | 'low' {
  if (confidence >= 0.7) return 'high'
  if (confidence >= 0.4) return 'mid'
  return 'low'
}

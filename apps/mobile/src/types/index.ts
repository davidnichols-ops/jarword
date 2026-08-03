/** CogGraph types — mirror of the web client types and Python Pydantic models. */

export type NodeKind =
  | 'concept' | 'claim' | 'entity' | 'system' | 'component'
  | 'metric' | 'method' | 'tool' | 'risk' | 'decision'
  | 'question' | 'evidence' | 'assumption' | 'tradeoff'
  | 'topic' | 'other'

export type EdgeKind =
  | 'depends_on' | 'implements' | 'causes' | 'requires'
  | 'contradicts' | 'supports' | 'relates_to' | 'part_of'
  | 'derives_from' | 'produces' | 'enables' | 'hinders'
  | 'alternative_to' | 'precedes' | 'evaluates' | 'answers' | 'assumes'

export interface Provenance {
  document_id: string
  chunk_id: string
  char_start: number
  char_end: number
  snippet: string
}

export interface Node {
  id: string
  label: string
  kind: NodeKind
  content: string
  provenance: Provenance[]
  confidence: number
  attributes: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface Edge {
  id: string
  src: string
  dst: string
  kind: EdgeKind
  provenance: Provenance[]
  confidence: number
  attributes: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface ExtractionMeta {
  model: string
  prompt_id: string
  extracted_at: string
  provider: string
  method: string
}

export interface CogGraph {
  id: string
  project_id: string
  parent_id: string | null
  document_ids: string[]
  nodes: Node[]
  edges: Edge[]
  meta: ExtractionMeta
  created_at: string
  node_count: number
  edge_count: number
}

export interface Chunk {
  id: string
  document_id: string
  kind: string
  content: string
  char_start: number
  char_end: number
  section: string
  section_level: number
  metadata: Record<string, unknown>
}

export interface Document {
  id: string
  project_id: string
  filename: string
  format: string
  content: string
  chunks: Chunk[]
  created_at: string
  lossy: boolean
}

export interface Project {
  id: string
  name: string
  path: string
  created_at: string
}

export interface IngestResponse {
  document: Document
  graph: CogGraph
}

export interface PatchResponse {
  accepted: boolean
  patch_id: string
  new_graph_id?: string
  summary?: string
  reasons?: string[]
}

/** User level for adaptive UI density. */
export type UserLevel = 'beginner' | 'intermediate' | 'advanced'

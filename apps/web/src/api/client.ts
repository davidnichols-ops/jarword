/** API client — talks to the Wordis FastAPI server. */

import type { CogGraph, Document, Edge, IngestResponse, Node, PatchResponse, ProjectInfo } from '../types'

const API_BASE = '/api'

async function fetchJSON<T>(url: string, options?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!resp.ok) {
    const error = await resp.json().catch(() => ({ detail: resp.statusText }))
    throw new Error(error.detail || `HTTP ${resp.status}`)
  }
  return resp.json()
}

export const api = {
  async createProject(path: string, name?: string): Promise<ProjectInfo> {
    return fetchJSON('/projects', {
      method: 'POST',
      body: JSON.stringify({ path, name }),
    })
  },

  async listProjects(): Promise<ProjectInfo[]> {
    return fetchJSON('/projects')
  },

  async getProject(projectId: string): Promise<ProjectInfo> {
    return fetchJSON(`/projects/${projectId}`)
  },

  async ingestText(projectId: string, content: string, filename: string, format: string): Promise<IngestResponse> {
    return fetchJSON(`/projects/${projectId}/documents/text`, {
      method: 'POST',
      body: JSON.stringify({ content, filename, format }),
    })
  },

  async listDocuments(projectId: string): Promise<{ documents: any[] }> {
    return fetchJSON(`/projects/${projectId}/documents`)
  },

  async getDocument(projectId: string, docId: string): Promise<Document> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}`)
  },

  async getHeadGraph(projectId: string): Promise<CogGraph> {
    return fetchJSON(`/projects/${projectId}/graphs/head`)
  },

  async getGraph(projectId: string, graphId: string): Promise<CogGraph> {
    return fetchJSON(`/projects/${projectId}/graphs/${graphId}`)
  },

  async getGraphStats(projectId: string, graphId: string): Promise<Record<string, unknown>> {
    return fetchJSON(`/projects/${projectId}/graphs/${graphId}/stats`)
  },

  async getNode(projectId: string, graphId: string, nodeId: string): Promise<any> {
    return fetchJSON(`/projects/${projectId}/graphs/${graphId}/nodes/${nodeId}`)
  },

  async getNodeNeighborhood(projectId: string, graphId: string, nodeId: string, radius = 1): Promise<{ nodes: any[]; edges: any[] }> {
    return fetchJSON(`/projects/${projectId}/graphs/${graphId}/nodes/${nodeId}/neighborhood?radius=${radius}`)
  },

  async query(projectId: string, q: string): Promise<{ results: any[]; query: string }> {
    return fetchJSON(`/projects/${projectId}/query`, {
      method: 'POST',
      body: JSON.stringify({ q }),
    })
  },

  async submitPatch(projectId: string, patch: Record<string, unknown>): Promise<PatchResponse> {
    return fetchJSON(`/projects/${projectId}/patches`, {
      method: 'POST',
      body: JSON.stringify({ patch }),
    })
  },

  async listPatches(projectId: string): Promise<{ patches: any[] }> {
    return fetchJSON(`/projects/${projectId}/patches`)
  },

  async getEvents(kind?: string): Promise<{ events: any[] }> {
    return fetchJSON(`/events${kind ? `?kind=${kind}` : ''}`)
  },

  /** Unified full-text search across documents and graph nodes. */
  async globalSearch(projectId: string, q: string): Promise<GlobalSearchResult> {
    return fetchJSON(`/search/${projectId}?q=${encodeURIComponent(q)}`)
  },

  // ─── Cognitive endpoints (iteration 19) ────────────────────────────

  async runCognitiveCycle(projectId: string): Promise<CognitiveCycleResult> {
    return fetchJSON(`/projects/${projectId}/cognitive/cycle`, { method: 'POST' })
  },

  async explainNode(projectId: string, graphId: string, nodeId: string): Promise<Explanation> {
    return fetchJSON(`/projects/${projectId}/graphs/${graphId}/nodes/${nodeId}/explain`)
  },

  async structuredQuery(projectId: string, graphId: string, q: string): Promise<QueryResult> {
    return fetchJSON(`/projects/${projectId}/graphs/${graphId}/query`, {
      method: 'POST',
      body: JSON.stringify({ q }),
    })
  },

  async getTimeline(projectId: string): Promise<TimelineResponse> {
    return fetchJSON(`/projects/${projectId}/timeline`)
  },

  async diffGraphs(projectId: string, graphId1: string, graphId2: string): Promise<DiffResult> {
    return fetchJSON(`/projects/${projectId}/graphs/${graphId1}/diff/${graphId2}`)
  },

  /** Structural diff between two graph versions (added/removed/changed nodes & edges). */
  async diffGraphVersions(projectId: string, fromId: string, toId: string): Promise<VersionDiffResult> {
    const qs = new URLSearchParams({ from: fromId, to: toId })
    return fetchJSON(`/projects/${projectId}/graphs/diff?${qs.toString()}`)
  },

  // ─── Async ingestion with job tracking ──────────────────────────────

  async uploadFileAsync(projectId: string, file: File): Promise<{ job_id: string; status: string; file_size: number }> {
    const formData = new FormData()
    formData.append('file', file)
    const resp = await fetch(`${API_BASE}/projects/${projectId}/documents/upload-async`, {
      method: 'POST',
      body: formData,
    })
    if (!resp.ok) {
      const error = await resp.json().catch(() => ({ detail: resp.statusText }))
      throw new Error(error.detail || `HTTP ${resp.status}`)
    }
    return resp.json()
  },

  async getJob(projectId: string, jobId: string): Promise<IngestionJob> {
    return fetchJSON(`/projects/${projectId}/jobs/${jobId}`)
  },

  async cancelJob(projectId: string, jobId: string): Promise<{ job_id: string; status: string }> {
    return fetchJSON(`/projects/${projectId}/jobs/${jobId}`, { method: 'DELETE' })
  },

  async listJobs(projectId: string): Promise<{ jobs: IngestionJob[] }> {
    return fetchJSON(`/projects/${projectId}/jobs`)
  },

  /** Create an SSE connection for real-time job progress. Returns the EventSource. */
  createJobProgressStream(projectId: string, jobId: string): EventSource {
    return new EventSource(`${API_BASE}/projects/${projectId}/jobs/${jobId}/stream`)
  },

  // ─── Google Drive integration ────────────────────────────────────────

  async getGoogleConfig(): Promise<GoogleConfig> {
    return fetchJSON('/auth/google/config')
  },

  async getGoogleAuthUrl(redirectUri: string): Promise<{ auth_url: string }> {
    return fetchJSON(`/auth/google/url?redirect_uri=${encodeURIComponent(redirectUri)}`)
  },

  async exchangeGoogleCode(
    code: string,
    redirectUri: string,
    userId: string,
  ): Promise<{ connected: boolean; email: string }> {
    return fetchJSON('/auth/google/callback', {
      method: 'POST',
      body: JSON.stringify({ code, redirect_uri: redirectUri, user_id: userId }),
    })
  },

  async getGoogleStatus(userId: string): Promise<{ connected: boolean; email: string | null }> {
    return fetchJSON(`/auth/google/status/${userId}`)
  },

  async disconnectGoogle(userId: string): Promise<{ disconnected: boolean }> {
    return fetchJSON(`/auth/google/disconnect/${userId}`, { method: 'POST' })
  },

  async listDriveFiles(
    userId: string,
    params?: { query?: string; folder_id?: string; file_type?: string; page_size?: number },
  ): Promise<{ files: DriveFile[] }> {
    const qs = new URLSearchParams()
    if (params?.query) qs.set('query', params.query)
    if (params?.folder_id) qs.set('folder_id', params.folder_id)
    if (params?.file_type) qs.set('file_type', params.file_type)
    if (params?.page_size) qs.set('page_size', String(params.page_size))
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return fetchJSON(`/drive/files/${userId}${suffix}`)
  },

  async importDriveFile(
    userId: string,
    fileId: string,
    projectId: string,
  ): Promise<{ imported: boolean; document_id: string; graph_id: string }> {
    return fetchJSON(`/drive/import/${userId}/${fileId}?project_id=${encodeURIComponent(projectId)}`, {
      method: 'POST',
    })
  },

  // ─── Templates + export ──────────────────────────────────────────────

  /** List all available document templates. */
  async getTemplates(): Promise<{ templates: TemplateInfo[] }> {
    return fetchJSON('/templates')
  },

  /** Save a user-defined (custom) template. */
  async saveCustomTemplate(template: CustomTemplateInput): Promise<SaveCustomTemplateResult> {
    return fetchJSON('/templates/custom', {
      method: 'POST',
      body: JSON.stringify(template),
    })
  },

  /** Apply a template to a document. */
  async applyTemplate(projectId: string, docId: string, templateId: string): Promise<ApplyTemplateResult> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/apply-template`, {
      method: 'POST',
      body: JSON.stringify({ template_id: templateId }),
    })
  },

  /** Get the template currently applied to a document (if any). */
  async getAppliedTemplate(projectId: string, docId: string): Promise<AppliedTemplateResult> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/applied-template`)
  },

  /**
   * Export a graph in the specified format. Returns the raw exported
   * content as a string. The server sets a Content-Disposition header
   * for download; the caller decides whether to trigger a download or
   * show a preview.
   */
  async exportToFormat(
    projectId: string,
    graphId: string,
    format: ExportFormat,
    templateId?: string,
  ): Promise<string> {
    const qs = new URLSearchParams()
    if (templateId) qs.set('template', templateId)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    const resp = await fetch(
      `${API_BASE}/projects/${projectId}/graphs/${graphId}/export/${format}${suffix}`,
    )
    if (!resp.ok) {
      const error = await resp.json().catch(() => ({ detail: resp.statusText }))
      throw new Error(error.detail || `HTTP ${resp.status}`)
    }
    return resp.text()
  },

  // ─── Doc↔Graph sync ──────────────────────────────────────────────────

  async syncToGraph(
    projectId: string,
    docId: string,
    body?: { old_text?: string; new_text?: string },
  ): Promise<SyncToGraphResult> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/sync-to-graph`, {
      method: 'POST',
      body: body ? JSON.stringify(body) : undefined,
    })
  },

  async syncToDoc(
    projectId: string,
    graphId: string,
    body?: { document_id?: string },
  ): Promise<SyncToDocResult> {
    return fetchJSON(`/projects/${projectId}/graphs/${graphId}/sync-to-doc`, {
      method: 'POST',
      body: body ? JSON.stringify(body) : undefined,
    })
  },

  async getSyncStatus(projectId: string, docId: string): Promise<SyncStatus> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/sync-status`)
  },

  // ─── Graph operations (merge / split / extract) ─────────────────────

  /** Merge 2+ selected nodes into one, preserving external edges. */
  async mergeNodes(projectId: string, graphId: string, nodeIds: string[]): Promise<CogGraph> {
    return fetchJSON(`/projects/${projectId}/graphs/${graphId}/merge`, {
      method: 'POST',
      body: JSON.stringify({ node_ids: nodeIds }),
    })
  },

  /** Split a node into `count` nodes, distributing its edges round-robin. */
  async splitNode(projectId: string, graphId: string, nodeId: string, count: number = 2): Promise<CogGraph> {
    return fetchJSON(`/projects/${projectId}/graphs/${graphId}/split`, {
      method: 'POST',
      body: JSON.stringify({ node_id: nodeId, count }),
    })
  },

  /** Extract a subgraph containing only the selected nodes and edges between them. */
  async extractSubgraph(projectId: string, graphId: string, nodeIds: string[]): Promise<CogGraph> {
    return fetchJSON(`/projects/${projectId}/graphs/${graphId}/extract`, {
      method: 'POST',
      body: JSON.stringify({ node_ids: nodeIds }),
    })
  },
}

// ─── Google Drive types ────────────────────────────────────────────────

export interface GoogleConfig {
  client_id: string
  configured: boolean
  picker_api_key: string | null
}

export interface DriveFile {
  id: string
  name: string
  mimeType: string
  modifiedTime: string
  iconLink?: string
  thumbnailLink?: string
  size?: string
}

// ─── Cognitive types ──────────────────────────────────────────────────

export interface CognitiveCycleResult {
  input_graph_id: string
  final_graph_id: string | null
  cycles_completed: number
  total_edges_added: number
  total_beliefs_revised: number
  total_contradictions_found: number
  total_events_published: number
  final_graph: CogGraph | null
}

export interface EvidenceItem {
  source: string
  description: string
  document_id: string | null
  snippet: string | null
  confidence: number
  supporting_node_id: string | null
  supporting_node_label: string | null
}

export interface ReasoningStep {
  step_type: string
  description: string
  inputs: string[]
  outputs: string[]
  confidence_before: number
  confidence_after: number
}

export interface Explanation {
  node_id: string
  node_label: string
  epistemic_state: string
  confidence: number
  evidence: EvidenceItem[]
  reasoning_chain: ReasoningStep[]
  supporting_nodes: string[]
  contradicting_nodes: string[]
  supersession_history: any[]
  summary: string
}

export interface QueryResult {
  node_count: number
  edge_count: number
  nodes: any[]
  edges: any[]
  explanation: string
}

export interface TimelineVersion {
  graph_id: string
  timestamp: string
  node_count: number
  edge_count: number
  author: string
}

export interface TimelineEntry {
  timestamp: string
  event_type: string
  description: string
  graph_id: string | null
  node_id: string | null
}

export interface TimelineResponse {
  versions: TimelineVersion[]
  timeline: TimelineEntry[]
}

export interface DiffResult {
  from_graph_id: string
  to_graph_id: string
  summary: Record<string, number>
  nodes_added: any[]
  nodes_removed: any[]
  edges_added: any[]
  edges_removed: any[]
  epistemic_changes: any[]
}

/** Structural diff between two graph versions (from the /graphs/diff endpoint). */
export interface VersionDiffSummary {
  node_additions: number
  node_removals: number
  node_changes: number
  edge_additions: number
  edge_removals: number
  edge_changes: number
}

export interface VersionDiffResult {
  added_nodes: Node[]
  removed_nodes: Node[]
  changed_nodes: Node[]
  added_edges: Edge[]
  removed_edges: Edge[]
  changed_edges: Edge[]
  summary: VersionDiffSummary
}

export interface IngestionJob {
  job_id: string
  project_id: string
  filename: string
  status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled'
  progress_pct: number
  phase: string
  chunks_processed: number
  nodes_extracted: number
  edges_extracted: number
  bytes_processed: number
  file_size: number
  error: string | null
  created_at: string
  updated_at: string
}

// ─── Global search types ──────────────────────────────────────────────

/** A single document search hit returned by the unified search endpoint. */
export interface GlobalSearchDocument {
  document_id: string
  filename: string
}

/** A single graph-node search hit returned by the unified search endpoint. */
export interface GlobalSearchNode {
  node_id: string
  label: string
  content: string
}

/** Result of the unified /search/{project_id} endpoint. */
export interface GlobalSearchResult {
  documents: GlobalSearchDocument[]
  nodes: GlobalSearchNode[]
  query: string
}

// ─── Export + template types ───────────────────────────────────────────

/** Supported graph export formats. */
export type ExportFormat = 'markdown' | 'latex' | 'html' | 'json' | 'mermaid' | 'csv'

/** A single template section returned by the /templates endpoint. */
export interface TemplateSectionInfo {
  title: string
  node_kinds: string[]
  edge_kinds: string[]
  order: number
  required: boolean
}

/** A document template returned by the /templates endpoint. */
export interface TemplateInfo {
  id: string
  name: string
  description: string
  sections: TemplateSectionInfo[]
  style: string
  export_format: string
  /** Display category for grouping (Academic, Business, Creative, Minimal, Custom). */
  category: string
  /** True for user-defined templates (as opposed to built-ins). */
  custom: boolean
}

/** A single section in a custom template save request. */
export interface CustomTemplateSectionInput {
  title: string
  node_kinds?: string[]
  edge_kinds?: string[]
  order?: number
  required?: boolean
}

/** Request body for saving a user-defined template. */
export interface CustomTemplateInput {
  id: string
  name: string
  description?: string
  category?: string
  style?: string
  export_format?: string
  sections?: CustomTemplateSectionInput[]
}

/** Response from POST /templates/custom. */
export interface SaveCustomTemplateResult {
  template: TemplateInfo
}

/** Response from POST /documents/{doc_id}/apply-template. */
export interface ApplyTemplateResult {
  applied: boolean
  document_id: string
  template_id: string
  template: TemplateInfo
}

/** Response from GET /documents/{doc_id}/applied-template. */
export interface AppliedTemplateResult {
  applied: boolean
  document_id: string
  template_id: string | null
  template: TemplateInfo | null
}

// ─── Sync types ──────────────────────────────────────────────────────────

/** A single conflict between document and graph during sync. */
export interface SyncConflictItem {
  node_id: string
  doc_text: string
  graph_label: string
  description: string
}

/** Sync status for a document. */
export interface SyncStatus {
  last_synced: string | null
  has_conflicts: boolean
  conflict_count: number
  conflicts: SyncConflictItem[]
}

/** A document change produced by a sync operation. */
export interface SyncDocChange {
  change_type: 'replace' | 'insert' | 'delete'
  char_start: number
  char_end: number
  old_text: string
  new_text: string
  node_id: string | null
  reason: string
}

/** Result of a sync-to-graph operation. */
export interface SyncToGraphResult {
  synced: boolean
  document_id: string
  graph_id: string
  patches: Record<string, unknown>[]
  doc_changes: SyncDocChange[]
  conflicts: SyncConflictItem[]
  summary: string
  sync_status: SyncStatus
}

/** Result of a sync-to-doc operation. */
export interface SyncToDocResult {
  synced: boolean
  document_id: string
  graph_id: string
  doc_changes: SyncDocChange[]
  new_content: string
  summary: string
  sync_status: SyncStatus
}


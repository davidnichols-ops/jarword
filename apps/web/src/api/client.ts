/** API client — talks to the Jarword FastAPI server. */

import type { CogGraph, Document, Edge, IngestResponse, Node, PatchResponse, ProjectInfo } from '../types'

const API_BASE = '/api'
const CLIENT_ID_KEY = 'jarword-client-id'

export function getClientId(): string {
  try {
    let id = localStorage.getItem(CLIENT_ID_KEY)
    if (!id) {
      id =
        typeof crypto !== 'undefined' && 'randomUUID' in crypto
          ? crypto.randomUUID()
          : `client-${Date.now()}-${Math.random().toString(36).slice(2)}`
      localStorage.setItem(CLIENT_ID_KEY, id)
    }
    return id
  } catch {
    return 'test-client'
  }
}

function clientHeaders(extra: Record<string, string> = {}): Record<string, string> {
  return { 'X-Client-Id': getClientId(), ...extra }
}

async function fetchJSON<T>(url: string, options?: RequestInit): Promise<T> {
  const headers = new Headers(clientHeaders())
  if (options?.headers) {
    const extra = new Headers(options.headers)
    extra.forEach((value, key) => headers.set(key, value))
  }
  if (!headers.has('Content-Type') && (!options?.body || typeof options.body === 'string')) {
    headers.set('Content-Type', 'application/json')
  }
  const resp = await fetch(`${API_BASE}${url}`, {
    ...options,
    headers,
  })
  // Detect HTML responses (SPA fallback when no backend is running).
  const contentType = resp.headers.get('content-type') || ''
  if (contentType.includes('text/html')) {
    throw new Error('Server not available. Run the Jarword backend server to use this feature.')
  }
  if (!resp.ok) {
    const error = await resp.json().catch(() => ({ detail: resp.statusText }))
    throw new Error(error.detail || `HTTP ${resp.status}`)
  }
  // Guard against non-JSON success responses.
  if (!contentType.includes('application/json')) {
    throw new Error('Server returned a non-JSON response. The backend may not be running.')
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
      headers: clientHeaders(),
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

  async getGoogleAuthUrl(redirectUri: string, state?: string): Promise<{ auth_url: string }> {
    const params = `redirect_uri=${encodeURIComponent(redirectUri)}${state ? `&state=${encodeURIComponent(state)}` : ''}`
    return fetchJSON(`/auth/google/url?${params}`)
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

  // ─── Obsidian export/import ──────────────────────────────────────────

  /** Export the project's head graph to an Obsidian vault on disk. */
  async exportToObsidian(projectId: string, outputDir: string): Promise<ObsidianExportResult> {
    return fetchJSON(`/projects/${projectId}/obsidian/export`, {
      method: 'POST',
      body: JSON.stringify({ output_dir: outputDir }),
    })
  },

  /** Import an Obsidian vault folder as a Jarword document. */
  async importFromObsidian(projectId: string, vaultDir: string): Promise<ObsidianImportResult> {
    return fetchJSON(`/projects/${projectId}/obsidian/import`, {
      method: 'POST',
      body: JSON.stringify({ vault_dir: vaultDir }),
    })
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

  // ─── Cognitive agents ─────────────────────────────────────────────────

  /** Run a cognitive agent against the project's head graph. */
  async runAgent(
    projectId: string,
    agentType: string,
    options?: { focus_area?: string; depth?: number; model?: string },
  ): Promise<AgentRunResult> {
    return fetchJSON(`/projects/${projectId}/agents/${agentType}/run`, {
      method: 'POST',
      body: JSON.stringify(options ?? {}),
    })
  },

  /** Get the agent run history for a project. */
  async getAgentHistory(projectId: string): Promise<AgentHistoryResult> {
    return fetchJSON(`/projects/${projectId}/agents/history`)
  },

  /** List the available cognitive agents. */
  async listAgents(projectId: string): Promise<AgentListResult> {
    return fetchJSON(`/projects/${projectId}/agents`)
  },

  // ─── Formula evaluation ─────────────────────────────────────────────

  /** Evaluate a formula via the backend FormulaEngine. */
  async evaluateFormula(
    projectId: string,
    formula: string,
    cellContext?: { row: number; col: number; sheet?: string },
    cells?: Record<string, unknown>,
  ): Promise<FormulaResult> {
    return fetchJSON(`/projects/${projectId}/grid/formula`, {
      method: 'POST',
      body: JSON.stringify({
        formula,
        cell_context: cellContext,
        cells: cells ?? {},
      }),
    })
  },

  // ─── Semantic search ────────────────────────────────────────────────

  /** Search for nodes semantically similar to a query string. */
  async semanticSearch(
    projectId: string,
    graphId: string,
    queryOrOptions: string | { query: string; top_k?: number; node_kinds?: string[]; min_score?: number },
    options?: { top_k?: number; node_kinds?: string[]; min_score?: number },
  ): Promise<SemanticSearchResult> {
    const query = typeof queryOrOptions === 'string' ? queryOrOptions : queryOrOptions.query
    const opts = typeof queryOrOptions === 'string' ? options : queryOrOptions
    return fetchJSON(`/projects/${projectId}/graphs/${graphId}/semantic-search`, {
      method: 'POST',
      body: JSON.stringify({
        query,
        top_k: opts?.top_k ?? 10,
        node_kinds: opts?.node_kinds,
        min_score: opts?.min_score ?? 0.0,
      }),
    })
  },

  /** Build the embedding index for a graph. */
  async buildEmbeddings(
    projectId: string,
    graphId: string,
  ): Promise<BuildEmbeddingsResult> {
    return fetchJSON(`/projects/${projectId}/graphs/${graphId}/build-embeddings`, {
      method: 'POST',
    })
  },

  // ─── Chat ────────────────────────────────────────────────────────────

  /** Send a message to the chat controller. */
  async chat(
    projectId: string,
    message: string,
    options?: {
      selected_node_id?: string
      active_surface?: string
      selectedNodeId?: string | null
      activeSurface?: string
    },
  ): Promise<ChatResponse> {
    return fetchJSON(`/projects/${projectId}/chat`, {
      method: 'POST',
      body: JSON.stringify({
        message,
        selected_node_id: options?.selected_node_id ?? options?.selectedNodeId ?? undefined,
        active_surface: options?.active_surface ?? options?.activeSurface ?? 'graph',
      }),
    })
  },

  // ─── Track Changes ───────────────────────────────────────────────────

  /** List tracked changes for a document. */
  async listTrackChanges(
    projectId: string,
    docId: string,
    status?: 'pending' | 'accepted' | 'rejected',
  ): Promise<{ changes: TrackChange[] }> {
    const qs = new URLSearchParams()
    if (status) qs.set('status', status)
    const q = qs.toString()
    return fetchJSON(`/projects/${projectId}/documents/${docId}/changes${q ? `?${q}` : ''}`)
  },

  /** Record a new tracked change. */
  async createTrackChange(
    projectId: string,
    docId: string,
    change: {
      author: string
      change_type: 'insert' | 'delete'
      char_start: number
      char_end: number
      old_text?: string
      new_text?: string
      note?: string
    },
  ): Promise<TrackChange> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/changes`, {
      method: 'POST',
      body: JSON.stringify(change),
    })
  },

  /** Accept a tracked change. */
  async acceptTrackChange(
    projectId: string,
    docId: string,
    changeId: string,
  ): Promise<TrackChange> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/changes/${changeId}/accept`, {
      method: 'POST',
    })
  },

  /** Reject a tracked change. */
  async rejectTrackChange(
    projectId: string,
    docId: string,
    changeId: string,
  ): Promise<TrackChange> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/changes/${changeId}/reject`, {
      method: 'POST',
    })
  },

  /** Accept all pending changes. */
  async acceptAllTrackChanges(
    projectId: string,
    docId: string,
  ): Promise<{ accepted: number }> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/changes/accept-all`, {
      method: 'POST',
    })
  },

  /** Reject all pending changes. */
  async rejectAllTrackChanges(
    projectId: string,
    docId: string,
  ): Promise<{ rejected: number }> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/changes/reject-all`, {
      method: 'POST',
    })
  },

  // ─── Inline Comments ─────────────────────────────────────────────────

  /** List comment threads for a document. */
  async listComments(
    projectId: string,
    docId: string,
  ): Promise<{ threads: CommentThread[] }> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/comments`)
  },

  /** Create a new comment on a text range. */
  async createComment(
    projectId: string,
    docId: string,
    comment: {
      author: string
      char_start: number
      char_end: number
      text: string
      parent_id?: string
      thread_id?: string
    },
  ): Promise<Comment> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/comments`, {
      method: 'POST',
      body: JSON.stringify(comment),
    })
  },

  /** Reply to an existing comment thread. */
  async replyToComment(
    projectId: string,
    docId: string,
    threadId: string,
    reply: { author: string; text: string },
  ): Promise<Comment> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/comments/${threadId}/reply`, {
      method: 'POST',
      body: JSON.stringify(reply),
    })
  },

  /** Resolve a comment thread. */
  async resolveComment(
    projectId: string,
    docId: string,
    threadId: string,
  ): Promise<{ resolved: number }> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/comments/${threadId}/resolve`, {
      method: 'POST',
    })
  },

  /** Unresolve a comment thread. */
  async unresolveComment(
    projectId: string,
    docId: string,
    threadId: string,
  ): Promise<{ unresolved: number }> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/comments/${threadId}/unresolve`, {
      method: 'POST',
    })
  },

  /** Delete a single comment. */
  async deleteComment(
    projectId: string,
    docId: string,
    commentId: string,
  ): Promise<{ deleted: boolean }> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/comments/${commentId}`, {
      method: 'DELETE',
    })
  },

  /** Delete an entire comment thread. */
  async deleteCommentThread(
    projectId: string,
    docId: string,
    threadId: string,
  ): Promise<{ deleted: number }> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/comments/threads/${threadId}`, {
      method: 'DELETE',
    })
  },

  // ─── Version History ─────────────────────────────────────────────────

  /** List all version snapshots for a document. */
  async listVersions(
    projectId: string,
    docId: string,
  ): Promise<{ versions: DocumentVersion[] }> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/versions`)
  },

  /** Get a specific version snapshot. */
  async getVersion(
    projectId: string,
    docId: string,
    version: number,
  ): Promise<DocumentVersion> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/versions/${version}`)
  },

  /** Create a new version snapshot. */
  async createVersion(
    projectId: string,
    docId: string,
    snapshot: {
      content: string
      title?: string
      graph_id?: string
      author?: string
    },
  ): Promise<DocumentVersion> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/versions`, {
      method: 'POST',
      body: JSON.stringify(snapshot),
    })
  },

  /** Restore a document to a specific version. */
  async restoreVersion(
    projectId: string,
    docId: string,
    version: number,
  ): Promise<{ restored: boolean; version: number; content: string }> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/versions/${version}/restore`, {
      method: 'POST',
    })
  },

  /** Delete a version snapshot. */
  async deleteVersion(
    projectId: string,
    docId: string,
    version: number,
  ): Promise<{ deleted: boolean }> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/versions/${version}`, {
      method: 'DELETE',
    })
  },

  // ─── Find & Replace ──────────────────────────────────────────────────

  /** Find matches in a document. */
  async findInDocument(
    projectId: string,
    docId: string,
    query: string,
    options?: Omit<FindReplaceOptions, 'apply'>,
  ): Promise<FindReplaceResult> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/find-replace`, {
      method: 'POST',
      body: JSON.stringify({ query, ...options }),
    })
  },

  /** Replace in a document. */
  async replaceInDocument(
    projectId: string,
    docId: string,
    query: string,
    replacement: string,
    options?: FindReplaceOptions,
  ): Promise<FindReplaceResult> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/find-replace`, {
      method: 'POST',
      body: JSON.stringify({ query, replacement, ...options }),
    })
  },

  // ─── Table of Contents ───────────────────────────────────────────────

  /** Get the table of contents for a document. */
  async getTableOfContents(
    projectId: string,
    docId: string,
  ): Promise<{ entries: TOCEntry[] }> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/toc`)
  },

  // ─── Citations ──────────────────────────────────────────────────────

  /** Search for citations across multiple sources. */
  async searchCitations(
    projectId: string,
    query: string,
    source?: CitationSource,
    limit?: number,
  ): Promise<{ results: CitationSearchHit[]; query: string; source: string }> {
    const qs = new URLSearchParams({ q: query })
    if (source) qs.set('source', source)
    if (limit) qs.set('limit', String(limit))
    return fetchJSON(`/projects/${projectId}/citations/search?${qs.toString()}`)
  },

  /** Insert a citation into a document. */
  async insertCitation(
    projectId: string,
    citation: CitationSearchHit | CitationData,
    documentId?: string,
    format?: string,
  ): Promise<{ inserted: boolean; document_id: string | null; citation: SavedCitation; text: string }> {
    return fetchJSON(`/projects/${projectId}/citations/insert`, {
      method: 'POST',
      body: JSON.stringify({ ...citation, document_id: documentId, format }),
    })
  },

  /** List all saved citations for a project. */
  async listCitations(projectId: string): Promise<{ citations: SavedCitation[] }> {
    return fetchJSON(`/projects/${projectId}/citations`)
  },

  /** Save a citation to the project's citation library. */
  async saveCitation(
    projectId: string,
    citation: CitationSearchHit | CitationData,
  ): Promise<{ saved: boolean; citation: SavedCitation }> {
    return fetchJSON(`/projects/${projectId}/citations`, {
      method: 'POST',
      body: JSON.stringify(citation),
    })
  },

  /** Delete a saved citation. */
  async deleteCitation(projectId: string, citationId: string): Promise<{ deleted: boolean; citation_id: string }> {
    return fetchJSON(`/projects/${projectId}/citations/${citationId}`, { method: 'DELETE' })
  },

  /** Export citations in the specified format. */
  async exportCitations(
    projectId: string,
    format: CitationExportFormat,
    citationIds?: string[],
  ): Promise<string> {
    const qs = new URLSearchParams({ format })
    if (citationIds && citationIds.length > 0) {
      qs.set('citation_ids', citationIds.join(','))
    }
    const resp = await fetch(
      `${API_BASE}/projects/${projectId}/citations/export?${qs.toString()}`,
    )
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
    return resp.text()
  },

  // ─── Spellcheck ─────────────────────────────────────────────────────

  /** Check spelling and grammar in a document. */
  async spellcheck(
    projectId: string,
    docId: string,
    text?: string,
  ): Promise<SpellcheckResult> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}/spellcheck`, {
      method: 'POST',
      body: text ? JSON.stringify({ text }) : undefined,
    })
  },

  // ─── File ingestion ─────────────────────────────────────────────────

  /** Ingest a file (PDF, DOCX, TXT, MD) and create a document + graph. */
  async ingestFile(projectId: string, file: File): Promise<IngestFileResult> {
    const formData = new FormData()
    formData.append('file', file)
    const resp = await fetch(`${API_BASE}/projects/${projectId}/ingest-file`, {
      method: 'POST',
      headers: clientHeaders(),
      body: formData,
    })
    if (!resp.ok) {
      const error = await resp.json().catch(() => ({ detail: resp.statusText }))
      throw new Error(error.detail || `HTTP ${resp.status}`)
    }
    return resp.json()
  },

  // ─── LLM extraction ─────────────────────────────────────────────────

  /** List available LLM providers. */
  async getLLMProviders(projectId: string): Promise<{ providers: LLMProviderInfo[] }> {
    return fetchJSON(`/projects/${projectId}/llm-providers`)
  },

  /** Run LLM-based extraction on a document. */
  async extractWithLLM(
    projectId: string,
    docId: string,
    options: {
      provider?: string
      model?: string
      confidence_threshold?: number
      max_nodes?: number
      options?: { confidence_threshold?: number; max_nodes?: number; fallback?: boolean }
    },
  ): Promise<LLMExtractResult> {
    const opts = options.options ?? {
      confidence_threshold: options.confidence_threshold,
      max_nodes: options.max_nodes,
    }
    return fetchJSON(`/projects/${projectId}/documents/${docId}/extract-llm`, {
      method: 'POST',
      body: JSON.stringify({
        provider: options.provider ?? 'ollama',
        model: options.model ?? 'llama3.1:8b',
        options: opts,
      }),
    })
  },

  // ─── Zotero ─────────────────────────────────────────────────────────

  /** List Zotero collections. */
  async getZoteroCollections(
    projectId: string,
    apiKey: string,
    libraryId: string,
    libraryType?: string,
  ): Promise<{ collections: ZoteroCollection[] }> {
    const qs = new URLSearchParams({ api_key: apiKey, library_id: libraryId })
    if (libraryType) qs.set('library_type', libraryType)
    return fetchJSON(`/projects/${projectId}/zotero/collections?${qs.toString()}`)
  },

  /** List Zotero items, optionally filtered by collection. */
  async getZoteroItems(
    projectId: string,
    apiKey: string,
    libraryId: string,
    options?: { collectionId?: string; libraryType?: string },
  ): Promise<{ items: ZoteroItem[] }> {
    const qs = new URLSearchParams({ api_key: apiKey, library_id: libraryId })
    if (options?.collectionId) qs.set('collection_id', options.collectionId)
    if (options?.libraryType) qs.set('library_type', options.libraryType)
    return fetchJSON(`/projects/${projectId}/zotero/items?${qs.toString()}`)
  },

  /** Import Zotero references as graph nodes. */
  async importZotero(
    projectId: string,
    body: { api_key: string; library_id: string; library_type?: string; collection_id?: string; item_keys?: string[] },
  ): Promise<ZoteroImportResult> {
    return fetchJSON(`/projects/${projectId}/zotero/import`, {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },

  // ─── Benchmarks ─────────────────────────────────────────────────────

  /** Run performance benchmarks at the given scales. */
  async runBenchmarks(
    projectId: string,
    scales?: number[],
  ): Promise<BenchmarkResponse> {
    return fetchJSON(`/projects/${projectId}/benchmark`, {
      method: 'POST',
      body: JSON.stringify({
        scales: scales ?? [100, 1000, 10000],
      }),
    })
  },

  // ─── Jupyter kernels ─────────────────────────────────────────────────

  /** Get Jupyter availability and the list of running kernels. */
  async getJupyterStatus(
    projectId: string,
  ): Promise<{ available: boolean; kernels: JupyterKernel[] }> {
    return fetchJSON(`/projects/${projectId}/jupyter/status`)
  },

  /** Start a new Jupyter kernel. Returns the kernel id. */
  async startJupyterKernel(
    projectId: string,
    kernelName: string = 'python3',
  ): Promise<{ kernel_id: string }> {
    return fetchJSON(`/projects/${projectId}/jupyter/kernels`, {
      method: 'POST',
      body: JSON.stringify({ kernel_name: kernelName }),
    })
  },

  /** List all running Jupyter kernels. */
  async listJupyterKernels(
    projectId: string,
  ): Promise<{ kernels: JupyterKernel[] }> {
    return fetchJSON(`/projects/${projectId}/jupyter/kernels`)
  },

  /** Stop a running Jupyter kernel. */
  async stopJupyterKernel(
    projectId: string,
    kernelId: string,
  ): Promise<{ stopped: boolean }> {
    return fetchJSON(`/projects/${projectId}/jupyter/kernels/${kernelId}`, {
      method: 'DELETE',
    })
  },

  /** Restart a running Jupyter kernel. */
  async restartJupyterKernel(
    projectId: string,
    kernelId: string,
  ): Promise<{ restarted: boolean }> {
    return fetchJSON(`/projects/${projectId}/jupyter/kernels/${kernelId}/restart`, {
      method: 'POST',
    })
  },

  /** Execute code in a Jupyter kernel and return the ExecutionResult. */
  async executeJupyterCode(
    projectId: string,
    kernelId: string,
    code: string,
    timeout: number = 30,
  ): Promise<ExecutionResult> {
    return fetchJSON(`/projects/${projectId}/jupyter/kernels/${kernelId}/execute`, {
      method: 'POST',
      body: JSON.stringify({ code, timeout }),
    })
  },

  // ─── Collaboration ──────────────────────────────────────────────────

  /** Create a new collaboration session for a project. */
  async createCollaborationSession(
    projectId: string,
  ): Promise<CollaborationSession> {
    return fetchJSON(`/projects/${projectId}/collaboration/sessions`, {
      method: 'POST',
    })
  },

  /** List all open collaboration sessions for a project. */
  async listCollaborationSessions(
    projectId: string,
  ): Promise<{ sessions: CollaborationSession[] }> {
    return fetchJSON(`/projects/${projectId}/collaboration/sessions`)
  },

  /** Get the details of a single collaboration session. */
  async getCollaborationSession(
    projectId: string,
    sessionId: string,
  ): Promise<CollaborationSession> {
    return fetchJSON(`/projects/${projectId}/collaboration/sessions/${sessionId}`)
  },

  /** Add a participant to a collaboration session. */
  async addCollaborationParticipant(
    projectId: string,
    sessionId: string,
    participantId: string,
  ): Promise<CollaborationSession> {
    return fetchJSON(`/projects/${projectId}/collaboration/sessions/${sessionId}/participants`, {
      method: 'POST',
      body: JSON.stringify({ participant_id: participantId }),
    })
  },

  /** Remove a participant from a collaboration session. */
  async removeCollaborationParticipant(
    projectId: string,
    sessionId: string,
    participantId: string,
  ): Promise<CollaborationSession> {
    return fetchJSON(
      `/projects/${projectId}/collaboration/sessions/${sessionId}/participants/${participantId}`,
      { method: 'DELETE' },
    )
  },

  /** Close a collaboration session. */
  async closeCollaborationSession(
    projectId: string,
    sessionId: string,
  ): Promise<CollaborationSession> {
    return fetchJSON(`/projects/${projectId}/collaboration/sessions/${sessionId}/close`, {
      method: 'POST',
    })
  },
}

// ─── Google Drive types ────────────────────────────────────────────────

export interface GoogleConfig {
  client_id: string
  configured: boolean
  picker_api_key: string | null
  redirect_uri?: string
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
export type ExportFormat = 'markdown' | 'latex' | 'html' | 'json' | 'mermaid' | 'csv' | 'obsidian'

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

// ─── Agent types ────────────────────────────────────────────────────────

/** A GraphPatch-shaped proposal dict produced by a cognitive agent. */
export interface AgentProposedPatch {
  intent: string
  reason: string
  verification: string
  add_nodes: Node[]
  add_edges: Edge[]
}

/** A single finding from an agent's analysis. */
export interface AgentFinding {
  severity: 'info' | 'warning' | 'critical'
  description: string
  node_ids: string[]
}

/** Response from POST /projects/{id}/agents/{agent_type}/run. */
export interface AgentRunResult {
  agent_type: string
  status: string
  proposed_patches: AgentProposedPatch[]
  reasoning: string
  findings: AgentFinding[]
  duration_ms: number
}

/** A single entry in the agent run history. */
export interface AgentHistoryEntry {
  agent_type: string
  status: string
  proposed_patches: AgentProposedPatch[]
  reasoning: string
  findings: AgentFinding[]
  duration_ms: number
  focus_area: string | null
  depth: number
  model: string | null
  graph_id: string
  run_at: string
}

/** Response from GET /projects/{id}/agents/history. */
export interface AgentHistoryResult {
  history: AgentHistoryEntry[]
}

/** A single agent descriptor returned by GET /projects/{id}/agents. */
export interface AgentInfo {
  agent_type: string
  name: string
  description: string
}

/** Response from GET /projects/{id}/agents. */
export interface AgentListResult {
  agents: AgentInfo[]
}

// ─── Formula types ─────────────────────────────────────────────────────

/** Result of evaluating a formula via POST /projects/{id}/grid/formula. */
export interface FormulaResult {
  result: unknown
  error: string | null
  type: 'number' | 'string' | 'error'
}

// ─── Semantic search types ─────────────────────────────────────────────

/** A single semantic search result. */
export interface SemanticSearchHit {
  node_id: string
  label: string
  kind: string
  score: number
  preview: string
}

/** Alias for SemanticSearchHit (used by some components). */
export type SemanticSearchResultItem = SemanticSearchHit

/** Response from POST /graphs/{id}/semantic-search. */
export interface SemanticSearchResult {
  results: SemanticSearchHit[]
  indexed: boolean
}

/** Response from POST /graphs/{id}/build-embeddings. */
export interface BuildEmbeddingsResult {
  built: boolean
  graph_id: string
  indexed_nodes: number
  provider: string
  model: string
}

// ─── Chat types ────────────────────────────────────────────────────────

/** Response from POST /projects/{id}/chat. */
export interface ChatResponse {
  message: string
  tool_calls: ChatToolCall[]
  patch_proposals: Array<Record<string, unknown>>
  error: string | null
}

/** A tool call in a chat response. */
export interface ChatToolCall {
  name: string
  args: Record<string, unknown>
}

// ─── Track Changes types ───────────────────────────────────────────────

/** A single tracked change record. */
export interface TrackChange {
  id: string
  document_id: string
  author: string
  timestamp: string
  change_type: 'insert' | 'delete'
  char_start: number
  char_end: number
  old_text: string
  new_text: string
  status: 'pending' | 'accepted' | 'rejected'
  note: string
}

// ─── Inline Comments types ─────────────────────────────────────────────

/** A single comment in a thread. */
export interface Comment {
  id: string
  document_id: string
  thread_id: string
  author: string
  timestamp: string
  char_start: number
  char_end: number
  text: string
  resolved: boolean
  parent_id: string | null
}

/** A comment thread with its replies. */
export interface CommentThread {
  thread_id: string
  comments: Comment[]
  char_start: number
  char_end: number
  resolved: boolean
  author: string
}

// ─── Version History types ─────────────────────────────────────────────

/** A document version snapshot. */
export interface DocumentVersion {
  id: string
  document_id: string
  version: number
  content: string
  title: string
  graph_id: string | null
  timestamp: string
  author: string
}

// ─── Find & Replace types ──────────────────────────────────────────────

/** A find match with position. */
export interface FindMatch {
  char_start: number
  char_end: number
  text: string
  groups: string[]
}

/** Result of a find/replace operation. */
export interface FindReplaceResult {
  matches: FindMatch[]
  count: number
  content: string
  replaced: number
}

/** Options for find/replace. */
export interface FindReplaceOptions {
  case_sensitive?: boolean
  whole_word?: boolean
  regex?: boolean
  replace_all?: boolean
  apply?: boolean
}

// ─── Table of Contents types ───────────────────────────────────────────

/** A TOC entry with optional children. */
export interface TOCEntry {
  node_id: string
  label: string
  kind: string
  level: number
  char_start: number | null
  char_end: number | null
  document_id: string | null
  children: TOCEntry[]
}

// ─── Citation types ────────────────────────────────────────────────────

/** A citation search hit from Crossref/arXiv/Semantic Scholar. */
export interface CitationSearchHit {
  id: string
  title: string
  authors: string[]
  year: number | string
  source: string
  doi: string
  url: string
  abstract: string
  relevance_score?: number
  source_db?: string
}

/** A saved citation in the project library. */
export interface SavedCitation {
  id: string
  citation_id: string
  title: string
  authors: string[]
  year: number | string
  source: string
  doi: string
  url: string
  abstract: string
  relevance_score?: number
  source_db?: string
}

/** Citation data for insert/save operations. */
export interface CitationData {
  id?: string
  doi?: string
  url?: string
  title: string
  authors: string[]
  year?: string | number
  publication?: string
  source?: string
  abstract?: string
}

/** Supported citation export formats. */
export type CitationExportFormat = 'bibtex' | 'ris' | 'json' | 'csv' | 'csl-json' | 'formatted'

/** Citation source enum. */
export type CitationSource = 'all' | 'crossref' | 'arxiv' | 'semantic_scholar'

// ─── Spellcheck types ──────────────────────────────────────────────────

/** A single spellcheck error. */
export interface SpellcheckError {
  word: string
  line: number
  column: number
  suggestions: string[]
  type: 'spelling' | 'grammar'
  context: string
  char_start: number
  char_end: number
}

/** Spellcheck result. */
export interface SpellcheckResult {
  errors: SpellcheckError[]
  summary: {
    errors: number
    grammar: number
  }
}

// ─── File ingestion types ──────────────────────────────────────────────

/** Result of POST /projects/{id}/ingest-file. */
export interface IngestFileResult {
  document_id: string
  title: string
  pages: number
  word_count: number
  status: string
}

// ─── LLM extraction types ──────────────────────────────────────────────

/** LLM provider info. */
export interface LLMProviderInfo {
  name: string
  label: string
  available: boolean
  models: string[]
}

/** Result of POST /documents/{id}/extract-llm. */
export interface LLMExtractResult {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  nodes: any[]
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  edges: any[]
  confidence_scores: Record<string, number>
  duration_ms: number
  node_count: number
  edge_count: number
  provider: string
  model: string
  used_fallback: boolean
  graph_id?: string
}

// ─── Zotero types ──────────────────────────────────────────────────────

/** A Zotero collection. */
export interface ZoteroCollection {
  key: string
  name: string
  parent: string
}

/** A Zotero library item. */
export interface ZoteroItem {
  key: string
  item_type: string
  title: string
  authors: string[]
  year: string
  publication: string
  doi: string
  url: string
  abstract: string
  tags: string[]
}

/** Result of POST /zotero/import. */
export interface ZoteroImportResult {
  imported: number
  nodes_created: string[]
  errors: string[]
}

// ─── Benchmark types ───────────────────────────────────────────────────

/** A single benchmark entry. */
export interface BenchmarkEntry {
  name: string
  scale: number
  duration_ms: number
  ops_per_sec: number
  memory_mb: number
  iterations?: number
  metadata?: Record<string, unknown>
}

/** A benchmark regression comparison. */
export interface BenchmarkRegression {
  name: string
  scale: number
  baseline_ms: number
  actual_ms: number
  ratio: number
  is_regression: boolean
}

/** Response from POST /projects/{id}/benchmark. */
export interface BenchmarkResponse {
  results: BenchmarkEntry[]
  baseline: Record<string, Record<string, number>>
  regressions: BenchmarkRegression[]
  timestamp: string
  duration_ms: number
}

// ─── Jupyter types ─────────────────────────────────────────────────────

/** A running Jupyter kernel session. */
export interface JupyterKernel {
  kernel_id: string
  kernel_name: string
  status: string
  started_at: number
  mock: boolean
}

/** The outcome of executing a code string in a kernel. */
export interface ExecutionResult {
  status: 'ok' | 'error' | 'timeout'
  stdout: string
  stderr: string
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  result: any
  execution_count: number
  error_name: string | null
  error_value: string | null
  traceback: string[]
}

/** A single notebook cell after execution. */
export interface CellResult {
  cell_type: string
  source: string
  outputs: Record<string, unknown>[]
  execution_count: number
  metadata: Record<string, unknown>
}


// ─── Collaboration types ───────────────────────────────────────────────

/** A collaboration session (full detail from GET /sessions/{id}). */
export interface CollaborationSession {
  session_id: string
  project_id: string
  participants: string[]
  document_state: Record<string, unknown>
  created_at: string
  closed: boolean
  update_count: number
}

// ─── Obsidian types ────────────────────────────────────────────────────

/** Result of POST /projects/{id}/obsidian/export. */
export interface ObsidianExportResult {
  path: string
  nodes_exported: number
}

/** Result of POST /projects/{id}/obsidian/import. */
export interface ObsidianImportResult {
  document: Document
}

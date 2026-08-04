/** API client — simplified mobile client that talks to the Jarword FastAPI server.
 *
 * Mirrors the web client's endpoints but trimmed to what the mobile stub needs.
 * The base URL defaults to a local server; override via the JARWORD_API_BASE
 * environment variable or the Settings screen.
 */

import type {
  CogGraph,
  Document,
  Edge,
  IngestResponse,
  Node,
  PatchResponse,
  Project,
} from '../types'

const DEFAULT_BASE = 'http://localhost:8000/api'
const API_BASE = (process.env.JARWORD_API_BASE as string | undefined) ?? DEFAULT_BASE

async function fetchJSON<T>(url: string, options?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!resp.ok) {
    const error = await resp.json().catch(() => ({ detail: resp.statusText }))
    throw new Error(error.detail || `HTTP ${resp.status}`)
  }
  return resp.json() as Promise<T>
}

export const api = {
  /** Set the server base URL at runtime (e.g. from Settings). */
  setBaseURL(base: string): void {
    // In a real app this would update a module-level variable; kept simple here.
    void base
  },

  // ─── Projects ──────────────────────────────────────────────────────

  async listProjects(): Promise<Project[]> {
    return fetchJSON('/projects')
  },

  async getProject(projectId: string): Promise<Project> {
    return fetchJSON(`/projects/${projectId}`)
  },

  // ─── Documents ─────────────────────────────────────────────────────

  async listDocuments(projectId: string): Promise<{ documents: Document[] }> {
    return fetchJSON(`/projects/${projectId}/documents`)
  },

  async getDocument(projectId: string, docId: string): Promise<Document> {
    return fetchJSON(`/projects/${projectId}/documents/${docId}`)
  },

  // ─── Graphs ────────────────────────────────────────────────────────

  async getHeadGraph(projectId: string): Promise<CogGraph> {
    return fetchJSON(`/projects/${projectId}/graphs/head`)
  },

  async getGraph(projectId: string, graphId: string): Promise<CogGraph> {
    return fetchJSON(`/projects/${projectId}/graphs/${graphId}`)
  },

  async getNodeNeighborhood(
    projectId: string,
    graphId: string,
    nodeId: string,
    radius = 1,
  ): Promise<{ nodes: Node[]; edges: Edge[] }> {
    return fetchJSON(
      `/projects/${projectId}/graphs/${graphId}/nodes/${nodeId}/neighborhood?radius=${radius}`,
    )
  },

  // ─── Query ─────────────────────────────────────────────────────────

  async query(projectId: string, q: string): Promise<{ results: Node[]; query: string }> {
    return fetchJSON(`/projects/${projectId}/query`, {
      method: 'POST',
      body: JSON.stringify({ q }),
    })
  },

  // ─── Patches ───────────────────────────────────────────────────────

  async submitPatch(
    projectId: string,
    patch: Record<string, unknown>,
  ): Promise<PatchResponse> {
    return fetchJSON(`/projects/${projectId}/patches`, {
      method: 'POST',
      body: JSON.stringify({ patch }),
    })
  },
}

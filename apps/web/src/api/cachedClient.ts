/** Cached API client — wraps the base `api` with in-memory caching.
 *
 * Read-heavy endpoints (list projects, list documents, get graph, get node)
 * are wrapped with `apiCache.fetch()` for TTL caching and request
 * deduplication. Mutation endpoints (create, ingest, patch, delete) bypass
 * the cache and invalidate relevant keys.
 *
 * Usage: `import { cachedApi } from './api/cachedClient'`
 * Then use `cachedApi.listProjects()` instead of `api.listProjects()`.
 */

import { api } from './client'
import { apiCache } from './cache'
import type { CogGraph, Document, IngestResponse, PatchResponse, ProjectInfo } from '../types'
import type { GlobalSearchResult, IngestionJob } from './client'

/** Cached read endpoints + pass-through mutation endpoints. */
export const cachedApi = {
  // ─── Cached reads ───────────────────────────────────────────────────

  async listProjects(): Promise<ProjectInfo[]> {
    return apiCache.fetch('GET:/projects', () => api.listProjects())
  },

  async getProject(projectId: string): Promise<ProjectInfo> {
    return apiCache.fetch(`GET:/projects/${projectId}`, () => api.getProject(projectId))
  },

  async listDocuments(projectId: string): Promise<{ documents: Document[] }> {
    return apiCache.fetch(`GET:/projects/${projectId}/documents`, () =>
      api.listDocuments(projectId),
    )
  },

  async getDocument(projectId: string, docId: string): Promise<Document> {
    return apiCache.fetch(`GET:/projects/${projectId}/documents/${docId}`, () =>
      api.getDocument(projectId, docId),
    )
  },

  async getHeadGraph(projectId: string): Promise<CogGraph> {
    return apiCache.fetch(`GET:/projects/${projectId}/graphs/head`, () =>
      api.getHeadGraph(projectId),
    )
  },

  async getGraph(projectId: string, graphId: string): Promise<CogGraph> {
    return apiCache.fetch(`GET:/projects/${projectId}/graphs/${graphId}`, () =>
      api.getGraph(projectId, graphId),
    )
  },

  async getGraphStats(projectId: string, graphId: string): Promise<Record<string, unknown>> {
    return apiCache.fetch(`GET:/projects/${projectId}/graphs/${graphId}/stats`, () =>
      api.getGraphStats(projectId, graphId),
    )
  },

  async getNode(projectId: string, graphId: string, nodeId: string): Promise<unknown> {
    return apiCache.fetch(`GET:/projects/${projectId}/graphs/${graphId}/nodes/${nodeId}`, () =>
      api.getNode(projectId, graphId, nodeId),
    )
  },

  async getNodeNeighborhood(
    projectId: string,
    graphId: string,
    nodeId: string,
    radius = 1,
  ): Promise<{ nodes: unknown[]; edges: unknown[] }> {
    return apiCache.fetch(
      `GET:/projects/${projectId}/graphs/${graphId}/nodes/${nodeId}/neighborhood?radius=${radius}`,
      () => api.getNodeNeighborhood(projectId, graphId, nodeId, radius),
    )
  },

  async listPatches(projectId: string): Promise<{ patches: unknown[] }> {
    return apiCache.fetch(`GET:/projects/${projectId}/patches`, () =>
      api.listPatches(projectId),
    )
  },

  async listJobs(projectId: string): Promise<{ jobs: IngestionJob[] }> {
    return apiCache.fetch(`GET:/projects/${projectId}/jobs`, () => api.listJobs(projectId))
  },

  async getTimeline(projectId: string): Promise<unknown> {
    return apiCache.fetch(`GET:/projects/${projectId}/timeline`, () =>
      api.getTimeline(projectId),
    )
  },

  // ─── Mutations (bypass cache, invalidate affected keys) ─────────────

  async createProject(path: string, name?: string): Promise<ProjectInfo> {
    const result = await api.createProject(path, name)
    apiCache.invalidatePrefix('GET:/projects')
    return result
  },

  async ingestText(
    projectId: string,
    content: string,
    filename: string,
    format: string,
  ): Promise<IngestResponse> {
    const result = await api.ingestText(projectId, content, filename, format)
    apiCache.invalidate(`GET:/projects/${projectId}/documents`)
    apiCache.invalidate(`GET:/projects/${projectId}/graphs/head`)
    return result
  },

  async uploadFileAsync(projectId: string, file: File): Promise<{ job_id: string; status: string; file_size: number }> {
    const result = await api.uploadFileAsync(projectId, file)
    apiCache.invalidate(`GET:/projects/${projectId}/documents`)
    return result
  },

  async submitPatch(projectId: string, patch: Record<string, unknown>): Promise<PatchResponse> {
    const result = await api.submitPatch(projectId, patch)
    apiCache.invalidatePrefix(`GET:/projects/${projectId}/graphs`)
    apiCache.invalidatePrefix(`GET:/projects/${projectId}/patches`)
    return result
  },

  async cancelJob(projectId: string, jobId: string): Promise<{ job_id: string; status: string }> {
    const result = await api.cancelJob(projectId, jobId)
    apiCache.invalidate(`GET:/projects/${projectId}/jobs`)
    return result
  },

  // ─── Pass-through (no caching, no invalidation needed) ──────────────

  async query(projectId: string, q: string): Promise<{ results: unknown[]; query: string }> {
    return api.query(projectId, q)
  },

  async globalSearch(projectId: string, q: string): Promise<GlobalSearchResult> {
    return api.globalSearch(projectId, q)
  },

  async runCognitiveCycle(projectId: string): Promise<unknown> {
    const result = await api.runCognitiveCycle(projectId)
    apiCache.invalidatePrefix(`GET:/projects/${projectId}/graphs`)
    return result
  },

  async explainNode(projectId: string, graphId: string, nodeId: string): Promise<unknown> {
    return apiCache.fetch(
      `GET:/projects/${projectId}/graphs/${graphId}/nodes/${nodeId}/explain`,
      () => api.explainNode(projectId, graphId, nodeId),
    )
  },

  // ─── Cache management ───────────────────────────────────────────────

  /** Invalidate all cached data for a project. */
  invalidateProject(projectId: string): void {
    apiCache.invalidatePrefix(`GET:/projects/${projectId}`)
  },

  /** Clear the entire cache. */
  clearCache(): void {
    apiCache.clear()
  },

  /** Get cache statistics. */
  getCacheStats(): { size: number; hits: number; misses: number; requests: number; hitRate: number } {
    return apiCache.getStats()
  },
}

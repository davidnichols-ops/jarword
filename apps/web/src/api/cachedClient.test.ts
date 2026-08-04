/** Tests for cachedApi — verifies caching and invalidation behavior. */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { cachedApi } from './cachedClient'
import { apiCache } from './cache'

// Mock the base api client
vi.mock('./client', () => ({
  api: {
    listProjects: vi.fn().mockResolvedValue([{ id: 'p1', name: 'Test', path: '/tmp', created_at: '2026-01-01' }]),
    getProject: vi.fn().mockResolvedValue({ id: 'p1', name: 'Test', path: '/tmp', created_at: '2026-01-01' }),
    listDocuments: vi.fn().mockResolvedValue({ documents: [] }),
    getDocument: vi.fn().mockResolvedValue({ id: 'd1', filename: 'test.md', content: 'hello' }),
    getHeadGraph: vi.fn().mockResolvedValue({ id: 'g1', nodes: [], edges: [] }),
    getGraph: vi.fn().mockResolvedValue({ id: 'g1', nodes: [], edges: [] }),
    getGraphStats: vi.fn().mockResolvedValue({ node_count: 0 }),
    getNode: vi.fn().mockResolvedValue({ id: 'n1', label: 'Node' }),
    getNodeNeighborhood: vi.fn().mockResolvedValue({ nodes: [], edges: [] }),
    listPatches: vi.fn().mockResolvedValue({ patches: [] }),
    listJobs: vi.fn().mockResolvedValue({ jobs: [] }),
    getTimeline: vi.fn().mockResolvedValue({ versions: [] }),
    createProject: vi.fn().mockResolvedValue({ id: 'p2', name: 'New', path: '/tmp2', created_at: '2026-01-01' }),
    ingestText: vi.fn().mockResolvedValue({ document_id: 'd1', graph_id: 'g1' }),
    uploadFileAsync: vi.fn().mockResolvedValue({ job_id: 'j1', status: 'pending', file_size: 100 }),
    submitPatch: vi.fn().mockResolvedValue({ applied: true, graph_id: 'g2' }),
    cancelJob: vi.fn().mockResolvedValue({ job_id: 'j1', status: 'cancelled' }),
    query: vi.fn().mockResolvedValue({ results: [], query: 'test' }),
    globalSearch: vi.fn().mockResolvedValue({ documents: [], nodes: [], query: '' }),
    runCognitiveCycle: vi.fn().mockResolvedValue({ cycle_id: 'c1' }),
    explainNode: vi.fn().mockResolvedValue({ explanation: 'test' }),
  },
}))

describe('cachedApi', () => {
  beforeEach(() => {
    apiCache.clear()
    vi.clearAllMocks()
  })

  it('caches listProjects and deduplicates', async () => {
    const { api } = await import('./client')
    await cachedApi.listProjects()
    await cachedApi.listProjects()
    expect(api.listProjects).toHaveBeenCalledTimes(1)
  })

  it('caches getHeadGraph per project', async () => {
    const { api } = await import('./client')
    await cachedApi.getHeadGraph('p1')
    await cachedApi.getHeadGraph('p1')
    await cachedApi.getHeadGraph('p2')
    expect(api.getHeadGraph).toHaveBeenCalledTimes(2)
  })

  it('caches listDocuments per project', async () => {
    const { api } = await import('./client')
    await cachedApi.listDocuments('p1')
    await cachedApi.listDocuments('p1')
    await cachedApi.listDocuments('p2')
    expect(api.listDocuments).toHaveBeenCalledTimes(2)
  })

  it('createProject invalidates projects cache', async () => {
    const { api } = await import('./client')
    await cachedApi.listProjects()
    await cachedApi.createProject('/tmp2', 'New')
    await cachedApi.listProjects()
    expect(api.listProjects).toHaveBeenCalledTimes(2)
  })

  it('ingestText invalidates documents and graphs cache', async () => {
    const { api } = await import('./client')
    await cachedApi.listDocuments('p1')
    await cachedApi.getHeadGraph('p1')
    await cachedApi.ingestText('p1', 'content', 'file.md', 'markdown')
    await cachedApi.listDocuments('p1')
    await cachedApi.getHeadGraph('p1')
    expect(api.listDocuments).toHaveBeenCalledTimes(2)
    expect(api.getHeadGraph).toHaveBeenCalledTimes(2)
  })

  it('submitPatch invalidates graphs and patches cache', async () => {
    const { api } = await import('./client')
    await cachedApi.getHeadGraph('p1')
    await cachedApi.listPatches('p1')
    await cachedApi.submitPatch('p1', { nodes: [] })
    await cachedApi.getHeadGraph('p1')
    await cachedApi.listPatches('p1')
    expect(api.getHeadGraph).toHaveBeenCalledTimes(2)
    expect(api.listPatches).toHaveBeenCalledTimes(2)
  })

  it('query is not cached (pass-through)', async () => {
    const { api } = await import('./client')
    await cachedApi.query('p1', 'test')
    await cachedApi.query('p1', 'test')
    expect(api.query).toHaveBeenCalledTimes(2)
  })

  it('globalSearch is not cached (pass-through)', async () => {
    const { api } = await import('./client')
    await cachedApi.globalSearch('p1', 'test')
    await cachedApi.globalSearch('p1', 'test')
    expect(api.globalSearch).toHaveBeenCalledTimes(2)
  })

  it('invalidateProject clears all keys for that project', async () => {
    const { api } = await import('./client')
    await cachedApi.listDocuments('p1')
    await cachedApi.getHeadGraph('p1')
    cachedApi.invalidateProject('p1')
    await cachedApi.listDocuments('p1')
    await cachedApi.getHeadGraph('p1')
    expect(api.listDocuments).toHaveBeenCalledTimes(2)
    expect(api.getHeadGraph).toHaveBeenCalledTimes(2)
  })

  it('getCacheStats returns cache statistics', async () => {
    const { api } = await import('./client')
    await cachedApi.listProjects()
    await cachedApi.listProjects()
    const stats = cachedApi.getCacheStats()
    expect(stats.requests).toBe(2)
    expect(stats.hits).toBe(1)
    expect(stats.misses).toBe(1)
    expect(stats.hitRate).toBe(0.5)
  })

  it('clearCache empties the cache', async () => {
    const { api } = await import('./client')
    await cachedApi.listProjects()
    cachedApi.clearCache()
    const stats = cachedApi.getCacheStats()
    expect(stats.size).toBe(0)
  })

  it('explainNode is cached', async () => {
    const { api } = await import('./client')
    await cachedApi.explainNode('p1', 'g1', 'n1')
    await cachedApi.explainNode('p1', 'g1', 'n1')
    expect(api.explainNode).toHaveBeenCalledTimes(1)
  })
})

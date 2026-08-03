/** Zustand store — global state for the Jarvis Word UI. */

import { create } from 'zustand'
import type { CogGraph, Document, Node, ProjectInfo } from '../types'
import { api, type IngestionJob, type TimelineVersion } from '../api/client'

interface JarvisState {
  // Project
  projects: ProjectInfo[]
  currentProject: ProjectInfo | null
  loading: boolean
  error: string | null

  // Document
  currentDocument: Document | null

  // Graph
  currentGraph: CogGraph | null
  graphVersions: TimelineVersion[]
  selectedNode: Node | null
  highlightedSpans: { start: number; end: number }[]
  focusedNodeId: string | null
  searchNodeIds: Set<string> | null
  theme: 'dark' | 'light'

  // Ingestion job
  ingestionJob: IngestionJob | null

  // Actions
  loadProjects: () => Promise<void>
  createProject: (path: string, name?: string) => Promise<void>
  selectProject: (project: ProjectInfo) => void
  ingestText: (content: string, filename: string, format: string) => Promise<void>
  uploadFile: (file: File) => Promise<void>
  cancelIngestion: () => Promise<void>
  setIngestionJob: (job: IngestionJob | null) => void
  loadHeadGraph: () => Promise<void>
  loadGraphVersions: () => Promise<void>
  loadGraphVersion: (graphId: string) => Promise<void>
  selectNode: (node: Node | null) => void
  setFocus: (nodeId: string | null) => void
  setSearchNodes: (ids: Set<string> | null) => void
  toggleTheme: () => void
  clearError: () => void
  refreshGraph: () => Promise<void>
}

export const useStore = create<JarvisState>((set, get) => ({
  projects: [],
  currentProject: null,
  loading: false,
  error: null,
  currentDocument: null,
  currentGraph: null,
  graphVersions: [],
  selectedNode: null,
  highlightedSpans: [],
  focusedNodeId: null,
  searchNodeIds: null,
  theme: (localStorage.getItem('jarvis-theme') as 'dark' | 'light') || 'dark',
  ingestionJob: null,

  loadProjects: async () => {
    set({ loading: true, error: null })
    try {
      const projects = await api.listProjects()
      set({ projects, loading: false })
    } catch (e) {
      set({ error: (e as Error).message, loading: false })
    }
  },

  createProject: async (path: string, name?: string) => {
    set({ loading: true, error: null })
    try {
      const project = await api.createProject(path, name)
      set({ currentProject: project, loading: false })
      await get().loadProjects()
    } catch (e) {
      set({ error: (e as Error).message, loading: false })
    }
  },

  selectProject: (project: ProjectInfo) => {
    set({ currentProject: project, currentGraph: null, currentDocument: null, selectedNode: null })
  },

  ingestText: async (content: string, filename: string, format: string) => {
    const project = get().currentProject
    if (!project) {
      set({ error: 'No project selected' })
      return
    }
    set({ loading: true, error: null })
    try {
      const result = await api.ingestText(project.id, content, filename, format)
      set({
        currentDocument: result.document,
        currentGraph: result.graph,
        loading: false,
        selectedNode: null,
        highlightedSpans: [],
      })
    } catch (e) {
      set({ error: (e as Error).message, loading: false })
    }
  },

  uploadFile: async (file: File) => {
    const project = get().currentProject
    if (!project) {
      set({ error: 'No project selected' })
      return
    }
    set({ loading: true, error: null, ingestionJob: null })
    try {
      // Start async upload — returns job_id immediately
      const { job_id } = await api.uploadFileAsync(project.id, file)

      // Connect SSE for real-time progress
      const eventSource = api.createJobProgressStream(project.id, job_id)

      eventSource.onmessage = (event) => {
        try {
          const job = JSON.parse(event.data) as IngestionJob
          set({ ingestionJob: job })

          if (job.status === 'completed') {
            eventSource.close()
            set({ loading: false })
            // Load the new graph
            get().loadHeadGraph()
          } else if (job.status === 'failed' || job.status === 'cancelled') {
            eventSource.close()
            set({ loading: false, error: job.error || 'Ingestion cancelled' })
          }
        } catch {
          // Ignore parse errors
        }
      }

      eventSource.onerror = () => {
        eventSource.close()
        // Fallback to polling if SSE fails
        const pollInterval = setInterval(async () => {
          try {
            const job = await api.getJob(project.id, job_id)
            set({ ingestionJob: job })
            if (job.status === 'completed') {
              clearInterval(pollInterval)
              set({ loading: false })
              get().loadHeadGraph()
            } else if (job.status === 'failed' || job.status === 'cancelled') {
              clearInterval(pollInterval)
              set({ loading: false, error: job.error || 'Ingestion cancelled' })
            }
          } catch {
            clearInterval(pollInterval)
            set({ loading: false })
          }
        }, 1000)
      }
    } catch (e) {
      set({ error: (e as Error).message, loading: false })
    }
  },

  cancelIngestion: async () => {
    const project = get().currentProject
    const job = get().ingestionJob
    if (!project || !job) return
    try {
      await api.cancelJob(project.id, job.job_id)
      set({ loading: false })
    } catch (e) {
      set({ error: (e as Error).message })
    }
  },

  setIngestionJob: (job: IngestionJob | null) => {
    set({ ingestionJob: job })
  },

  loadHeadGraph: async () => {
    const project = get().currentProject
    if (!project) return
    set({ loading: true, error: null })
    try {
      const graph = await api.getHeadGraph(project.id)
      set({ currentGraph: graph, loading: false })
      // Also load versions in the background
      get().loadGraphVersions()
    } catch (e) {
      set({ error: (e as Error).message, loading: false })
    }
  },

  loadGraphVersions: async () => {
    const project = get().currentProject
    if (!project) return
    try {
      const tl = await api.getTimeline(project.id)
      set({ graphVersions: tl.versions })
    } catch {
      // Silent fail — versions are optional
    }
  },

  loadGraphVersion: async (graphId: string) => {
    const project = get().currentProject
    if (!project) return
    set({ loading: true, error: null })
    try {
      const graph = await api.getGraph(project.id, graphId)
      set({ currentGraph: graph, loading: false, selectedNode: null, highlightedSpans: [] })
    } catch (e) {
      set({ error: (e as Error).message, loading: false })
    }
  },

  selectNode: (node: Node | null) => {
    if (node) {
      const spans = node.provenance.map((p) => ({
        start: p.char_start,
        end: p.char_end,
      }))
      set({ selectedNode: node, highlightedSpans: spans })
    } else {
      set({ selectedNode: null, highlightedSpans: [] })
    }
  },

  setFocus: (nodeId: string | null) => {
    set({ focusedNodeId: nodeId })
  },

  setSearchNodes: (ids: Set<string> | null) => {
    set({ searchNodeIds: ids })
  },

  toggleTheme: () => {
    const next = get().theme === 'dark' ? 'light' : 'dark'
    localStorage.setItem('jarvis-theme', next)
    document.documentElement.setAttribute('data-theme', next)
    set({ theme: next })
  },

  clearError: () => set({ error: null }),

  refreshGraph: async () => {
    const project = get().currentProject
    if (!project) return
    try {
      const graph = await api.getHeadGraph(project.id)
      set({ currentGraph: graph })
    } catch (e) {
      set({ error: (e as Error).message })
    }
  },
}))

/** Zustand store — global state for the Jarword UI. */

import { create } from 'zustand'
import type { Editor } from '@tiptap/react'
import type { CogGraph, Document, Node, ProjectInfo } from '../types'
import { api, type IngestionJob, type SyncStatus, type TimelineVersion } from '../api/client'
import { toast } from '../lib/toast'

/** View modes for the main content area. */
export type ViewMode = 'document' | 'graph' | 'grid' | 'canvas'

/** Progressive disclosure user levels. */
export type UserLevel = 'beginner' | 'intermediate' | 'advanced'

/** Compute undo/redo availability from the current graph and version timeline. */
function computeUndoRedo(
  currentGraph: CogGraph | null,
  graphVersions: TimelineVersion[]
): { canUndo: boolean; canRedo: boolean } {
  if (!currentGraph || graphVersions.length === 0) {
    return { canUndo: false, canRedo: false }
  }
  const idx = graphVersions.findIndex((v) => v.graph_id === currentGraph.id)
  return {
    canUndo: idx > 0,
    canRedo: idx >= 0 && idx < graphVersions.length - 1,
  }
}

interface JarwordState {
  // Project
  projects: ProjectInfo[]
  currentProject: ProjectInfo | null
  loading: boolean
  error: string | null

  // Document
  currentDocument: Document | null
  documents: Document[]
  /** Active TipTap editor instance (published by DocumentEditor). */
  editor: Editor | null

  // Graph
  currentGraph: CogGraph | null
  graphVersions: TimelineVersion[]
  selectedNode: Node | null
  /** Multi-select nodes (for graph operations like merge/extract). */
  selectedNodes: Node[]
  highlightedSpans: { start: number; end: number }[]
  focusedNodeId: string | null
  searchNodeIds: Set<string> | null
  theme: 'dark' | 'light'

  // Ingestion job
  ingestionJob: IngestionJob | null

  // Sync state
  syncStatus: SyncStatus | null
  syncing: boolean

  // View + progressive disclosure
  view: ViewMode
  userLevel: UserLevel

  // Actions
  loadProjects: () => Promise<void>
  createProject: (path: string, name?: string) => Promise<void>
  selectProject: (project: ProjectInfo) => void
  loadDocuments: () => Promise<void>
  loadDocument: (docId: string) => Promise<void>
  selectDocument: (docId: string) => Promise<void>
  createDocument: (filename?: string, format?: string) => Promise<void>
  ingestText: (content: string, filename: string, format: string) => Promise<void>
  uploadFile: (file: File) => Promise<void>
  cancelIngestion: () => Promise<void>
  setIngestionJob: (job: IngestionJob | null) => void
  loadHeadGraph: () => Promise<void>
  loadGraphVersions: () => Promise<void>
  loadGraphVersion: (graphId: string) => Promise<void>
  selectNode: (node: Node | null) => void
  setSelectedNodes: (nodes: Node[]) => void
  setFocus: (nodeId: string | null) => void
  setSearchNodes: (ids: Set<string> | null) => void
  toggleTheme: () => void
  clearError: () => void
  setError: (msg: string) => void
  refreshGraph: () => Promise<void>
  resetWorkspace: () => void
  setView: (view: ViewMode) => void
  setUserLevel: (level: UserLevel) => void
  setEditor: (editor: Editor | null) => void
  undo: () => Promise<void>
  redo: () => Promise<void>
  canUndo: boolean
  canRedo: boolean
  syncToGraph: () => Promise<void>
  syncToDoc: () => Promise<void>
  loadSyncStatus: () => Promise<void>
}

export const useStore = create<JarwordState>((set, get) => ({
  projects: [],
  currentProject: null,
  loading: false,
  error: null,
  currentDocument: null,
  documents: [],
  editor: null,
  currentGraph: null,
  graphVersions: [],
  selectedNode: null,
  selectedNodes: [],
  highlightedSpans: [],
  focusedNodeId: null,
  searchNodeIds: null,
  theme: (localStorage.getItem('jarword-theme') as 'dark' | 'light') || 'dark',
  ingestionJob: null,
  syncStatus: null,
  syncing: false,
  view: 'document',
  userLevel: (localStorage.getItem('jarword-user-level') as UserLevel) || 'beginner',
  canUndo: false,
  canRedo: false,

  loadProjects: async () => {
    set({ loading: true, error: null })
    try {
      const projects = await api.listProjects()
      set({ projects, loading: false })
    } catch (e) {
      const msg = (e as Error).message
      set({ error: msg, loading: false })
      toast.error(`Failed to load projects: ${msg}`)
    }
  },

  createProject: async (path: string, name?: string) => {
    set({ loading: true, error: null })
    try {
      const project = await api.createProject(path, name)
      set({ currentProject: project, loading: false })
      await get().loadProjects()
    } catch (e) {
      const msg = (e as Error).message
      set({ error: msg, loading: false })
      toast.error(`Failed to create project: ${msg}`)
    }
  },

  selectProject: (project: ProjectInfo) => {
    set({ currentProject: project, currentGraph: null, currentDocument: null, documents: [], selectedNode: null, selectedNodes: [], graphVersions: [], canUndo: false, canRedo: false })
    // Load documents for the newly selected project (fire-and-forget).
    get().loadDocuments()
  },

  loadDocuments: async () => {
    const project = get().currentProject
    if (!project) return
    try {
      const result = await api.listDocuments(project.id)
      set({ documents: (result.documents as Document[]) ?? [] })
    } catch {
      // Silent fail — documents are optional for the command palette
    }
  },

  loadDocument: async (docId: string) => {
    const project = get().currentProject
    if (!project) {
      set({ error: 'No project selected' })
      toast.error('No project selected')
      return
    }
    set({ loading: true, error: null })
    try {
      const doc = await api.getDocument(project.id, docId)
      set({ currentDocument: doc, view: 'document', loading: false })
    } catch (e) {
      const msg = (e as Error).message
      set({ error: msg, loading: false })
      toast.error(`Failed to load document: ${msg}`)
    }
  },

  selectDocument: async (docId: string) => {
    await get().loadDocument(docId)
  },

  createDocument: async (filename?: string, format?: string) => {
    const project = get().currentProject
    if (!project) {
      set({ error: 'No project selected' })
      return
    }
    const name = filename?.trim() || 'untitled.md'
    const fmt = format || (name.endsWith('.txt') ? 'txt' : name.endsWith('.json') ? 'json' : 'md')
    // Create a new document with minimal placeholder content.
    await get().ingestText('# New Document\n\n', name, fmt)
    // Refresh the document list so the new doc appears.
    await get().loadDocuments()
  },

  ingestText: async (content: string, filename: string, format: string) => {
    const project = get().currentProject
    if (!project) {
      set({ error: 'No project selected' })
      toast.error('No project selected')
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
        ...computeUndoRedo(result.graph, get().graphVersions),
      })
      toast.success(`Imported "${filename}"`)
    } catch (e) {
      const msg = (e as Error).message
      set({ error: msg, loading: false })
      toast.error(`Import failed: ${msg}`)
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
            toast.success(`Imported "${file.name}"`)
            // Load the new graph
            get().loadHeadGraph()
          } else if (job.status === 'failed' || job.status === 'cancelled') {
            eventSource.close()
            const errMsg = job.error || 'Ingestion cancelled'
            set({ loading: false, error: errMsg })
            toast.error(`Import failed: ${errMsg}`)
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
              toast.success(`Imported "${file.name}"`)
              get().loadHeadGraph()
            } else if (job.status === 'failed' || job.status === 'cancelled') {
              clearInterval(pollInterval)
              const errMsg = job.error || 'Ingestion cancelled'
              set({ loading: false, error: errMsg })
              toast.error(`Import failed: ${errMsg}`)
            }
          } catch {
            clearInterval(pollInterval)
            set({ loading: false })
          }
        }, 1000)
      }
    } catch (e) {
      const msg = (e as Error).message
      set({ error: msg, loading: false })
      toast.error(`Upload failed: ${msg}`)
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
      const msg = (e as Error).message
      set({ error: msg })
      toast.error(`Failed to cancel: ${msg}`)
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
      set({ currentGraph: graph, loading: false, ...computeUndoRedo(graph, get().graphVersions) })
      // Also load versions in the background
      get().loadGraphVersions()
    } catch (e) {
      const msg = (e as Error).message
      set({ error: msg, loading: false })
      toast.error(`Failed to load graph: ${msg}`)
    }
  },

  loadGraphVersions: async () => {
    const project = get().currentProject
    if (!project) return
    try {
      const tl = await api.getTimeline(project.id)
      set({ graphVersions: tl.versions, ...computeUndoRedo(get().currentGraph, tl.versions) })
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
      set({
        currentGraph: graph,
        loading: false,
        selectedNode: null,
        selectedNodes: [],
        highlightedSpans: [],
        ...computeUndoRedo(graph, get().graphVersions),
      })
    } catch (e) {
      const msg = (e as Error).message
      set({ error: msg, loading: false })
      toast.error(`Failed to load graph version: ${msg}`)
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

  setSelectedNodes: (nodes: Node[]) => {
    set({ selectedNodes: nodes })
  },

  setFocus: (nodeId: string | null) => {
    set({ focusedNodeId: nodeId })
  },

  setSearchNodes: (ids: Set<string> | null) => {
    set({ searchNodeIds: ids })
  },

  toggleTheme: () => {
    const next = get().theme === 'dark' ? 'light' : 'dark'
    localStorage.setItem('jarword-theme', next)
    document.documentElement.setAttribute('data-theme', next)
    set({ theme: next })
  },

  clearError: () => set({ error: null }),

  setError: (msg: string) => set({ error: msg }),

  refreshGraph: async () => {
    const project = get().currentProject
    if (!project) return
    try {
      const graph = await api.getHeadGraph(project.id)
      set({ currentGraph: graph, ...computeUndoRedo(graph, get().graphVersions) })
    } catch (e) {
      const msg = (e as Error).message
      set({ error: msg })
      toast.error(`Failed to refresh graph: ${msg}`)
    }
  },

  resetWorkspace: () => {
    set({
      currentProject: null,
      currentDocument: null,
      currentGraph: null,
      graphVersions: [],
      selectedNode: null,
      selectedNodes: [],
      highlightedSpans: [],
      canUndo: false,
      canRedo: false,
      view: 'document',
    })
  },

  setView: (view: ViewMode) => {
    set({ view })
  },

  setUserLevel: (level: UserLevel) => {
    localStorage.setItem('jarword-user-level', level)
    set({ userLevel: level })
  },

  setEditor: (editor: Editor | null) => {
    set({ editor })
  },

  undo: async () => {
    const { currentGraph, graphVersions, loadGraphVersion } = get()
    if (!currentGraph || graphVersions.length === 0) return
    const idx = graphVersions.findIndex((v) => v.graph_id === currentGraph.id)
    if (idx <= 0) return
    const prev = graphVersions[idx - 1]
    await loadGraphVersion(prev.graph_id)
  },

  redo: async () => {
    const { currentGraph, graphVersions, loadGraphVersion } = get()
    if (!currentGraph || graphVersions.length === 0) return
    const idx = graphVersions.findIndex((v) => v.graph_id === currentGraph.id)
    if (idx < 0 || idx >= graphVersions.length - 1) return
    const next = graphVersions[idx + 1]
    await loadGraphVersion(next.graph_id)
  },

  syncToGraph: async () => {
    const project = get().currentProject
    const doc = get().currentDocument
    if (!project || !doc) {
      toast.error('No document selected to sync')
      return
    }
    set({ syncing: true })
    try {
      const result = await api.syncToGraph(project.id, doc.id)
      set({ syncStatus: result.sync_status, syncing: false })
      if (result.sync_status.has_conflicts) {
        toast.warning(`Synced with ${result.sync_status.conflict_count} conflict(s)`)
      } else {
        toast.success('Document synced to graph')
      }
    } catch (e) {
      const msg = (e as Error).message
      set({ syncing: false })
      toast.error(`Sync to graph failed: ${msg}`)
    }
  },

  syncToDoc: async () => {
    const project = get().currentProject
    const graph = get().currentGraph
    if (!project || !graph) {
      toast.error('No graph selected to sync')
      return
    }
    set({ syncing: true })
    try {
      const result = await api.syncToDoc(project.id, graph.id)
      // Update the current document with the new content
      const currentDoc = get().currentDocument
      if (currentDoc && currentDoc.id === result.document_id) {
        set({
          currentDocument: { ...currentDoc, content: result.new_content },
          syncStatus: result.sync_status,
          syncing: false,
        })
      } else {
        set({ syncStatus: result.sync_status, syncing: false })
      }
      toast.success('Graph synced to document')
    } catch (e) {
      const msg = (e as Error).message
      set({ syncing: false })
      toast.error(`Sync to document failed: ${msg}`)
    }
  },

  loadSyncStatus: async () => {
    const project = get().currentProject
    const doc = get().currentDocument
    if (!project || !doc) return
    try {
      const status = await api.getSyncStatus(project.id, doc.id)
      set({ syncStatus: status })
    } catch {
      // Silent fail — sync status is optional
    }
  },
}))

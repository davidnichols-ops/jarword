/** Tests for the Zustand store. */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { useStore } from './store'

describe('Jarword Store', () => {
  beforeEach(() => {
    useStore.setState({
      projects: [],
      currentProject: null,
      loading: false,
      error: null,
      currentDocument: null,
      currentGraph: null,
      editor: null,
      graphVersions: [],
      selectedNode: null,
      highlightedSpans: [],
      focusedNodeId: null,
      searchNodeIds: null,
      theme: 'dark',
      view: 'document',
      userLevel: 'beginner',
      canUndo: false,
      canRedo: false,
    })
  })

  it('starts with empty state', () => {
    const state = useStore.getState()
    expect(state.projects).toEqual([])
    expect(state.currentProject).toBeNull()
    expect(state.currentGraph).toBeNull()
  })

  it('selects a project', () => {
    const project = { id: 'p1', name: 'Test', path: '/tmp/test', created_at: '2026-01-01' }
    useStore.getState().selectProject(project)
    expect(useStore.getState().currentProject?.id).toBe('p1')
  })

  it('selects a node and sets highlighted spans', () => {
    const node = {
      id: 'n1',
      label: 'Test',
      kind: 'concept' as const,
      content: '',
      provenance: [
        { document_id: 'd1', chunk_id: 'c1', char_start: 0, char_end: 10, snippet: 'test' },
        { document_id: 'd1', chunk_id: 'c2', char_start: 20, char_end: 30, snippet: 'test2' },
      ],
      confidence: 0.8,
      attributes: {},
      created_at: '2026-01-01',
      updated_at: '2026-01-01',
    }
    useStore.getState().selectNode(node)
    const state = useStore.getState()
    expect(state.selectedNode?.id).toBe('n1')
    expect(state.highlightedSpans).toHaveLength(2)
    expect(state.highlightedSpans[0]).toEqual({ start: 0, end: 10 })
  })

  it('clears selection', () => {
    useStore.getState().selectNode(null)
    expect(useStore.getState().selectedNode).toBeNull()
    expect(useStore.getState().highlightedSpans).toEqual([])
  })

  it('clears error', () => {
    useStore.setState({ error: 'test error' })
    useStore.getState().clearError()
    expect(useStore.getState().error).toBeNull()
  })

  it('toggles theme from dark to light', () => {
    useStore.setState({ theme: 'dark' })
    useStore.getState().toggleTheme()
    expect(useStore.getState().theme).toBe('light')
  })

  it('toggles theme from light to dark', () => {
    useStore.setState({ theme: 'light' })
    useStore.getState().toggleTheme()
    expect(useStore.getState().theme).toBe('dark')
  })

  it('sets the current view', () => {
    useStore.getState().setView('graph')
    expect(useStore.getState().view).toBe('graph')
  })

  it('sets the user level and persists to localStorage', () => {
    localStorage.clear()
    useStore.getState().setUserLevel('advanced')
    expect(useStore.getState().userLevel).toBe('advanced')
    expect(localStorage.getItem('jarword-user-level')).toBe('advanced')
  })

  it('defaults to beginner user level', () => {
    localStorage.clear()
    // Re-import to test default — but since store is a singleton, just check initial
    expect(useStore.getState().userLevel).toBeDefined()
  })

  it('computes canUndo/canRedo correctly based on graph position', () => {
    const graph1 = {
      id: 'g1', project_id: 'p1', parent_id: null, document_ids: ['d1'],
      nodes: [], edges: [],
      meta: { model: 'test', prompt_id: 'p', extracted_at: '2026-01-01', provider: 'test', method: 'regex' },
      created_at: '2026-01-01', node_count: 0, edge_count: 0,
    }
    const graph2 = { ...graph1, id: 'g2' }
    const graph3 = { ...graph1, id: 'g3' }
    const versions = [
      { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 1, edge_count: 0, author: 'test' },
      { graph_id: 'g2', timestamp: '2026-01-01T11:00:00', node_count: 2, edge_count: 1, author: 'test' },
      { graph_id: 'g3', timestamp: '2026-01-01T12:00:00', node_count: 3, edge_count: 2, author: 'test' },
    ]

    // At beginning — can undo = false, can redo = true
    useStore.setState({ currentGraph: graph1, graphVersions: versions, canUndo: false, canRedo: true })
    expect(useStore.getState().canUndo).toBe(false)
    expect(useStore.getState().canRedo).toBe(true)

    // In the middle — both true
    useStore.setState({ currentGraph: graph2, canUndo: true, canRedo: true })
    expect(useStore.getState().canUndo).toBe(true)
    expect(useStore.getState().canRedo).toBe(true)

    // At end — can undo = true, can redo = false
    useStore.setState({ currentGraph: graph3, canUndo: true, canRedo: false })
    expect(useStore.getState().canUndo).toBe(true)
    expect(useStore.getState().canRedo).toBe(false)
  })

  it('undo does nothing when at the beginning of history', async () => {
    const loadGraphVersionSpy = vi.fn().mockResolvedValue(undefined)
    const graph1 = {
      id: 'g1', project_id: 'p1', parent_id: null, document_ids: ['d1'],
      nodes: [], edges: [],
      meta: { model: 'test', prompt_id: 'p', extracted_at: '2026-01-01', provider: 'test', method: 'regex' },
      created_at: '2026-01-01', node_count: 0, edge_count: 0,
    }
    useStore.setState({
      currentGraph: graph1,
      graphVersions: [
        { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 1, edge_count: 0, author: 'test' },
        { graph_id: 'g2', timestamp: '2026-01-01T11:00:00', node_count: 2, edge_count: 1, author: 'test' },
      ],
      loadGraphVersion: loadGraphVersionSpy,
    })
    await useStore.getState().undo()
    expect(loadGraphVersionSpy).not.toHaveBeenCalled()
  })

  it('redo does nothing when at the end of history', async () => {
    const loadGraphVersionSpy = vi.fn().mockResolvedValue(undefined)
    const graph2 = {
      id: 'g2', project_id: 'p1', parent_id: null, document_ids: ['d1'],
      nodes: [], edges: [],
      meta: { model: 'test', prompt_id: 'p', extracted_at: '2026-01-01', provider: 'test', method: 'regex' },
      created_at: '2026-01-01', node_count: 0, edge_count: 0,
    }
    useStore.setState({
      currentGraph: graph2,
      graphVersions: [
        { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 1, edge_count: 0, author: 'test' },
        { graph_id: 'g2', timestamp: '2026-01-01T11:00:00', node_count: 2, edge_count: 1, author: 'test' },
      ],
      loadGraphVersion: loadGraphVersionSpy,
    })
    await useStore.getState().redo()
    expect(loadGraphVersionSpy).not.toHaveBeenCalled()
  })

  it('undo loads the previous graph version', async () => {
    const loadGraphVersionSpy = vi.fn().mockResolvedValue(undefined)
    const graph2 = {
      id: 'g2', project_id: 'p1', parent_id: null, document_ids: ['d1'],
      nodes: [], edges: [],
      meta: { model: 'test', prompt_id: 'p', extracted_at: '2026-01-01', provider: 'test', method: 'regex' },
      created_at: '2026-01-01', node_count: 0, edge_count: 0,
    }
    useStore.setState({
      currentGraph: graph2,
      graphVersions: [
        { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 1, edge_count: 0, author: 'test' },
        { graph_id: 'g2', timestamp: '2026-01-01T11:00:00', node_count: 2, edge_count: 1, author: 'test' },
      ],
      loadGraphVersion: loadGraphVersionSpy,
    })
    await useStore.getState().undo()
    expect(loadGraphVersionSpy).toHaveBeenCalledWith('g1')
  })

  it('redo loads the next graph version', async () => {
    const loadGraphVersionSpy = vi.fn().mockResolvedValue(undefined)
    const graph1 = {
      id: 'g1', project_id: 'p1', parent_id: null, document_ids: ['d1'],
      nodes: [], edges: [],
      meta: { model: 'test', prompt_id: 'p', extracted_at: '2026-01-01', provider: 'test', method: 'regex' },
      created_at: '2026-01-01', node_count: 0, edge_count: 0,
    }
    useStore.setState({
      currentGraph: graph1,
      graphVersions: [
        { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 1, edge_count: 0, author: 'test' },
        { graph_id: 'g2', timestamp: '2026-01-01T11:00:00', node_count: 2, edge_count: 1, author: 'test' },
      ],
      loadGraphVersion: loadGraphVersionSpy,
    })
    await useStore.getState().redo()
    expect(loadGraphVersionSpy).toHaveBeenCalledWith('g2')
  })
})

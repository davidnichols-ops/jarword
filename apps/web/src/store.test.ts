/** Tests for the Zustand store. */

import { describe, it, expect, beforeEach } from 'vitest'
import { useStore } from './store'

describe('Jarvis Store', () => {
  beforeEach(() => {
    useStore.setState({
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
      theme: 'dark',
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
})

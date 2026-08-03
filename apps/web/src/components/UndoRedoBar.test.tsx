/** Tests for UndoRedoBar — verifies undo/redo buttons and version display. */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { useStore } from '../store'
import { UndoRedoBar } from './UndoRedoBar'
import type { CogGraph, Node } from '../types'

function makeNode(): Node {
  return {
    id: 'n1',
    label: 'Test',
    kind: 'concept',
    content: '',
    provenance: [{ document_id: 'd1', chunk_id: 'c1', char_start: 0, char_end: 4, snippet: 'test' }],
    confidence: 0.8,
    attributes: {},
    created_at: '2026-01-01',
    updated_at: '2026-01-01',
  }
}

function makeGraph(id: string): CogGraph {
  return {
    id,
    project_id: 'p1',
    parent_id: null,
    document_ids: ['d1'],
    nodes: [makeNode()],
    edges: [],
    meta: { model: 'test', prompt_id: 'p', extracted_at: '2026-01-01', provider: 'test', method: 'regex' },
    created_at: '2026-01-01',
    node_count: 1,
    edge_count: 0,
  }
}

describe('UndoRedoBar', () => {
  beforeEach(() => {
    useStore.setState({
      currentGraph: null,
      graphVersions: [],
      canUndo: false,
      canRedo: false,
    })
  })

  it('renders undo and redo buttons', () => {
    render(<UndoRedoBar />)
    expect(screen.getByLabelText('Undo (Cmd+Z)')).toBeInTheDocument()
    expect(screen.getByLabelText('Redo (Cmd+Shift+Z)')).toBeInTheDocument()
  })

  it('disables both buttons when no graph versions exist', () => {
    render(<UndoRedoBar />)
    expect(screen.getByLabelText('Undo (Cmd+Z)')).toBeDisabled()
    expect(screen.getByLabelText('Redo (Cmd+Shift+Z)')).toBeDisabled()
  })

  it('disables undo when at the beginning of history', () => {
    useStore.setState({
      currentGraph: makeGraph('g1'),
      graphVersions: [
        { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 1, edge_count: 0, author: 'test' },
        { graph_id: 'g2', timestamp: '2026-01-01T11:00:00', node_count: 2, edge_count: 1, author: 'test' },
      ],
      canUndo: false,
      canRedo: true,
    })
    render(<UndoRedoBar />)
    expect(screen.getByLabelText('Undo (Cmd+Z)')).toBeDisabled()
    expect(screen.getByLabelText('Redo (Cmd+Shift+Z)')).not.toBeDisabled()
  })

  it('disables redo when at the end of history', () => {
    useStore.setState({
      currentGraph: makeGraph('g2'),
      graphVersions: [
        { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 1, edge_count: 0, author: 'test' },
        { graph_id: 'g2', timestamp: '2026-01-01T11:00:00', node_count: 2, edge_count: 1, author: 'test' },
      ],
      canUndo: true,
      canRedo: false,
    })
    render(<UndoRedoBar />)
    expect(screen.getByLabelText('Undo (Cmd+Z)')).not.toBeDisabled()
    expect(screen.getByLabelText('Redo (Cmd+Shift+Z)')).toBeDisabled()
  })

  it('enables both buttons when in the middle of history', () => {
    useStore.setState({
      currentGraph: makeGraph('g2'),
      graphVersions: [
        { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 1, edge_count: 0, author: 'test' },
        { graph_id: 'g2', timestamp: '2026-01-01T11:00:00', node_count: 2, edge_count: 1, author: 'test' },
        { graph_id: 'g3', timestamp: '2026-01-01T12:00:00', node_count: 3, edge_count: 2, author: 'test' },
      ],
      canUndo: true,
      canRedo: true,
    })
    render(<UndoRedoBar />)
    expect(screen.getByLabelText('Undo (Cmd+Z)')).not.toBeDisabled()
    expect(screen.getByLabelText('Redo (Cmd+Shift+Z)')).not.toBeDisabled()
  })

  it('shows version number and total versions', () => {
    useStore.setState({
      currentGraph: makeGraph('g2'),
      graphVersions: [
        { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 1, edge_count: 0, author: 'test' },
        { graph_id: 'g2', timestamp: '2026-01-01T11:00:00', node_count: 2, edge_count: 1, author: 'test' },
        { graph_id: 'g3', timestamp: '2026-01-01T12:00:00', node_count: 3, edge_count: 2, author: 'test' },
      ],
    })
    render(<UndoRedoBar />)
    expect(screen.getByText('2 / 3')).toBeInTheDocument()
  })

  it('calls undo when undo button is clicked', async () => {
    const undoSpy = vi.fn().mockResolvedValue(undefined)
    useStore.setState({
      currentGraph: makeGraph('g2'),
      graphVersions: [
        { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 1, edge_count: 0, author: 'test' },
        { graph_id: 'g2', timestamp: '2026-01-01T11:00:00', node_count: 2, edge_count: 1, author: 'test' },
      ],
      canUndo: true,
      canRedo: false,
      undo: undoSpy,
    })
    render(<UndoRedoBar />)
    fireEvent.click(screen.getByLabelText('Undo (Cmd+Z)'))
    expect(undoSpy).toHaveBeenCalled()
  })

  it('calls redo when redo button is clicked', async () => {
    const redoSpy = vi.fn().mockResolvedValue(undefined)
    useStore.setState({
      currentGraph: makeGraph('g1'),
      graphVersions: [
        { graph_id: 'g1', timestamp: '2026-01-01T10:00:00', node_count: 1, edge_count: 0, author: 'test' },
        { graph_id: 'g2', timestamp: '2026-01-01T11:00:00', node_count: 2, edge_count: 1, author: 'test' },
      ],
      canUndo: false,
      canRedo: true,
      redo: redoSpy,
    })
    render(<UndoRedoBar />)
    fireEvent.click(screen.getByLabelText('Redo (Cmd+Shift+Z)'))
    expect(redoSpy).toHaveBeenCalled()
  })

  it('has role toolbar', () => {
    render(<UndoRedoBar />)
    expect(screen.getByRole('toolbar', { name: 'Undo and redo' })).toBeInTheDocument()
  })

  it('does not show version label when no versions exist', () => {
    render(<UndoRedoBar />)
    expect(screen.queryByText(/\d+ \/ \d+/)).not.toBeInTheDocument()
  })
})

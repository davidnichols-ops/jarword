/** Component tests for GridSurface — verifies the spreadsheet view renders,
 * toolbar buttons are present, and CogGraph data is converted to grid rows.
 *
 * The Fortune-sheet Workbook is mocked because its canvas-heavy rendering
 * does not work in jsdom. The data-conversion logic in lib/gridData is
 * tested directly (no mock) so the real transformations are exercised.
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useStore } from '../store'
import { GridSurface } from './GridSurface'
import type { CogGraph, Edge, Node } from '../types'
import {
  graphToSheets,
  sheetsToCsv,
  graphToCsv,
  sheetsToPatch,
  parseCsv,
  csvRowsToSheets,
  nodeToRow,
  edgeToRow,
  NODE_COLUMNS,
  EDGE_COLUMNS,
} from '../lib/gridData'

// Mock Fortune-sheet Workbook — jsdom cannot render its canvas
vi.mock('@fortune-sheet/react', () => ({
  Workbook: (props: { data: unknown[] }) => (
    <div
      data-testid="fortune-workbook"
      data-sheet-count={props.data.length}
      aria-label="Spreadsheet"
    >
      Fortune-sheet mock
    </div>
  ),
}))

// Mock the API client so Sync to Graph doesn't hit the network
vi.mock('../api/client', () => ({
  api: {
    submitPatch: vi.fn().mockResolvedValue({
      accepted: true,
      patch_id: 'p1',
      new_graph_id: 'g2',
    }),
    getHeadGraph: vi.fn().mockResolvedValue(null),
  },
}))

function makeNode(overrides: Partial<Node> = {}): Node {
  return {
    id: 'n1',
    label: 'Neural Networks',
    kind: 'concept',
    content: 'A set of layered algorithms',
    provenance: [
      { document_id: 'd1', chunk_id: 'c1', char_start: 0, char_end: 10, snippet: 'test' },
      { document_id: 'd1', chunk_id: 'c2', char_start: 20, char_end: 30, snippet: 'test2' },
    ],
    confidence: 0.85,
    attributes: {},
    created_at: '2026-01-01',
    updated_at: '2026-01-01',
    ...overrides,
  }
}

function makeEdge(overrides: Partial<Edge> = {}): Edge {
  return {
    id: 'e1',
    src: 'n1',
    dst: 'n2',
    kind: 'depends_on',
    provenance: [],
    confidence: 0.7,
    attributes: {},
    created_at: '2026-01-01',
    updated_at: '2026-01-01',
    ...overrides,
  }
}

function makeGraph(nodes: Node[] = [], edges: Edge[] = [], overrides: Partial<CogGraph> = {}): CogGraph {
  return {
    id: 'g1',
    project_id: 'p1',
    parent_id: null,
    document_ids: ['d1'],
    nodes,
    edges,
    meta: { model: 'test-model', prompt_id: 'p1', extracted_at: '2026-01-01', provider: 'test', method: 'regex' },
    created_at: '2026-01-01',
    node_count: nodes.length,
    edge_count: edges.length,
    ...overrides,
  }
}

describe('GridSurface', () => {
  beforeEach(() => {
    useStore.setState({
      currentGraph: makeGraph(),
      currentProject: { id: 'p1', name: 'Test', path: '/tmp', created_at: '2026-01-01' },
      error: null,
    })
  })

  it('renders the grid surface with header', () => {
    render(<GridSurface />)
    expect(screen.getByText('Grid Surface')).toBeInTheDocument()
  })

  it('shows the empty state when no graph is loaded', () => {
    useStore.setState({ currentGraph: null })
    render(<GridSurface />)
    expect(screen.getByText('No grid data')).toBeInTheDocument()
    expect(screen.getByText('Import a spreadsheet or ingest a document to populate the grid.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Import CSV' })).toBeInTheDocument()
    // Workbook is not rendered in the empty state
    expect(screen.queryByTestId('fortune-workbook')).not.toBeInTheDocument()
  })

  it('renders the mocked Fortune-sheet workbook', () => {
    render(<GridSurface />)
    expect(screen.getByTestId('fortune-workbook')).toBeInTheDocument()
  })

  it('shows toolbar buttons', () => {
    render(<GridSurface />)
    expect(screen.getByLabelText('Import CSV')).toBeInTheDocument()
    expect(screen.getByLabelText('Export CSV')).toBeInTheDocument()
    expect(screen.getByLabelText('Add row')).toBeInTheDocument()
    expect(screen.getByLabelText('Delete row')).toBeInTheDocument()
    expect(screen.getByLabelText('Sync to graph')).toBeInTheDocument()
    expect(screen.getByLabelText('Formula help')).toBeInTheDocument()
  })

  it('shows row and edge count badges from an empty graph', () => {
    render(<GridSurface />)
    // Empty graph -> 0 rows, 0 edges (header only)
    expect(screen.getByText('0 rows')).toBeInTheDocument()
    expect(screen.getByText('0 edges')).toBeInTheDocument()
  })

  it('opens the formula help dialog when the Formulas button is clicked', async () => {
    const user = userEvent.setup()
    render(<GridSurface />)
    await user.click(screen.getByLabelText('Formula help'))
    expect(screen.getByRole('dialog', { name: 'Available formulas' })).toBeInTheDocument()
    expect(screen.getByText('SUM')).toBeInTheDocument()
    expect(screen.getByText('LLM')).toBeInTheDocument()
  })

  it('renders with a loaded graph without crashing', () => {
    const graph = makeGraph([makeNode(), makeNode({ id: 'n2', label: 'CoreML' })])
    useStore.setState({ currentGraph: graph })
    render(<GridSurface />)
    expect(screen.getByText('2 rows')).toBeInTheDocument()
  })
})

// ─── gridData conversion tests (no mocks — real logic) ────────────────────

describe('gridData conversions', () => {
  it('converts a node into a row with the right columns', () => {
    const node = makeNode()
    const row = nodeToRow(node)
    expect(row).toHaveLength(NODE_COLUMNS.length)
    expect(row[0]?.v).toBe('Neural Networks')
    expect(row[1]?.v).toBe('concept')
    expect(row[2]?.v).toBe(0.85)
    expect(row[3]?.v).toBe('A set of layered algorithms')
    expect(row[4]?.v).toBe(2) // provenance count
  })

  it('converts an edge into a row, resolving node labels', () => {
    const n1 = makeNode({ id: 'n1', label: 'Alpha' })
    const n2 = makeNode({ id: 'n2', label: 'Beta' })
    const edge = makeEdge({ src: 'n1', dst: 'n2', kind: 'supports' })
    const row = edgeToRow(edge, [n1, n2])
    expect(row).toHaveLength(EDGE_COLUMNS.length)
    expect(row[0]?.v).toBe('Alpha')
    expect(row[1]?.v).toBe('Beta')
    expect(row[2]?.v).toBe('supports')
    expect(row[3]?.v).toBe(0.7)
  })

  it('falls back to node ids when labels are missing', () => {
    const edge = makeEdge({ src: 'x', dst: 'y' })
    const row = edgeToRow(edge, [])
    expect(row[0]?.v).toBe('x')
    expect(row[1]?.v).toBe('y')
  })

  it('builds three sheets (Nodes, Edges, Stats) from a graph', () => {
    const graph = makeGraph([makeNode()], [makeEdge()])
    const sheets = graphToSheets(graph)
    expect(sheets).toHaveLength(3)
    expect(sheets[0].name).toBe('Nodes')
    expect(sheets[1].name).toBe('Edges')
    expect(sheets[2].name).toBe('Stats')
  })

  it('includes a header row plus one row per node in the Nodes sheet', () => {
    const graph = makeGraph([makeNode(), makeNode({ id: 'n2' })])
    const sheets = graphToSheets(graph)
    const nodesSheet = sheets[0]
    const data = nodesSheet.data ?? []
    // 1 header + 2 nodes
    expect(data).toHaveLength(3)
    // header labels
    expect(data[0]?.map((c) => c?.v)).toEqual([...NODE_COLUMNS])
  })

  it('produces an empty workbook (headers only) for a null graph', () => {
    const sheets = graphToSheets(null)
    expect(sheets).toHaveLength(3)
    for (const s of sheets) {
      expect((s.data ?? []).length).toBeGreaterThanOrEqual(1) // header row
    }
  })

  it('converts sheets back into a GraphPatch of added nodes', () => {
    const graph = makeGraph([makeNode(), makeNode({ id: 'n2', label: 'CoreML', kind: 'tool' })])
    const sheets = graphToSheets(graph)
    const patch = sheetsToPatch(sheets)
    expect(patch.author).toBe('grid-surface')
    expect(patch.add_nodes).toHaveLength(2)
    expect(patch.add_nodes[0].label).toBe('Neural Networks')
    expect(patch.add_nodes[0].kind).toBe('concept')
    expect(patch.add_nodes[0].confidence).toBe(0.85)
    expect(patch.add_nodes[1].label).toBe('CoreML')
  })

  it('skips blank rows when converting to a patch', () => {
    const sheets = graphToSheets(null)
    // append a blank row
    const nodesSheet = sheets[0]
    nodesSheet.data?.push([{ m: '', v: '' }, { m: '', v: '' }, { m: '', v: '' }, { m: '', v: '' }, { m: '', v: '' }])
    const patch = sheetsToPatch(sheets)
    expect(patch.add_nodes).toHaveLength(0)
  })
})

// ─── CSV tests ────────────────────────────────────────────────────────────

describe('CSV export and import', () => {
  it('exports sheets to a CSV string with headers and rows', () => {
    const graph = makeGraph([makeNode()])
    const sheets = graphToSheets(graph)
    const csv = sheetsToCsv(sheets, 'Nodes')
    const lines = csv.split('\n')
    expect(lines[0]).toBe('Label,Kind,Confidence,Content,Provenance')
    expect(lines[1]).toContain('Neural Networks')
    expect(lines[1]).toContain('concept')
    expect(lines[1]).toContain('0.85')
  })

  it('exports a graph directly to CSV', () => {
    const graph = makeGraph([makeNode({ label: 'X' })])
    const csv = graphToCsv(graph)
    expect(csv).toContain('Label')
    expect(csv).toContain('X')
  })

  it('escapes fields containing commas and quotes', () => {
    const graph = makeGraph([makeNode({ label: 'Hello, "World"', content: 'a,b' })])
    const csv = graphToCsv(graph)
    // The quoted field should be wrapped and inner quotes doubled
    expect(csv).toContain('"Hello, ""World"""')
    expect(csv).toContain('"a,b"')
  })

  it('parses a CSV string back into rows', () => {
    const csv = 'Label,Kind,Confidence,Content,Provenance\nA,concept,0.5,"some, content",1\nB,tool,0.9,plain,0'
    const rows = parseCsv(csv)
    expect(rows).toHaveLength(3)
    expect(rows[0]).toEqual(['Label', 'Kind', 'Confidence', 'Content', 'Provenance'])
    expect(rows[1][0]).toBe('A')
    expect(rows[1][3]).toBe('some, content')
    expect(rows[2][0]).toBe('B')
  })

  it('converts parsed CSV rows into sheets, reusing an existing header', () => {
    const csv = 'Label,Kind,Confidence,Content,Provenance\nA,concept,0.5,text,1'
    const rows = parseCsv(csv)
    const sheets = csvRowsToSheets(rows)
    const nodesSheet = sheets[0]
    const data = nodesSheet.data ?? []
    // header (reused) + 1 data row
    expect(data).toHaveLength(2)
    expect(data[0]?.[0]?.v).toBe('Label')
    expect(data[1]?.[0]?.v).toBe('A')
    expect(data[1]?.[2]?.v).toBe(0.5)
  })

  it('synthesizes a header when the CSV has none', () => {
    const csv = 'A,concept,0.5,text,1'
    const rows = parseCsv(csv)
    const sheets = csvRowsToSheets(rows)
    const data = sheets[0].data ?? []
    expect(data).toHaveLength(2)
    expect(data[0]?.[0]?.v).toBe('Label') // synthesized header
    expect(data[1]?.[0]?.v).toBe('A')
  })

  it('round-trips a graph through CSV export and import', () => {
    const graph = makeGraph([makeNode(), makeNode({ id: 'n2', label: 'CoreML', kind: 'tool' })])
    const csv = graphToCsv(graph)
    const rows = parseCsv(csv)
    const sheets = csvRowsToSheets(rows)
    const patch = sheetsToPatch(sheets)
    expect(patch.add_nodes).toHaveLength(2)
    expect(patch.add_nodes[0].label).toBe('Neural Networks')
    expect(patch.add_nodes[1].label).toBe('CoreML')
  })
})

/** Grid data conversions — CogGraph <-> Fortune-sheet, CSV export/import.
 *
 * The Grid Surface renders the CogGraph as a spreadsheet. Nodes become rows
 * in the "Nodes" sheet, edges in the "Edges" sheet, and computed statistics
 * in the "Stats" sheet. Edits in the grid can be converted back into a
 * GraphPatch (the only mutation path — TD-11).
 */

import type { Cell, CellWithRowAndCol, Sheet } from '@fortune-sheet/core'
import type { CogGraph, Edge, Node } from '../types'

// ─── Column layouts ────────────────────────────────────────────────────────

export const NODE_COLUMNS = [
  'Label',
  'Kind',
  'Confidence',
  'Content',
  'Provenance',
] as const

export const EDGE_COLUMNS = [
  'Source',
  'Destination',
  'Kind',
  'Confidence',
] as const

/** Build a Cell value from a primitive. */
function cell(value: string | number | boolean | null | undefined): Cell {
  if (value === null || value === undefined) return { m: '', v: '' }
  return { m: String(value), v: value }
}

/** Build a header row. */
function headerRow(columns: readonly string[]): (Cell | null)[] {
  return columns.map((c) => ({ m: c, v: c, bl: 1, bg: 'var(--bg-panel)' }))
}

/** Convert a 2D cell matrix into Fortune-sheet's initial `celldata` format. */
export function dataToCelldata(data: (Cell | null)[][]): CellWithRowAndCol[] {
  const celldata: CellWithRowAndCol[] = []
  for (let r = 0; r < data.length; r += 1) {
    const row = data[r]
    if (!row) continue
    for (let c = 0; c < row.length; c += 1) {
      const cell = row[c]
      if (!cell) continue
      const m = cell.m
      const v = cell.v
      if ((m === '' || m === undefined) && (v === '' || v === undefined || v === null)) continue
      celldata.push({ r, c, v: cell })
    }
  }
  return celldata
}

/** Convert internal sheets (data matrix) into the format Fortune-sheet's
 * Workbook expects for initial render: `celldata` plus explicit `row`/`column`
 * dimensions. */
export function toWorkbookSheets(sheets: Sheet[]): Sheet[] {
  return sheets.map((sheet) => {
    const data = sheet.data ?? []
    const rowCount = data.length
    const colCount = data.reduce((max, row) => Math.max(max, row?.length ?? 0), 0)
    const row = sheet.row ?? Math.max(rowCount + 20, 30)
    const column = sheet.column ?? Math.max(colCount + 3, 10)
    const workbookSheet: Sheet = {
      ...sheet,
      row,
      column,
      celldata: dataToCelldata(data),
    }
    delete (workbookSheet as { data?: unknown }).data
    return workbookSheet
  })
}

// ─── CogGraph -> Fortune-sheet ─────────────────────────────────────────────

/** Convert a single node into a grid row. */
export function nodeToRow(node: Node): (Cell | null)[] {
  return [
    cell(node.label),
    cell(node.kind),
    cell(node.confidence),
    cell(node.content),
    cell(node.provenance.length),
  ]
}

/** Convert a single edge into a grid row. */
export function edgeToRow(edge: Edge, nodes: Node[]): (Cell | null)[] {
  const src = nodes.find((n) => n.id === edge.src)?.label ?? edge.src
  const dst = nodes.find((n) => n.id === edge.dst)?.label ?? edge.dst
  return [
    cell(src),
    cell(dst),
    cell(edge.kind),
    cell(edge.confidence),
  ]
}

/** Build the Nodes sheet from a CogGraph. */
export function buildNodesSheet(graph: CogGraph | null): Sheet {
  const rows: (Cell | null)[][] = [headerRow(NODE_COLUMNS)]
  if (graph) {
    for (const node of graph.nodes) {
      rows.push(nodeToRow(node))
    }
  }
  return {
    name: 'Nodes',
    id: 'nodes',
    status: 1,
    order: 0,
    data: rows,
    row: Math.max(rows.length + 20, 30),
    column: Math.max(NODE_COLUMNS.length + 3, 10),
    config: {
      columnlen: { '0': 200, '1': 120, '2': 100, '3': 320, '4': 100 },
    },
  }
}

/** Build the Edges sheet from a CogGraph. */
export function buildEdgesSheet(graph: CogGraph | null): Sheet {
  const rows: (Cell | null)[][] = [headerRow(EDGE_COLUMNS)]
  if (graph) {
    for (const edge of graph.edges) {
      rows.push(edgeToRow(edge, graph.nodes))
    }
  }
  return {
    name: 'Edges',
    id: 'edges',
    status: 0,
    order: 1,
    data: rows,
    row: Math.max(rows.length + 20, 30),
    column: Math.max(EDGE_COLUMNS.length + 3, 10),
    config: {
      columnlen: { '0': 200, '1': 200, '2': 120, '3': 100 },
    },
  }
}

/** Build the Stats sheet from a CogGraph. */
export function buildStatsSheet(graph: CogGraph | null): Sheet {
  const rows: (Cell | null)[][] = [
    [cell('Metric'), cell('Value')],
    [cell('Node count'), cell(graph?.node_count ?? 0)],
    [cell('Edge count'), cell(graph?.edge_count ?? 0)],
  ]
  if (graph && graph.nodes.length > 0) {
    const avgConf =
      graph.nodes.reduce((sum, n) => sum + n.confidence, 0) /
      graph.nodes.length
    rows.push([cell('Avg confidence'), cell(Number(avgConf.toFixed(3)))])
    const kindCounts = new Map<string, number>()
    for (const n of graph.nodes) {
      kindCounts.set(n.kind, (kindCounts.get(n.kind) ?? 0) + 1)
    }
    rows.push([cell('—'), cell('—')])
    rows.push([cell('Kind'), cell('Count')])
    for (const [kind, count] of [...kindCounts.entries()].sort()) {
      rows.push([cell(kind), cell(count)])
    }
  }
  return {
    name: 'Stats',
    id: 'stats',
    status: 0,
    order: 2,
    data: rows,
    row: Math.max(rows.length + 10, 20),
    column: 6,
    config: {
      columnlen: { '0': 200, '1': 100 },
    },
  }
}

/** Convert a CogGraph into the full Fortune-sheet workbook data. */
export function graphToSheets(graph: CogGraph | null): Sheet[] {
  return [buildNodesSheet(graph), buildEdgesSheet(graph), buildStatsSheet(graph)]
}

// ─── Fortune-sheet -> GraphPatch ───────────────────────────────────────────

export interface GridPatchNode {
  label: string
  kind: string
  confidence: number
  content: string
}

export interface GraphPatch {
  author: string
  intent: string
  reason: string
  verification: string
  add_nodes: GridPatchNode[]
}

/** Read a cell value as a string. */
function cellValue(c: Cell | null | undefined): string {
  if (!c) return ''
  if (c.v === null || c.v === undefined) return ''
  return String(c.v)
}

/** Read a cell value as a number (defaults to 0). */
function cellNumber(c: Cell | null | undefined): number {
  if (!c) return 0
  const v = c.v
  if (typeof v === 'number') return v
  const parsed = Number(String(v))
  return Number.isFinite(parsed) ? parsed : 0
}

/** Convert the Nodes sheet data back into a GraphPatch of added nodes. */
export function sheetsToPatch(sheets: Sheet[]): GraphPatch {
  const nodesSheet = sheets.find((s) => s.name === 'Nodes') ?? sheets[0]
  const data = nodesSheet.data ?? []
  const add_nodes: GridPatchNode[] = []
  // Skip the header row (row 0)
  for (let r = 1; r < data.length; r++) {
    const row = data[r]
    const label = cellValue(row?.[0]).trim()
    if (!label) continue
    add_nodes.push({
      label,
      kind: cellValue(row?.[1]).trim() || 'other',
      confidence: cellNumber(row?.[2]),
      content: cellValue(row?.[3]),
    })
  }
  return {
    author: 'grid-surface',
    intent: 'manual-edit',
    reason: 'Edited via Grid Surface',
    verification: 'pending',
    add_nodes,
  }
}

// ─── CSV export / import ───────────────────────────────────────────────────

/** Escape a CSV field (RFC 4180). */
function csvField(value: string): string {
  if (value.includes(',') || value.includes('"') || value.includes('\n')) {
    return `"${value.replace(/"/g, '""')}"`
  }
  return value
}

/** Export the Nodes sheet to a CSV string. */
export function sheetsToCsv(sheets: Sheet[], sheetName = 'Nodes'): string {
  const sheet = sheets.find((s) => s.name === sheetName) ?? sheets[0]
  const data = sheet?.data ?? []
  const lines: string[] = []
  let lastNonEmpty = -1
  for (let i = 0; i < data.length; i += 1) {
    const row = data[i]
    const fields = (row ?? []).map((c) => csvField(cellValue(c)))
    const line = fields.join(',')
    lines.push(line)
    if (line.trim() !== '') lastNonEmpty = i
  }
  return lines.slice(0, lastNonEmpty + 1).join('\n')
}

/** Export a CogGraph directly to a CSV string of its nodes. */
export function graphToCsv(graph: CogGraph | null): string {
  return sheetsToCsv(graphToSheets(graph))
}

/** Trigger a browser download of a CSV string. */
export function downloadCsv(csv: string, filename = 'jarword-grid.csv'): void {
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

/** Parse a CSV string into rows of string fields (handles quoted fields). */
export function parseCsv(text: string): string[][] {
  const rows: string[][] = []
  let row: string[] = []
  let field = ''
  let inQuotes = false
  for (let i = 0; i < text.length; i++) {
    const ch = text[i]
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          field += '"'
          i++
        } else {
          inQuotes = false
        }
      } else {
        field += ch
      }
    } else {
      if (ch === '"') {
        inQuotes = true
      } else if (ch === ',') {
        row.push(field)
        field = ''
      } else if (ch === '\n' || ch === '\r') {
        if (ch === '\r' && text[i + 1] === '\n') i++
        row.push(field)
        field = ''
        rows.push(row)
        row = []
      } else {
        field += ch
      }
    }
  }
  // final field/row
  if (field.length > 0 || row.length > 0) {
    row.push(field)
    rows.push(row)
  }
  return rows.filter((r) => r.some((f) => f.trim() !== ''))
}

/** Convert parsed CSV rows into Fortune-sheet Nodes sheet data. */
export function csvRowsToSheets(rows: string[][]): Sheet[] {
  const data: (Cell | null)[][] = []
  // If the first row looks like a header (contains "Label"), keep it;
  // otherwise synthesize a header.
  const hasHeader =
    rows.length > 0 &&
    rows[0].some((f) => NODE_COLUMNS.includes(f as (typeof NODE_COLUMNS)[number]))
  data.push(headerRow(NODE_COLUMNS))
  const start = hasHeader ? 1 : 0
  for (let i = start; i < rows.length; i++) {
    const r = rows[i]
    data.push([
      cell(r[0] ?? ''),
      cell(r[1] ?? ''),
      cell(Number(r[2] ?? 0) || 0),
      cell(r[3] ?? ''),
      cell(Number(r[4] ?? 0) || 0),
    ])
  }
  return [
    { name: 'Nodes', id: 'nodes', status: 1, order: 0, data, row: Math.max(data.length + 20, 30), column: Math.max(NODE_COLUMNS.length + 3, 10) },
    { name: 'Edges', id: 'edges', status: 0, order: 1, data: [headerRow(EDGE_COLUMNS)], row: 30, column: Math.max(EDGE_COLUMNS.length + 3, 10) },
    { name: 'Stats', id: 'stats', status: 0, order: 2, data: [[cell('Metric'), cell('Value')]], row: 20, column: 6 },
  ]
}

/** Read a File as text (CSV). */
export function readFileAsText(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result ?? ''))
    reader.onerror = () => reject(reader.error ?? new Error('Failed to read file'))
    reader.readAsText(file)
  })
}

// ─── Formula reference ─────────────────────────────────────────────────────

/** Available formulas (mirrors the backend FormulaEngine). */
export const FORMULA_HELP: { name: string; syntax: string; description: string }[] = [
  { name: 'SUM', syntax: '=SUM(A1:A10)', description: 'Sum all numeric values in a range.' },
  { name: 'AVG', syntax: '=AVG(A1:A10)', description: 'Average of numeric values.' },
  { name: 'MAX', syntax: '=MAX(A1:A10)', description: 'Maximum value in a range.' },
  { name: 'MIN', syntax: '=MIN(A1:A10)', description: 'Minimum value in a range.' },
  { name: 'CONCAT', syntax: '=CONCAT(A1, " ", B1)', description: 'Concatenate strings.' },
  { name: 'UPPER', syntax: '=UPPER(A1)', description: 'Convert string to uppercase.' },
  { name: 'LOWER', syntax: '=LOWER(A1)', description: 'Convert string to lowercase.' },
  { name: 'LEN', syntax: '=LEN(A1)', description: 'Length of a string.' },
  { name: 'COUNT', syntax: '=COUNT(A1:A10)', description: 'Count numeric values.' },
  { name: 'IF', syntax: '=IF(A1>0.5, "high", "low")', description: 'Conditional value.' },
  { name: 'LLM', syntax: '=LLM("Summarize", A1)', description: 'Run an LLM prompt on a cell (async).' },
  { name: 'GRAPH', syntax: '=GRAPH("depends_on:Neural Networks")', description: 'Query the CogGraph.' },
]

/** Names of all supported formula functions (used for autocomplete). */
export const FORMULA_FUNCTIONS: string[] = FORMULA_HELP.map((f) => f.name)

/** Parse a cell reference like "A1" into { col, row }. Returns null if invalid. */
export function parseCellId(ref: string): { col: string; row: number } | null {
  const m = /^([A-Z]+)(\d+)$/.exec(ref)
  if (!m) return null
  return { col: m[1], row: parseInt(m[2], 10) }
}

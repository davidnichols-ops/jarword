/** GridSurface — spreadsheet-like view of the CogGraph using Fortune-sheet.
 *
 * Each node becomes a row (Label, Kind, Confidence, Content, Provenance count).
 * Edges are shown in a separate "Edges" sheet and computed statistics in a
 * "Stats" sheet. The grid supports Fortune-sheet's built-in formula input.
 *
 * Mutations flow through GraphPatch (TD-11): the "Sync to Graph" button
 * converts the edited grid back into a patch and submits it via the API.
 */

import { useCallback, useMemo, useRef, useState } from 'react'
import { Workbook, type WorkbookInstance } from '@fortune-sheet/react'
import type { Sheet } from '@fortune-sheet/core'
import '@fortune-sheet/react/dist/index.css'
import { useStore } from '../store'
import { api } from '../api/client'
import {
  graphToSheets,
  sheetsToCsv,
  sheetsToPatch,
  downloadCsv,
  csvRowsToSheets,
  parseCsv,
  readFileAsText,
} from '../lib/gridData'
import { GridToolbar } from './GridToolbar'
import { EmptyGrid } from './empty-states/EmptyGrid'

export function GridSurface() {
  const { currentGraph, currentProject, refreshGraph, setError } = useStore()
  const workbookRef = useRef<WorkbookInstance>(null)
  const emptyFileInputRef = useRef<HTMLInputElement>(null)
  const [sheets, setSheets] = useState<Sheet[]>(() => graphToSheets(currentGraph))
  const [syncing, setSyncing] = useState(false)

  // Rebuild sheets when the loaded graph changes (e.g. after ingest/sync).
  // We track the graph id so local edits aren't clobbered on every render.
  const [lastGraphId, setLastGraphId] = useState<string | null>(currentGraph?.id ?? null)
  if (currentGraph && currentGraph.id !== lastGraphId) {
    setLastGraphId(currentGraph.id)
    setSheets(graphToSheets(currentGraph))
  }

  const onChange = useCallback((data: Sheet[]) => {
    setSheets(data)
  }, [])

  const handleExportCsv = useCallback(() => {
    const csv = sheetsToCsv(sheets, 'Nodes')
    downloadCsv(csv, `jarword-grid-${currentGraph?.id?.slice(0, 8) ?? 'new'}.csv`)
  }, [sheets, currentGraph])

  const handleImportCsv = useCallback(async (file: File) => {
    try {
      const text = await readFileAsText(file)
      const rows = parseCsv(text)
      const imported = csvRowsToSheets(rows)
      setSheets(imported)
      workbookRef.current?.updateSheet(imported)
    } catch (e) {
      setError((e as Error).message)
    }
  }, [setError])

  const handleAddRow = useCallback(() => {
    const nodesSheet = sheets.find((s) => s.name === 'Nodes') ?? sheets[0]
    const data = [...(nodesSheet.data ?? [])]
    // Append a blank row sized to the header width
    const width = data[0]?.length ?? 5
    data.push(new Array(width).fill(null).map(() => ({ m: '', v: '' })))
    const updated: Sheet[] = sheets.map((s) =>
      s.id === nodesSheet.id ? { ...s, data } : s,
    )
    setSheets(updated)
    workbookRef.current?.updateSheet(updated)
  }, [sheets])

  const handleDeleteRow = useCallback(() => {
    const selection = workbookRef.current?.getSelection()
    if (!selection || selection.length === 0) return
    const sel = selection[0]
    if (!sel.row || sel.row.length === 0) return
    const start = Math.min(...sel.row)
    const end = Math.max(...sel.row)
    // Don't allow deleting the header row (row 0)
    if (start === 0) return
    const nodesSheet = sheets.find((s) => s.name === 'Nodes') ?? sheets[0]
    const data = (nodesSheet.data ?? []).filter((_, i) => i < start || i > end)
    const updated: Sheet[] = sheets.map((s) =>
      s.id === nodesSheet.id ? { ...s, data } : s,
    )
    setSheets(updated)
    workbookRef.current?.updateSheet(updated)
  }, [sheets])

  const handleSyncToGraph = useCallback(async () => {
    const project = currentProject
    if (!project) return
    setSyncing(true)
    try {
      const patch = sheetsToPatch(sheets)
      await api.submitPatch(project.id, patch as unknown as Record<string, unknown>)
      await refreshGraph()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSyncing(false)
    }
  }, [sheets, currentProject, refreshGraph, setError])

  const stats = useMemo(() => {
    const nodesSheet = sheets.find((s) => s.name === 'Nodes')
    const rowCount = Math.max(0, (nodesSheet?.data?.length ?? 1) - 1)
    const edgeSheet = sheets.find((s) => s.name === 'Edges')
    const edgeCount = Math.max(0, (edgeSheet?.data?.length ?? 1) - 1)
    return { rowCount, edgeCount }
  }, [sheets])

  return (
    <div className="pane grid-surface" role="region" aria-label="Grid surface">
      <div className="pane-header">
        <h2>Grid Surface</h2>
        <span className="badge">{stats.rowCount} rows</span>
        <span className="badge">{stats.edgeCount} edges</span>
        {syncing && <span className="badge">syncing…</span>}
      </div>

      {!currentGraph ? (
        <div className="pane-body empty">
          {/* Hidden file input so the EmptyGrid CTA can trigger a CSV import. */}
          <input
            ref={emptyFileInputRef}
            type="file"
            accept=".csv,text/csv"
            aria-label="Import CSV file"
            className="grid-file-input"
            onChange={async (e) => {
              const file = e.target.files?.[0]
              if (file) await handleImportCsv(file)
              e.target.value = ''
            }}
          />
          <EmptyGrid onImportCsv={() => emptyFileInputRef.current?.click()} />
        </div>
      ) : (
        <>
          <GridToolbar
            onImportCsv={handleImportCsv}
            onExportCsv={handleExportCsv}
            onAddRow={handleAddRow}
            onDeleteRow={handleDeleteRow}
            onSyncToGraph={handleSyncToGraph}
            disabled={syncing}
          />

          <div className="grid-body">
            <Workbook
              ref={workbookRef}
              data={sheets}
              onChange={onChange}
              showToolbar={true}
              showFormulaBar={true}
              showSheetTabs={true}
              allowEdit={true}
            />
          </div>
        </>
      )}
    </div>
  )
}

/** GridToolbar — actions above the spreadsheet grid.
 *
 * Buttons: Import CSV, Export CSV, Add Row, Delete Row, Sync to Graph,
 * Formula help. The toolbar is presentational: it calls callbacks passed
 * from GridSurface so the data flow stays in one place.
 */

import { useRef, useState } from 'react'
import { Upload, Download, Plus, Trash2, RefreshCw, HelpCircle, X } from 'lucide-react'
import { FORMULA_HELP } from '../lib/gridData'

interface GridToolbarProps {
  onImportCsv: (file: File) => void
  onExportCsv: () => void
  onAddRow: () => void
  onDeleteRow: () => void
  onSyncToGraph: () => void
  disabled?: boolean
}

export function GridToolbar({
  onImportCsv,
  onExportCsv,
  onAddRow,
  onDeleteRow,
  onSyncToGraph,
  disabled,
}: GridToolbarProps) {
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [showHelp, setShowHelp] = useState(false)

  return (
    <div className="grid-toolbar" role="toolbar" aria-label="Grid actions">
      <input
        ref={fileInputRef}
        type="file"
        accept=".csv,text/csv"
        className="grid-file-input"
        aria-label="Import CSV file"
        onChange={(e) => {
          const file = e.target.files?.[0]
          if (file) onImportCsv(file)
          // reset so the same file can be re-selected
          e.target.value = ''
        }}
      />
      <button
        className="btn btn-sm"
        onClick={() => fileInputRef.current?.click()}
        disabled={disabled}
        aria-label="Import CSV"
        title="Import a CSV file into the grid"
      >
        <Upload size={14} /> Import CSV
      </button>
      <button
        className="btn btn-sm"
        onClick={onExportCsv}
        disabled={disabled}
        aria-label="Export CSV"
        title="Export the current grid to CSV"
      >
        <Download size={14} /> Export CSV
      </button>
      <span className="grid-toolbar-divider" aria-hidden="true" />
      <button
        className="btn btn-sm"
        onClick={onAddRow}
        disabled={disabled}
        aria-label="Add row"
        title="Add a new node row"
      >
        <Plus size={14} /> Add Row
      </button>
      <button
        className="btn btn-sm"
        onClick={onDeleteRow}
        disabled={disabled}
        aria-label="Delete row"
        title="Delete the selected row"
      >
        <Trash2 size={14} /> Delete Row
      </button>
      <span className="grid-toolbar-divider" aria-hidden="true" />
      <button
        className="btn btn-sm btn-primary"
        onClick={onSyncToGraph}
        disabled={disabled}
        aria-label="Sync to graph"
        title="Send grid changes to the CogGraph as a patch"
      >
        <RefreshCw size={14} /> Sync to Graph
      </button>
      <button
        className="btn btn-sm"
        onClick={() => setShowHelp(true)}
        aria-label="Formula help"
        title="Show available formulas"
      >
        <HelpCircle size={14} /> Formulas
      </button>

      {showHelp && (
        <div
          className="formula-help-overlay"
          role="dialog"
          aria-label="Available formulas"
          onClick={() => setShowHelp(false)}
        >
          <div
            className="formula-help-modal"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="formula-help-header">
              <h3>Available Formulas</h3>
              <button
                className="formula-help-close"
                onClick={() => setShowHelp(false)}
                aria-label="Close formula help"
              >
                <X size={16} />
              </button>
            </div>
            <table className="formula-help-table">
              <thead>
                <tr>
                  <th>Function</th>
                  <th>Syntax</th>
                  <th>Description</th>
                </tr>
              </thead>
              <tbody>
                {FORMULA_HELP.map((f) => (
                  <tr key={f.name}>
                    <td className="formula-name">{f.name}</td>
                    <td className="formula-syntax">{f.syntax}</td>
                    <td className="formula-desc">{f.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

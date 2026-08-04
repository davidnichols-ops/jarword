/** BenchmarkReport — performance benchmark visualization component.
 *
 * Displays benchmark results in a table with CSS bar charts comparing scales.
 * Detects regressions by comparing each result to the baseline (smallest
 * scale) and highlights regressions in red. Includes a "Run Benchmarks"
 * button with progress feedback and export-to-JSON/CSV buttons.
 *
 * No heavy chart library — bars are pure CSS divs sized by percentage.
 */

import { useState, useCallback, useMemo, useRef } from 'react'
import { Play, Download, FileJson, FileSpreadsheet, AlertTriangle, CheckCircle, Loader2 } from 'lucide-react'
import { api, type BenchmarkEntry, type BenchmarkResponse, type BenchmarkRegression } from '../api/client'
import { useStore } from '../store'

/** Human-readable benchmark names. */
const BENCH_LABELS: Record<string, string> = {
  graph_creation: 'Graph Creation',
  patch_application: 'Patch Application',
  query: 'Query',
  extraction: 'Extraction',
  embedding: 'Embedding',
  semantic_search: 'Semantic Search',
}

/** Format a number with thousands separators. */
function fmt(n: number): string {
  return n.toLocaleString(undefined, { maximumFractionDigits: 2 })
}

/** Format a scale as a human-readable label (e.g. 10000 → "10K"). */
function fmtScale(scale: number): string {
  if (scale >= 1000) return `${scale / 1000}K`
  return String(scale)
}

/** Available scale presets for the run button. */
const SCALE_PRESETS = [10_000, 50_000, 100_000] as const

export interface BenchmarkReportProps {
  /** Whether the report is currently visible (used when embedded in a tab). */
  visible?: boolean
}

export function BenchmarkReport({ visible = true }: BenchmarkReportProps) {
  const currentProject = useStore((s) => s.currentProject)
  const [results, setResults] = useState<BenchmarkEntry[]>([])
  const [baseline, setBaseline] = useState<Record<string, Record<string, number>>>({})
  const [regressions, setRegressions] = useState<BenchmarkRegression[]>([])
  const [running, setRunning] = useState(false)
  const [progress, setProgress] = useState<string>('')
  const [error, setError] = useState<string | null>(null)
  const [hasRun, setHasRun] = useState(false)
  const [selectedScales, setSelectedScales] = useState<number[]>([...SCALE_PRESETS])
  const downloadLinkRef = useRef<HTMLAnchorElement | null>(null)

  /** Run the benchmark suite via the API. */
  const handleRun = useCallback(async () => {
    if (!currentProject) {
      setError('No project selected. Open a project first.')
      return
    }
    setRunning(true)
    setError(null)
    setProgress('Starting benchmarks…')
    try {
      setProgress(`Running at scales: ${selectedScales.map(fmtScale).join(', ')}`)
      const resp: BenchmarkResponse = await api.runBenchmarks(
        currentProject.id,
        selectedScales,
      )
      setResults(resp.results)
      setBaseline(resp.baseline)
      setRegressions(resp.regressions)
      setHasRun(true)
      setProgress('')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Benchmark failed')
      setProgress('')
    } finally {
      setRunning(false)
    }
  }, [currentProject, selectedScales])

  /** Toggle a scale on/off in the selection. */
  const toggleScale = useCallback((scale: number) => {
    setSelectedScales((prev) => {
      if (prev.includes(scale)) {
        return prev.filter((s) => s !== scale)
      }
      return [...prev, scale].sort((a, b) => a - b)
    })
  }, [])

  /** Export results as JSON. */
  const handleExportJSON = useCallback(() => {
    if (results.length === 0) return
    const payload = { results, baseline, regressions, exportedAt: new Date().toISOString() }
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    triggerDownload(url, 'benchmark-results.json')
    URL.revokeObjectURL(url)
  }, [results, baseline, regressions])

  /** Export results as CSV. */
  const handleExportCSV = useCallback(() => {
    if (results.length === 0) return
    const header = 'name,scale,duration_ms,ops_per_sec,memory_mb'
    const rows = results.map(
      (r) => `${r.name},${r.scale},${r.duration_ms},${r.ops_per_sec},${r.memory_mb}`,
    )
    const csv = [header, ...rows].join('\n')
    const blob = new Blob([csv], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    triggerDownload(url, 'benchmark-results.csv')
    URL.revokeObjectURL(url)
  }, [results])

  /** Trigger a file download via a temporary anchor. */
  const triggerDownload = useCallback((url: string, filename: string) => {
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
  }, [])

  /** Group results by benchmark name for chart rendering. */
  const grouped = useMemo(() => {
    const map: Record<string, BenchmarkEntry[]> = {}
    for (const r of results) {
      if (!map[r.name]) map[r.name] = []
      map[r.name].push(r)
    }
    // Sort each group by scale.
    for (const key of Object.keys(map)) {
      map[key].sort((a, b) => a.scale - b.scale)
    }
    return map
  }, [results])

  /** Max duration across all results (for bar chart scaling). */
  const maxDuration = useMemo(() => {
    return Math.max(...results.map((r) => r.duration_ms), 1)
  }, [results])

  /** Set of "name:scale" keys that are regressed. */
  const regressionKeys = useMemo(() => {
    return new Set(regressions.map((r) => `${r.name}:${r.scale}`))
  }, [regressions])

  if (!visible) return null

  return (
    <div className="benchmark-report" data-testid="benchmark-report">
      {/* Controls */}
      <div className="benchmark-controls">
        <div className="benchmark-scale-picker" role="group" aria-label="Benchmark scales">
          <span className="benchmark-scale-label">Scales:</span>
          {SCALE_PRESETS.map((scale) => {
            const active = selectedScales.includes(scale)
            return (
              <button
                key={scale}
                type="button"
                className={`benchmark-scale-chip ${active ? 'active' : ''}`}
                aria-pressed={active}
                onClick={() => toggleScale(scale)}
                disabled={running}
              >
                {fmtScale(scale)}
              </button>
            )
          })}
        </div>

        <button
          type="button"
          className="benchmark-run-btn"
          onClick={handleRun}
          disabled={running || selectedScales.length === 0}
          aria-label="Run benchmarks"
        >
          {running ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <Play size={16} aria-hidden="true" />}
          <span>{running ? 'Running…' : 'Run Benchmarks'}</span>
        </button>

        <div className="benchmark-export-buttons">
          <button
            type="button"
            className="benchmark-export-btn"
            onClick={handleExportJSON}
            disabled={results.length === 0 || running}
            aria-label="Export results as JSON"
          >
            <FileJson size={14} aria-hidden="true" />
            <span>JSON</span>
          </button>
          <button
            type="button"
            className="benchmark-export-btn"
            onClick={handleExportCSV}
            disabled={results.length === 0 || running}
            aria-label="Export results as CSV"
          >
            <FileSpreadsheet size={14} aria-hidden="true" />
            <span>CSV</span>
          </button>
        </div>
        <a ref={downloadLinkRef} style={{ display: 'none' }} />
      </div>

      {/* Progress / error */}
      {progress && (
        <div className="benchmark-progress" role="status" aria-live="polite" data-testid="benchmark-progress">
          <Loader2 size={14} className="spin" aria-hidden="true" />
          <span>{progress}</span>
        </div>
      )}
      {error && (
        <div className="benchmark-error" role="alert" data-testid="benchmark-error">
          <AlertTriangle size={14} aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {/* Regression summary */}
      {hasRun && regressions.length > 0 && (
        <div className="benchmark-regressions" data-testid="benchmark-regressions">
          <div className="benchmark-regressions-header">
            <AlertTriangle size={14} aria-hidden="true" />
            <span>{regressions.length} regression{regressions.length !== 1 ? 's' : ''} detected</span>
          </div>
          <ul>
            {regressions.map((r, i) => (
              <li key={`${r.name}:${r.scale}:${i}`} className="benchmark-regression-item">
                <strong>{BENCH_LABELS[r.name] ?? r.name}</strong>
                {' '}@ {fmtScale(r.scale)}: {fmt(r.actual_ms)}ms vs baseline {fmt(r.baseline_ms)}ms
                {' '}({r.ratio}x)
              </li>
            ))}
          </ul>
        </div>
      )}
      {hasRun && regressions.length === 0 && (
        <div className="benchmark-no-regressions" data-testid="benchmark-no-regressions">
          <CheckCircle size={14} aria-hidden="true" />
          <span>No regressions detected — scaling is within expected bounds.</span>
        </div>
      )}

      {/* Empty state */}
      {!hasRun && !running && !error && (
        <div className="benchmark-empty" data-testid="benchmark-empty">
          <p>Run benchmarks to measure graph creation, patching, querying, extraction, embeddings, and semantic search performance at scale.</p>
        </div>
      )}

      {/* Results table */}
      {results.length > 0 && (
        <div className="benchmark-table-wrapper" data-testid="benchmark-table">
          <table className="benchmark-table">
            <thead>
              <tr>
                <th scope="col">Benchmark</th>
                <th scope="col">Scale</th>
                <th scope="col">Duration (ms)</th>
                <th scope="col">Ops/sec</th>
                <th scope="col">Memory (MB)</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {results.map((r, i) => {
                const isRegression = regressionKeys.has(`${r.name}:${r.scale}`)
                return (
                  <tr
                    key={`${r.name}:${r.scale}:${i}`}
                    className={isRegression ? 'regressed' : ''}
                  >
                    <td>{BENCH_LABELS[r.name] ?? r.name}</td>
                    <td>{fmtScale(r.scale)}</td>
                    <td>{fmt(r.duration_ms)}</td>
                    <td>{fmt(r.ops_per_sec)}</td>
                    <td>{fmt(r.memory_mb)}</td>
                    <td>
                      {isRegression ? (
                        <span className="benchmark-status-regressed" title="Regression detected">
                          <AlertTriangle size={12} aria-hidden="true" /> Regressed
                        </span>
                      ) : (
                        <span className="benchmark-status-ok" title="Within expected bounds">
                          <CheckCircle size={12} aria-hidden="true" /> OK
                        </span>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Bar charts comparing scales */}
      {Object.keys(grouped).length > 0 && (
        <div className="benchmark-charts" data-testid="benchmark-charts">
          <h4 className="benchmark-charts-title">Duration by Scale</h4>
          {Object.entries(grouped).map(([name, entries]) => (
            <div key={name} className="benchmark-chart-group">
              <div className="benchmark-chart-label">{BENCH_LABELS[name] ?? name}</div>
              <div className="benchmark-bars">
                {entries.map((e, i) => {
                  const pct = (e.duration_ms / maxDuration) * 100
                  const isRegression = regressionKeys.has(`${e.name}:${e.scale}`)
                  return (
                    <div key={`${e.scale}:${i}`} className="benchmark-bar-row">
                      <span className="benchmark-bar-scale">{fmtScale(e.scale)}</span>
                      <div className="benchmark-bar-track">
                        <div
                          className={`benchmark-bar-fill ${isRegression ? 'regressed' : ''}`}
                          style={{ width: `${Math.max(pct, 2)}%` }}
                          title={`${fmt(e.duration_ms)}ms`}
                        />
                      </div>
                      <span className="benchmark-bar-value">{fmt(e.duration_ms)}ms</span>
                    </div>
                  )
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default BenchmarkReport

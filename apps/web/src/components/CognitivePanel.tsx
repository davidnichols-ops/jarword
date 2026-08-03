/**
 * CognitivePanel — UI for the cognitive architecture.
 *
 * Core truth: cognitive features are first-class, not buried.
 * Think / Explain / Timeline must be obvious, always available
 * when a project is open, with clear empty/loading/error states.
 */

import { useState, useCallback } from 'react'
import { api, type CognitiveCycleResult, type TimelineResponse, type Explanation, type DiffResult, type QueryResult } from '../api/client'
import { useStore } from '../store'

/** Collapsible section — wraps cognitive panel sections with a toggle header. */
function CollapsibleSection({
  title,
  defaultOpen = false,
  badge,
  children,
}: {
  title: string
  defaultOpen?: boolean
  badge?: string
  children: React.ReactNode
}) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <div className="cognitive-section">
      <button
        className="section-toggle"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-label={`${open ? 'Collapse' : 'Expand'} ${title} section`}
      >
        <span className="section-toggle-arrow" aria-hidden="true">{open ? '▾' : '▸'}</span>
        <span className="section-toggle-title">{title}</span>
        {badge && <span className="section-toggle-badge">{badge}</span>}
      </button>
      {open && <div className="section-content" role="region" aria-label={`${title} section content`}>{children}</div>}
    </div>
  )
}

interface CognitivePanelProps {
  projectId: string | null
  graphId: string | null
  selectedNodeId: string | null
  selectedNodeLabel?: string | null
  onGraphUpdated?: () => void
}

type LoadingState = 'think' | 'explain' | 'timeline' | 'diff' | 'query' | null

export function CognitivePanel({ projectId, graphId, selectedNodeId, selectedNodeLabel, onGraphUpdated }: CognitivePanelProps) {
  const [cycleResult, setCycleResult] = useState<CognitiveCycleResult | null>(null)
  const [timeline, setTimeline] = useState<TimelineResponse | null>(null)
  const [explanation, setExplanation] = useState<Explanation | null>(null)
  const [diffResult, setDiffResult] = useState<DiffResult | null>(null)
  const [diffFrom, setDiffFrom] = useState<string>('')
  const [diffTo, setDiffTo] = useState<string>('')
  const [queryText, setQueryText] = useState('')
  const [queryResult, setQueryResult] = useState<QueryResult | null>(null)
  const [loading, setLoading] = useState<LoadingState>(null)
  const [error, setError] = useState<string | null>(null)

  const handleThink = useCallback(async () => {
    if (!projectId) return
    setLoading('think')
    setError(null)
    try {
      const result = await api.runCognitiveCycle(projectId)
      setCycleResult(result)
      onGraphUpdated?.()
    } catch (e: any) {
      setError(e.message || 'Failed to run cognitive cycle')
    } finally {
      setLoading(null)
    }
  }, [projectId, onGraphUpdated])

  const handleLoadTimeline = useCallback(async () => {
    if (!projectId) return
    setLoading('timeline')
    setError(null)
    try {
      const result = await api.getTimeline(projectId)
      setTimeline(result)
    } catch (e: any) {
      setError(e.message || 'Failed to load timeline')
    } finally {
      setLoading(null)
    }
  }, [projectId])

  const handleExplain = useCallback(async () => {
    if (!projectId || !graphId || !selectedNodeId) return
    setLoading('explain')
    setError(null)
    try {
      const result = await api.explainNode(projectId, graphId, selectedNodeId)
      setExplanation(result)
    } catch (e: any) {
      setError(e.message || 'Failed to explain node')
    } finally {
      setLoading(null)
    }
  }, [projectId, graphId, selectedNodeId])

  const handleDiff = useCallback(async () => {
    if (!projectId || !diffFrom || !diffTo) return
    setLoading('diff')
    setError(null)
    try {
      const result = await api.diffGraphs(projectId, diffFrom, diffTo)
      setDiffResult(result)
    } catch (e: any) {
      setError(e.message || 'Failed to diff graphs')
    } finally {
      setLoading(null)
    }
  }, [projectId, diffFrom, diffTo])

  // Load timeline first if not loaded (diff needs version list)
  const handleDiffClick = useCallback(async () => {
    if (!projectId) return
    if (!timeline) {
      setLoading('timeline')
      try {
        const tl = await api.getTimeline(projectId)
        setTimeline(tl)
        // Auto-select first and last version
        if (tl.versions.length >= 2) {
          setDiffFrom(tl.versions[0].graph_id)
          setDiffTo(tl.versions[tl.versions.length - 1].graph_id)
        }
      } catch (e: any) {
        setError(e.message || 'Failed to load timeline')
      } finally {
        setLoading(null)
      }
    }
  }, [projectId, timeline])

  const handleQuery = useCallback(async () => {
    if (!projectId || !graphId || !queryText.trim()) return
    setLoading('query')
    setError(null)
    try {
      const result = await api.structuredQuery(projectId, graphId, queryText.trim())
      setQueryResult(result)
    } catch (e: any) {
      setError(e.message || 'Failed to run query')
    } finally {
      setLoading(null)
    }
  }, [projectId, graphId, queryText])

  const quickQuery = useCallback((q: string) => {
    setQueryText(q)
  }, [])

  if (!projectId) {
    return (
      <div className="cognitive-panel empty">
        <div className="empty-icon">◇</div>
        <div className="empty-title">Cognitive Dashboard</div>
        <div className="empty-hint">Select a project to use cognitive features.</div>
      </div>
    )
  }

  return (
    <div className="cognitive-panel">
      <h3>Cognitive Dashboard</h3>

      {error && (
        <div className="error" style={{
          padding: '8px 10px',
          background: 'rgba(239,68,68,0.15)',
          border: '1px solid rgba(239,68,68,0.3)',
          borderRadius: 'var(--radius-sm)',
          color: 'var(--error)',
          fontSize: 'var(--fs-sm)',
          marginBottom: '12px',
        }}>
          {error}
        </div>
      )}

      {/* Think */}
      <CollapsibleSection title="Think" defaultOpen={true}>
        <button onClick={handleThink} disabled={loading === 'think'} aria-label="Run cognitive cycle">
          {loading === 'think' ? 'Thinking…' : 'Think'}
        </button>

        {loading === 'think' && !cycleResult && (
          <div style={{ marginTop: '8px', color: 'var(--text-dim)', fontSize: 'var(--fs-sm)' }}>
            Running cognitive cycle: reasoning → contradiction detection → belief revision…
          </div>
        )}

        {cycleResult && (
          <div className="cycle-results">
            <h4>Cycle Results</h4>
            <table>
              <tbody>
                <tr><td>Cycles</td><td>{cycleResult.cycles_completed}</td></tr>
                <tr><td>Edges added</td><td>{cycleResult.total_edges_added}</td></tr>
                <tr><td>Beliefs revised</td><td>{cycleResult.total_beliefs_revised}</td></tr>
                <tr><td>Contradictions</td><td>{cycleResult.total_contradictions_found}</td></tr>
                <tr><td>Events published</td><td>{cycleResult.total_events_published}</td></tr>
              </tbody>
            </table>
            {cycleResult.total_edges_added === 0 &&
             cycleResult.total_beliefs_revised === 0 &&
             cycleResult.total_contradictions_found === 0 && (
              <p style={{ color: 'var(--text-faint)', fontSize: 'var(--fs-sm)', marginTop: '6px' }}>
                No changes — the graph is stable.
              </p>
            )}
          </div>
        )}
      </CollapsibleSection>

      {/* Explain */}
      <CollapsibleSection title="Explain" defaultOpen={!!selectedNodeId} badge={selectedNodeLabel || undefined}>
        <button
          onClick={handleExplain}
          disabled={loading === 'explain' || !graphId || !selectedNodeId}
          aria-label={selectedNodeLabel ? `Explain ${selectedNodeLabel}` : 'Explain selected node'}
        >
          {loading === 'explain'
            ? 'Explaining…'
            : selectedNodeLabel
              ? `Explain "${selectedNodeLabel.slice(0, 20)}${selectedNodeLabel.length > 20 ? '…' : ''}"`
              : 'Explain (select a node first)'}
        </button>

        {!selectedNodeId && !loading && (
          <p style={{ color: 'var(--text-faint)', fontSize: 'var(--fs-sm)', marginTop: '6px' }}>
            Click a node in the graph to explain its evidence chain.
          </p>
        )}

        {explanation && (
          <div className="explanation">
            <h4>{explanation.node_label}</h4>
            <p className="summary">{explanation.summary}</p>
            <div className="meta">
              <span>State: {explanation.epistemic_state}</span>
              <span>Confidence: {(explanation.confidence * 100).toFixed(0)}%</span>
            </div>

            {explanation.evidence.length > 0 && (
              <div className="evidence">
                <h5 style={{ margin: '8px 0 4px', fontSize: 'var(--fs-xs)', textTransform: 'uppercase', color: 'var(--text-faint)' }}>
                  Evidence ({explanation.evidence.length})
                </h5>
                <ul>
                  {explanation.evidence.map((e, i) => (
                    <li key={i}>
                      <span className="source">{e.source}</span>: {e.description}
                      {e.confidence > 0 && <span className="conf"> ({(e.confidence * 100).toFixed(0)}%)</span>}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {explanation.reasoning_chain.length > 0 && (
              <div className="reasoning-chain">
                <h5 style={{ margin: '8px 0 4px', fontSize: 'var(--fs-xs)', textTransform: 'uppercase', color: 'var(--text-faint)' }}>
                  Reasoning Chain
                </h5>
                <ol>
                  {explanation.reasoning_chain.map((step, i) => (
                    <li key={i}>
                      <strong>{step.step_type}</strong>: {step.description}
                    </li>
                  ))}
                </ol>
              </div>
            )}

            {explanation.contradicting_nodes.length > 0 && (
              <div className="contradictions">
                <h5>Contradicted by</h5>
                <p>{explanation.contradicting_nodes.join(', ')}</p>
              </div>
            )}
          </div>
        )}
      </CollapsibleSection>

      {/* Query */}
      <CollapsibleSection title="Query" defaultOpen={false}>
        <div className="query-input-row">
          <input
            type="text"
            className="input"
            placeholder="kind:tool min_conf:0.5"
            value={queryText}
            onChange={(e) => setQueryText(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleQuery()}
            aria-label="Query string"
            disabled={!graphId}
          />
          <button
            onClick={handleQuery}
            disabled={loading === 'query' || !graphId || !queryText.trim()}
            aria-label="Run query"
          >
            {loading === 'query' ? '…' : 'Run'}
          </button>
        </div>
        <div className="query-quick">
          {['active', 'superseded', 'contradicted', 'kind:tool', 'kind:claim', 'min_conf:0.7'].map((q) => (
            <button
              key={q}
              className="btn btn-sm query-chip"
              onClick={() => quickQuery(q)}
              disabled={!graphId}
              aria-label={`Quick query: ${q}`}
            >
              {q}
            </button>
          ))}
        </div>
        {!graphId && (
          <p style={{ color: 'var(--text-faint)', fontSize: 'var(--fs-sm)', marginTop: '4px' }}>
            Load a graph first to run queries.
          </p>
        )}
        {queryResult && (
          <div className="query-results" style={{ marginTop: '10px' }}>
            <div className="query-results-header">
              <span style={{ fontSize: 'var(--fs-sm)', color: 'var(--text-dim)' }}>
                {queryResult.node_count} nodes, {queryResult.edge_count} edges — {queryResult.explanation}
              </span>
              <button
                className="btn btn-sm"
                onClick={() => {
                  const json = JSON.stringify(queryResult, null, 2)
                  const blob = new Blob([json], { type: 'application/json' })
                  const url = URL.createObjectURL(blob)
                  const a = document.createElement('a')
                  a.href = url
                  a.download = `query-results-${queryResult.node_count}n.json`
                  document.body.appendChild(a)
                  a.click()
                  document.body.removeChild(a)
                  URL.revokeObjectURL(url)
                }}
                aria-label="Export query results as JSON"
                title="Download query results"
              >
                Export
              </button>
            </div>
            {queryResult.nodes.slice(0, 15).map((n: any, i: number) => (
              <div
                key={i}
                className="query-result-item"
                role="button"
                tabIndex={0}
                onClick={() => useStore.getState().selectNode(n)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    useStore.getState().selectNode(n)
                  }
                }}
                aria-label={`Select node ${n.label} (${n.kind}, ${(n.confidence * 100).toFixed(0)}% confidence)`}
              >
                <span className="query-result-label">{n.label}</span>
                <span className="query-result-kind">{n.kind}</span>
                <span className="query-result-conf">{(n.confidence * 100).toFixed(0)}%</span>
              </div>
            ))}
            {queryResult.nodes.length > 15 && (
              <div style={{ fontSize: 'var(--fs-xs)', color: 'var(--text-faint)', marginTop: '4px' }}>
                +{queryResult.nodes.length - 15} more…
              </div>
            )}
            {queryResult.nodes.length === 0 && (
              <p style={{ color: 'var(--text-faint)', fontSize: 'var(--fs-sm)' }}>
                No nodes match this query.
              </p>
            )}
          </div>
        )}
      </CollapsibleSection>

      {/* Timeline */}
      <CollapsibleSection title="Timeline" defaultOpen={false} badge={timeline ? `${timeline.versions.length}v` : undefined}>
        <button onClick={handleLoadTimeline} disabled={loading === 'timeline'} aria-label="Load timeline">
          {loading === 'timeline' ? 'Loading…' : 'Load Timeline'}
        </button>

        {timeline && (
          <div className="timeline">
            <h4>{timeline.versions.length} version{timeline.versions.length !== 1 ? 's' : ''}</h4>
            {timeline.timeline.length === 0 ? (
              <p style={{ color: 'var(--text-faint)', fontSize: 'var(--fs-sm)' }}>
                No changes recorded yet.
              </p>
            ) : (
              <table>
                <thead>
                  <tr><th>Time</th><th>Event</th><th>Description</th></tr>
                </thead>
                <tbody>
                  {timeline.timeline.slice(-20).reverse().map((entry, i) => (
                    <tr key={i}>
                      <td style={{ whiteSpace: 'nowrap' }}>{entry.timestamp?.slice(0, 19) || ''}</td>
                      <td>{entry.event_type}</td>
                      <td style={{ maxWidth: '180px', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                        {entry.description}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}
      </CollapsibleSection>

      {/* Diff */}
      <CollapsibleSection title="Diff" defaultOpen={false}>
        {!timeline && (
          <button onClick={handleDiffClick} disabled={loading === 'timeline'} aria-label="Load diff tool">
            {loading === 'timeline' ? 'Loading versions…' : 'Load Diff Tool'}
          </button>
        )}

        {timeline && (
          <div className="diff-tool">
            <h4>Diff Graph Versions</h4>
            {timeline.versions.length < 2 ? (
              <p style={{ color: 'var(--text-faint)', fontSize: 'var(--fs-sm)' }}>
                Need at least 2 graph versions to diff. Run Think to create new versions.
              </p>
            ) : (
              <>
                <div className="diff-selectors">
                  <select
                    className="select"
                    value={diffFrom}
                    onChange={(e) => setDiffFrom(e.target.value)}
                    aria-label="From graph version"
                  >
                    <option value="">From…</option>
                    {timeline.versions.map((v) => (
                      <option key={v.graph_id} value={v.graph_id}>
                        {v.timestamp.slice(0, 19)} ({v.node_count}n)
                      </option>
                    ))}
                  </select>
                  <span style={{ color: 'var(--text-faint)' }}>→</span>
                  <select
                    className="select"
                    value={diffTo}
                    onChange={(e) => setDiffTo(e.target.value)}
                    aria-label="To graph version"
                  >
                    <option value="">To…</option>
                    {timeline.versions.map((v) => (
                      <option key={v.graph_id} value={v.graph_id}>
                        {v.timestamp.slice(0, 19)} ({v.node_count}n)
                      </option>
                    ))}
                  </select>
                </div>
                <button
                  onClick={handleDiff}
                  disabled={loading === 'diff' || !diffFrom || !diffTo || diffFrom === diffTo}
                  style={{ marginTop: '8px' }}
                  aria-label="Compute diff between selected versions"
                >
                  {loading === 'diff' ? 'Diffing…' : 'Compute Diff'}
                </button>
                {diffFrom && diffTo && diffFrom === diffTo && (
                  <p style={{ color: 'var(--warning)', fontSize: 'var(--fs-sm)', marginTop: '4px' }}>
                    Select two different versions.
                  </p>
                )}
              </>
            )}

            {diffResult && (
              <div className="diff-results" style={{ marginTop: '10px' }}>
                <h5 style={{ fontSize: 'var(--fs-xs)', textTransform: 'uppercase', color: 'var(--text-faint)', margin: '0 0 6px' }}>
                  Summary
                </h5>
                <table style={{ width: '100%', fontSize: 'var(--fs-sm)' }}>
                  <tbody>
                    {Object.entries(diffResult.summary).map(([key, val]) => (
                      <tr key={key}>
                        <td style={{ color: 'var(--text-dim)', padding: '2px 8px' }}>
                          {key.replace(/_/g, ' ')}
                        </td>
                        <td style={{ textAlign: 'right', fontWeight: 600, color: val > 0 ? 'var(--primary)' : 'var(--text-faint)' }}>
                          {val}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>

                {diffResult.nodes_added.length > 0 && (
                  <div style={{ marginTop: '8px' }}>
                    <h5 style={{ color: 'var(--success)', fontSize: 'var(--fs-xs)', margin: '0 0 4px' }}>
                      + Nodes Added ({diffResult.nodes_added.length})
                    </h5>
                    {diffResult.nodes_added.slice(0, 10).map((n: any, i: number) => (
                      <div key={i} style={{ fontSize: 'var(--fs-sm)', color: 'var(--text-dim)', padding: '2px 0' }}>
                        + {n.label} ({n.kind})
                      </div>
                    ))}
                    {diffResult.nodes_added.length > 10 && (
                      <div style={{ fontSize: 'var(--fs-xs)', color: 'var(--text-faint)' }}>
                        +{diffResult.nodes_added.length - 10} more…
                      </div>
                    )}
                  </div>
                )}

                {diffResult.nodes_removed.length > 0 && (
                  <div style={{ marginTop: '8px' }}>
                    <h5 style={{ color: 'var(--error)', fontSize: 'var(--fs-xs)', margin: '0 0 4px' }}>
                      − Nodes Removed ({diffResult.nodes_removed.length})
                    </h5>
                    {diffResult.nodes_removed.slice(0, 10).map((n: any, i: number) => (
                      <div key={i} style={{ fontSize: 'var(--fs-sm)', color: 'var(--text-dim)', padding: '2px 0' }}>
                        − {n.label} ({n.kind})
                      </div>
                    ))}
                  </div>
                )}

                {diffResult.epistemic_changes.length > 0 && (
                  <div style={{ marginTop: '8px' }}>
                    <h5 style={{ color: 'var(--warning)', fontSize: 'var(--fs-xs)', margin: '0 0 4px' }}>
                      ~ Epistemic Changes ({diffResult.epistemic_changes.length})
                    </h5>
                    {diffResult.epistemic_changes.slice(0, 10).map((c: any, i: number) => (
                      <div key={i} style={{ fontSize: 'var(--fs-sm)', color: 'var(--text-dim)', padding: '2px 0' }}>
                        ~ {c[0]?.label || c[0]}: {c[1]?.value || c[1]} → {c[2]?.value || c[2]}
                      </div>
                    ))}
                  </div>
                )}

                {diffResult.nodes_added.length === 0 &&
                 diffResult.nodes_removed.length === 0 &&
                 diffResult.epistemic_changes.length === 0 && (
                  <p style={{ color: 'var(--text-faint)', fontSize: 'var(--fs-sm)', marginTop: '6px' }}>
                    No structural changes between these versions.
                  </p>
                )}
              </div>
            )}
          </div>
        )}
      </CollapsibleSection>
    </div>
  )
}

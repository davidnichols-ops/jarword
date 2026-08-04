/** LLMExtractorDialog — modal for LLM-based graph extraction.
 *
 * Lets the user pick an LLM provider (Ollama, MLX, OpenAI-compatible),
 * select a model, configure extraction options (confidence threshold,
 * max nodes), and run extraction against the current document. Results
 * are previewed with confidence scores and can be compared side-by-side
 * with the deterministic extractor's output. The user can then apply the
 * extracted graph as a GraphPatch.
 *
 * Closes on Escape, backdrop click, or the X button. The dialog is
 * marked aria-modal with role="dialog".
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { X, Loader2, Sparkles, Check, GitCompare } from 'lucide-react'
import { api, type LLMProviderInfo, type LLMExtractResult } from '../api/client'
import { useStore } from '../store'
import { toast } from '../lib/toast'
import type { Node } from '../types'

export interface LLMExtractorDialogProps {
  /** Whether the dialog is currently open. */
  open: boolean
  /** Called when the dialog should close (Escape, backdrop, X). */
  onClose: () => void
}

/** Provider dropdown options. */
const PROVIDER_OPTIONS = [
  { value: 'ollama', label: 'Ollama (local)' },
  { value: 'mlx', label: 'MLX (Apple Silicon)' },
  { value: 'openai', label: 'OpenAI-compatible' },
] as const

/** Maximum nodes shown in the preview list. */
const PREVIEW_NODE_LIMIT = 50

export function LLMExtractorDialog({ open, onClose }: LLMExtractorDialogProps) {
  const [providers, setProviders] = useState<LLMProviderInfo[]>([])
  const [providerName, setProviderName] = useState<string>('ollama')
  const [model, setModel] = useState<string>('llama3.1:8b')
  const [confidenceThreshold, setConfidenceThreshold] = useState<number>(0)
  const [maxNodes, setMaxNodes] = useState<number>(0)
  const [batchMode, setBatchMode] = useState<boolean>(false)
  const [compareMode, setCompareMode] = useState<boolean>(false)
  const [extracting, setExtracting] = useState<boolean>(false)
  const [progress, setProgress] = useState<number>(0)
  const [result, setResult] = useState<LLMExtractResult | null>(null)
  const [detResult, setDetResult] = useState<LLMExtractResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [applying, setApplying] = useState<boolean>(false)
  const [applied, setApplied] = useState<boolean>(false)

  const dialogRef = useRef<HTMLDivElement>(null)
  const closeBtnRef = useRef<HTMLButtonElement>(null)

  const currentProject = useStore((s) => s.currentProject)
  const currentDocument = useStore((s) => s.currentDocument)
  const currentGraph = useStore((s) => s.currentGraph)
  const documents = useStore((s) => s.documents)
  const refreshGraph = useStore((s) => s.refreshGraph)

  // Close on Escape.
  useEffect(() => {
    if (!open) return
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        e.stopPropagation()
        onClose()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open, onClose])

  // Lock body scroll while open.
  useEffect(() => {
    if (!open) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = prev
    }
  }, [open])

  // Load providers when the dialog opens.
  useEffect(() => {
    if (!open || !currentProject) return
    let cancelled = false
    setError(null)
    api
      .getLLMProviders(currentProject.id)
      .then((data) => {
        if (cancelled) return
        setProviders(data.providers)
        // Auto-select the first available provider.
        const firstAvailable = data.providers.find((p) => p.available)
        if (firstAvailable) {
          setProviderName(firstAvailable.name)
          if (firstAvailable.models.length > 0) {
            setModel(firstAvailable.models[0])
          }
        }
      })
      .catch((e) => {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : 'Failed to load providers')
        }
      })
    return () => {
      cancelled = true
    }
  }, [open, currentProject])

  // Reset state when the dialog opens.
  useEffect(() => {
    if (open) {
      setResult(null)
      setDetResult(null)
      setError(null)
      setExtracting(false)
      setProgress(0)
      setApplied(false)
      setApplying(false)
      setCompareMode(false)
      requestAnimationFrame(() => closeBtnRef.current?.focus())
    }
  }, [open])

  /** The currently selected provider info (from the providers list). */
  const selectedProvider = providers.find((p) => p.name === providerName)

  /** Models for the currently selected provider. */
  const availableModels = selectedProvider?.models ?? []

  /** Run LLM extraction on the current document (or all documents in batch mode). */
  const handleExtract = useCallback(async () => {
    if (!currentProject) return
    const docIds = batchMode
      ? documents.map((d) => d.id).filter((id): id is string => !!id)
      : currentDocument?.id
        ? [currentDocument.id]
        : currentGraph?.document_ids?.length
          ? [currentGraph.document_ids[0]]
          : []

    if (docIds.length === 0) {
      setError('No document selected. Open a document or enable batch mode.')
      return
    }

    setExtracting(true)
    setError(null)
    setResult(null)
    setDetResult(null)
    setApplied(false)
    setProgress(0)

    try {
      // Simulate progress for UX feedback while extraction runs.
      const progressTimer = setInterval(() => {
        setProgress((p) => Math.min(p + 5, 90))
      }, 200)

      const allNodes: Node[] = []
      const allEdges: any[] = []
      const allConfidence: Record<string, number> = {}
      let totalDuration = 0
      let usedFallback = false
      let graphId = ''

      for (let i = 0; i < docIds.length; i++) {
        const docId = docIds[i]
        const res = await api.extractWithLLM(currentProject.id, docId, {
          provider: providerName as 'ollama' | 'mlx' | 'openai',
          model,
          options: {
            confidence_threshold: confidenceThreshold,
            max_nodes: maxNodes,
          },
        })
        allNodes.push(...res.nodes)
        allEdges.push(...res.edges)
        Object.assign(allConfidence, res.confidence_scores)
        totalDuration += res.duration_ms
        usedFallback = res.used_fallback
        graphId = res.graph_id ?? ''
        setProgress(Math.round(((i + 1) / docIds.length) * 100))
      }

      clearInterval(progressTimer)
      setProgress(100)

      const combined: LLMExtractResult = {
        nodes: allNodes,
        edges: allEdges,
        confidence_scores: allConfidence,
        duration_ms: totalDuration,
        provider: providerName,
        model,
        used_fallback: usedFallback,
        graph_id: graphId,
        node_count: allNodes.length,
        edge_count: allEdges.length,
      }
      setResult(combined)

      if (usedFallback) {
        toast.warning('LLM provider unavailable — used deterministic fallback')
      } else {
        toast.success(`Extracted ${allNodes.length} nodes, ${allEdges.length} edges`)
      }

      // If compare mode is on, also fetch deterministic results.
      if (compareMode && docIds.length > 0) {
        const detRes = await api.extractWithLLM(currentProject.id, docIds[0], {
          provider: 'ollama' as 'ollama',
          model: 'deterministic-fallback',
          options: { fallback: true },
        })
        setDetResult(detRes)
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Extraction failed')
      toast.error('LLM extraction failed')
    } finally {
      setExtracting(false)
    }
  }, [currentProject, currentDocument, currentGraph, documents, batchMode, providerName, model, confidenceThreshold, maxNodes, compareMode])

  /** Apply the extracted graph as a GraphPatch. */
  const handleApply = useCallback(async () => {
    if (!currentProject || !result || !currentGraph) return
    setApplying(true)
    setError(null)
    try {
      const patch = {
        base_id: currentGraph.id,
        author: 'llm-extractor-ui',
        intent: `LLM extraction with ${result.provider}:${result.model}`,
        reason: `User applied LLM-extracted graph (${result.node_count} nodes, ${result.edge_count} edges)`,
        verification: 'user-approved',
        add_nodes: result.nodes,
        add_edges: result.edges,
      }
      await api.submitPatch(currentProject.id, patch)
      setApplied(true)
      toast.success('Applied LLM extraction to graph')
      await refreshGraph()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to apply patch')
      toast.error('Failed to apply extraction')
    } finally {
      setApplying(false)
    }
  }, [currentProject, result, currentGraph, refreshGraph])

  if (!open) return null

  const previewNodes = result?.nodes.slice(0, PREVIEW_NODE_LIMIT) ?? []
  const hasMoreNodes = (result?.nodes.length ?? 0) > PREVIEW_NODE_LIMIT

  return (
    <div
      className="llm-extractor-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Extract with LLM"
      onClick={onClose}
    >
      <div
        className="llm-extractor-dialog"
        ref={dialogRef}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="llm-extractor-header">
          <h2 className="llm-extractor-title">
            <Sparkles size={18} aria-hidden="true" />
            Extract with LLM
          </h2>
          <button
            ref={closeBtnRef}
            type="button"
            className="llm-extractor-close"
            onClick={onClose}
            aria-label="Close LLM extractor dialog"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <div className="llm-extractor-body">
          {!currentProject && (
            <p className="llm-extractor-empty" data-testid="llm-no-project">
              No project is currently open. Open a project to use LLM extraction.
            </p>
          )}

          {currentProject && (
            <>
              {/* Provider selection */}
              <div className="llm-extractor-field">
                <label className="llm-extractor-label" htmlFor="llm-provider">
                  Provider
                </label>
                <select
                  id="llm-provider"
                  className="llm-extractor-select"
                  value={providerName}
                  onChange={(e) => {
                    setProviderName(e.target.value)
                    const p = providers.find((p) => p.name === e.target.value)
                    if (p && p.models.length > 0) setModel(p.models[0])
                  }}
                  aria-label="LLM provider"
                  disabled={extracting}
                >
                  {PROVIDER_OPTIONS.map((opt) => {
                    const info = providers.find((p) => p.name === opt.value)
                    const isAvailable = info?.available ?? false
                    return (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}{!isAvailable ? ' (unavailable)' : ''}
                      </option>
                    )
                  })}
                </select>
                {selectedProvider && !selectedProvider.available && (
                  <span className="llm-extractor-hint" data-testid="llm-provider-unavailable">
                    Provider not running. Extraction will fall back to deterministic mode.
                  </span>
                )}
              </div>

              {/* Model selection */}
              <div className="llm-extractor-field">
                <label className="llm-extractor-label" htmlFor="llm-model">
                  Model
                </label>
                <select
                  id="llm-model"
                  className="llm-extractor-select"
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                  aria-label="LLM model"
                  disabled={extracting}
                >
                  {availableModels.length > 0 ? (
                    availableModels.map((m) => (
                      <option key={m} value={m}>{m}</option>
                    ))
                  ) : (
                    <option value={model}>{model} (manual)</option>
                  )}
                </select>
              </div>

              {/* Extraction options */}
              <div className="llm-extractor-options">
                <div className="llm-extractor-field">
                  <label className="llm-extractor-label" htmlFor="llm-confidence">
                    Confidence threshold
                  </label>
                  <select
                    id="llm-confidence"
                    className="llm-extractor-select"
                    value={confidenceThreshold}
                    onChange={(e) => setConfidenceThreshold(Number(e.target.value))}
                    aria-label="Confidence threshold"
                    disabled={extracting}
                  >
                    <option value={0}>No filter</option>
                    <option value={0.3}>≥30%</option>
                    <option value={0.5}>≥50%</option>
                    <option value={0.7}>≥70%</option>
                    <option value={0.9}>≥90%</option>
                  </select>
                </div>

                <div className="llm-extractor-field">
                  <label className="llm-extractor-label" htmlFor="llm-max-nodes">
                    Max nodes
                  </label>
                  <select
                    id="llm-max-nodes"
                    className="llm-extractor-select"
                    value={maxNodes}
                    onChange={(e) => setMaxNodes(Number(e.target.value))}
                    aria-label="Maximum nodes"
                    disabled={extracting}
                  >
                    <option value={0}>No limit</option>
                    <option value={10}>10</option>
                    <option value={25}>25</option>
                    <option value={50}>50</option>
                    <option value={100}>100</option>
                  </select>
                </div>
              </div>

              {/* Toggles */}
              <div className="llm-extractor-toggles">
                <label className="llm-extractor-toggle">
                  <input
                    type="checkbox"
                    checked={batchMode}
                    onChange={(e) => setBatchMode(e.target.checked)}
                    disabled={extracting}
                    aria-label="Batch extraction across all documents"
                  />
                  <span>Batch: all documents ({documents.length})</span>
                </label>
                <label className="llm-extractor-toggle">
                  <input
                    type="checkbox"
                    checked={compareMode}
                    onChange={(e) => setCompareMode(e.target.checked)}
                    disabled={extracting}
                    aria-label="Compare with deterministic extractor"
                  />
                  <span>
                    <GitCompare size={12} aria-hidden="true" /> Compare with deterministic
                  </span>
                </label>
              </div>

              {/* Error display */}
              {error && (
                <div className="llm-extractor-error" role="alert" data-testid="llm-error">
                  {error}
                </div>
              )}

              {/* Extract button + progress */}
              <div className="llm-extractor-actions">
                <button
                  type="button"
                  className="btn btn-primary btn-sm llm-extractor-run"
                  onClick={handleExtract}
                  disabled={extracting}
                  aria-label="Start LLM extraction"
                >
                  {extracting ? (
                    <>
                      <Loader2 size={14} className="spin" aria-hidden="true" />
                      <span>Extracting… {progress}%</span>
                    </>
                  ) : (
                    <>
                      <Sparkles size={14} aria-hidden="true" />
                      <span>Start extraction</span>
                    </>
                  )}
                </button>
              </div>

              {/* Progress bar */}
              {extracting && (
                <div
                  className="llm-extractor-progress-bar"
                  role="progressbar"
                  aria-valuenow={progress}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label="Extraction progress"
                  data-testid="llm-progress"
                >
                  <div className="llm-extractor-progress-fill" style={{ width: `${progress}%` }} />
                </div>
              )}

              {/* Results preview */}
              {result && (
                <div className="llm-extractor-results" data-testid="llm-results">
                  <div className="llm-extractor-results-header">
                    <span className="llm-extractor-results-summary" data-testid="llm-results-summary">
                      {result.node_count} nodes · {result.edge_count} edges · {result.duration_ms}ms
                    </span>
                    {result.used_fallback && (
                      <span className="llm-extractor-badge llm-extractor-badge-warning" data-testid="llm-fallback-badge">
                        fallback
                      </span>
                    )}
                    <span className="llm-extractor-badge">
                      {result.provider}:{result.model}
                    </span>
                  </div>

                  {/* Side-by-side comparison */}
                  {compareMode && detResult ? (
                    <div className="llm-extractor-compare" data-testid="llm-compare">
                      <div className="llm-extractor-compare-col">
                        <div className="llm-extractor-compare-title">LLM ({result.node_count} nodes)</div>
                        <NodeList nodes={previewNodes} confidenceScores={result.confidence_scores} />
                      </div>
                      <div className="llm-extractor-compare-col">
                        <div className="llm-extractor-compare-title">Deterministic ({detResult.node_count} nodes)</div>
                        <NodeList
                          nodes={detResult.nodes.slice(0, PREVIEW_NODE_LIMIT)}
                          confidenceScores={detResult.confidence_scores}
                        />
                      </div>
                    </div>
                  ) : (
                    <NodeList nodes={previewNodes} confidenceScores={result.confidence_scores} />
                  )}

                  {hasMoreNodes && (
                    <p className="llm-extractor-more" data-testid="llm-more-nodes">
                      Showing {PREVIEW_NODE_LIMIT} of {result.nodes.length} nodes
                    </p>
                  )}

                  {/* Apply button */}
                  <div className="llm-extractor-apply-row">
                    <button
                      type="button"
                      className="btn btn-sm llm-extractor-apply"
                      onClick={handleApply}
                      disabled={applying || applied}
                      aria-label="Apply extracted graph"
                      data-testid="llm-apply-btn"
                    >
                      {applying ? (
                        <>
                          <Loader2 size={14} className="spin" aria-hidden="true" />
                          <span>Applying…</span>
                        </>
                      ) : applied ? (
                        <>
                          <Check size={14} aria-hidden="true" />
                          <span>Applied</span>
                        </>
                      ) : (
                        <span>Apply to graph</span>
                      )}
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}

/** Compact node list with confidence indicators. */
function NodeList({
  nodes,
  confidenceScores,
}: {
  nodes: Node[]
  confidenceScores: Record<string, number>
}) {
  if (nodes.length === 0) {
    return <p className="llm-extractor-no-nodes" data-testid="llm-no-nodes">No nodes extracted.</p>
  }
  return (
    <ul className="llm-extractor-node-list" data-testid="llm-node-list">
      {nodes.map((node) => {
        const conf = confidenceScores[node.id] ?? node.confidence
        const confClass = conf >= 0.7 ? 'high' : conf >= 0.4 ? 'mid' : 'low'
        return (
          <li key={node.id} className="llm-extractor-node-item">
            <span className={`llm-extractor-node-conf llm-conf-${confClass}`}>
              {(conf * 100).toFixed(0)}%
            </span>
            <span className="llm-extractor-node-label">{node.label}</span>
            <span className="llm-extractor-node-kind">{node.kind}</span>
          </li>
        )
      })}
    </ul>
  )
}

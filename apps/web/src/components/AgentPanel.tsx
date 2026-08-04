/**
 * AgentPanel — UI for the four cognitive agents.
 *
 * Displays agent cards (Critic, Research, Architecture, Teacher) with icons
 * and descriptions. Each card has a Run button with configuration (focus
 * area, depth). Running status shows a spinner. Results display proposed
 * patches as preview diffs with Approve/Reject buttons. Agent reasoning is
 * shown alongside results. A collapsible history log lists past runs.
 */

import { useCallback, useEffect, useState } from 'react'
import {
  AlertTriangle,
  BookOpen,
  Compass,
  GraduationCap,
  type LucideIcon,
} from 'lucide-react'
import {
  api,
  type AgentHistoryEntry,
  type AgentHistoryResult,
  type AgentProposedPatch,
  type AgentRunResult,
} from '../api/client'

/** Metadata for each of the four built-in agents. */
interface AgentMeta {
  type: string
  label: string
  icon: LucideIcon
  description: string
}

const AGENTS: AgentMeta[] = [
  {
    type: 'critic',
    label: 'Critic',
    icon: AlertTriangle,
    description:
      'Reviews the graph for contradictions, unsupported claims, low-confidence nodes, and missing provenance.',
  },
  {
    type: 'research',
    label: 'Research',
    icon: Compass,
    description:
      'Identifies claims that need citations and proposes placeholder evidence nodes plus search queries.',
  },
  {
    type: 'architecture',
    label: 'Architecture',
    icon: BookOpen,
    description:
      'Analyzes dependency structure: bottlenecks, orphans, and cycles.',
  },
  {
    type: 'teacher',
    label: 'Teacher',
    icon: GraduationCap,
    description:
      'Generates explanations, summaries, and learning materials from the graph.',
  },
]

/** Per-patch approval state. */
type PatchVerdict = 'pending' | 'approved' | 'rejected'

interface AgentPanelProps {
  /** The active project id, or null when no project is open. */
  projectId: string | null
  /** Called after a patch is approved (e.g. to refresh the graph). */
  onPatchApproved?: () => void
}

export function AgentPanel({ projectId, onPatchApproved }: AgentPanelProps) {
  const [runningAgent, setRunningAgent] = useState<string | null>(null)
  const [results, setResults] = useState<Record<string, AgentRunResult | null>>({})
  const [verdicts, setVerdicts] = useState<
    Record<string, Record<number, PatchVerdict>>
  >({})
  const [error, setError] = useState<string | null>(null)
  const [focusArea, setFocusArea] = useState('')
  const [depth, setDepth] = useState(1)
  const [history, setHistory] = useState<AgentHistoryEntry[]>([])
  const [historyOpen, setHistoryOpen] = useState(false)
  const [expandedConfig, setExpandedConfig] = useState<string | null>(null)

  /** Load agent history when the project changes. */
  const loadHistory = useCallback(async () => {
    if (!projectId) {
      setHistory([])
      return
    }
    try {
      const res: AgentHistoryResult = await api.getAgentHistory(projectId)
      setHistory(res.history)
    } catch {
      // History is best-effort; ignore load failures.
    }
  }, [projectId])

  useEffect(() => {
    loadHistory()
  }, [loadHistory])

  /** Run a single agent and store its result. */
  const runAgent = useCallback(
    async (agentType: string) => {
      if (!projectId) return
      setRunningAgent(agentType)
      setError(null)
      try {
        const res = await api.runAgent(projectId, agentType, {
          focus_area: focusArea || undefined,
          depth,
        })
        setResults((prev) => ({ ...prev, [agentType]: res }))
        setVerdicts((prev) => ({ ...prev, [agentType]: {} }))
        await loadHistory()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Agent run failed')
      } finally {
        setRunningAgent(null)
      }
    },
    [projectId, focusArea, depth, loadHistory],
  )

  /** Set the verdict (approve/reject) for a specific proposed patch. */
  const setPatchVerdict = useCallback(
    (agentType: string, patchIndex: number, verdict: PatchVerdict) => {
      setVerdicts((prev) => ({
        ...prev,
        [agentType]: { ...(prev[agentType] ?? {}), [patchIndex]: verdict },
      }))
      if (verdict === 'approved') {
        onPatchApproved?.()
      }
    },
    [onPatchApproved],
  )

  if (!projectId) {
    return (
      <div className="agent-panel" role="region" aria-label="Cognitive agents">
        <div className="agent-panel-empty">
          <span className="agent-panel-empty-icon" aria-hidden="true">
            ◇
          </span>
          <p>Open a project to run cognitive agents</p>
        </div>
      </div>
    )
  }

  return (
    <div className="agent-panel" role="region" aria-label="Cognitive agents">
      <div className="agent-panel-header">
        <h3 className="agent-panel-title">Cognitive Agents</h3>
        <p className="agent-panel-subtitle">
          Run agents to analyze your graph and propose patches for review.
        </p>
      </div>

      {error && (
        <div className="agent-panel-error" role="alert">
          <span className="agent-panel-error-text">{error}</span>
          <button
            className="agent-panel-error-dismiss"
            onClick={() => setError(null)}
            aria-label="Dismiss error"
          >
            ×
          </button>
        </div>
      )}

      {/* Shared configuration */}
      <div className="agent-panel-config">
        <label className="agent-panel-config-label">
          Focus area
          <input
            type="text"
            className="agent-panel-input"
            value={focusArea}
            onChange={(e) => setFocusArea(e.target.value)}
            placeholder="e.g. claims, evidence, structure"
            aria-label="Focus area"
          />
        </label>
        <label className="agent-panel-config-label">
          Depth
          <select
            className="agent-panel-select"
            value={depth}
            onChange={(e) => setDepth(Number(e.target.value))}
            aria-label="Analysis depth"
          >
            <option value={1}>1 — Quick</option>
            <option value={2}>2 — Standard</option>
            <option value={3}>3 — Deep</option>
          </select>
        </label>
      </div>

      {/* Agent cards */}
      <div className="agent-cards">
        {AGENTS.map((meta) => {
          const Icon = meta.icon
          const isRunning = runningAgent === meta.type
          const result = results[meta.type] ?? null
          const configOpen = expandedConfig === meta.type
          return (
            <div
              key={meta.type}
              className={`agent-card${isRunning ? ' agent-card-running' : ''}`}
              data-testid={`agent-card-${meta.type}`}
            >
              <div className="agent-card-header">
                <Icon className="agent-card-icon" size={18} aria-hidden="true" />
                <div className="agent-card-meta">
                  <span className="agent-card-name">{meta.label}</span>
                  <span className="agent-card-type">{meta.type}</span>
                </div>
                <button
                  type="button"
                  className="btn btn-sm agent-card-run-btn"
                  onClick={() => runAgent(meta.type)}
                  disabled={isRunning}
                  aria-label={`Run ${meta.label} agent`}
                >
                  {isRunning ? 'Running…' : 'Run'}
                </button>
              </div>
              <p className="agent-card-description">{meta.description}</p>

              <button
                type="button"
                className="agent-card-config-toggle"
                aria-expanded={configOpen}
                onClick={() =>
                  setExpandedConfig(configOpen ? null : meta.type)
                }
              >
                {configOpen ? '▾ Hide config' : '▸ Configure'}
              </button>
              {configOpen && (
                <div className="agent-card-config">
                  <p className="agent-card-config-hint">
                    Uses the shared focus area and depth settings above.
                  </p>
                </div>
              )}

              {/* Running spinner */}
              {isRunning && (
                <div className="agent-card-spinner" role="status" aria-label={`${meta.label} is running`}>
                  <span className="spinner" aria-hidden="true" />
                  <span>Analyzing graph…</span>
                </div>
              )}

              {/* Results */}
              {result && !isRunning && (
                <AgentResult
                  agentType={meta.type}
                  result={result}
                  verdicts={verdicts[meta.type] ?? {}}
                  onVerdict={setPatchVerdict}
                />
              )}
            </div>
          )
        })}
      </div>

      {/* History log (collapsible) */}
      <div className="agent-history">
        <button
          type="button"
          className="agent-history-toggle"
          aria-expanded={historyOpen}
          onClick={() => setHistoryOpen(!historyOpen)}
        >
          <span aria-hidden="true">{historyOpen ? '▾' : '▸'}</span>
          <span>Agent History</span>
          {history.length > 0 && (
            <span className="agent-history-count">{history.length}</span>
          )}
        </button>
        {historyOpen && (
          <div className="agent-history-content" role="region" aria-label="Agent history log">
            {history.length === 0 ? (
              <p className="agent-history-empty">No agent runs yet.</p>
            ) : (
              <ul className="agent-history-list">
                {history
                  .slice()
                  .reverse()
                  .map((entry, i) => (
                    <li key={i} className="agent-history-item">
                      <span className="agent-history-agent">{entry.agent_type}</span>
                      <span className="agent-history-time">{entry.run_at}</span>
                      <span className="agent-history-duration">
                        {entry.duration_ms}ms
                      </span>
                      <span className="agent-history-patches">
                        {entry.proposed_patches.length} patch(es)
                      </span>
                    </li>
                  ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

/** Renders the result of a single agent run: reasoning + proposed patches. */
function AgentResult({
  agentType,
  result,
  verdicts,
  onVerdict,
}: {
  agentType: string
  result: AgentRunResult
  verdicts: Record<number, PatchVerdict>
  onVerdict: (agentType: string, patchIndex: number, verdict: PatchVerdict) => void
}) {
  return (
    <div className="agent-result" data-testid={`agent-result-${agentType}`}>
      <div className="agent-result-meta">
        <span className="agent-result-status">{result.status}</span>
        <span className="agent-result-duration">{result.duration_ms}ms</span>
      </div>
      <div className="agent-result-reasoning" data-testid={`agent-reasoning-${agentType}`}>
        <span className="agent-result-reasoning-label">Reasoning</span>
        <p className="agent-result-reasoning-text">{result.reasoning}</p>
      </div>
      {result.proposed_patches.length > 0 ? (
        <div className="agent-result-patches">
          <span className="agent-result-patches-label">
            Proposed patches ({result.proposed_patches.length})
          </span>
          {result.proposed_patches.map((patch, idx) => (
            <PatchPreview
              key={idx}
              patch={patch}
              index={idx}
              verdict={verdicts[idx] ?? 'pending'}
              onApprove={() => onVerdict(agentType, idx, 'approved')}
              onReject={() => onVerdict(agentType, idx, 'rejected')}
            />
          ))}
        </div>
      ) : (
        <p className="agent-result-no-patches">No patches proposed.</p>
      )}
    </div>
  )
}

/** Renders a single proposed patch as a preview diff with approve/reject. */
function PatchPreview({
  patch,
  index,
  verdict,
  onApprove,
  onReject,
}: {
  patch: AgentProposedPatch
  index: number
  verdict: PatchVerdict
  onApprove: () => void
  onReject: () => void
}) {
  return (
    <div
      className={`patch-preview patch-preview-${verdict}`}
      data-testid={`patch-preview-${index}`}
    >
      <div className="patch-preview-header">
        <span className="patch-preview-intent">{patch.intent}</span>
        <span className="patch-preview-verdict">{verdict}</span>
      </div>
      <div className="patch-preview-diff" role="region" aria-label={`Patch ${index + 1} diff`}>
        {patch.add_nodes.map((node) => (
          <div key={node.id} className="patch-diff-line patch-diff-add">
            <span className="patch-diff-sign" aria-hidden="true">+</span>
            <span className="patch-diff-kind">{node.kind}</span>
            <span className="patch-diff-label">{node.label}</span>
          </div>
        ))}
        {patch.add_edges.map((edge) => (
          <div key={edge.id} className="patch-diff-line patch-diff-add">
            <span className="patch-diff-sign" aria-hidden="true">+</span>
            <span className="patch-diff-kind">{edge.kind}</span>
            <span className="patch-diff-label">
              {edge.src} → {edge.dst}
            </span>
          </div>
        ))}
      </div>
      <div className="patch-preview-reason">
        <span className="patch-preview-reason-label">Reason:</span>
        <span className="patch-preview-reason-text">{patch.reason}</span>
      </div>
      <div className="patch-preview-actions">
        <button
          type="button"
          className="btn btn-sm patch-approve-btn"
          onClick={onApprove}
          disabled={verdict !== 'pending'}
          aria-label={`Approve patch ${index + 1}`}
        >
          Approve
        </button>
        <button
          type="button"
          className="btn btn-sm patch-reject-btn"
          onClick={onReject}
          disabled={verdict !== 'pending'}
          aria-label={`Reject patch ${index + 1}`}
        >
          Reject
        </button>
      </div>
    </div>
  )
}

export default AgentPanel

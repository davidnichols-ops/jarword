/** Node detail panel — rich detail view for a selected graph node.
 *
 * Renders in the right sidebar when a node is selected. Shows label, kind
 * badge, confidence bar, epistemic state, content/excerpt, provenance,
 * connection counts, and a clickable neighbor list. Actions: Open Document,
 * Focus Here, Copy Link, Delete (with confirmation). Sections are collapsible
 * for progressive disclosure.
 */

import { useEffect, useMemo, useState, useCallback } from 'react'
import { useStore } from '../store'
import { api } from '../api/client'
import { toast } from '../lib/toast'
import { NODE_COLORS } from './GraphPane'
import type { Node, Edge, NodeKind } from '../types'

const EDGE_LABELS: Record<string, string> = {
  depends_on: 'depends on',
  implements: 'implements',
  causes: 'causes',
  requires: 'requires',
  contradicts: 'contradicts',
  supports: 'supports',
  relates_to: 'relates to',
  part_of: 'part of',
  derives_from: 'derives from',
  produces: 'produces',
  enables: 'enables',
  hinders: 'hinders',
  alternative_to: 'alternative to',
  precedes: 'precedes',
  evaluates: 'evaluates',
  answers: 'answers',
  assumes: 'assumes',
}

const EPISTEMIC_STATES = [
  'observed',
  'inferred',
  'hypothesized',
  'superseded',
  'retracted',
] as const

interface NodeDetailPanelProps {
  nodeId: string | null
  onClose: () => void
}

interface Neighbor {
  node: Node
  edge: Edge
  direction: 'incoming' | 'outgoing'
}

/** Collapsible section wrapper. */
function Section({
  title,
  defaultOpen = true,
  children,
}: {
  title: string
  defaultOpen?: boolean
  children: React.ReactNode
}) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <div className="node-detail-section">
      <button
        type="button"
        className="node-detail-section-header"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-label={`Toggle ${title} section`}
      >
        <span className="node-detail-chevron" aria-hidden="true">
          {open ? '▾' : '▸'}
        </span>
        <span className="node-detail-section-title">{title}</span>
      </button>
      {open && <div className="node-detail-section-body">{children}</div>}
    </div>
  )
}

export function NodeDetailPanel({ nodeId, onClose }: NodeDetailPanelProps) {
  const currentGraph = useStore((s) => s.currentGraph)
  const selectNode = useStore((s) => s.selectNode)
  const setFocus = useStore((s) => s.setFocus)
  const setView = useStore((s) => s.setView)
  const loadDocument = useStore((s) => s.loadDocument)
  const refreshGraph = useStore((s) => s.refreshGraph)
  const currentProject = useStore((s) => s.currentProject)
  const documents = useStore((s) => s.documents)

  const [showFullContent, setShowFullContent] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [copied, setCopied] = useState(false)

  const node = useMemo<Node | null>(() => {
    if (!nodeId || !currentGraph) return null
    return currentGraph.nodes.find((n) => n.id === nodeId) ?? null
  }, [nodeId, currentGraph])

  // Reset transient UI state when the node changes.
  useEffect(() => {
    setShowFullContent(false)
    setConfirmDelete(false)
    setCopied(false)
  }, [nodeId])

  // Escape closes the panel.
  useEffect(() => {
    if (!nodeId) return
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        onClose()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [nodeId, onClose])

  const { incoming, outgoing, neighbors } = useMemo(() => {
    if (!currentGraph || !node) {
      return { incoming: [] as Edge[], outgoing: [] as Edge[], neighbors: [] as Neighbor[] }
    }
    const inc = currentGraph.edges.filter((e) => e.dst === node.id)
    const out = currentGraph.edges.filter((e) => e.src === node.id)
    const nbrs: Neighbor[] = []
    for (const e of out) {
      const target = currentGraph.nodes.find((n) => n.id === e.dst)
      if (target) nbrs.push({ node: target, edge: e, direction: 'outgoing' })
    }
    for (const e of inc) {
      const source = currentGraph.nodes.find((n) => n.id === e.src)
      if (source) nbrs.push({ node: source, edge: e, direction: 'incoming' })
    }
    return { incoming: inc, outgoing: out, neighbors: nbrs }
  }, [currentGraph, node])

  const handleCopyLink = useCallback(async () => {
    if (!node) return
    try {
      await navigator.clipboard.writeText(node.id)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
      toast.success('Copied node link to clipboard')
    } catch {
      toast.error('Could not copy to clipboard')
    }
  }, [node])

  const handleOpenDocument = useCallback(() => {
    if (!node || node.provenance.length === 0) return
    const docId = node.provenance[0].document_id
    void loadDocument(docId)
  }, [node, loadDocument])

  const handleFocus = useCallback(() => {
    if (!node) return
    setFocus(node.id)
  }, [node, setFocus])

  const handleDelete = useCallback(async () => {
    if (!node || !currentProject || !currentGraph) return
    setDeleting(true)
    try {
      await api.submitPatch(currentProject.id, {
        op: 'remove_node',
        node_id: node.id,
        author: 'jarword-ui',
        intent: 'delete_node',
        reason: 'Deleted via node detail panel',
        verification: 'user_confirmed',
        provenance: [],
      })
      selectNode(null)
      await refreshGraph()
    } catch {
      // Surface via store error is optional; keep local failure silent for now.
    } finally {
      setDeleting(false)
      setConfirmDelete(false)
    }
  }, [node, currentProject, currentGraph, selectNode, refreshGraph])

  // ── Empty state ──
  if (!nodeId || !node) {
    return (
      <div className="node-detail-panel" role="region" aria-label="Node details">
        <div className="node-detail-empty">
          <span className="node-detail-empty-icon" aria-hidden="true">
            ◍
          </span>
          <p>Click a node to see details</p>
        </div>
      </div>
    )
  }

  const epState =
    ((node as unknown as { epistemic_state?: string }).epistemic_state as
      | (typeof EPISTEMIC_STATES)[number]
      | undefined) || 'observed'
  const confidence = node.confidence
  const confClass =
    confidence > 0.7 ? 'high' : confidence > 0.4 ? 'mid' : 'low'
  const kindColor = NODE_COLORS[node.kind as NodeKind] || NODE_COLORS.other
  const docName =
    documents.find((d) => d.id === node.provenance[0]?.document_id)?.filename ||
    node.provenance[0]?.document_id ||
    'Unknown'
  const content = node.content
  const truncated =
    !showFullContent && content.length > 200
      ? content.slice(0, 200) + '…'
      : content

  return (
    <div className="node-detail-panel" role="region" aria-label="Node details">
      {/* Header: label + close */}
      <div className="node-detail-header">
        <h3 className="node-detail-label" title={node.label}>
          {node.label}
        </h3>
        <button
          type="button"
          className="btn-close"
          onClick={onClose}
          aria-label="Close node details"
        >
          ×
        </button>
      </div>

      <div className="node-detail-body">
        {/* Kind badge */}
        <div className="node-detail-meta-row">
          <span
            className="node-detail-kind"
            style={{ background: kindColor, color: '#fff' }}
          >
            {node.kind}
          </span>
          <span className={`node-detail-epistemic ep-${epState}`}>
            {epState}
          </span>
        </div>

        {/* Confidence bar */}
        <div className="node-detail-confidence">
          <div className="node-detail-confidence-label">
            Confidence
            <span className="node-detail-confidence-value">
              {(confidence * 100).toFixed(0)}%
            </span>
          </div>
          <div className="confidence-bar">
            <div
              className={`confidence-fill ${confClass}`}
              style={{ width: `${Math.max(confidence * 100, 2)}%` }}
            />
          </div>
        </div>

        {/* Content / excerpt */}
        {content && (
          <div className="node-detail-content-wrap">
            <p className="node-detail-content">{truncated}</p>
            {content.length > 200 && (
              <button
                type="button"
                className="node-detail-show-more"
                onClick={() => setShowFullContent((s) => !s)}
              >
                {showFullContent ? 'Show less' : 'Show more'}
              </button>
            )}
          </div>
        )}

        {/* Provenance */}
        <Section title="Provenance">
          <div className="node-detail-provenance">
            <div className="node-detail-provenance-row">
              <span className="node-detail-provenance-label">Source</span>
              <span className="node-detail-provenance-value">{docName}</span>
            </div>
            {node.provenance.map((p, i) => (
              <div key={i} className="node-detail-provenance-item">
                <span className="snippet">“{p.snippet}”</span>
                <span className="span-info">
                  {p.char_start}–{p.char_end}
                </span>
              </div>
            ))}
            {node.provenance.length === 0 && (
              <p className="content-text" style={{ color: 'var(--error)' }}>
                No provenance — this node cannot be traced to a source span.
              </p>
            )}
          </div>
        </Section>

        {/* Connections */}
        <Section title="Connections">
          <div className="node-detail-connections">
            <div className="node-detail-connection-count">
              {incoming.length} incoming, {outgoing.length} outgoing
            </div>
            {neighbors.length > 0 ? (
              <ul className="node-detail-neighbor-list">
                {neighbors.map((nbr) => (
                  <li key={nbr.edge.id}>
                    <button
                      type="button"
                      className="node-detail-neighbor"
                      onClick={() => selectNode(nbr.node)}
                      title={nbr.node.label}
                    >
                      <span
                        className="node-detail-neighbor-dot"
                        style={{
                          background:
                            NODE_COLORS[nbr.node.kind as NodeKind] ||
                            NODE_COLORS.other,
                        }}
                        aria-hidden="true"
                      />
                      <span className="node-detail-neighbor-label">
                        {nbr.node.label}
                      </span>
                      <span className="node-detail-neighbor-edge">
                        {nbr.direction === 'outgoing' ? '→' : '←'}{' '}
                        {EDGE_LABELS[nbr.edge.kind] || nbr.edge.kind}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="content-text">No connections.</p>
            )}
          </div>
        </Section>

        {/* Actions */}
        <Section title="Actions" defaultOpen={true}>
          <div className="node-detail-actions">
            <button
              type="button"
              className="node-detail-action"
              onClick={handleOpenDocument}
              disabled={node.provenance.length === 0}
            >
              Open Document
            </button>
            <button
              type="button"
              className="node-detail-action"
              onClick={handleFocus}
            >
              Focus Here
            </button>
            <button
              type="button"
              className="node-detail-action"
              onClick={handleCopyLink}
            >
              {copied ? 'Copied!' : 'Copy Link'}
            </button>
            <button
              type="button"
              className="node-detail-action node-detail-action-danger"
              onClick={() => setConfirmDelete(true)}
              disabled={deleting}
            >
              Delete
            </button>

            {confirmDelete && (
              <div className="node-detail-confirm" role="alertdialog">
                <p>Delete this node? This cannot be undone.</p>
                <div className="node-detail-confirm-buttons">
                  <button
                    type="button"
                    className="node-detail-action node-detail-action-danger"
                    onClick={handleDelete}
                    disabled={deleting}
                  >
                    {deleting ? 'Deleting…' : 'Confirm Delete'}
                  </button>
                  <button
                    type="button"
                    className="node-detail-action"
                    onClick={() => setConfirmDelete(false)}
                    disabled={deleting}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}
          </div>
        </Section>
      </div>
    </div>
  )
}

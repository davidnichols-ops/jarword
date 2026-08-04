/** Node inspector — shows details about the selected node.
 *
 * Core truth: provenance is mandatory. Every node shows its source spans.
 * Epistemic state and confidence are visually distinct.
 * Lives in the cognitive zone, not floating over the graph.
 */

import { useEffect, useRef, useState, useCallback } from 'react'
import { useStore } from '../store'
import { toast } from '../lib/toast'
import type { EdgeKind } from '../types'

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

export function NodeInspector() {
  const { selectedNode, currentGraph, selectNode, focusedNodeId, setFocus } = useStore()
  const closeRef = useRef<HTMLButtonElement>(null)
  const [copied, setCopied] = useState<string | null>(null)

  const copyToClipboard = useCallback((text: string, label: string) => {
    navigator.clipboard.writeText(text).then(() => {
      setCopied(label)
      setTimeout(() => setCopied(null), 1500)
      toast.success(`Copied ${label} to clipboard`)
    })
  }, [])

  // Escape closes inspector. Focus close button on open.
  useEffect(() => {
    if (!selectedNode) return
    closeRef.current?.focus()

    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        selectNode(null)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [selectedNode, selectNode])

  if (!selectedNode) return null

  const outgoing = currentGraph?.edges.filter((e) => e.src === selectedNode.id) || []
  const incoming = currentGraph?.edges.filter((e) => e.dst === selectedNode.id) || []
  const epState = (selectedNode as any).epistemic_state || 'observed'
  const confidence = selectedNode.confidence
  const confClass = confidence >= 0.7 ? 'high' : confidence >= 0.4 ? 'mid' : 'low'

  return (
    <div className="node-inspector" role="region" aria-label="Node inspector">
      <div className="inspector-header">
        <h3 title={selectedNode.label}>{selectedNode.label}</h3>
        <button
          className="btn btn-sm copy-btn"
          onClick={() => copyToClipboard(selectedNode.label, 'label')}
          aria-label="Copy node label"
          title="Copy label"
        >
          {copied === 'label' ? '✓' : '⧉'}
        </button>
        <button
          className="btn btn-sm focus-btn"
          onClick={() => setFocus(focusedNodeId === selectedNode.id ? null : selectedNode.id)}
          aria-label={focusedNodeId === selectedNode.id ? 'Unfocus node' : 'Focus on node neighborhood'}
          title={focusedNodeId === selectedNode.id ? 'Show all nodes' : 'Focus on this node and its neighbors'}
        >
          {focusedNodeId === selectedNode.id ? 'Unfocus' : 'Focus'}
        </button>
        <button
          ref={closeRef}
          className="btn-close"
          onClick={() => selectNode(null)}
          aria-label="Close inspector"
        >
          ×
        </button>
      </div>
      <div className="inspector-body">
        <div className="inspector-section">
          <span className="label">Kind</span>
          <span className="value">{selectedNode.kind}</span>
        </div>

        <div className="inspector-section">
          <span className="label">Epistemic State</span>
          <span className={`badge epistemic ep-${epState}`}>{epState}</span>
        </div>

        <div className="inspector-section">
          <span className="label">Confidence</span>
          <div className="confidence-bar">
            <div
              className={`confidence-fill ${confClass}`}
              style={{ width: `${confidence * 100}%` }}
            />
            <span className="confidence-text">{(confidence * 100).toFixed(0)}%</span>
          </div>
        </div>

        {selectedNode.content && (
          <div className="inspector-section">
            <div className="label-row">
              <span className="label">Content</span>
              <button
                className="btn btn-sm copy-btn"
                onClick={() => copyToClipboard(selectedNode.content, 'content')}
                aria-label="Copy node content"
                title="Copy content"
              >
                {copied === 'content' ? '✓' : '⧉'}
              </button>
            </div>
            <p className="content-text">{selectedNode.content}</p>
          </div>
        )}

        <div className="inspector-section">
          <span className="label">Provenance ({selectedNode.provenance.length})</span>
          {selectedNode.provenance.length === 0 ? (
            <p className="content-text" style={{ color: 'var(--error)' }}>
              No provenance — this node cannot be traced to a source span.
            </p>
          ) : (
            <div className="provenance-list">
              {selectedNode.provenance.map((p, i) => (
                <div key={i} className="provenance-item">
                  <span className="snippet">"{p.snippet}"</span>
                  <span className="span-info">{p.char_start}–{p.char_end}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        {outgoing.length > 0 && (
          <div className="inspector-section">
            <span className="label">Outgoing ({outgoing.length})</span>
            <div className="edge-list">
              {outgoing.map((e) => {
                const target = currentGraph?.nodes.find((n) => n.id === e.dst)
                return (
                  <div key={e.id} className="edge-item">
                    <span className="edge-kind">{EDGE_LABELS[e.kind] || e.kind}</span>
                    <span className="arrow">→</span>
                    <span className="edge-target">{target?.label || e.dst}</span>
                  </div>
                )
              })}
            </div>
          </div>
        )}

        {incoming.length > 0 && (
          <div className="inspector-section">
            <span className="label">Incoming ({incoming.length})</span>
            <div className="edge-list">
              {incoming.map((e) => {
                const source = currentGraph?.nodes.find((n) => n.id === e.src)
                return (
                  <div key={e.id} className="edge-item">
                    <span className="edge-source">{source?.label || e.src}</span>
                    <span className="arrow">→</span>
                    <span className="edge-kind">{EDGE_LABELS[e.kind] || e.kind}</span>
                  </div>
                )
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

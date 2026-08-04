/**
 * ChatPanel — LLM chat surface for talking about the cognitive graph.
 *
 * Connects to the existing `POST /projects/{id}/chat` endpoint via
 * `api.chat()`. The LLM can query the graph, propose patches, detect
 * contradictions, and explain nodes. Messages render with a lightweight
 * markdown renderer (no extra dependency). Graph node references are
 * detected and made clickable — clicking jumps to the graph view and
 * selects/focuses the referenced node.
 *
 * Features:
 * - Message list (user right-aligned, assistant left-aligned)
 * - Text input with send button (Enter to send, Shift+Enter for newline)
 * - Tool-use results displayed inline beneath assistant messages
 * - Typing indicator while awaiting a response
 * - Quick-action buttons: Summarize graph, Find contradictions, Suggest patches
 * - Chat history persisted per project in localStorage
 * - Graph node/edge references clickable (links to graph view)
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Send, Sparkles, AlertCircle, Wrench, FileText } from 'lucide-react'
import { api, type ChatResponse, type ChatToolCall } from '../api/client'
import { useStore } from '../store'
import type { Node } from '../types'

// ─── Types ────────────────────────────────────────────────────────────────

/** A single chat message in the local conversation history. */
export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  /** Tool calls the assistant made for this turn (if any). */
  toolCalls?: ChatToolCall[]
  /** Patch proposals awaiting user approval (if any). */
  patchProposals?: Record<string, unknown>[]
  /** Error message if this turn failed. */
  error?: string | null
  /** ISO timestamp. */
  timestamp: string
}

/** Quick-action button definition. */
interface QuickAction {
  label: string
  message: string
}

/** Quick actions surfaced as buttons above the input. */
export const QUICK_ACTIONS: QuickAction[] = [
  { label: 'Summarize graph', message: 'Summarize the current graph: what are the main concepts and how do they relate?' },
  { label: 'Find contradictions', message: 'Find contradictions in the current graph.' },
  { label: 'Suggest patches', message: 'Suggest patches to improve the graph — add missing edges or nodes.' },
]

/** localStorage key prefix for per-project chat history. */
const STORAGE_PREFIX = 'jarword-chat-'

/** Maximum number of messages retained in persisted history. */
const MAX_HISTORY = 100

// ─── localStorage helpers (exported for testing) ──────────────────────────

/** Build the localStorage key for a given project. */
export function chatStorageKey(projectId: string): string {
  return `${STORAGE_PREFIX}${projectId}`
}

/** Load chat history for a project from localStorage. */
export function loadChatHistory(projectId: string): ChatMessage[] {
  try {
    const raw = localStorage.getItem(chatStorageKey(projectId))
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed.slice(0, MAX_HISTORY) : []
  } catch {
    return []
  }
}

/** Persist chat history for a project to localStorage. */
export function saveChatHistory(projectId: string, messages: ChatMessage[]): void {
  try {
    localStorage.setItem(chatStorageKey(projectId), JSON.stringify(messages.slice(0, MAX_HISTORY)))
  } catch {
    // Ignore storage errors (private mode, quota, etc.)
  }
}

/** Generate a unique message id. */
function makeId(): string {
  return `msg-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

// ─── Graph reference detection ─────────────────────────────────────────────

/**
 * Parse a markdown/content string into a list of segments, where graph node
 * references are split out as clickable links. Two reference syntaxes are
 * supported:
 *   - Explicit: `[[node:NODE_ID]]` or `[[node:NODE_ID|Label]]`
 *   - Implicit: any substring matching a known node label (case-insensitive)
 *     is linked, as long as the label is ≥ 3 characters and not inside a
 *     code span / link.
 */
export interface ContentSegment {
  type: 'text' | 'nodeRef'
  text: string
  /** Node id for nodeRef segments. */
  nodeId?: string
}

/**
 * Split `content` into segments, promoting graph node references to
 * clickable `nodeRef` segments. Uses the current graph's nodes for
 * implicit label matching.
 */
export function splitGraphRefs(content: string, nodes: Node[]): ContentSegment[] {
  // Build a label → id map (longest labels first to avoid partial matches).
  const labelMap = new Map<string, string>()
  for (const n of nodes) {
    const label = n.label.trim()
    if (label.length >= 3) labelMap.set(label.toLowerCase(), n.id)
  }
  const sortedLabels = Array.from(labelMap.keys()).sort((a, b) => b.length - a.length)

  // First pass: extract explicit [[node:ID]] or [[node:ID|Label]] references.
  const explicitRe = /\[\[node:([^\]|]+)(?:\|([^\]]+))?\]\]/g
  const explicitRanges: { start: number; end: number; nodeId: string; label: string }[] = []
  let m: RegExpExecArray | null
  while ((m = explicitRe.exec(content)) !== null) {
    explicitRanges.push({
      start: m.index,
      end: m.index + m[0].length,
      nodeId: m[1].trim(),
      label: m[2]?.trim() ?? m[1].trim(),
    })
  }

  // Collect all ranges to skip (explicit refs + code spans + links).
  type Range = { start: number; end: number }
  const skipRanges: Range[] = [...explicitRanges]

  // Inline code spans: `...`
  const codeRe = /`[^`]+`/g
  while ((m = codeRe.exec(content)) !== null) {
    skipRanges.push({ start: m.index, end: m.index + m[0].length })
  }
  // Markdown links: [text](url)
  const linkRe = /\[[^\]]+\]\([^)]+\)/g
  while ((m = linkRe.exec(content)) !== null) {
    skipRanges.push({ start: m.index, end: m.index + m[0].length })
  }

  /** True if `idx` falls inside any skip range. */
  const inSkip = (idx: number): boolean =>
    skipRanges.some((r) => idx >= r.start && idx < r.end)

  // Second pass: find implicit label matches outside skip ranges.
  const implicitRanges: { start: number; end: number; nodeId: string; label: string }[] = []
  const lower = content.toLowerCase()
  for (const ll of sortedLabels) {
    let from = 0
    while (from <= lower.length) {
      const idx = lower.indexOf(ll, from)
      if (idx < 0) break
      // Check word boundaries (avoid matching inside a larger word).
      const before = idx > 0 ? content[idx - 1] : ' '
      const after = idx + ll.length < content.length ? content[idx + ll.length] : ' '
      const isWordBoundary = (ch: string) => /[\s.,;:!?"'()\[\]{}|/\\-]/.test(ch) || ch === ''
      if (!inSkip(idx) && isWordBoundary(before) && isWordBoundary(after)) {
        // Also make sure this isn't already covered by an implicit range.
        const overlapsImplicit = implicitRanges.some(
          (r) => idx < r.end && idx + ll.length > r.start,
        )
        if (!overlapsImplicit) {
          implicitRanges.push({
            start: idx,
            end: idx + ll.length,
            nodeId: labelMap.get(ll)!,
            label: content.slice(idx, idx + ll.length),
          })
        }
      }
      from = idx + ll.length
    }
  }

  // Merge explicit + implicit, sort by start position.
  const allRefs = [...explicitRanges, ...implicitRanges].sort((a, b) => a.start - b.start)

  // Build segments.
  const segments: ContentSegment[] = []
  let cursor = 0
  for (const ref of allRefs) {
    if (ref.start > cursor) {
      segments.push({ type: 'text', text: content.slice(cursor, ref.start) })
    }
    segments.push({ type: 'nodeRef', text: ref.label, nodeId: ref.nodeId })
    cursor = ref.end
  }
  if (cursor < content.length) {
    segments.push({ type: 'text', text: content.slice(cursor) })
  }
  return segments
}

// ─── Lightweight markdown renderer ────────────────────────────────────────

/**
 * Render a markdown string as React elements. Supports: headings, bold,
 * italic, inline code, fenced code blocks, bullet/ordered lists,
 * blockquotes, and links. Graph node references are promoted to clickable
 * links via `onNodeClick`.
 */
export function renderMarkdown(
  text: string,
  nodes: Node[],
  onNodeClick: (nodeId: string) => void,
): React.ReactNode {
  const lines = text.split('\n')
  const blocks: React.ReactNode[] = []
  let i = 0
  let key = 0

  while (i < lines.length) {
    const line = lines[i]

    // Fenced code block.
    const fenceMatch = line.match(/^```(\w*)/)
    if (fenceMatch) {
      const lang = fenceMatch[1] || ''
      const codeLines: string[] = []
      i++
      while (i < lines.length && !lines[i].startsWith('```')) {
        codeLines.push(lines[i])
        i++
      }
      i++ // skip closing ```
      blocks.push(
        <pre key={key++} className="chat-md-codeblock" data-lang={lang}>
          <code>{codeLines.join('\n')}</code>
        </pre>,
      )
      continue
    }

    // Blank line.
    if (line.trim() === '') {
      i++
      continue
    }

    // Heading.
    const headingMatch = line.match(/^(#{1,6})\s+(.*)/)
    if (headingMatch) {
      const level = headingMatch[1].length
      const content = headingMatch[2]
      const Tag = (`h${Math.min(level + 2, 6)}` as unknown) as keyof JSX.IntrinsicElements
      blocks.push(
        <Tag key={key++} className={`chat-md-h${level}`}>
          {renderInline(content, nodes, onNodeClick)}
        </Tag>,
      )
      i++
      continue
    }

    // Blockquote.
    if (line.startsWith('> ')) {
      const quoteLines: string[] = []
      while (i < lines.length && lines[i].startsWith('> ')) {
        quoteLines.push(lines[i].slice(2))
        i++
      }
      blocks.push(
        <blockquote key={key++} className="chat-md-quote">
          {renderInline(quoteLines.join(' '), nodes, onNodeClick)}
        </blockquote>,
      )
      continue
    }

    // Ordered list.
    if (/^\d+\.\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\d+\.\s+/, ''))
        i++
      }
      blocks.push(
        <ol key={key++} className="chat-md-ol">
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item, nodes, onNodeClick)}</li>
          ))}
        </ol>,
      )
      continue
    }

    // Bullet list.
    if (/^[-*]\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^[-*]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^[-*]\s+/, ''))
        i++
      }
      blocks.push(
        <ul key={key++} className="chat-md-ul">
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item, nodes, onNodeClick)}</li>
          ))}
        </ul>,
      )
      continue
    }

    // Paragraph (consume consecutive non-empty, non-special lines).
    const paraLines: string[] = []
    while (
      i < lines.length &&
      lines[i].trim() !== '' &&
      !lines[i].startsWith('```') &&
      !lines[i].match(/^#{1,6}\s+/) &&
      !lines[i].startsWith('> ') &&
      !/^\d+\.\s+/.test(lines[i]) &&
      !/^[-*]\s+/.test(lines[i])
    ) {
      paraLines.push(lines[i])
      i++
    }
    blocks.push(
      <p key={key++} className="chat-md-p">
        {renderInline(paraLines.join(' '), nodes, onNodeClick)}
      </p>,
    )
  }

  return <>{blocks}</>
}

/** Inline markdown: bold, italic, code, links, + graph node references. */
function renderInline(
  text: string,
  nodes: Node[],
  onNodeClick: (nodeId: string) => void,
): React.ReactNode {
  // Tokenize into segments handling **bold**, *italic*, `code`, [text](url),
  // and graph node references.
  const tokens: React.ReactNode[] = []
  let remaining = text
  let key = 0

  // Combined regex for inline patterns.
  const re = /(\*\*([^*]+)\*\*|\*([^*]+)\*|`([^`]+)`|\[([^\]]+)\]\(([^)]+)\))/g

  let lastIndex = 0
  let match: RegExpExecArray | null
  while ((match = re.exec(remaining)) !== null) {
    // Text before the match — may contain graph refs.
    if (match.index > lastIndex) {
      const before = remaining.slice(lastIndex, match.index)
      tokens.push(...renderGraphRefs(before, nodes, onNodeClick, key))
      key += 1000
    }
    if (match[2] !== undefined) {
      tokens.push(
        <strong key={key++} className="chat-md-bold">
          {renderGraphRefs(match[2], nodes, onNodeClick, key)}
        </strong>,
      )
      key += 100
    } else if (match[3] !== undefined) {
      tokens.push(
        <em key={key++} className="chat-md-italic">
          {renderGraphRefs(match[3], nodes, onNodeClick, key)}
        </em>,
      )
      key += 100
    } else if (match[4] !== undefined) {
      tokens.push(
        <code key={key++} className="chat-md-code">
          {match[4]}
        </code>,
      )
    } else if (match[5] !== undefined && match[6] !== undefined) {
      tokens.push(
        <a
          key={key++}
          href={match[6]}
          target="_blank"
          rel="noopener noreferrer"
          className="chat-md-link"
        >
          {match[5]}
        </a>,
      )
    }
    lastIndex = match.index + match[0].length
  }

  // Trailing text.
  if (lastIndex < remaining.length) {
    tokens.push(...renderGraphRefs(remaining.slice(lastIndex), nodes, onNodeClick, key))
  }

  return <>{tokens}</>
}

/** Render a plain text string, splitting out graph node references. */
function renderGraphRefs(
  text: string,
  nodes: Node[],
  onNodeClick: (nodeId: string) => void,
  baseKey: number,
): React.ReactNode[] {
  const segments = splitGraphRefs(text, nodes)
  return segments.map((seg, idx) => {
    if (seg.type === 'nodeRef' && seg.nodeId) {
      return (
        <button
          key={`ref-${baseKey}-${idx}`}
          type="button"
          className="chat-node-ref"
          onClick={() => onNodeClick(seg.nodeId!)}
          title={`Jump to node ${seg.nodeId}`}
        >
          {seg.text}
        </button>
      )
    }
    return <span key={`txt-${baseKey}-${idx}`}>{seg.text}</span>
  })
}

// ─── Tool-use display ─────────────────────────────────────────────────────

/** Friendly labels for known tool names. */
const TOOL_LABELS: Record<string, string> = {
  query_graph: 'Query Graph',
  get_node: 'Get Node',
  get_graph_stats: 'Graph Stats',
  propose_patch: 'Propose Patch',
  detect_contradictions: 'Detect Contradictions',
  explain_node: 'Explain Node',
  search_web: 'Search Web',
}

/** Render the tool-use results for an assistant message. */
function ToolUseDisplay({ toolCalls }: { toolCalls: ChatToolCall[] }) {
  if (!toolCalls || toolCalls.length === 0) return null
  return (
    <div className="chat-tool-use" role="region" aria-label="Tool use">
      <div className="chat-tool-use-header">
        <Wrench size={12} aria-hidden="true" />
        <span>Tools used ({toolCalls.length})</span>
      </div>
      <ul className="chat-tool-use-list">
        {toolCalls.map((tc, idx) => (
          <li key={idx} className="chat-tool-use-item">
            <span className="chat-tool-use-name">
              {TOOL_LABELS[tc.name] ?? tc.name}
            </span>
            {Object.keys(tc.args).length > 0 && (
              <code className="chat-tool-use-args">
                {JSON.stringify(tc.args)}
              </code>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

// ─── Typing indicator ─────────────────────────────────────────────────────

/** Three-dot bouncing typing indicator. */
function TypingIndicator() {
  return (
    <div className="chat-typing" role="status" aria-label="Assistant is typing">
      <span className="chat-typing-dot" />
      <span className="chat-typing-dot" />
      <span className="chat-typing-dot" />
    </div>
  )
}

// ─── Main component ───────────────────────────────────────────────────────

interface ChatPanelProps {
  /** Project id. When null, the panel shows an empty state. */
  projectId: string | null
}

export function ChatPanel({ projectId }: ChatPanelProps) {
  const currentGraph = useStore((s) => s.currentGraph)
  const selectedNode = useStore((s) => s.selectedNode)
  const selectNode = useStore((s) => s.selectNode)
  const setView = useStore((s) => s.setView)
  const setFocus = useStore((s) => s.setFocus)

  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const messagesEndRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  // Load persisted history when the project changes.
  useEffect(() => {
    if (projectId) {
      setMessages(loadChatHistory(projectId))
    } else {
      setMessages([])
    }
    setError(null)
  }, [projectId])

  // Persist history whenever messages change (and we have a project).
  useEffect(() => {
    if (projectId && messages.length > 0) {
      saveChatHistory(projectId, messages)
    }
  }, [projectId, messages])

  // Auto-scroll to the latest message.
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  /** Jump to a graph node: switch to graph view, select + focus the node. */
  const handleNodeClick = useCallback(
    (nodeId: string) => {
      const node = currentGraph?.nodes.find((n) => n.id === nodeId)
      if (node) {
        selectNode(node)
        setFocus(nodeId)
      }
      setView('graph')
    },
    [currentGraph, selectNode, setFocus, setView],
  )

  /** Send a message to the chat endpoint and handle the response. */
  const sendMessage = useCallback(
    async (text: string) => {
      const trimmed = text.trim()
      if (!trimmed || !projectId || loading) return

      const userMsg: ChatMessage = {
        id: makeId(),
        role: 'user',
        content: trimmed,
        timestamp: new Date().toISOString(),
      }
      setMessages((prev) => [...prev, userMsg])
      setInput('')
      setLoading(true)
      setError(null)

      try {
        const res: ChatResponse = await api.chat(projectId, trimmed, {
          selectedNodeId: selectedNode?.id ?? null,
          activeSurface: 'graph',
        })

        const assistantMsg: ChatMessage = {
          id: makeId(),
          role: 'assistant',
          content: res.message || '(no response)',
          toolCalls: res.tool_calls ?? [],
          patchProposals: res.patch_proposals ?? [],
          error: res.error ?? null,
          timestamp: new Date().toISOString(),
        }
        setMessages((prev) => [...prev, assistantMsg])

        if (res.error) {
          setError(res.error)
        }
      } catch (e: any) {
        const msg = e?.message || 'Failed to send message'
        const errorMsg: ChatMessage = {
          id: makeId(),
          role: 'assistant',
          content: '',
          error: msg,
          timestamp: new Date().toISOString(),
        }
        setMessages((prev) => [...prev, errorMsg])
        setError(msg)
      } finally {
        setLoading(false)
        inputRef.current?.focus()
      }
    },
    [projectId, loading, selectedNode],
  )

  /** Submit on Enter (without Shift). */
  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault()
        sendMessage(input)
      }
    },
    [input, sendMessage],
  )

  /** Quick-action button click. */
  const handleQuickAction = useCallback(
    (action: QuickAction) => {
      sendMessage(action.message)
    },
    [sendMessage],
  )

  /** Clear the conversation history (and persisted store). */
  const handleClear = useCallback(() => {
    setMessages([])
    setError(null)
    if (projectId) {
      try {
        localStorage.removeItem(chatStorageKey(projectId))
      } catch {
        // Ignore
      }
    }
  }, [projectId])

  const graphNodes = useMemo(() => currentGraph?.nodes ?? [], [currentGraph])

  // Empty state: no project selected.
  if (!projectId) {
    return (
      <div className="chat-panel chat-panel-empty" role="region" aria-label="Chat">
        <div className="chat-empty-state">
          <Sparkles size={28} aria-hidden="true" />
          <p className="chat-empty-title">Chat with your graph</p>
          <p className="chat-empty-hint">
            Open a project to start a conversation with the Jarword assistant.
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="chat-panel" role="region" aria-label="Chat">
      {/* Message list */}
      <div className="chat-messages" aria-live="polite">
        {messages.length === 0 && !loading && (
          <div className="chat-welcome">
            <Sparkles size={24} aria-hidden="true" />
            <p className="chat-welcome-title">Ask about your graph</p>
            <p className="chat-welcome-hint">
              The assistant can summarize, find contradictions, query nodes, and propose patches.
            </p>
          </div>
        )}

        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`chat-message chat-message-${msg.role}`}
            data-role={msg.role}
          >
            <div className="chat-message-bubble">
              {msg.error ? (
                <div className="chat-message-error">
                  <AlertCircle size={14} aria-hidden="true" />
                  <span>{msg.error}</span>
                </div>
              ) : (
                renderMarkdown(msg.content, graphNodes, handleNodeClick)
              )}
              {msg.toolCalls && msg.toolCalls.length > 0 && (
                <ToolUseDisplay toolCalls={msg.toolCalls} />
              )}
              {msg.patchProposals && msg.patchProposals.length > 0 && (
                <div className="chat-patch-proposals" role="region" aria-label="Patch proposals">
                  <div className="chat-patch-proposals-header">
                    <FileText size={12} aria-hidden="true" />
                    <span>{msg.patchProposals.length} patch proposal(s) — review required</span>
                  </div>
                </div>
              )}
            </div>
          </div>
        ))}

        {loading && (
          <div className="chat-message chat-message-assistant" data-role="assistant">
            <div className="chat-message-bubble">
              <TypingIndicator />
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Error banner (for non-message errors) */}
      {error && !messages.some((m) => m.error) && (
        <div className="chat-error-banner" role="alert">
          <AlertCircle size={14} aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {/* Quick actions */}
      <div className="chat-quick-actions" role="toolbar" aria-label="Quick actions">
        {QUICK_ACTIONS.map((action) => (
          <button
            key={action.label}
            type="button"
            className="chat-quick-action-btn"
            onClick={() => handleQuickAction(action)}
            disabled={loading}
          >
            {action.label}
          </button>
        ))}
        {messages.length > 0 && (
          <button
            type="button"
            className="chat-clear-btn"
            onClick={handleClear}
            disabled={loading}
            aria-label="Clear conversation"
          >
            Clear
          </button>
        )}
      </div>

      {/* Input */}
      <div className="chat-input-area">
        <textarea
          ref={inputRef}
          className="chat-input"
          placeholder="Ask about your graph…  (Enter to send, Shift+Enter for newline)"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          rows={2}
          aria-label="Chat message input"
          disabled={loading}
        />
        <button
          type="button"
          className="chat-send-btn"
          onClick={() => sendMessage(input)}
          disabled={!input.trim() || loading}
          aria-label="Send message"
        >
          <Send size={16} aria-hidden="true" />
        </button>
      </div>
    </div>
  )
}

export default ChatPanel

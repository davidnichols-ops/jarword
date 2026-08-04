/**
 * RightPanel — tabbed container for the right sidebar.
 *
 * Replaces the ad-hoc conditional rendering in App.tsx with a proper
 * three-tab system:
 *   1. Outline  — DocumentOutline (heading navigation, when editor available)
 *   2. Chat     — CognitivePanel (cognitive dashboard)
 *   3. Details  — NodeDetailPanel (when a node is selected) or empty state
 *
 * Features:
 * - Tab bar at top (horizontal, icon + label)
 * - Active tab highlighted with accent color
 * - Tab state persisted to localStorage ('wordis-right-tab')
 * - Default tab: 'chat'
 * - Selecting a node auto-switches to 'details'; deselecting returns to the
 *   previous tab.
 * - Tab badges: Details shows connection count; Chat shows unread count when
 *   provided.
 * - Keyboard shortcut: Cmd/Ctrl+Shift+O cycles through tabs.
 * - Each tab content is wrapped in its own scroll container.
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { List, MessageSquare, Info, Bot } from 'lucide-react'
import { useStore } from '../store'
import { CognitivePanel } from './CognitivePanel'
import { NodeDetailPanel } from './NodeDetailPanel'
import { DocumentOutline } from './DocumentOutline'
import { ProgressiveDisclosure } from './ProgressiveDisclosure'
import { AgentPanel } from './AgentPanel'

/** The right-panel tabs. */
type TabId = 'outline' | 'chat' | 'details' | 'agents'

/** Ordered list of tabs — used for cycling. */
const TAB_ORDER: TabId[] = ['outline', 'chat', 'details', 'agents']

const STORAGE_KEY = 'wordis-right-tab'

/** Read the persisted tab, falling back to the default. */
function readStoredTab(): TabId {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (raw === 'outline' || raw === 'chat' || raw === 'details' || raw === 'agents') return raw
  } catch {
    // localStorage may be unavailable — ignore.
  }
  return 'chat'
}

/** Persist the active tab to localStorage. */
function writeStoredTab(tab: TabId): void {
  try {
    localStorage.setItem(STORAGE_KEY, tab)
  } catch {
    // Ignore write failures.
  }
}

interface RightPanelProps {
  /** Optional unread message count for the Chat tab badge. */
  unreadCount?: number
}

export function RightPanel({ unreadCount = 0 }: RightPanelProps) {
  const selectedNode = useStore((s) => s.selectedNode)
  const currentGraph = useStore((s) => s.currentGraph)
  const currentProject = useStore((s) => s.currentProject)
  const editor = useStore((s) => s.editor)
  const view = useStore((s) => s.view)
  const refreshGraph = useStore((s) => s.refreshGraph)
  const selectNode = useStore((s) => s.selectNode)

  const [activeTab, setActiveTab] = useState<TabId>(readStoredTab)

  // Track the tab the user was on before a node selection auto-switched them,
  // so we can return to it when the node is deselected.
  const previousTabRef = useRef<TabId | null>(null)
  // Track the previously-seen selectedNode id so we can detect transitions.
  const prevSelectedIdRef = useRef<string | null>(selectedNode?.id ?? null)

  // Auto-switch to 'details' when a node is selected; return to previous tab
  // when deselected.
  useEffect(() => {
    const currentId = selectedNode?.id ?? null
    const prevId = prevSelectedIdRef.current
    if (currentId && currentId !== prevId) {
      // A node was just selected — remember where we were (unless we're
      // already on details from a prior selection) and jump to details.
      if (activeTab !== 'details') {
        previousTabRef.current = activeTab
      }
      setActiveTab('details')
    } else if (!currentId && prevId) {
      // Node was deselected — return to the previous tab if we have one,
      // otherwise stay put.
      if (previousTabRef.current) {
        setActiveTab(previousTabRef.current)
        previousTabRef.current = null
      }
    }
    prevSelectedIdRef.current = currentId
  }, [selectedNode, activeTab])

  // Persist the active tab whenever it changes.
  useEffect(() => {
    writeStoredTab(activeTab)
  }, [activeTab])

  /** Cycle to the next tab in TAB_ORDER. */
  const cycleTab = useCallback(() => {
    setActiveTab((cur) => {
      const idx = TAB_ORDER.indexOf(cur)
      const next = TAB_ORDER[(idx + 1) % TAB_ORDER.length]
      // Cycling counts as an explicit user action — clear any pending return.
      previousTabRef.current = null
      return next
    })
  }, [])

  // Keyboard shortcut: Cmd/Ctrl+Shift+O cycles tabs.
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.shiftKey && (e.key === 'o' || e.key === 'O')) {
        e.preventDefault()
        cycleTab()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [cycleTab])

  // Compute the connection count for the Details badge.
  const connectionCount = (() => {
    if (!selectedNode || !currentGraph) return 0
    const inc = currentGraph.edges.filter((e) => e.dst === selectedNode.id).length
    const out = currentGraph.edges.filter((e) => e.src === selectedNode.id).length
    return inc + out
  })()

  const selectedNodeId = selectedNode?.id ?? null
  const selectedNodeLabel = selectedNode?.label ?? null

  const tabs: {
    id: TabId
    label: string
    icon: typeof List
    badge?: number
  }[] = [
    { id: 'outline', label: 'Outline', icon: List },
    { id: 'chat', label: 'Chat', icon: MessageSquare, badge: unreadCount || undefined },
    { id: 'details', label: 'Details', icon: Info, badge: selectedNode ? connectionCount : undefined },
    { id: 'agents', label: 'Agents', icon: Bot },
  ]

  return (
    <div className="right-panel" role="region" aria-label="Right panel">
      <div className="right-panel-tabs" role="tablist" aria-label="Right panel tabs">
        {tabs.map((tab) => {
          const Icon = tab.icon
          const isActive = activeTab === tab.id
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={isActive}
              aria-controls={`right-panel-panel-${tab.id}`}
              id={`right-panel-tab-${tab.id}`}
              className={`right-panel-tab${isActive ? ' right-panel-tab-active' : ''}`}
              onClick={() => {
                // Explicit click clears any pending auto-return.
                previousTabRef.current = null
                setActiveTab(tab.id)
              }}
            >
              <Icon className="right-panel-tab-icon" size={14} aria-hidden="true" />
              <span className="right-panel-tab-label">{tab.label}</span>
              {tab.badge != null && tab.badge > 0 && (
                <span className="right-panel-tab-badge" aria-label={`${tab.badge}`}>
                  {tab.badge}
                </span>
              )}
            </button>
          )
        })}
      </div>

      <div className="right-panel-content">
        {activeTab === 'outline' && (
          <div
            id="right-panel-panel-outline"
            role="tabpanel"
            aria-labelledby="right-panel-tab-outline"
            className="right-panel-tabpanel"
          >
            <DocumentOutline editor={editor} />
          </div>
        )}

        {activeTab === 'chat' && (
          <div
            id="right-panel-panel-chat"
            role="tabpanel"
            aria-labelledby="right-panel-tab-chat"
            className="right-panel-tabpanel"
          >
            <ProgressiveDisclosure level="intermediate">
              {currentProject ? (
                <CognitivePanel
                  projectId={currentProject.id}
                  graphId={currentGraph?.id ?? null}
                  selectedNodeId={selectedNodeId}
                  selectedNodeLabel={selectedNodeLabel}
                  onGraphUpdated={refreshGraph}
                />
              ) : (
                <CognitivePanel
                  projectId={null}
                  graphId={null}
                  selectedNodeId={null}
                />
              )}
            </ProgressiveDisclosure>
          </div>
        )}

        {activeTab === 'details' && (
          <div
            id="right-panel-panel-details"
            role="tabpanel"
            aria-labelledby="right-panel-tab-details"
            className="right-panel-tabpanel"
          >
            {selectedNode ? (
              <NodeDetailPanel
                nodeId={selectedNode.id}
                onClose={() => selectNode(null)}
              />
            ) : (
              <div className="node-detail-panel" role="region" aria-label="Node details">
                <div className="node-detail-empty">
                  <span className="node-detail-empty-icon" aria-hidden="true">
                    ◍
                  </span>
                  <p>Click a node to see details</p>
                </div>
              </div>
            )}
          </div>
        )}

        {activeTab === 'agents' && (
          <div
            id="right-panel-panel-agents"
            role="tabpanel"
            aria-labelledby="right-panel-tab-agents"
            className="right-panel-tabpanel"
          >
            <AgentPanel
              projectId={currentProject?.id ?? null}
              onPatchApproved={refreshGraph}
            />
          </div>
        )}
      </div>
    </div>
  )
}

export default RightPanel

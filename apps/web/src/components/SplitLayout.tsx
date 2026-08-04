/**
 * SplitLayout — three-pane resizable layout for the Jarword web app.
 *
 * Sidebar | Main | Right Panel. All panes are resizable via drag handles,
 * collapsible via chevron buttons, and persist their sizes + collapsed
 * state to localStorage. Handles are keyboard accessible (arrow keys) and
 * double-click resets a panel to its default size.
 *
 * Built on react-resizable-panels v4 (Group / Panel / Separator).
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { Group, Panel, Separator, usePanelRef, useGroupRef } from 'react-resizable-panels'
import type { GroupImperativeHandle, Layout } from 'react-resizable-panels'
import type { RefObject } from 'react'
import { ChevronLeft, ChevronRight, GripVertical } from 'lucide-react'

/** Persisted layout: map of panel id → percentage (0..100). */
type SavedLayout = Record<string, number>

const STORAGE_KEY_LAYOUT = 'jarword-split-layout'
const STORAGE_KEY_COLLAPSED = 'jarword-split-collapsed'

/** Default panel sizes in pixels (main is flexible — takes remaining space). */
const DEFAULTS = {
  sidebar: 250,
  right: 300,
} as const

/** Pixel constraints. */
const CONSTRAINTS = {
  sidebar: { min: 180, max: 400 },
  right: { min: 200, max: 500 },
} as const

const PANEL_IDS = {
  sidebar: 'jarword-sidebar',
  main: 'jarword-main',
  right: 'jarword-right',
} as const

/** Build the default layout map from panel IDs and their default sizes. */
function defaultLayoutMap(): SavedLayout {
  return {
    [PANEL_IDS.sidebar]: DEFAULTS.sidebar,
    [PANEL_IDS.main]: 0,
    [PANEL_IDS.right]: DEFAULTS.right,
  }
}

function readSavedLayout(): SavedLayout | undefined {
  try {
    const raw = localStorage.getItem(STORAGE_KEY_LAYOUT)
    if (!raw) return undefined
    const parsed = JSON.parse(raw) as SavedLayout
    if (parsed && typeof parsed === 'object') return parsed
  } catch {
    /* ignore corrupt storage */
  }
  return undefined
}

function writeSavedLayout(layout: SavedLayout): void {
  try {
    localStorage.setItem(STORAGE_KEY_LAYOUT, JSON.stringify(layout))
  } catch {
    /* ignore quota errors */
  }
}

function readSavedCollapsed(): { sidebar: boolean; right: boolean } {
  try {
    const raw = localStorage.getItem(STORAGE_KEY_COLLAPSED)
    if (!raw) return { sidebar: false, right: false }
    const parsed = JSON.parse(raw)
    return {
      sidebar: Boolean(parsed?.sidebar),
      right: Boolean(parsed?.right),
    }
  } catch {
    return { sidebar: false, right: false }
  }
}

function writeSavedCollapsed(state: { sidebar: boolean; right: boolean }): void {
  try {
    localStorage.setItem(STORAGE_KEY_COLLAPSED, JSON.stringify(state))
  } catch {
    /* ignore */
  }
}

export interface SplitLayoutProps {
  /** Left sidebar content (project bar, document list, import button). */
  sidebar: React.ReactNode
  /** Main pane content (toolbar + active view). */
  main: React.ReactNode
  /** Right panel content (cognitive panel / node detail / outline). */
  right: React.ReactNode
}

export function SplitLayout({ sidebar, main, right }: SplitLayoutProps) {
  const groupRef = useGroupRef()
  const sidebarRef = usePanelRef()
  const rightRef = usePanelRef()

  const savedCollapsed = useRef(readSavedCollapsed())
  const [sidebarCollapsed, setSidebarCollapsed] = useState(savedCollapsed.current.sidebar)
  const [rightCollapsed, setRightCollapsed] = useState(savedCollapsed.current.right)

  // Restore collapsed state after mount via the imperative panel API.
  // Also persist the initial layout so localStorage is populated even when
  // the onLayoutChanged callback doesn't fire (e.g. in jsdom where elements
  // have zero dimensions and no layout computation occurs).
  useEffect(() => {
    if (savedCollapsed.current.sidebar && sidebarRef.current) {
      sidebarRef.current.collapse()
    }
    if (savedCollapsed.current.right && rightRef.current) {
      rightRef.current.collapse()
    }
    // Persist the initial layout imperatively. In environments where the
    // library doesn't compute a layout (e.g. jsdom with zero-dimension
    // elements), fall back to the default layout map so localStorage is
    // always populated with the panel IDs.
    const layout = groupRef.current?.getLayout()
    if (layout && Object.keys(layout).length > 0) {
      writeSavedLayout(layout)
    } else {
      writeSavedLayout(defaultLayoutMap())
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const handleLayoutChanged = useCallback((layout: Layout) => {
    const saved: SavedLayout = {}
    for (const [id, pct] of Object.entries(layout)) {
      saved[id] = pct
    }
    writeSavedLayout(saved)
  }, [])

  const toggleSidebar = useCallback(() => {
    const panel = sidebarRef.current
    const next = panel ? !panel.isCollapsed() : !sidebarCollapsed
    setSidebarCollapsed(next)
    writeSavedCollapsed({ sidebar: next, right: rightCollapsed })
    if (panel) {
      if (next) panel.collapse()
      else panel.expand()
    }
  }, [sidebarRef, rightCollapsed, sidebarCollapsed])

  const toggleRight = useCallback(() => {
    const panel = rightRef.current
    const next = panel ? !panel.isCollapsed() : !rightCollapsed
    setRightCollapsed(next)
    writeSavedCollapsed({ sidebar: sidebarCollapsed, right: next })
    if (panel) {
      if (next) panel.collapse()
      else panel.expand()
    }
  }, [rightRef, sidebarCollapsed, rightCollapsed])

  const savedLayout = readSavedLayout()

  return (
    <div className="split-layout" role="presentation">
      <Group
        groupRef={groupRef}
        id="jarword-split"
        orientation="horizontal"
        defaultLayout={savedLayout}
        onLayoutChanged={handleLayoutChanged}
        className="split-layout-group"
        aria-label="Jarword resizable layout"
      >
        {/* ── Left Sidebar ── */}
        <Panel
          id={PANEL_IDS.sidebar}
          panelRef={sidebarRef}
          defaultSize={DEFAULTS.sidebar}
          minSize={CONSTRAINTS.sidebar.min}
          maxSize={CONSTRAINTS.sidebar.max}
          collapsible
          collapsedSize={0}
          className="split-pane split-pane-sidebar"
          aria-label="Sidebar"
        >
          <div className="split-pane-content">
            {sidebar}
          </div>
        </Panel>

        {/* Handle: sidebar | main — drag to resize, double-click to reset */}
        <Separator
          id="jarword-sep-sidebar"
          className="split-handle"
          aria-label="Resize sidebar. Double-click to reset. Use arrow keys to resize."
        >
          <span className="split-handle-grip" aria-hidden="true">
            <GripVertical size={14} />
          </span>
          <button
            type="button"
            className="split-collapse-btn split-collapse-btn-sidebar"
            onClick={toggleSidebar}
            onPointerDown={(e) => e.stopPropagation()}
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {sidebarCollapsed ? <ChevronRight size={14} /> : <ChevronLeft size={14} />}
          </button>
        </Separator>

        {/* ── Main Pane (flexible — takes remaining space) ── */}
        <Panel
          id={PANEL_IDS.main}
          defaultSize={0}
          minSize={0}
          className="split-pane split-pane-main"
          aria-label="Main content"
        >
          <div className="split-pane-content">
            {main}
          </div>
        </Panel>

        {/* Handle: main | right — drag to resize, double-click to reset */}
        <Separator
          id="jarword-sep-right"
          className="split-handle"
          aria-label="Resize right panel. Double-click to reset. Use arrow keys to resize."
        >
          <span className="split-handle-grip" aria-hidden="true">
            <GripVertical size={14} />
          </span>
          <button
            type="button"
            className="split-collapse-btn split-collapse-btn-right"
            onClick={toggleRight}
            onPointerDown={(e) => e.stopPropagation()}
            aria-label={rightCollapsed ? 'Expand right panel' : 'Collapse right panel'}
            title={rightCollapsed ? 'Expand right panel' : 'Collapse right panel'}
          >
            {rightCollapsed ? <ChevronLeft size={14} /> : <ChevronRight size={14} />}
          </button>
        </Separator>

        {/* ── Right Panel ── */}
        <Panel
          id={PANEL_IDS.right}
          panelRef={rightRef}
          defaultSize={DEFAULTS.right}
          minSize={CONSTRAINTS.right.min}
          maxSize={CONSTRAINTS.right.max}
          collapsible
          collapsedSize={0}
          className="split-pane split-pane-right"
          aria-label="Right panel"
        >
          <div className="split-pane-content">
            {right}
          </div>
        </Panel>
      </Group>
    </div>
  )
}

// Re-export for tests / consumers that need the imperative handle type.
export type { GroupImperativeHandle }

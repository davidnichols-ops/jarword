/** ViewSwitcher — segmented control to switch between Document, Graph, Grid, and Canvas views.
 *
 * Only one view is visible at a time on smaller screens; on larger screens
 * the layout may show side-by-side panes. The selected view is persisted
 * in the Zustand store.
 */

import { FileText, Share2, Table, Layout } from 'lucide-react'
import { useStore, type ViewMode } from '../store'
import type { UserLevel } from '../store'

const VIEW_CONFIG: {
  id: ViewMode
  label: string
  icon: typeof FileText
  minLevel: UserLevel
}[] = [
  { id: 'document', label: 'Document', icon: FileText, minLevel: 'beginner' },
  { id: 'graph', label: 'Graph', icon: Share2, minLevel: 'beginner' },
  { id: 'grid', label: 'Grid', icon: Table, minLevel: 'intermediate' },
  { id: 'canvas', label: 'Canvas', icon: Layout, minLevel: 'intermediate' },
]

const LEVEL_ORDER: Record<UserLevel, number> = {
  beginner: 0,
  intermediate: 1,
  advanced: 2,
}

export function ViewSwitcher() {
  const view = useStore((s) => s.view)
  const setView = useStore((s) => s.setView)
  const userLevel = useStore((s) => s.userLevel)

  const visibleViews = VIEW_CONFIG.filter((v) => LEVEL_ORDER[userLevel] >= LEVEL_ORDER[v.minLevel])

  return (
    <div className="view-switcher" role="tablist" aria-label="Switch view">
      {visibleViews.map(({ id, label, icon: Icon }) => {
        const isActive = view === id
        return (
          <button
            key={id}
            role="tab"
            aria-selected={isActive}
            aria-label={`${label} view`}
            className={`view-switcher-btn ${isActive ? 'active' : ''}`}
            onClick={() => setView(id)}
          >
            <Icon size={14} aria-hidden="true" />
            <span>{label}</span>
          </button>
        )
      })}
    </div>
  )
}

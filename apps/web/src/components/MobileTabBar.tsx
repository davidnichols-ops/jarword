/** MobileTabBar — bottom tab bar for mobile view.
 *
 * Shows 5 tabs: Document, Graph, Grid, Chat, More.
 * Active tab is highlighted. Tapping a tab switches the view.
 */

import { FileText, Share2, Table, MessageSquare, Menu } from 'lucide-react'
import { useStore } from '../store'

type View = 'document' | 'graph' | 'grid' | 'canvas'

interface TabDef {
  id: View | 'chat'
  label: string
  icon: typeof FileText
}

const TABS: TabDef[] = [
  { id: 'document', label: 'Document', icon: FileText },
  { id: 'graph', label: 'Graph', icon: Share2 },
  { id: 'grid', label: 'Grid', icon: Table },
  { id: 'chat', label: 'Chat', icon: MessageSquare },
  { id: 'canvas', label: 'More', icon: Menu },
]

export function MobileTabBar() {
  const view = useStore((s) => s.view)
  const setView = useStore((s) => s.setView)

  return (
    <nav
      className="mobile-tab-bar"
      role="tablist"
      aria-label="Mobile navigation"
    >
      {TABS.map((tab) => {
        const Icon = tab.icon
        const isActive = view === tab.id
        return (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={isActive}
            className={`mobile-tab-item${isActive ? ' mobile-tab-active' : ''}`}
            onClick={() => setView(tab.id as View)}
            aria-label={tab.label}
          >
            <Icon size={20} aria-hidden="true" />
            <span className="mobile-tab-label">{tab.label}</span>
          </button>
        )
      })}
    </nav>
  )
}

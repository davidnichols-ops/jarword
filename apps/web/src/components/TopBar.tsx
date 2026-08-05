/** TopBar — sticky universal search + brand logo + user profile hub.
 *
 * Stays fixed at the top of the app. The brand logo returns the user to the
 * workspace home; the large search trigger opens the command palette;
 * the user hub groups settings, theme, plugins, and notifications.
 */

import { Search, Command } from 'lucide-react'
import { useStore } from '../store'
import { UserHub } from './UserHub'

export interface TopBarProps {
  onOpenSettings: () => void
  onOpenPlugins: () => void
  onOpenKeyboardHelp: () => void
  onShowOnboarding: () => void
}

export function TopBar({ onOpenSettings, onOpenPlugins, onOpenKeyboardHelp, onShowOnboarding }: TopBarProps) {
  const resetWorkspace = useStore((s) => s.resetWorkspace)

  const openCommandPalette = () => {
    window.dispatchEvent(new CustomEvent('jarword:open-command-palette'))
  }

  return (
    <header className="app-topbar" role="banner">
      <button
        type="button"
        className="topbar-brand"
        onClick={resetWorkspace}
        aria-label="Jarword home"
        title="Go home"
      >
        <span className="topbar-logo" aria-hidden="true">
          J
        </span>
        <span className="topbar-brand-text">Jarword</span>
      </button>

      <div className="topbar-search-wrap" role="search">
        <button
          type="button"
          className="topbar-search"
          onClick={openCommandPalette}
          aria-label="Open search or command palette"
        >
          <Search size={16} className="topbar-search-icon" aria-hidden="true" />
          <span className="topbar-search-placeholder">Search or run a command…</span>
          <span className="topbar-search-meta">
            <Command size={12} aria-hidden="true" />
            <span>K</span>
          </span>
        </button>
      </div>

      <div className="topbar-actions">
        <UserHub
          onOpenSettings={onOpenSettings}
          onOpenPlugins={onOpenPlugins}
          onOpenKeyboardHelp={onOpenKeyboardHelp}
          onShowOnboarding={onShowOnboarding}
        />
      </div>
    </header>
  )
}

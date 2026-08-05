/** UserHub — top-right profile, notifications, and settings dropdown.
 *
 * Groups account-related actions into a single corner of the top bar:
 * theme toggle, settings, plugins, keyboard shortcuts, onboarding, and
 * a notifications bell (placeholder when none exist).
 */

import { useEffect, useRef, useState } from 'react'
import { Bell, HelpCircle, Keyboard, Puzzle, Settings, User } from 'lucide-react'
import { ThemeToggle } from './ThemeToggle'
import { useStore } from '../store'

export interface UserHubProps {
  onOpenSettings: () => void
  onOpenPlugins: () => void
  onOpenKeyboardHelp: () => void
  onShowOnboarding: () => void
}

export function UserHub({ onOpenSettings, onOpenPlugins, onOpenKeyboardHelp, onShowOnboarding }: UserHubProps) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const userLevel = useStore((s) => s.userLevel)

  useEffect(() => {
    if (!open) return
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [open])

  const handle = (fn: () => void) => {
    fn()
    setOpen(false)
  }

  return (
    <div className="user-hub" ref={ref}>
      <button
        type="button"
        className="user-hub-bell"
        disabled
        aria-label="No notifications"
        title="No notifications"
      >
        <Bell size={16} aria-hidden="true" />
      </button>
      <button
        type="button"
        className="user-hub-trigger"
        onClick={() => setOpen((v) => !v)}
        aria-label="Open user menu"
        aria-expanded={open}
        aria-haspopup="menu"
      >
        <span className="user-hub-avatar" aria-hidden="true">
          <User size={16} />
        </span>
        <span className="user-hub-name">{userLevel}</span>
      </button>
      {open && (
        <div className="user-hub-dropdown" role="menu" aria-label="User menu">
          <div className="user-hub-section" role="group" aria-label="Theme">
            <span className="user-hub-section-title">Theme</span>
            <ThemeToggle />
          </div>
          <button type="button" className="user-hub-item" role="menuitem" onClick={() => handle(onOpenSettings)}>
            <Settings size={14} aria-hidden="true" />
            <span>Settings</span>
          </button>
          <button type="button" className="user-hub-item" role="menuitem" onClick={() => handle(onOpenPlugins)}>
            <Puzzle size={14} aria-hidden="true" />
            <span>Plugins</span>
          </button>
          <button type="button" className="user-hub-item" role="menuitem" onClick={() => handle(onOpenKeyboardHelp)}>
            <Keyboard size={14} aria-hidden="true" />
            <span>Keyboard shortcuts</span>
          </button>
          <button type="button" className="user-hub-item" role="menuitem" onClick={() => handle(onShowOnboarding)}>
            <HelpCircle size={14} aria-hidden="true" />
            <span>Replay onboarding</span>
          </button>
        </div>
      )}
    </div>
  )
}

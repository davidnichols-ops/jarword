/** UserLevel — progressive disclosure level selector (Beginner / Intermediate / Advanced).
 *
 * The level is persisted to localStorage via the Zustand store.
 * Placed in the ProjectBar so users can switch complexity at any time.
 */

import { useState, useRef, useEffect } from 'react'
import { GraduationCap, ChevronDown } from 'lucide-react'
import { useStore, type UserLevel } from '../store'

const LEVELS: { id: UserLevel; label: string; description: string }[] = [
  { id: 'beginner', label: 'Beginner', description: 'Document + Graph views, simplified toolbar' },
  { id: 'intermediate', label: 'Intermediate', description: 'All views, formula bar, basic agents' },
  { id: 'advanced', label: 'Advanced', description: 'Everything: raw JSON, patch history, plugins' },
]

export interface UserLevelProps {
  /** Optional callback to re-trigger the first-run onboarding wizard. */
  onShowOnboarding?: () => void
}

export function UserLevel({ onShowOnboarding }: UserLevelProps = {}) {
  const userLevel = useStore((s) => s.userLevel)
  const setUserLevel = useStore((s) => s.setUserLevel)
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  // Close dropdown when clicking outside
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

  const current = LEVELS.find((l) => l.id === userLevel) ?? LEVELS[0]

  return (
    <div className="user-level" ref={ref}>
      <button
        className="btn btn-sm user-level-toggle"
        onClick={() => setOpen(!open)}
        aria-label={`User level: ${current.label}. Click to change.`}
        aria-expanded={open}
        aria-haspopup="listbox"
        title={current.description}
      >
        <GraduationCap size={14} aria-hidden="true" />
        <span>{current.label}</span>
        <ChevronDown size={12} aria-hidden="true" />
      </button>
      {open && (
        <div className="user-level-dropdown" role="listbox" aria-label="Select user level">
          {LEVELS.map((level) => (
            <button
              key={level.id}
              role="option"
              aria-selected={level.id === userLevel}
              className={`user-level-option ${level.id === userLevel ? 'selected' : ''}`}
              onClick={() => {
                setUserLevel(level.id)
                setOpen(false)
              }}
            >
              <span className="user-level-option-label">{level.label}</span>
              <span className="user-level-option-desc">{level.description}</span>
            </button>
          ))}
          {onShowOnboarding && (
            <button
              type="button"
              className="user-level-option user-level-option-action"
              onClick={() => {
                onShowOnboarding()
                setOpen(false)
              }}
            >
              <span className="user-level-option-label">Show Onboarding Again</span>
              <span className="user-level-option-desc">Replay the first-run wizard</span>
            </button>
          )}
        </div>
      )}
    </div>
  )
}

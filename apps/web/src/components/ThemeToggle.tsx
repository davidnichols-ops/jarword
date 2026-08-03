/** ThemeToggle — three-state segmented control for Light / System / Dark.
 *
 * Renders a radiogroup of three icon buttons (Sun, Monitor, Moon). The
 * active mode is highlighted and each button exposes a tooltip + ARIA label
 * describing its mode. Uses the `useTheme` hook for state.
 */

import { Sun, Moon, Monitor } from 'lucide-react'
import { useTheme, type Theme } from '../hooks/useTheme'

const MODES: { id: Theme; label: string; icon: typeof Sun }[] = [
  { id: 'light', label: 'Light', icon: Sun },
  { id: 'system', label: 'System', icon: Monitor },
  { id: 'dark', label: 'Dark', icon: Moon },
]

export function ThemeToggle() {
  const { theme, setTheme } = useTheme()

  return (
    <div
      className="theme-toggle"
      role="radiogroup"
      aria-label="Color theme"
    >
      {MODES.map(({ id, label, icon: Icon }) => {
        const isActive = theme === id
        return (
          <button
            key={id}
            type="button"
            role="radio"
            aria-checked={isActive}
            aria-label={`${label} theme`}
            title={label}
            className={`theme-toggle-btn ${isActive ? 'active' : ''}`}
            onClick={() => setTheme(id)}
          >
            <Icon size={14} aria-hidden="true" />
          </button>
        )
      })}
    </div>
  )
}

/** Keyboard help overlay — press ? to toggle. Shows all available shortcuts. */

import { useEffect, useState } from 'react'

export function KeyboardHelp() {
  const [open, setOpen] = useState(false)

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      // Don't trigger when typing in inputs
      const active = document.activeElement
      if (active && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA' || active.tagName === 'SELECT')) {
        return
      }
      if (e.key === '?' || (e.key === '/' && e.shiftKey)) {
        e.preventDefault()
        setOpen((v) => !v)
      }
      if (e.key === 'Escape' && open) {
        setOpen(false)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open])

  // Open via custom event (e.g. from the command palette)
  useEffect(() => {
    const handler = () => setOpen(true)
    window.addEventListener('jarword:open-keyboard-help', handler)
    return () => window.removeEventListener('jarword:open-keyboard-help', handler)
  }, [])

  if (!open) return null

  return (
    <div className="keyboard-help-overlay" role="dialog" aria-label="Keyboard shortcuts help" onClick={() => setOpen(false)}>
      <div className="keyboard-help-content" onClick={(e) => e.stopPropagation()}>
        <div className="keyboard-help-header">
          <h2>Keyboard Shortcuts</h2>
          <button className="btn-close" onClick={() => setOpen(false)} aria-label="Close help">×</button>
        </div>
        <div className="keyboard-help-body">
          <table>
            <thead>
              <tr><th>Key</th><th>Action</th></tr>
            </thead>
            <tbody>
              <tr><td><kbd>Tab</kbd></td><td>Cycle to next node (when graph is focused)</td></tr>
              <tr><td><kbd>Shift</kbd>+<kbd>Tab</kbd></td><td>Cycle to previous node</td></tr>
              <tr><td><kbd>Escape</kbd></td><td>Deselect node / Close inspector / Close this help</td></tr>
              <tr><td><kbd>?</kbd></td><td>Toggle this help overlay</td></tr>
              <tr><td><kbd>/</kbd></td><td>Focus document search</td></tr>
              <tr><td><kbd>g</kbd></td><td>Focus graph search</td></tr>
              <tr><td><kbd>Enter</kbd></td><td>Run query (when in query input)</td></tr>
            </tbody>
          </table>
          <p className="keyboard-help-hint">
            Click the graph canvas first to enable Tab navigation between nodes.
          </p>
        </div>
      </div>
    </div>
  )
}

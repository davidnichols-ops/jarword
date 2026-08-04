/** KeyboardShortcuts — modal overlay listing every keyboard shortcut.
 *
 * Opens when the user presses `?` (Shift+/), closes with Escape or click
 * outside. Shortcuts are grouped by category (Navigation, Editor, Graph,
 * View, Actions) and can be filtered via a search input. Key combos are
 * platform-aware: ⌘ on macOS, Ctrl on Windows/Linux.
 *
 * The overlay also opens in response to the `jarword:open-keyboard-help`
 * custom event (dispatched by the command palette's "Keyboard Shortcuts"
 * entry), keeping the existing integration intact.
 */

import { useEffect, useMemo, useRef, useState } from 'react'

/** A single keyboard shortcut definition. */
export interface ShortcutDef {
  /** Category the shortcut belongs to. */
  category: ShortcutCategory
  /** Human-readable description of what the shortcut does. */
  description: string
  /** Ordered key tokens. Use `Mod` for the platform modifier (⌘/Ctrl). */
  keys: string[]
}

/** All shortcut categories, in display order. */
export type ShortcutCategory = 'Navigation' | 'Editor' | 'Graph' | 'View' | 'Actions'

export const CATEGORY_ORDER: ShortcutCategory[] = [
  'Navigation',
  'Editor',
  'Graph',
  'View',
  'Actions',
]

/** Every shortcut documented in the overlay. */
export const SHORTCUTS: ShortcutDef[] = [
  // Navigation
  { category: 'Navigation', description: 'Command Palette', keys: ['Mod', 'K'] },
  { category: 'Navigation', description: 'Go to Graph', keys: ['Mod', 'G'] },
  { category: 'Navigation', description: 'Go to Grid', keys: ['Mod', 'Shift', 'G'] },
  { category: 'Navigation', description: 'Go to Canvas', keys: ['Mod', 'Shift', 'C'] },
  { category: 'Navigation', description: 'Go to Document', keys: ['Mod', 'Shift', 'D'] },

  // Editor
  { category: 'Editor', description: 'Bold', keys: ['Mod', 'B'] },
  { category: 'Editor', description: 'Italic', keys: ['Mod', 'I'] },
  { category: 'Editor', description: 'Insert Link', keys: ['Mod', 'K'] },
  { category: 'Editor', description: 'Slash Menu', keys: ['/'] },
  { category: 'Editor', description: 'Undo', keys: ['Mod', 'Z'] },
  { category: 'Editor', description: 'Redo', keys: ['Mod', 'Shift', 'Z'] },

  // Graph
  { category: 'Graph', description: 'Focus selected node', keys: ['Mod', 'F'] },
  { category: 'Graph', description: 'Export graph', keys: ['Mod', 'E'] },

  // View
  { category: 'View', description: 'Toggle Sidebar', keys: ['Mod', '\\'] },
  { category: 'View', description: 'Toggle Right Panel', keys: ['Mod', 'Shift', '\\'] },
  { category: 'View', description: 'Toggle Outline', keys: ['Mod', 'Shift', 'O'] },

  // Actions
  { category: 'Actions', description: 'Save', keys: ['Mod', 'S'] },
  { category: 'Actions', description: 'New Document', keys: ['Mod', 'N'] },
  { category: 'Actions', description: 'Import', keys: ['Mod', 'I'] },
]

/** Detect whether the current platform is macOS/iOS. */
export function isMacPlatform(
  nav: { platform?: string; userAgent?: string } = navigator,
): boolean {
  const platform = nav.platform ?? ''
  const ua = nav.userAgent ?? ''
  return /mac|iphone|ipad|ipod/i.test(platform) || /mac|iphone|ipad|ipod/i.test(ua)
}

/** Render a single key token for the current platform. */
function renderKey(token: string, isMac: boolean): string {
  if (token === 'Mod') return isMac ? '⌘' : 'Ctrl'
  if (token === 'Shift') return isMac ? '⇧' : 'Shift'
  return token
}

/** Returns true when focus is in a text-editing element. */
function isTextEditing(): boolean {
  const el = document.activeElement
  if (!el) return false
  const tag = el.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true
  const html = el as HTMLElement
  if (html.isContentEditable) return true
  // jsdom doesn't always compute isContentEditable; check the attribute too.
  if (html.getAttribute && html.getAttribute('contenteditable') === 'true') return true
  return false
}

export interface KeyboardShortcutsProps {
  /** Override platform detection (used in tests). */
  isMac?: boolean
}

export function KeyboardShortcuts({ isMac }: KeyboardShortcutsProps = {}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const searchRef = useRef<HTMLInputElement | null>(null)

  const mac = isMac ?? isMacPlatform()

  // Global keydown listener: open on `?`, close on Escape.
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && open) {
        setOpen(false)
        return
      }
      // Don't toggle when typing in inputs/textareas/contenteditable.
      if (isTextEditing()) return
      if (e.key === '?' || (e.key === '/' && e.shiftKey)) {
        e.preventDefault()
        setOpen((v) => !v)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open])

  // Open via custom event (e.g. from the command palette).
  useEffect(() => {
    const handler = () => setOpen(true)
    window.addEventListener('jarword:open-keyboard-help', handler)
    return () => window.removeEventListener('jarword:open-keyboard-help', handler)
  }, [])

  // Focus the search input + reset query whenever the overlay opens.
  useEffect(() => {
    if (open) {
      setQuery('')
      requestAnimationFrame(() => searchRef.current?.focus())
    }
  }, [open])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return SHORTCUTS
    return SHORTCUTS.filter((s) => {
      const keyText = s.keys.map((k) => renderKey(k, mac)).join(' ').toLowerCase()
      return s.description.toLowerCase().includes(q) || keyText.includes(q)
    })
  }, [query, mac])

  const grouped = useMemo(() => {
    const map = new Map<ShortcutCategory, ShortcutDef[]>()
    for (const cat of CATEGORY_ORDER) map.set(cat, [])
    for (const s of filtered) map.get(s.category)?.push(s)
    return map
  }, [filtered])

  if (!open) return null

  return (
    <div
      className="shortcuts-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Keyboard shortcuts"
      onClick={() => setOpen(false)}
    >
      <div
        className="shortcuts-modal"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="shortcuts-header">
          <h2>Keyboard Shortcuts</h2>
          <button
            className="btn-close"
            onClick={() => setOpen(false)}
            aria-label="Close keyboard shortcuts"
          >
            ×
          </button>
        </div>
        <input
          ref={searchRef}
          className="shortcuts-search"
          type="text"
          placeholder="Search shortcuts…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Search shortcuts"
        />
        <div className="shortcuts-groups">
          {CATEGORY_ORDER.map((cat) => {
            const items = grouped.get(cat) ?? []
            if (items.length === 0) return null
            return (
              <div className="shortcuts-group" key={cat}>
                <div className="shortcuts-group-title">{cat}</div>
                {items.map((s) => (
                  <div className="shortcuts-item" key={`${cat}-${s.description}`}>
                    <span className="shortcuts-desc">{s.description}</span>
                    <span className="shortcuts-combo">
                      {s.keys.map((k, i) => (
                        <span className="shortcuts-keywrap" key={i}>
                          {i > 0 && <span className="shortcuts-key-sep">+</span>}
                          <kbd className="shortcuts-key">{renderKey(k, mac)}</kbd>
                        </span>
                      ))}
                    </span>
                  </div>
                ))}
              </div>
            )
          })}
          {filtered.length === 0 && (
            <div className="shortcuts-empty">No shortcuts match “{query}”.</div>
          )}
        </div>
      </div>
    </div>
  )
}

export default KeyboardShortcuts

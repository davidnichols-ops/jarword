/** SettingsModal — application preferences dialog.
 *
 * A tabbed modal with four sections: Appearance, Editor, Google Drive, and
 * About. Settings apply immediately (no save button) and are persisted to
 * localStorage under `jarword-*` keys. Closes on Escape, backdrop click, or
 * the X button. Reuses the existing ThemeToggle, UserLevel, and
 * GoogleDriveConnect components so behaviour stays consistent with the rest
 * of the app.
 */

import { useEffect, useState, useCallback, useRef } from 'react'
import { X, Palette, FileText, Cloud, Info, RotateCcw, GraduationCap, Download, Puzzle, LayoutTemplate } from 'lucide-react'
import { ThemeToggle } from './ThemeToggle'
import { UserLevel } from './UserLevel'
import { GoogleDriveConnect } from './GoogleDriveConnect'
import { TemplateSelector } from './TemplateSelector'
import { useStore, type UserLevel as UserLevelType } from '../store'
import { useFocusTrap } from '../hooks/useFocusTrap'
import { cachedApi } from '../api/cachedClient'
import { api } from '../api/client'
import pkg from '../../package.json'

/** Section ids for the settings sidebar. */
type SectionId = 'appearance' | 'editor' | 'templates' | 'gdrive' | 'plugins' | 'about'

/** Sidebar tab definition. */
interface SectionDef {
  id: SectionId
  label: string
  icon: typeof Palette
}

const SECTIONS: SectionDef[] = [
  { id: 'appearance', label: 'Appearance', icon: Palette },
  { id: 'editor', label: 'Editor', icon: FileText },
  { id: 'templates', label: 'Templates', icon: LayoutTemplate },
  { id: 'gdrive', label: 'Google Drive', icon: Cloud },
  { id: 'plugins', label: 'Plugins', icon: Puzzle },
  { id: 'about', label: 'About', icon: Info },
]

/** Preset accent colors for the color picker. */
const ACCENT_COLORS = ['#6366f1', '#0891b2', '#059669', '#d97706', '#dc2626'] as const

/** localStorage keys managed by the settings modal. */
const KEYS = {
  accent: 'jarword-accent',
  fontSize: 'jarword-font-size',
  spellcheck: 'jarword-spellcheck',
  autosave: 'jarword-autosave',
  autosync: 'jarword-autosync',
  lineNumbers: 'jarword-line-numbers',
  onboarded: 'jarword-onboarded',
} as const

/** Default editor font size in pixels. */
const DEFAULT_FONT_SIZE = 16
/** Min/max font size for the slider. */
const FONT_SIZE_MIN = 12
const FONT_SIZE_MAX = 20

export interface SettingsModalProps {
  /** Whether the modal is currently open. */
  open: boolean
  /** Called when the modal should close (Escape, backdrop, X). */
  onClose: () => void
  /** Optional callback to re-trigger the first-run onboarding wizard. */
  onShowOnboarding?: () => void
  /** Optional callback to open the plugin manager. */
  onOpenPlugins?: () => void
}

/** Read a boolean localStorage flag (defaults to false when unset/invalid). */
function readBoolFlag(key: string, fallback = false): boolean {
  try {
    const v = localStorage.getItem(key)
    if (v === null) return fallback
    return v === 'true'
  } catch {
    return fallback
  }
}

/** Read a numeric localStorage value with bounds clamping. */
function readNumber(key: string, fallback: number, min: number, max: number): number {
  try {
    const v = localStorage.getItem(key)
    if (v === null) return fallback
    const n = Number(v)
    if (!Number.isFinite(n)) return fallback
    return Math.min(max, Math.max(min, n))
  } catch {
    return fallback
  }
}

/** Read a string localStorage value. */
function readString(key: string, fallback: string): string {
  try {
    const v = localStorage.getItem(key)
    return v ?? fallback
  } catch {
    return fallback
  }
}

export function SettingsModal({ open, onClose, onShowOnboarding, onOpenPlugins }: SettingsModalProps) {
  const [section, setSection] = useState<SectionId>('appearance')
  const [accent, setAccent] = useState<string>(() => readString(KEYS.accent, ACCENT_COLORS[0]))
  const [fontSize, setFontSize] = useState<number>(() =>
    readNumber(KEYS.fontSize, DEFAULT_FONT_SIZE, FONT_SIZE_MIN, FONT_SIZE_MAX),
  )
  const [spellcheck, setSpellcheck] = useState<boolean>(() => readBoolFlag(KEYS.spellcheck, true))
  const [autosave, setAutosave] = useState<boolean>(() => readBoolFlag(KEYS.autosave, true))
  const [autosync, setAutosync] = useState<boolean>(() => readBoolFlag(KEYS.autosync, false))
  const [lineNumbers, setLineNumbers] = useState<boolean>(() => readBoolFlag(KEYS.lineNumbers, false))

  const dialogRef = useRef<HTMLDivElement>(null)
  const closeBtnRef = useRef<HTMLButtonElement>(null)

  // Trap keyboard focus inside the modal while open.
  useFocusTrap(dialogRef, open)

  // Store access for the user level selector + onboarding reset.
  const userLevel = useStore((s) => s.userLevel)
  const setUserLevel = useStore((s) => s.setUserLevel)
  // Store access for the templates section (apply template to current doc).
  const currentProject = useStore((s) => s.currentProject)
  const currentDocument = useStore((s) => s.currentDocument)

  // Close on Escape.
  useEffect(() => {
    if (!open) return
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        e.stopPropagation()
        onClose()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open, onClose])

  // Focus the close button on open + reset to the first section.
  useEffect(() => {
    if (open) {
      setSection('appearance')
      requestAnimationFrame(() => closeBtnRef.current?.focus())
    }
  }, [open])

  // Lock body scroll while open.
  useEffect(() => {
    if (!open) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = prev
    }
  }, [open])

  const handleAccentChange = useCallback((color: string) => {
    setAccent(color)
    try {
      localStorage.setItem(KEYS.accent, color)
    } catch {
      // Ignore storage errors
    }
  }, [])

  const handleFontSizeChange = useCallback((value: number) => {
    setFontSize(value)
    try {
      localStorage.setItem(KEYS.fontSize, String(value))
    } catch {
      // Ignore storage errors
    }
  }, [])

  const handleSpellcheckChange = useCallback((value: boolean) => {
    setSpellcheck(value)
    try {
      localStorage.setItem(KEYS.spellcheck, String(value))
    } catch {
      // Ignore
    }
  }, [])

  const handleAutosaveChange = useCallback((value: boolean) => {
    setAutosave(value)
    try {
      localStorage.setItem(KEYS.autosave, String(value))
    } catch {
      // Ignore
    }
  }, [])

  const handleAutosyncChange = useCallback((value: boolean) => {
    setAutosync(value)
    try {
      localStorage.setItem(KEYS.autosync, String(value))
    } catch {
      // Ignore
    }
  }, [])

  const handleLineNumbersChange = useCallback((value: boolean) => {
    setLineNumbers(value)
    try {
      localStorage.setItem(KEYS.lineNumbers, String(value))
    } catch {
      // Ignore
    }
  }, [])

  /** Clear the onboarding flag and re-trigger the wizard, then close. */
  const handleShowOnboarding = useCallback(() => {
    try {
      localStorage.removeItem(KEYS.onboarded)
    } catch {
      // Ignore
    }
    onShowOnboarding?.()
    onClose()
  }, [onShowOnboarding, onClose])

  /** Remove every `jarword-*` key from localStorage, then close. */
  const handleResetAll = useCallback(() => {
    try {
      const toRemove: string[] = []
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i)
        if (key && key.startsWith('jarword-')) toRemove.push(key)
      }
      for (const key of toRemove) localStorage.removeItem(key)
    } catch {
      // Ignore
    }
    // Reset local state to defaults.
    setAccent(ACCENT_COLORS[0])
    setFontSize(DEFAULT_FONT_SIZE)
    setSpellcheck(true)
    setAutosave(true)
    setAutosync(false)
    setLineNumbers(false)
    onClose()
  }, [onClose])

  if (!open) return null

  return (
    <div
      className="settings-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Settings"
      onClick={onClose}
    >
      <div
        className="settings-modal"
        ref={dialogRef}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="settings-modal-header">
          <h2 className="settings-modal-title">Settings</h2>
          <button
            ref={closeBtnRef}
            type="button"
            className="settings-modal-close"
            onClick={onClose}
            aria-label="Close settings"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <div className="settings-body">
          <nav className="settings-sidebar" aria-label="Settings sections">
            {SECTIONS.map(({ id, label, icon: Icon }) => {
              const isActive = section === id
              return (
                <button
                  key={id}
                  type="button"
                  role="tab"
                  aria-selected={isActive}
                  aria-controls={`settings-panel-${id}`}
                  id={`settings-tab-${id}`}
                  className={`settings-sidebar-tab ${isActive ? 'active' : ''}`}
                  onClick={() => setSection(id)}
                >
                  <Icon size={16} aria-hidden="true" />
                  <span>{label}</span>
                </button>
              )
            })}
          </nav>

          <div
            className="settings-section"
            role="tabpanel"
            id={`settings-panel-${section}`}
            aria-labelledby={`settings-tab-${section}`}
          >
            {section === 'appearance' && (
              <AppearanceSection
                accent={accent}
                onAccentChange={handleAccentChange}
                userLevel={userLevel}
                onUserLevelChange={setUserLevel}
              />
            )}
            {section === 'editor' && (
              <EditorSection
                fontSize={fontSize}
                onFontSizeChange={handleFontSizeChange}
                spellcheck={spellcheck}
                onSpellcheckChange={handleSpellcheckChange}
                autosave={autosave}
                onAutosaveChange={handleAutosaveChange}
                autosync={autosync}
                onAutosyncChange={handleAutosyncChange}
                lineNumbers={lineNumbers}
                onLineNumbersChange={handleLineNumbersChange}
              />
            )}
            {section === 'templates' && (
              <TemplatesSection
                currentProjectId={currentProject?.id ?? null}
                currentDocId={currentDocument?.id ?? null}
              />
            )}
            {section === 'gdrive' && <GdriveSection />}
            {section === 'plugins' && <PluginsSection onOpenPlugins={onOpenPlugins} onClose={onClose} />}
            {section === 'about' && (
              <AboutSection
                version={pkg.version}
                onShowOnboarding={handleShowOnboarding}
                onResetAll={handleResetAll}
              />
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

// ─── Section components ───────────────────────────────────────────────────

interface AppearanceSectionProps {
  accent: string
  onAccentChange: (color: string) => void
  userLevel: UserLevelType
  onUserLevelChange: (level: UserLevelType) => void
}

function AppearanceSection({
  accent,
  onAccentChange,
  userLevel,
  onUserLevelChange,
}: AppearanceSectionProps) {
  return (
    <div className="settings-section-content">
      <h3 className="settings-section-heading">Appearance</h3>

      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Theme</span>
          <span className="settings-description">
            Choose Light, System, or Dark color theme.
          </span>
        </div>
        <div className="settings-control">
          <ThemeToggle />
        </div>
      </div>

      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">
            <GraduationCap size={14} aria-hidden="true" /> User level
          </span>
          <span className="settings-description">
            Progressive disclosure: controls which features are visible.
          </span>
        </div>
        <div className="settings-control">
          <UserLevelSelectorInline
            value={userLevel}
            onChange={onUserLevelChange}
          />
        </div>
      </div>

      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Accent color</span>
          <span className="settings-description">
            Highlight color used for selections and focus rings.
          </span>
        </div>
        <div className="settings-control settings-color-picker" role="radiogroup" aria-label="Accent color">
          {ACCENT_COLORS.map((color) => {
            const isActive = accent.toLowerCase() === color.toLowerCase()
            return (
              <button
                key={color}
                type="button"
                role="radio"
                aria-checked={isActive}
                aria-label={`Accent color ${color}`}
                className={`settings-color-swatch ${isActive ? 'active' : ''}`}
                style={{ backgroundColor: color }}
                onClick={() => onAccentChange(color)}
              />
            )
          })}
        </div>
      </div>
    </div>
  )
}

/** Inline user-level selector (Beginner / Intermediate / Advanced). */
function UserLevelSelectorInline({
  value,
  onChange,
}: {
  value: UserLevelType
  onChange: (level: UserLevelType) => void
}) {
  const levels: { id: UserLevelType; label: string }[] = [
    { id: 'beginner', label: 'Beginner' },
    { id: 'intermediate', label: 'Intermediate' },
    { id: 'advanced', label: 'Advanced' },
  ]
  return (
    <div className="settings-segmented" role="radiogroup" aria-label="User level">
      {levels.map((lvl) => {
        const isActive = lvl.id === value
        return (
          <button
            key={lvl.id}
            type="button"
            role="radio"
            aria-checked={isActive}
            className={`settings-segmented-btn ${isActive ? 'active' : ''}`}
            onClick={() => onChange(lvl.id)}
          >
            {lvl.label}
          </button>
        )
      })}
    </div>
  )
}

interface EditorSectionProps {
  fontSize: number
  onFontSizeChange: (value: number) => void
  spellcheck: boolean
  onSpellcheckChange: (value: boolean) => void
  autosave: boolean
  onAutosaveChange: (value: boolean) => void
  autosync: boolean
  onAutosyncChange: (value: boolean) => void
  lineNumbers: boolean
  onLineNumbersChange: (value: boolean) => void
}

function EditorSection({
  fontSize,
  onFontSizeChange,
  spellcheck,
  onSpellcheckChange,
  autosave,
  onAutosaveChange,
  autosync,
  onAutosyncChange,
  lineNumbers,
  onLineNumbersChange,
}: EditorSectionProps) {
  return (
    <div className="settings-section-content">
      <h3 className="settings-section-heading">Editor</h3>

      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Default font size</span>
          <span className="settings-description">
            Base font size for the document editor ({FONT_SIZE_MIN}–{FONT_SIZE_MAX}px).
          </span>
        </div>
        <div className="settings-control">
          <input
            type="range"
            min={FONT_SIZE_MIN}
            max={FONT_SIZE_MAX}
            step={1}
            value={fontSize}
            onChange={(e) => onFontSizeChange(Number(e.target.value))}
            className="settings-slider"
            aria-label="Default font size"
          />
          <span className="settings-slider-value" aria-live="polite">{fontSize}px</span>
        </div>
      </div>

      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Spell check</span>
          <span className="settings-description">
            Enable browser spell checking in the editor.
          </span>
        </div>
        <div className="settings-control">
          <ToggleSwitch
            checked={spellcheck}
            onChange={onSpellcheckChange}
            label="Spell check"
          />
        </div>
      </div>

      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Auto-save</span>
          <span className="settings-description">
            Automatically save document changes as you type.
          </span>
        </div>
        <div className="settings-control">
          <ToggleSwitch
            checked={autosave}
            onChange={onAutosaveChange}
            label="Auto-save"
          />
        </div>
      </div>

      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Auto-sync</span>
          <span className="settings-description">
            Automatically sync document changes to the graph.
          </span>
        </div>
        <div className="settings-control">
          <ToggleSwitch
            checked={autosync}
            onChange={onAutosyncChange}
            label="Auto-sync"
          />
        </div>
      </div>

      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Line numbers</span>
          <span className="settings-description">
            Show line numbers in code blocks.
          </span>
        </div>
        <div className="settings-control">
          <ToggleSwitch
            checked={lineNumbers}
            onChange={onLineNumbersChange}
            label="Line numbers"
          />
        </div>
      </div>
    </div>
  )
}

/** A styled checkbox/toggle switch. */
function ToggleSwitch({
  checked,
  onChange,
  label,
}: {
  checked: boolean
  onChange: (value: boolean) => void
  label: string
}) {
  return (
    <label className="settings-toggle">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        aria-label={label}
      />
      <span className="settings-toggle-track" aria-hidden="true">
        <span className="settings-toggle-thumb" />
      </span>
    </label>
  )
}

function GdriveSection() {
  return (
    <div className="settings-section-content">
      <h3 className="settings-section-heading">Google Drive</h3>
      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Connection</span>
          <span className="settings-description">
            Connect your Google account to import documents from Drive.
          </span>
        </div>
        <div className="settings-control settings-gdrive-control">
          <GoogleDriveConnect />
        </div>
      </div>
      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Setup guide</span>
          <span className="settings-description">
            Instructions for configuring Google Drive integration.
          </span>
        </div>
        <div className="settings-control">
          <a
            className="settings-link"
            href="/docs/google-drive-setup.md"
            target="_blank"
            rel="noopener noreferrer"
          >
            Open setup guide
          </a>
        </div>
      </div>
    </div>
  )
}

interface TemplatesSectionProps {
  currentProjectId: string | null
  currentDocId: string | null
}

function TemplatesSection({ currentProjectId, currentDocId }: TemplatesSectionProps) {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [applying, setApplying] = useState(false)
  const [message, setMessage] = useState<string | null>(null)

  const handleSelect = useCallback(async (templateId: string) => {
    setSelectedId(templateId)
    if (!currentProjectId || !currentDocId) return
    setApplying(true)
    setMessage(null)
    try {
      await api.applyTemplate(currentProjectId, currentDocId, templateId)
      setMessage('Template applied successfully.')
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Failed to apply template.')
    } finally {
      setApplying(false)
    }
  }, [currentProjectId, currentDocId])

  return (
    <div className="settings-section-content">
      <h3 className="settings-section-heading">Templates</h3>
      {!currentProjectId || !currentDocId ? (
        <p className="settings-description">
          Open a project and document to apply a template.
        </p>
      ) : (
        <p className="settings-description">
          Select a template to apply to the current document.
        </p>
      )}
      <TemplateSelector
        selectedId={selectedId}
        onSelect={handleSelect}
      />
      {applying && <p className="settings-description">Applying template…</p>}
      {message && <p className="settings-description" data-testid="template-apply-message">{message}</p>}
    </div>
  )
}

interface PluginsSectionProps {
  onOpenPlugins?: () => void
  onClose: () => void
}

function PluginsSection({ onOpenPlugins, onClose }: PluginsSectionProps) {
  const handleOpen = useCallback(() => {
    onOpenPlugins?.()
    onClose()
  }, [onOpenPlugins, onClose])
  return (
    <div className="settings-section-content">
      <h3 className="settings-section-heading">Plugins</h3>
      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">
            <Puzzle size={14} aria-hidden="true" /> Plugin manager
          </span>
          <span className="settings-description">
            Browse, install, enable/disable, and configure plugins.
          </span>
        </div>
        <div className="settings-control">
          <button
            type="button"
            className="btn btn-sm settings-reset-btn"
            onClick={handleOpen}
            disabled={!onOpenPlugins}
            aria-label="Open plugin manager"
          >
            <Puzzle size={14} aria-hidden="true" /> Open Plugin Manager
          </button>
        </div>
      </div>
    </div>
  )
}

interface AboutSectionProps {
  version: string
  onShowOnboarding: () => void
  onResetAll: () => void
}

function AboutSection({ version, onShowOnboarding, onResetAll }: AboutSectionProps) {
  return (
    <div className="settings-section-content settings-about">
      <h3 className="settings-section-heading">About</h3>

      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Version</span>
          <span className="settings-description">Jarword web application version.</span>
        </div>
        <div className="settings-control">
          <span className="settings-version" data-testid="settings-version">
            v{version}
          </span>
        </div>
      </div>

      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Resources</span>
          <span className="settings-description">
            Source code, documentation, and support.
          </span>
        </div>
        <div className="settings-control settings-links">
          <a
            className="settings-link"
            href="https://github.com/davidnichols-ops/jarvis-word"
            target="_blank"
            rel="noopener noreferrer"
          >
            GitHub
          </a>
          <a
            className="settings-link"
            href="/docs"
            target="_blank"
            rel="noopener noreferrer"
          >
            Documentation
          </a>
          <a
            className="settings-link"
            href="https://github.com/davidnichols-ops/jarvis-word/issues"
            target="_blank"
            rel="noopener noreferrer"
          >
            Support
          </a>
        </div>
      </div>

      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Onboarding</span>
          <span className="settings-description">
            Replay the first-run wizard to re-learn the basics.
          </span>
        </div>
        <div className="settings-control">
          <button
            type="button"
            className="btn btn-sm settings-reset-btn"
            onClick={onShowOnboarding}
          >
            Show Onboarding Again
          </button>
        </div>
      </div>

      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Cache</span>
          <span className="settings-description">
            API response cache statistics and management.
          </span>
        </div>
        <div className="settings-control">
          <CacheStatsControl />
        </div>
      </div>

      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Offline</span>
          <span className="settings-description">
            Cache all documents for the current project so you can keep
            working without an internet connection.
          </span>
        </div>
        <div className="settings-control">
          <OfflineDownloadControl />
        </div>
      </div>

      <div className="settings-item">
        <div className="settings-label-group">
          <span className="settings-label">Reset</span>
          <span className="settings-description">
            Clear all Jarword preferences from localStorage. This cannot be undone.
          </span>
        </div>
        <div className="settings-control">
          <button
            type="button"
            className="btn btn-sm settings-reset-btn settings-reset-btn-danger"
            onClick={onResetAll}
          >
            <RotateCcw size={14} aria-hidden="true" /> Reset All Settings
          </button>
        </div>
      </div>
    </div>
  )
}

export { ACCENT_COLORS, KEYS }

/** Offline download control — caches all documents for the current project
 *  via the service worker so they're available without a connection. */
function OfflineDownloadControl() {
  const currentProject = useStore((s) => s.currentProject)
  const documents = useStore((s) => s.documents)
  const [status, setStatus] = useState<'idle' | 'caching' | 'done' | 'error'>('idle')
  const [count, setCount] = useState<number | null>(null)

  const handleDownload = useCallback(async () => {
    if (!currentProject) return
    if (!('serviceWorker' in navigator) || !navigator.serviceWorker.controller) {
      setStatus('error')
      return
    }
    setStatus('caching')
    try {
      // Build the list of API URLs to cache: project, documents list, and
      // each individual document + head graph.
      const projectId = currentProject.id
      const urls = [
        `/api/projects/${projectId}`,
        `/api/projects/${projectId}/documents`,
        `/api/projects/${projectId}/graphs/head`,
      ]
      for (const doc of documents) {
        urls.push(`/api/projects/${projectId}/documents/${doc.id}`)
      }
      navigator.serviceWorker.controller.postMessage({
        type: 'CACHE_URLS',
        urls,
      })
      setCount(urls.length)
      setStatus('done')
    } catch {
      setStatus('error')
    }
  }, [currentProject, documents])

  if (!currentProject) {
    return (
      <span className="settings-offline-hint" data-testid="offline-hint">
        Select a project to enable offline caching.
      </span>
    )
  }

  return (
    <div className="settings-offline-control">
      <button
        type="button"
        className="btn btn-sm settings-offline-btn"
        onClick={handleDownload}
        disabled={status === 'caching'}
        aria-label="Download for offline"
        data-testid="offline-download-btn"
      >
        <Download size={14} aria-hidden="true" />
        {status === 'caching' ? 'Caching…' : 'Download for offline'}
      </button>
      {status === 'done' && count !== null && (
        <span className="settings-offline-result" data-testid="offline-result">
          Cached {count} resources
        </span>
      )}
      {status === 'error' && (
        <span className="settings-offline-error" data-testid="offline-error">
          Offline caching unavailable
        </span>
      )}
    </div>
  )
}

/** Cache statistics control — shows hit rate and a clear cache button. */
function CacheStatsControl() {
  const [stats, setStats] = useState(() => cachedApi.getCacheStats())
  const [tick, setTick] = useState(0)

  // Refresh stats when the section is opened or cache is cleared
  useEffect(() => {
    setStats(cachedApi.getCacheStats())
  }, [tick])

  const handleClear = () => {
    cachedApi.clearCache()
    setTick((t) => t + 1)
  }

  const hitRatePct = (stats.hitRate * 100).toFixed(0)
  return (
    <div className="settings-cache-control">
      <span className="settings-cache-stat" data-testid="cache-size">
        {stats.size} entries
      </span>
      <span className="settings-cache-stat" data-testid="cache-hitrate">
        {hitRatePct}% hit rate
      </span>
      <span className="settings-cache-stat" data-testid="cache-requests">
        {stats.requests} requests
      </span>
      <button
        type="button"
        className="btn btn-sm settings-cache-clear"
        onClick={handleClear}
        aria-label="Clear API cache"
      >
        Clear Cache
      </button>
    </div>
  )
}

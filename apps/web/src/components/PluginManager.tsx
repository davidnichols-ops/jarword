/** PluginManager — modal for browsing, installing, and configuring plugins.
 *
 * A tabbed modal with two views: "Installed" (lists installed plugins with
 * enable/disable toggles, config buttons, and uninstall) and "Browse"
 * (lists available plugins from the registry with install buttons). A
 * search box filters plugins by name in both tabs. Each installed plugin
 * can be configured via a per-plugin config form rendered from the
 * plugin's config schema.
 *
 * Closes on Escape, backdrop click, or the X button. Marked aria-modal
 * with role="dialog".
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { X, Search, Settings as SettingsIcon, Trash2, Download, Loader2, CheckCircle, AlertCircle, MinusCircle } from 'lucide-react'
import {
  type InstalledPlugin,
  type RegistryPlugin,
  type PluginConfigField,
  listPlugins,
  listRegistry,
  installPlugin,
  uninstallPlugin,
  togglePlugin,
  configurePlugin,
} from '../api/plugins'

/** Tab ids for the plugin manager. */
type TabId = 'installed' | 'browse'

export interface PluginManagerProps {
  /** Whether the modal is currently open. */
  open: boolean
  /** Called when the modal should close (Escape, backdrop, X). */
  onClose: () => void
}

export function PluginManager({ open, onClose }: PluginManagerProps) {
  const [tab, setTab] = useState<TabId>('installed')
  const [search, setSearch] = useState('')
  const [installed, setInstalled] = useState<InstalledPlugin[]>([])
  const [registry, setRegistry] = useState<RegistryPlugin[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [configPlugin, setConfigPlugin] = useState<InstalledPlugin | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)

  const dialogRef = useRef<HTMLDivElement>(null)
  const closeBtnRef = useRef<HTMLButtonElement>(null)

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

  // Lock body scroll while open.
  useEffect(() => {
    if (!open) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = prev
    }
  }, [open])

  // Reset state + load data when the modal opens.
  useEffect(() => {
    if (!open) return
    setTab('installed')
    setSearch('')
    setError(null)
    setConfigPlugin(null)
    setBusyId(null)
    requestAnimationFrame(() => closeBtnRef.current?.focus())
    void loadAll()
  }, [open])

  /** Load installed plugins and registry in parallel. */
  const loadAll = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [installedData, registryData] = await Promise.all([
        listPlugins(),
        listRegistry().catch(() => ({ plugins: [] })),
      ])
      setInstalled(installedData.plugins)
      setRegistry(registryData.plugins)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load plugins')
    } finally {
      setLoading(false)
    }
  }, [])

  /** Reload only the installed list (after install/uninstall/toggle). */
  const reloadInstalled = useCallback(async () => {
    try {
      const data = await listPlugins()
      setInstalled(data.plugins)
      // Also refresh registry so installed flags stay in sync.
      const reg = await listRegistry().catch(() => ({ plugins: [] }))
      setRegistry(reg.plugins)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to reload plugins')
    }
  }, [])

  /** Toggle a plugin's enabled state. */
  const handleToggle = useCallback(
    async (plugin: InstalledPlugin, enabled: boolean) => {
      setBusyId(plugin.id)
      setError(null)
      try {
        const updated = await togglePlugin(plugin.id, enabled)
        setInstalled((prev) => prev.map((p) => (p.id === plugin.id ? updated : p)))
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to toggle plugin')
      } finally {
        setBusyId(null)
      }
    },
    [],
  )

  /** Install a plugin from the registry. */
  const handleInstall = useCallback(
    async (plugin: RegistryPlugin) => {
      setBusyId(plugin.id)
      setError(null)
      try {
        await installPlugin(plugin.id)
        await reloadInstalled()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to install plugin')
      } finally {
        setBusyId(null)
      }
    },
    [reloadInstalled],
  )

  /** Uninstall an installed plugin. */
  const handleUninstall = useCallback(
    async (plugin: InstalledPlugin) => {
      setBusyId(plugin.id)
      setError(null)
      try {
        await uninstallPlugin(plugin.id)
        await reloadInstalled()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to uninstall plugin')
      } finally {
        setBusyId(null)
      }
    },
    [reloadInstalled],
  )

  /** Save a plugin's configuration. */
  const handleSaveConfig = useCallback(
    async (plugin: InstalledPlugin, config: Record<string, unknown>) => {
      setBusyId(plugin.id)
      setError(null)
      try {
        const updated = await configurePlugin(plugin.id, config)
        setInstalled((prev) => prev.map((p) => (p.id === plugin.id ? updated : p)))
        setConfigPlugin(null)
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to save configuration')
      } finally {
        setBusyId(null)
      }
    },
    [],
  )

  if (!open) return null

  const searchLower = search.trim().toLowerCase()
  const filteredInstalled = searchLower
    ? installed.filter((p) => p.name.toLowerCase().includes(searchLower))
    : installed
  const filteredRegistry = searchLower
    ? registry.filter((p) => p.name.toLowerCase().includes(searchLower))
    : registry

  return (
    <div
      className="plugin-manager-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Plugin manager"
      onClick={onClose}
    >
      <div
        className="plugin-manager"
        ref={dialogRef}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="plugin-manager-header">
          <h2 className="plugin-manager-title">Plugins</h2>
          <button
            ref={closeBtnRef}
            type="button"
            className="plugin-manager-close"
            onClick={onClose}
            aria-label="Close plugin manager"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <div className="plugin-manager-toolbar">
          <div className="plugin-manager-tabs" role="tablist" aria-label="Plugin views">
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'installed'}
              className={`plugin-manager-tab ${tab === 'installed' ? 'active' : ''}`}
              onClick={() => setTab('installed')}
            >
              Installed
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'browse'}
              className={`plugin-manager-tab ${tab === 'browse' ? 'active' : ''}`}
              onClick={() => setTab('browse')}
            >
              Browse
            </button>
          </div>

          <div className="plugin-manager-search">
            <Search size={14} aria-hidden="true" />
            <input
              type="text"
              className="plugin-manager-search-input"
              placeholder="Search plugins…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              aria-label="Search plugins"
            />
          </div>
        </div>

        {error && (
          <div className="plugin-manager-error" role="alert" data-testid="plugin-error">
            {error}
          </div>
        )}

        <div className="plugin-manager-body">
          {loading ? (
            <div className="plugin-manager-loading" data-testid="plugin-loading">
              <Loader2 size={20} className="spin" aria-hidden="true" />
              <span>Loading plugins…</span>
            </div>
          ) : configPlugin ? (
            <PluginConfigForm
              plugin={configPlugin}
              onSave={(config) => handleSaveConfig(configPlugin, config)}
              onCancel={() => setConfigPlugin(null)}
              saving={busyId === configPlugin.id}
            />
          ) : tab === 'installed' ? (
            <InstalledList
              plugins={filteredInstalled}
              busyId={busyId}
              onToggle={handleToggle}
              onUninstall={handleUninstall}
              onConfigure={(p) => setConfigPlugin(p)}
            />
          ) : (
            <BrowseList
              plugins={filteredRegistry}
              busyId={busyId}
              onInstall={handleInstall}
            />
          )}
        </div>
      </div>
    </div>
  )
}

// ─── Status badge ────────────────────────────────────────────────────────

function StatusBadge({ status }: { status: InstalledPlugin['status'] }) {
  if (status === 'active') {
    return (
      <span className="plugin-status plugin-status-active" title="Active">
        <CheckCircle size={12} aria-hidden="true" /> Active
      </span>
    )
  }
  if (status === 'error') {
    return (
      <span className="plugin-status plugin-status-error" title="Error">
        <AlertCircle size={12} aria-hidden="true" /> Error
      </span>
    )
  }
  return (
    <span className="plugin-status plugin-status-inactive" title="Inactive">
      <MinusCircle size={12} aria-hidden="true" /> Inactive
    </span>
  )
}

// ─── Installed list ──────────────────────────────────────────────────────

interface InstalledListProps {
  plugins: InstalledPlugin[]
  busyId: string | null
  onToggle: (plugin: InstalledPlugin, enabled: boolean) => void
  onUninstall: (plugin: InstalledPlugin) => void
  onConfigure: (plugin: InstalledPlugin) => void
}

function InstalledList({ plugins, busyId, onToggle, onUninstall, onConfigure }: InstalledListProps) {
  if (plugins.length === 0) {
    return (
      <p className="plugin-manager-empty" data-testid="plugin-empty">
        No plugins installed. Switch to the Browse tab to install one.
      </p>
    )
  }
  return (
    <ul className="plugin-list" data-testid="plugin-installed-list">
      {plugins.map((plugin) => (
        <li key={plugin.id} className="plugin-card" data-testid={`plugin-card-${plugin.id}`}>
          <div className="plugin-card-info">
            <div className="plugin-card-header">
              <span className="plugin-card-name">{plugin.name}</span>
              <StatusBadge status={plugin.status} />
            </div>
            <p className="plugin-card-description">{plugin.description}</p>
            <div className="plugin-card-meta">
              <span className="plugin-card-version">v{plugin.version}</span>
              <span className="plugin-card-author">{plugin.author}</span>
            </div>
            {plugin.status === 'error' && plugin.error && (
              <p className="plugin-card-error" data-testid={`plugin-error-msg-${plugin.id}`}>
                {plugin.error}
              </p>
            )}
          </div>
          <div className="plugin-card-actions">
            <label className="plugin-toggle">
              <input
                type="checkbox"
                checked={plugin.enabled}
                onChange={(e) => onToggle(plugin, e.target.checked)}
                disabled={busyId === plugin.id}
                aria-label={`Enable ${plugin.name}`}
              />
              <span className="plugin-toggle-track" aria-hidden="true">
                <span className="plugin-toggle-thumb" />
              </span>
            </label>
            <button
              type="button"
              className="btn btn-sm plugin-card-btn"
              onClick={() => onConfigure(plugin)}
              disabled={busyId === plugin.id}
              aria-label={`Configure ${plugin.name}`}
            >
              <SettingsIcon size={14} aria-hidden="true" />
              <span>Settings</span>
            </button>
            <button
              type="button"
              className="btn btn-sm plugin-card-btn plugin-card-btn-danger"
              onClick={() => onUninstall(plugin)}
              disabled={busyId === plugin.id}
              aria-label={`Uninstall ${plugin.name}`}
            >
              <Trash2 size={14} aria-hidden="true" />
              <span>Uninstall</span>
            </button>
          </div>
        </li>
      ))}
    </ul>
  )
}

// ─── Browse list ─────────────────────────────────────────────────────────

interface BrowseListProps {
  plugins: RegistryPlugin[]
  busyId: string | null
  onInstall: (plugin: RegistryPlugin) => void
}

function BrowseList({ plugins, busyId, onInstall }: BrowseListProps) {
  if (plugins.length === 0) {
    return (
      <p className="plugin-manager-empty" data-testid="plugin-registry-empty">
        No plugins available in the registry.
      </p>
    )
  }
  return (
    <ul className="plugin-list" data-testid="plugin-browse-list">
      {plugins.map((plugin) => (
        <li key={plugin.id} className="plugin-card" data-testid={`registry-card-${plugin.id}`}>
          <div className="plugin-card-info">
            <div className="plugin-card-header">
              <span className="plugin-card-name">{plugin.name}</span>
              {plugin.installed && (
                <span className="plugin-status plugin-status-installed" title="Installed">
                  <CheckCircle size={12} aria-hidden="true" /> Installed
                </span>
              )}
            </div>
            <p className="plugin-card-description">{plugin.description}</p>
            <div className="plugin-card-meta">
              <span className="plugin-card-version">v{plugin.version}</span>
              <span className="plugin-card-author">{plugin.author}</span>
              {plugin.homepage && (
                <a
                  className="plugin-card-link"
                  href={plugin.homepage}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Homepage
                </a>
              )}
            </div>
          </div>
          <div className="plugin-card-actions">
            <button
              type="button"
              className="btn btn-sm plugin-card-btn"
              onClick={() => onInstall(plugin)}
              disabled={plugin.installed || busyId === plugin.id}
              aria-label={`Install ${plugin.name}`}
            >
              <Download size={14} aria-hidden="true" />
              <span>{plugin.installed ? 'Installed' : 'Install'}</span>
            </button>
          </div>
        </li>
      ))}
    </ul>
  )
}

// ─── Config form ─────────────────────────────────────────────────────────

interface PluginConfigFormProps {
  plugin: InstalledPlugin
  onSave: (config: Record<string, unknown>) => void
  onCancel: () => void
  saving: boolean
}

function PluginConfigForm({ plugin, onSave, onCancel, saving }: PluginConfigFormProps) {
  const schema = plugin.config_schema ?? []
  const [values, setValues] = useState<Record<string, unknown>>(() => {
    const initial: Record<string, unknown> = {}
    for (const field of schema) {
      initial[field.key] = plugin.config[field.key] ?? field.default ?? null
    }
    return initial
  })

  const handleChange = useCallback((key: string, value: unknown) => {
    setValues((prev) => ({ ...prev, [key]: value }))
  }, [])

  const handleSubmit = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault()
      onSave(values)
    },
    [onSave, values],
  )

  if (schema.length === 0) {
    return (
      <div className="plugin-config" data-testid="plugin-config-form">
        <div className="plugin-config-header">
          <h3 className="plugin-config-title">{plugin.name} Settings</h3>
          <button
            type="button"
            className="btn btn-sm"
            onClick={onCancel}
            aria-label="Back to plugin list"
          >
            Back
          </button>
        </div>
        <p className="plugin-manager-empty">
          This plugin has no configurable options.
        </p>
      </div>
    )
  }

  return (
    <form className="plugin-config" onSubmit={handleSubmit} data-testid="plugin-config-form">
      <div className="plugin-config-header">
        <h3 className="plugin-config-title">{plugin.name} Settings</h3>
        <button
          type="button"
          className="btn btn-sm"
          onClick={onCancel}
          aria-label="Back to plugin list"
        >
          Back
        </button>
      </div>
      {schema.map((field) => (
        <ConfigField
          key={field.key}
          field={field}
          value={values[field.key]}
          onChange={(v) => handleChange(field.key, v)}
        />
      ))}
      <div className="plugin-config-actions">
        <button type="submit" className="btn btn-sm" disabled={saving} aria-label="Save configuration">
          {saving ? 'Saving…' : 'Save'}
        </button>
        <button type="button" className="btn btn-sm" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  )
}

/** Render a single config field based on its type. */
function ConfigField({
  field,
  value,
  onChange,
}: {
  field: PluginConfigField
  value: unknown
  onChange: (value: unknown) => void
}) {
  const fieldId = `plugin-config-${field.key}`
  if (field.type === 'boolean') {
    return (
      <div className="plugin-config-field">
        <label className="plugin-config-label" htmlFor={fieldId}>
          {field.label}
        </label>
        <label className="plugin-toggle">
          <input
            id={fieldId}
            type="checkbox"
            checked={Boolean(value)}
            onChange={(e) => onChange(e.target.checked)}
          />
          <span className="plugin-toggle-track" aria-hidden="true">
            <span className="plugin-toggle-thumb" />
          </span>
        </label>
        {field.help && <p className="plugin-config-help">{field.help}</p>}
      </div>
    )
  }
  if (field.type === 'select') {
    return (
      <div className="plugin-config-field">
        <label className="plugin-config-label" htmlFor={fieldId}>
          {field.label}
        </label>
        <select
          id={fieldId}
          className="plugin-config-select"
          value={String(value ?? '')}
          onChange={(e) => onChange(e.target.value)}
        >
          {(field.options ?? []).map((opt) => (
            <option key={opt} value={opt}>
              {opt}
            </option>
          ))}
        </select>
        {field.help && <p className="plugin-config-help">{field.help}</p>}
      </div>
    )
  }
  if (field.type === 'number') {
    return (
      <div className="plugin-config-field">
        <label className="plugin-config-label" htmlFor={fieldId}>
          {field.label}
        </label>
        <input
          id={fieldId}
          type="number"
          className="plugin-config-input"
          value={value === null || value === undefined ? '' : Number(value)}
          onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))}
        />
        {field.help && <p className="plugin-config-help">{field.help}</p>}
      </div>
    )
  }
  // string (default)
  return (
    <div className="plugin-config-field">
      <label className="plugin-config-label" htmlFor={fieldId}>
        {field.label}
      </label>
      <input
        id={fieldId}
        type="text"
        className="plugin-config-input"
        value={String(value ?? '')}
        onChange={(e) => onChange(e.target.value)}
      />
      {field.help && <p className="plugin-config-help">{field.help}</p>}
    </div>
  )
}

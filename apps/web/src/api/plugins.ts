/** Plugin API client — talks to the Jarword FastAPI server plugin endpoints.
 *
 * Provides typed functions for listing, installing, uninstalling,
 * toggling, and configuring plugins, plus browsing the plugin registry.
 */

const API_BASE = '/api'

/** Runtime status of an installed plugin. */
export type PluginStatus = 'active' | 'inactive' | 'error'

/** An installed plugin as returned by `GET /plugins`. */
export interface InstalledPlugin {
  /** Unique plugin identifier. */
  id: string
  /** Human-readable plugin name. */
  name: string
  /** Short description of what the plugin does. */
  description: string
  /** Semantic version string (e.g. "1.2.0"). */
  version: string
  /** Plugin author or maintainer. */
  author: string
  /** Whether the plugin is currently enabled. */
  enabled: boolean
  /** Runtime status: active, inactive, or error. */
  status: PluginStatus
  /** Optional error message when status is "error". */
  error?: string | null
  /** Current configuration values (key/value pairs). */
  config: Record<string, unknown>
  /** Schema describing the configurable options. */
  config_schema?: PluginConfigField[]
}

/** A plugin available in the registry (`GET /plugins/registry`). */
export interface RegistryPlugin {
  /** Unique plugin identifier. */
  id: string
  /** Human-readable plugin name. */
  name: string
  /** Short description of what the plugin does. */
  description: string
  /** Semantic version string. */
  version: string
  /** Plugin author or maintainer. */
  author: string
  /** Whether the plugin is already installed locally. */
  installed: boolean
  /** Optional homepage or documentation URL. */
  homepage?: string
}

/** A single configurable field for a plugin. */
export interface PluginConfigField {
  /** Field key (matches a key in the plugin's config object). */
  key: string
  /** Human-readable label. */
  label: string
  /** Field type: string, number, boolean, or select. */
  type: 'string' | 'number' | 'boolean' | 'select'
  /** Default value when unset. */
  default?: unknown
  /** Options for select-type fields. */
  options?: string[]
  /** Short help text shown beneath the field. */
  help?: string
}

/** Response shape for `listPlugins()`. */
export interface ListPluginsResponse {
  plugins: InstalledPlugin[]
}

/** Response shape for `listRegistry()`. */
export interface ListRegistryResponse {
  plugins: RegistryPlugin[]
}

/** Body for `togglePlugin` / `configurePlugin` (PATCH). */
export interface PluginPatchBody {
  enabled?: boolean
  config?: Record<string, unknown>
}

async function fetchJSON<T>(url: string, options?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!resp.ok) {
    const error = await resp.json().catch(() => ({ detail: resp.statusText }))
    throw new Error(error.detail || `HTTP ${resp.status}`)
  }
  return resp.json()
}

/** List all installed plugins. */
export async function listPlugins(): Promise<ListPluginsResponse> {
  return fetchJSON<ListPluginsResponse>('/plugins')
}

/** List available plugins from the registry. */
export async function listRegistry(): Promise<ListRegistryResponse> {
  return fetchJSON<ListRegistryResponse>('/plugins/registry')
}

/** Install a plugin from the registry by id. */
export async function installPlugin(id: string): Promise<InstalledPlugin> {
  return fetchJSON<InstalledPlugin>(`/plugins/${encodeURIComponent(id)}/install`, {
    method: 'POST',
  })
}

/** Uninstall a plugin by id. */
export async function uninstallPlugin(id: string): Promise<{ uninstalled: boolean; id: string }> {
  return fetchJSON<{ uninstalled: boolean; id: string }>(`/plugins/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  })
}

/** Toggle a plugin's enabled state. */
export async function togglePlugin(id: string, enabled: boolean): Promise<InstalledPlugin> {
  return fetchJSON<InstalledPlugin>(`/plugins/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify({ enabled }),
  })
}

/** Update a plugin's configuration. */
export async function configurePlugin(
  id: string,
  config: Record<string, unknown>,
): Promise<InstalledPlugin> {
  return fetchJSON<InstalledPlugin>(`/plugins/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify({ config }),
  })
}

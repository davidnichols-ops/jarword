/** Tests for PluginManager — plugin browsing, install, toggle, and config modal. */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { PluginManager } from './PluginManager'
import * as pluginsApi from '../api/plugins'

// Mock the plugin API module.
vi.mock('../api/plugins', () => ({
  listPlugins: vi.fn(),
  listRegistry: vi.fn(),
  installPlugin: vi.fn(),
  uninstallPlugin: vi.fn(),
  togglePlugin: vi.fn(),
  configurePlugin: vi.fn(),
}))

const INSTALLED_PLUGINS = [
  {
    id: 'cognitive-summary',
    name: 'Cognitive Summary',
    description: 'Generates a natural-language summary of the current CogGraph.',
    version: '1.0.0',
    author: 'Jarword Team',
    enabled: false,
    status: 'inactive' as const,
    error: null,
    config: { max_sentences: 5, style: 'concise' },
    config_schema: [
      { key: 'max_sentences', label: 'Max sentences', type: 'number' as const, default: 5 },
      { key: 'style', label: 'Summary style', type: 'select' as const, default: 'concise', options: ['concise', 'detailed', 'bullet'] },
    ],
  },
  {
    id: 'auto-tag',
    name: 'Auto Tagger',
    description: 'Automatically tags nodes with semantic labels based on content.',
    version: '0.3.1',
    author: 'Jarword Team',
    enabled: true,
    status: 'active' as const,
    error: null,
    config: { confidence_threshold: 0.7, auto_apply: false },
    config_schema: [
      { key: 'confidence_threshold', label: 'Confidence threshold', type: 'number' as const, default: 0.7 },
      { key: 'auto_apply', label: 'Auto-apply tags', type: 'boolean' as const, default: false },
    ],
  },
]

const REGISTRY_PLUGINS = [
  {
    id: 'cognitive-summary',
    name: 'Cognitive Summary',
    description: 'Generates a natural-language summary of the current CogGraph.',
    version: '1.0.0',
    author: 'Jarword Team',
    installed: true,
  },
  {
    id: 'auto-tag',
    name: 'Auto Tagger',
    description: 'Automatically tags nodes with semantic labels based on content.',
    version: '0.3.1',
    author: 'Jarword Team',
    installed: true,
  },
  {
    id: 'graph-viz-plus',
    name: 'GraphViz Plus',
    description: 'Enhanced graph visualisation with layout algorithms and themes.',
    version: '2.1.0',
    author: 'Community',
    installed: false,
    homepage: 'https://example.com/graphviz-plus',
  },
  {
    id: 'export-bundle',
    name: 'Export Bundle',
    description: 'Batch-export graphs to multiple formats in one operation.',
    version: '1.2.0',
    author: 'Jarword Team',
    installed: false,
  },
]

describe('PluginManager', () => {
  beforeEach(() => {
    vi.mocked(pluginsApi.listPlugins).mockResolvedValue({ plugins: INSTALLED_PLUGINS })
    vi.mocked(pluginsApi.listRegistry).mockResolvedValue({ plugins: REGISTRY_PLUGINS })
    vi.mocked(pluginsApi.installPlugin).mockResolvedValue(INSTALLED_PLUGINS[0])
    vi.mocked(pluginsApi.uninstallPlugin).mockResolvedValue({ uninstalled: true, id: 'cognitive-summary' })
    vi.mocked(pluginsApi.togglePlugin).mockImplementation(async (id, enabled) => ({
      ...INSTALLED_PLUGINS.find((p) => p.id === id)!,
      enabled,
      status: enabled ? 'active' : 'inactive',
    }))
    vi.mocked(pluginsApi.configurePlugin).mockImplementation(async (id, config) => ({
      ...INSTALLED_PLUGINS.find((p) => p.id === id)!,
      config,
    }))
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders nothing when open is false', () => {
    render(<PluginManager open={false} onClose={() => {}} />)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('renders the dialog when open is true', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByText('Plugins')).toBeInTheDocument()
  })

  it('has aria-modal="true" on the dialog', () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-modal', 'true')
  })

  it('closes on Escape key', () => {
    const onClose = vi.fn()
    render(<PluginManager open={true} onClose={onClose} />)
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(onClose).toHaveBeenCalled()
  })

  it('closes on X button click', () => {
    const onClose = vi.fn()
    render(<PluginManager open={true} onClose={onClose} />)
    fireEvent.click(screen.getByLabelText('Close plugin manager'))
    expect(onClose).toHaveBeenCalled()
  })

  it('closes on backdrop click', () => {
    const onClose = vi.fn()
    render(<PluginManager open={true} onClose={onClose} />)
    fireEvent.click(screen.getByRole('dialog'))
    expect(onClose).toHaveBeenCalled()
  })

  // ─── Listing plugins ────────────────────────────────────────────────

  it('loads and lists installed plugins on open', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-installed-list')).toBeInTheDocument()
    })
    expect(screen.getByTestId('plugin-card-cognitive-summary')).toBeInTheDocument()
    expect(screen.getByTestId('plugin-card-auto-tag')).toBeInTheDocument()
    expect(pluginsApi.listPlugins).toHaveBeenCalled()
  })

  it('shows plugin name, version, and author for each installed plugin', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-card-cognitive-summary')).toBeInTheDocument()
    })
    expect(screen.getByText('Cognitive Summary')).toBeInTheDocument()
    expect(screen.getByText('v1.0.0')).toBeInTheDocument()
    // "Jarword Team" appears for both plugins — assert at least one match.
    expect(screen.getAllByText('Jarword Team').length).toBeGreaterThanOrEqual(1)
  })

  it('shows status badges (active/inactive)', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-card-cognitive-summary')).toBeInTheDocument()
    })
    // cognitive-summary is inactive
    expect(screen.getByText('Inactive')).toBeInTheDocument()
    // auto-tag is active
    expect(screen.getByText('Active')).toBeInTheDocument()
  })

  it('shows empty message when no plugins are installed', async () => {
    vi.mocked(pluginsApi.listPlugins).mockResolvedValue({ plugins: [] })
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-empty')).toBeInTheDocument()
    })
  })

  // ─── Toggling enable/disable ────────────────────────────────────────

  it('toggles a plugin from disabled to enabled', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-card-cognitive-summary')).toBeInTheDocument()
    })
    const toggle = screen.getByLabelText('Enable Cognitive Summary') as HTMLInputElement
    expect(toggle.checked).toBe(false)
    fireEvent.click(toggle)
    await waitFor(() => {
      expect(pluginsApi.togglePlugin).toHaveBeenCalledWith('cognitive-summary', true)
    })
  })

  it('toggles a plugin from enabled to disabled', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-card-auto-tag')).toBeInTheDocument()
    })
    const toggle = screen.getByLabelText('Enable Auto Tagger') as HTMLInputElement
    expect(toggle.checked).toBe(true)
    fireEvent.click(toggle)
    await waitFor(() => {
      expect(pluginsApi.togglePlugin).toHaveBeenCalledWith('auto-tag', false)
    })
  })

  // ─── Install / uninstall flow ───────────────────────────────────────

  it('switches to the Browse tab and shows registry plugins', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-installed-list')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('tab', { name: 'Browse' }))
    await waitFor(() => {
      expect(screen.getByTestId('plugin-browse-list')).toBeInTheDocument()
    })
    expect(screen.getByTestId('registry-card-graph-viz-plus')).toBeInTheDocument()
    expect(screen.getByTestId('registry-card-export-bundle')).toBeInTheDocument()
  })

  it('installs a plugin from the browse tab', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-installed-list')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('tab', { name: 'Browse' }))
    await waitFor(() => {
      expect(screen.getByTestId('registry-card-graph-viz-plus')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByLabelText('Install GraphViz Plus'))
    await waitFor(() => {
      expect(pluginsApi.installPlugin).toHaveBeenCalledWith('graph-viz-plus')
    })
  })

  it('disables the install button for already-installed plugins', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-installed-list')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('tab', { name: 'Browse' }))
    await waitFor(() => {
      expect(screen.getByTestId('registry-card-cognitive-summary')).toBeInTheDocument()
    })
    const installBtn = screen.getByLabelText('Install Cognitive Summary') as HTMLButtonElement
    expect(installBtn.disabled).toBe(true)
  })

  it('uninstalls an installed plugin', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-card-cognitive-summary')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByLabelText('Uninstall Cognitive Summary'))
    await waitFor(() => {
      expect(pluginsApi.uninstallPlugin).toHaveBeenCalledWith('cognitive-summary')
    })
  })

  // ─── Search filtering ───────────────────────────────────────────────

  it('filters installed plugins by name', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-card-cognitive-summary')).toBeInTheDocument()
      expect(screen.getByTestId('plugin-card-auto-tag')).toBeInTheDocument()
    })
    fireEvent.change(screen.getByLabelText('Search plugins'), { target: { value: 'cognitive' } })
    expect(screen.getByTestId('plugin-card-cognitive-summary')).toBeInTheDocument()
    expect(screen.queryByTestId('plugin-card-auto-tag')).not.toBeInTheDocument()
  })

  it('filters registry plugins by name in browse tab', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-installed-list')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('tab', { name: 'Browse' }))
    await waitFor(() => {
      expect(screen.getByTestId('registry-card-graph-viz-plus')).toBeInTheDocument()
    })
    fireEvent.change(screen.getByLabelText('Search plugins'), { target: { value: 'graph' } })
    expect(screen.getByTestId('registry-card-graph-viz-plus')).toBeInTheDocument()
    expect(screen.queryByTestId('registry-card-export-bundle')).not.toBeInTheDocument()
  })

  it('shows empty message when search has no matches', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-installed-list')).toBeInTheDocument()
    })
    fireEvent.change(screen.getByLabelText('Search plugins'), { target: { value: 'zzzzz' } })
    expect(screen.getByTestId('plugin-empty')).toBeInTheDocument()
  })

  // ─── Tab switching ──────────────────────────────────────────────────

  it('defaults to the Installed tab', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-installed-list')).toBeInTheDocument()
    })
    const installedTab = screen.getByRole('tab', { name: 'Installed' })
    expect(installedTab).toHaveAttribute('aria-selected', 'true')
  })

  it('switches back to Installed from Browse', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-installed-list')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('tab', { name: 'Browse' }))
    await waitFor(() => {
      expect(screen.getByTestId('plugin-browse-list')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('tab', { name: 'Installed' }))
    await waitFor(() => {
      expect(screen.getByTestId('plugin-installed-list')).toBeInTheDocument()
    })
  })

  // ─── Config form ────────────────────────────────────────────────────

  it('opens the config form when Settings is clicked', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-card-cognitive-summary')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByLabelText('Configure Cognitive Summary'))
    await waitFor(() => {
      expect(screen.getByTestId('plugin-config-form')).toBeInTheDocument()
    })
    expect(screen.getByText('Cognitive Summary Settings')).toBeInTheDocument()
  })

  it('saves the configuration via configurePlugin', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-card-cognitive-summary')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByLabelText('Configure Cognitive Summary'))
    await waitFor(() => {
      expect(screen.getByTestId('plugin-config-form')).toBeInTheDocument()
    })
    // Change the max_sentences field.
    const numberInput = screen.getByLabelText('Max sentences') as HTMLInputElement
    fireEvent.change(numberInput, { target: { value: '10' } })
    // Submit the form.
    fireEvent.click(screen.getByLabelText('Save configuration'))
    await waitFor(() => {
      expect(pluginsApi.configurePlugin).toHaveBeenCalledWith(
        'cognitive-summary',
        expect.objectContaining({ max_sentences: 10 }),
      )
    })
  })

  it('returns to the plugin list when Back is clicked in config form', async () => {
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-card-cognitive-summary')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByLabelText('Configure Cognitive Summary'))
    await waitFor(() => {
      expect(screen.getByTestId('plugin-config-form')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByLabelText('Back to plugin list'))
    await waitFor(() => {
      expect(screen.getByTestId('plugin-installed-list')).toBeInTheDocument()
    })
  })

  it('shows a no-options message for plugins without a config schema', async () => {
    const noSchemaPlugin = {
      ...INSTALLED_PLUGINS[1],
      id: 'no-config',
      name: 'No Config Plugin',
      config_schema: [],
    }
    vi.mocked(pluginsApi.listPlugins).mockResolvedValue({ plugins: [noSchemaPlugin] })
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-card-no-config')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByLabelText('Configure No Config Plugin'))
    await waitFor(() => {
      expect(screen.getByTestId('plugin-config-form')).toBeInTheDocument()
    })
    expect(screen.getByText(/no configurable options/i)).toBeInTheDocument()
  })

  // ─── Error handling ─────────────────────────────────────────────────

  it('shows an error message when loading plugins fails', async () => {
    vi.mocked(pluginsApi.listPlugins).mockRejectedValueOnce(new Error('Network error'))
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-error')).toHaveTextContent('Network error')
    })
  })

  it('shows an error when install fails', async () => {
    vi.mocked(pluginsApi.installPlugin).mockRejectedValueOnce(new Error('Install failed'))
    render(<PluginManager open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(screen.getByTestId('plugin-installed-list')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('tab', { name: 'Browse' }))
    await waitFor(() => {
      expect(screen.getByTestId('registry-card-graph-viz-plus')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByLabelText('Install GraphViz Plus'))
    await waitFor(() => {
      expect(screen.getByTestId('plugin-error')).toHaveTextContent('Install failed')
    })
  })
})

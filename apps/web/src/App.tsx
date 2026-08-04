/** App — main Jarword UI.
 *
 * Three-pane resizable layout: Sidebar | Main | Right Panel.
 * The view switcher controls which primary view is shown in the main pane.
 * Progressive disclosure hides advanced features for beginner users.
 * Undo/redo navigates the graph version timeline.
 */

import { lazy, Suspense, useEffect, useState } from 'react'
import { Settings as SettingsIcon, Puzzle as PuzzleIcon } from 'lucide-react'
import { useStore } from './store'
import { ThemeProvider } from './hooks/useTheme'
import { Sidebar } from './components/Sidebar'
import { IngestPanel } from './components/IngestPanel'
import { DocumentEditor } from './components/DocumentEditor'
import { GraphPane } from './components/GraphPane'
import { RightPanel } from './components/RightPanel'
import { CommandPalette } from './components/CommandPalette'
import { GlobalSearch } from './components/GlobalSearch'
import { ViewSwitcher } from './components/ViewSwitcher'
import { UndoRedoBar } from './components/UndoRedoBar'
import { VersionDiffViewer } from './components/VersionDiffViewer'
import { UserLevel } from './components/UserLevel'
import { ThemeToggle } from './components/ThemeToggle'
import { SplitLayout } from './components/SplitLayout'
import { SettingsModal } from './components/SettingsModal'
import { ExportDialog } from './components/ExportDialog'
import { PluginManager } from './components/PluginManager'
import { ErrorBoundary } from './components/ErrorBoundary'
import { ToastContainer } from './components/Toast'
import { OfflineIndicator } from './components/OfflineIndicator'
import { MobileTabBar } from './components/MobileTabBar'
import { useViewport } from './hooks/useViewport'
import { isOnboarded, resetOnboarding } from './lib/onboarding'
import './App.css'

// Heavy components are lazy-loaded so their vendor deps (Fortune-sheet,
// React Flow, etc.) are only fetched when actually needed.
const GridSurface = lazy(() =>
  import('./components/GridSurface').then((m) => ({ default: m.GridSurface })),
)
const CanvasSurface = lazy(() =>
  import('./components/CanvasSurface').then((m) => ({ default: m.CanvasSurface })),
)
const GoogleDriveImport = lazy(() =>
  import('./components/GoogleDriveImport').then((m) => ({ default: m.GoogleDriveImport })),
)
const OnboardingWizard = lazy(() =>
  import('./components/OnboardingWizard').then((m) => ({ default: m.OnboardingWizard })),
)
const KeyboardShortcuts = lazy(() =>
  import('./components/KeyboardShortcuts').then((m) => ({ default: m.KeyboardShortcuts })),
)

/** Shared Suspense fallback for lazy-loaded surfaces. */
const LazyFallback = () => <div className="lazy-fallback" role="status" aria-label="Loading">Loading…</div>

export default function App() {
  const {
    loadProjects,
    error,
    clearError,
    currentProject,
    refreshGraph,
    loading,
    view,
  } = useStore()

  const [showGdriveImport, setShowGdriveImport] = useState(false)
  const [showOnboarding, setShowOnboarding] = useState(false)
  const [showSettings, setShowSettings] = useState(false)
  const [showExport, setShowExport] = useState(false)
  const [showPlugins, setShowPlugins] = useState(false)
  const [showVersionDiff, setShowVersionDiff] = useState(false)
  const viewport = useViewport()

  useEffect(() => {
    loadProjects()
    // Show the first-run onboarding wizard unless already completed.
    if (!isOnboarded()) {
      setShowOnboarding(true)
    }
  }, [loadProjects])

  // Listen for the command palette's "Open Settings" event.
  useEffect(() => {
    const handler = () => setShowSettings(true)
    window.addEventListener('jarword:open-settings', handler)
    return () => window.removeEventListener('jarword:open-settings', handler)
  }, [])

  // Listen for the command palette's "Export graph…" event.
  useEffect(() => {
    const handler = () => setShowExport(true)
    window.addEventListener('jarword:open-export-dialog', handler)
    return () => window.removeEventListener('jarword:open-export-dialog', handler)
  }, [])

  // Listen for the "Open plugin manager" event.
  useEffect(() => {
    const handler = () => setShowPlugins(true)
    window.addEventListener('jarword:open-plugins', handler)
    return () => window.removeEventListener('jarword:open-plugins', handler)
  }, [])

  // Listen for the command palette's "Compare graph versions…" event.
  useEffect(() => {
    const handler = () => setShowVersionDiff(true)
    window.addEventListener('jarword:open-version-diff', handler)
    return () => window.removeEventListener('jarword:open-version-diff', handler)
  }, [])

  // Listen for the command palette's "Import from Google Drive" event.
  useEffect(() => {
    const handler = () => setShowGdriveImport(true)
    window.addEventListener('jarword:open-google-drive', handler)
    return () => window.removeEventListener('jarword:open-google-drive', handler)
  }, [])

  // Cmd+D / Ctrl+D opens the version diff viewer.
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'd') {
        e.preventDefault()
        setShowVersionDiff(true)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [])

  /** Re-trigger the onboarding wizard (used by the settings/UserLevel menu). */
  const showOnboardingAgain = () => {
    resetOnboarding()
    setShowOnboarding(true)
  }

  // ── Sidebar pane: project selector + document tree + import ──
  const sidebar = (
    <>
      <Sidebar onImportGoogleDrive={() => setShowGdriveImport(true)} />
      {currentProject && <IngestPanel />}
    </>
  )

  // ── Main pane: toolbar + active view ──
  const main = (
    <>
      <div className="app-toolbar" role="toolbar" aria-label="Main toolbar">
        <ViewSwitcher />
        <div className="app-toolbar-right">
          <UndoRedoBar onCompareVersions={() => setShowVersionDiff(true)} />
          <ThemeToggle />
          <UserLevel onShowOnboarding={showOnboardingAgain} />
          <button
            type="button"
            className="btn btn-sm settings-toolbar-btn"
            onClick={() => setShowSettings(true)}
            aria-label="Open settings"
            title="Settings"
          >
            <SettingsIcon size={14} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="btn btn-sm settings-toolbar-btn"
            onClick={() => setShowPlugins(true)}
            aria-label="Open plugin manager"
            title="Plugins"
          >
            <PuzzleIcon size={14} aria-hidden="true" />
          </button>
        </div>
      </div>
      {error && (
        <div className="error-bar" role="alert">
          <span className="error-bar-text">{error}</span>
          <button
            className="error-bar-dismiss"
            onClick={clearError}
            aria-label="Dismiss error"
          >
            ×
          </button>
        </div>
      )}
      <div className="main-content" id="main-content">
        <div className="zone zone-primary" role="region" aria-label="Primary view">
          {view === 'document' && (
            <ErrorBoundary name="document">
              <DocumentEditor />
            </ErrorBoundary>
          )}
          {view === 'graph' && (
            <ErrorBoundary name="graph">
              <GraphPane loading={loading} />
            </ErrorBoundary>
          )}
          {view === 'grid' && (
            <Suspense fallback={<LazyFallback />}>
              <ErrorBoundary name="grid">
                <GridSurface />
              </ErrorBoundary>
            </Suspense>
          )}
          {view === 'canvas' && (
            <Suspense fallback={<LazyFallback />}>
              <ErrorBoundary name="canvas">
                <CanvasSurface />
              </ErrorBoundary>
            </Suspense>
          )}
        </div>
      </div>
    </>
  )

  // ── Right pane: tabbed panel (Outline | Chat | Details) ──
  const right = <RightPanel />

  return (
    <ThemeProvider>
    <div className="app" role="main">
      <a href="#main-content" className="skip-link">Skip to main content</a>
      <SplitLayout sidebar={sidebar} main={main} right={right} />
      <Suspense fallback={null}>
        <KeyboardShortcuts />
      </Suspense>
      <CommandPalette />
      <GlobalSearch />
      <SettingsModal
        open={showSettings}
        onClose={() => setShowSettings(false)}
        onShowOnboarding={showOnboardingAgain}
        onOpenPlugins={() => setShowPlugins(true)}
      />
      <ExportDialog
        open={showExport}
        onClose={() => setShowExport(false)}
      />
      <PluginManager
        open={showPlugins}
        onClose={() => setShowPlugins(false)}
      />
      <VersionDiffViewer
        open={showVersionDiff}
        onClose={() => setShowVersionDiff(false)}
      />
      {showGdriveImport && currentProject && (
        <Suspense fallback={<LazyFallback />}>
          <GoogleDriveImport
            projectId={currentProject.id}
            onClose={() => setShowGdriveImport(false)}
            onImported={() => refreshGraph()}
          />
        </Suspense>
      )}
      {showOnboarding && (
        <Suspense fallback={<LazyFallback />}>
          <OnboardingWizard
            onComplete={() => setShowOnboarding(false)}
            onImportDrive={() => setShowGdriveImport(true)}
          />
        </Suspense>
      )}
      <ToastContainer />
      <OfflineIndicator />
      {viewport === 'mobile' && <MobileTabBar />}
    </div>
    </ThemeProvider>
  )
}

/** App — main Wordis UI.
 *
 * Three-pane resizable layout: Sidebar | Main | Right Panel.
 * The view switcher controls which primary view is shown in the main pane.
 * Progressive disclosure hides advanced features for beginner users.
 * Undo/redo navigates the graph version timeline.
 */

import { useEffect, useState } from 'react'
import { useStore } from './store'
import { ThemeProvider } from './hooks/useTheme'
import { ProjectBar } from './components/ProjectBar'
import { IngestPanel } from './components/IngestPanel'
import { DocumentEditor } from './components/DocumentEditor'
import { GraphPane } from './components/GraphPane'
import { NodeInspector } from './components/NodeInspector'
import { NodeDetailPanel } from './components/NodeDetailPanel'
import { CognitivePanel } from './components/CognitivePanel'
import { DocumentOutline } from './components/DocumentOutline'
import { KeyboardShortcuts } from './components/KeyboardShortcuts'
import { CommandPalette } from './components/CommandPalette'
import { ViewSwitcher } from './components/ViewSwitcher'
import { UndoRedoBar } from './components/UndoRedoBar'
import { UserLevel } from './components/UserLevel'
import { ThemeToggle } from './components/ThemeToggle'
import { ProgressiveDisclosure } from './components/ProgressiveDisclosure'
import { GridSurface } from './components/GridSurface'
import { CanvasSurface } from './components/CanvasSurface'
import { SplitLayout } from './components/SplitLayout'
import { GoogleDriveImport } from './components/GoogleDriveImport'
import { OnboardingWizard, isOnboarded, resetOnboarding } from './components/OnboardingWizard'
import './App.css'

export default function App() {
  const {
    loadProjects,
    error,
    clearError,
    currentProject,
    currentDocument,
    currentGraph,
    selectedNode,
    refreshGraph,
    loading,
    view,
    editor,
  } = useStore()

  const [showGdriveImport, setShowGdriveImport] = useState(false)
  const [showOnboarding, setShowOnboarding] = useState(false)

  useEffect(() => {
    loadProjects()
    // Show the first-run onboarding wizard unless already completed.
    if (!isOnboarded()) {
      setShowOnboarding(true)
    }
  }, [loadProjects])

  /** Re-trigger the onboarding wizard (used by the settings/UserLevel menu). */
  const showOnboardingAgain = () => {
    resetOnboarding()
    setShowOnboarding(true)
  }

  // ── Sidebar pane: project bar + document navigation + import ──
  const sidebar = (
    <>
      <ProjectBar />
      {currentProject && <IngestPanel />}
      {currentProject && (
        <div className="sidebar-gdrive">
          <button
            className="btn btn-sm gdrive-import-btn"
            onClick={() => setShowGdriveImport(true)}
            aria-label="Import from Google Drive"
          >
            Import from Google Drive
          </button>
        </div>
      )}
      <nav className="sidebar-nav" aria-label="Document navigation">
        <div className="sidebar-nav-header">
          <h2>Documents</h2>
        </div>
        <div className="sidebar-nav-body">
          {currentDocument ? (
            <span className="sidebar-nav-doc">{currentDocument.filename}</span>
          ) : (
            <span className="sidebar-nav-empty">No document loaded</span>
          )}
        </div>
      </nav>
    </>
  )

  // ── Main pane: toolbar + active view ──
  const main = (
    <>
      <div className="app-toolbar" role="toolbar" aria-label="Main toolbar">
        <ViewSwitcher />
        <div className="app-toolbar-right">
          <UndoRedoBar />
          <ThemeToggle />
          <UserLevel onShowOnboarding={showOnboardingAgain} />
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
          {view === 'document' && <DocumentEditor />}
          {view === 'graph' && <GraphPane loading={loading} />}
          {view === 'grid' && <GridSurface />}
          {view === 'canvas' && <CanvasSurface />}
        </div>
      </div>
    </>
  )

  // ── Right pane: node detail (when selected) → outline (document view) → cognitive ──
  const selectedNodeId = selectedNode?.id ?? null
  const selectedNodeLabel = selectedNode?.label ?? null
  const right = (
    <>
      {selectedNode ? (
        <NodeDetailPanel
          nodeId={selectedNode.id}
          onClose={() => useStore.getState().selectNode(null)}
        />
      ) : (
        <>
          {view === 'document' && <DocumentOutline editor={editor} />}
          <ProgressiveDisclosure level="intermediate">
            {currentProject && (
              <CognitivePanel
                projectId={currentProject.id}
                graphId={currentGraph?.id ?? null}
                selectedNodeId={selectedNodeId}
                selectedNodeLabel={selectedNodeLabel}
                onGraphUpdated={refreshGraph}
              />
            )}
          </ProgressiveDisclosure>
        </>
      )}
    </>
  )

  return (
    <ThemeProvider>
    <div className="app" role="main">
      <a href="#main-content" className="skip-link">Skip to main content</a>
      <SplitLayout sidebar={sidebar} main={main} right={right} />
      <KeyboardShortcuts />
      <CommandPalette />
      {showGdriveImport && currentProject && (
        <GoogleDriveImport
          projectId={currentProject.id}
          onClose={() => setShowGdriveImport(false)}
          onImported={() => refreshGraph()}
        />
      )}
      {showOnboarding && (
        <OnboardingWizard
          onComplete={() => setShowOnboarding(false)}
          onImportDrive={() => setShowGdriveImport(true)}
        />
      )}
    </div>
    </ThemeProvider>
  )
}

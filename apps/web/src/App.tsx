/** App — main Jarvis Word UI. Three-zone layout: document | graph | cognitive. */

import { useEffect } from 'react'
import { useStore } from './store'
import { ProjectBar } from './components/ProjectBar'
import { IngestPanel } from './components/IngestPanel'
import { DocumentPane } from './components/DocumentPane'
import { GraphPane } from './components/GraphPane'
import { NodeInspector } from './components/NodeInspector'
import { CognitivePanel } from './components/CognitivePanel'
import { KeyboardHelp } from './components/KeyboardHelp'
import './App.css'

export default function App() {
  const { loadProjects, error, clearError, currentProject, currentGraph, selectedNode, refreshGraph, loading, theme } = useStore()

  useEffect(() => {
    loadProjects()
  }, [loadProjects])

  // Apply theme to document root
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
  }, [theme])

  return (
    <div className="app" role="main">
      <a href="#main-content" className="skip-link">Skip to main content</a>
      <ProjectBar />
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
        {/* Left zone: document */}
        <div className="zone zone-document" role="region" aria-label="Document pane">
          {currentProject && <IngestPanel />}
          <DocumentPane />
        </div>

        {/* Center zone: graph */}
        <div className="zone zone-graph" role="region" aria-label="Graph pane">
          <GraphPane loading={loading} />
        </div>

        {/* Right zone: cognitive + inspector */}
        <div className="zone zone-cognitive" role="region" aria-label="Cognitive panel">
          {selectedNode && <NodeInspector />}
          {currentProject && (
            <CognitivePanel
              projectId={currentProject.id}
              graphId={currentGraph?.id ?? null}
              selectedNodeId={selectedNode?.id ?? null}
              selectedNodeLabel={selectedNode?.label ?? null}
              onGraphUpdated={refreshGraph}
            />
          )}
        </div>
      </div>
      <KeyboardHelp />
    </div>
  )
}

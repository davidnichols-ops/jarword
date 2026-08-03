/** Project bar — project selection and creation. */

import { useState } from 'react'
import { useStore } from '../store'

export function ProjectBar() {
  const { projects, currentProject, createProject, selectProject, loadProjects, loading, theme, toggleTheme } = useStore()
  const [showCreate, setShowCreate] = useState(false)
  const [path, setPath] = useState('')
  const [name, setName] = useState('')

  const handleCreate = async () => {
    if (!path.trim()) return
    await createProject(path, name || undefined)
    setShowCreate(false)
    setPath('')
    setName('')
  }

  return (
    <div className="project-bar" role="banner">
      <div className="project-bar-left">
        <span className="logo">Jarvis Word</span>
        {currentProject ? (
          <span className="current-project" aria-label={`Current project: ${currentProject.name}`}>
            {currentProject.name}
          </span>
        ) : (
          <span className="no-project">No project selected</span>
        )}
      </div>
      <div className="project-bar-right">
        {projects.length > 0 && (
          <select
            value={currentProject?.id || ''}
            onChange={(e) => {
              const p = projects.find((p) => p.id === e.target.value)
              if (p) selectProject(p)
            }}
            className="select"
            aria-label="Select project"
          >
            <option value="">Select project...</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>
        )}
        <button onClick={() => loadProjects()} className="btn btn-sm" aria-label="Refresh project list">
          Refresh
        </button>
        <button
          onClick={toggleTheme}
          className="btn btn-sm theme-toggle"
          aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
          title={`Current: ${theme} theme`}
        >
          {theme === 'dark' ? '☀' : '☾'}
        </button>
        <button
          onClick={() => setShowCreate(!showCreate)}
          className="btn btn-sm btn-primary"
          aria-label="Create new project"
          aria-expanded={showCreate}
        >
          New Project
        </button>
      </div>
      {showCreate && (
        <div className="create-form" role="form" aria-label="Create new project form">
          <input
            type="text"
            placeholder="Project path (e.g. ~/Projects/my-project)"
            value={path}
            onChange={(e) => setPath(e.target.value)}
            className="input"
            aria-label="Project path"
          />
          <input
            type="text"
            placeholder="Name (optional)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="input"
            aria-label="Project name (optional)"
          />
          <button
            onClick={handleCreate}
            disabled={loading || !path.trim()}
            className="btn btn-primary"
            aria-label="Create project"
          >
            {loading ? 'Creating...' : 'Create'}
          </button>
        </div>
      )}
    </div>
  )
}

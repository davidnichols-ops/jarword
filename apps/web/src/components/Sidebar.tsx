/** Sidebar — project selector, document tree, and import actions.
 *
 * Replaces the old ProjectBar + IngestPanel + sidebar-nav combo with a
 * single cohesive sidebar component. Three sections:
 *
 *  1. Project selector (top) — dropdown with all projects + "New Project".
 *  2. Document list (middle, scrollable) — sorted by modified time, with
 *     search filter, kind badges, and active-document highlighting.
 *  3. Import section (bottom) — Google Drive import + local file picker.
 *
 * When `collapsed` is true the sidebar renders icon-only buttons so it
 * remains usable in a narrow pane.
 */

import { useState, useRef, useEffect, useMemo, type ReactNode } from 'react'
import {
  ChevronDown,
  FileText,
  FilePlus2,
  FolderPlus,
  Search,
  Upload,
  CloudUpload,
  RefreshCw,
} from 'lucide-react'
import { useStore } from '../store'
import type { Document } from '../types'

export interface SidebarProps {
  /** When true, render icon-only mode for narrow/collapsed panes. */
  collapsed?: boolean
  /** Called when the user clicks "Import from Google Drive". */
  onImportGoogleDrive?: () => void
}

/** Format a document's created_at timestamp as a short relative-ish date. */
function formatModifiedDate(iso: string): string {
  try {
    const d = new Date(iso)
    return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
  } catch {
    return ''
  }
}

/** Pick a human-friendly kind label from the document format. */
function kindLabel(format: string): string {
  const f = format.toLowerCase()
  if (f === 'md' || f === 'markdown') return 'md'
  if (f === 'txt' || f === 'text') return 'txt'
  if (f === 'json') return 'json'
  if (f === 'pdf') return 'pdf'
  if (f === 'docx' || f === 'doc') return 'docx'
  return f || 'doc'
}

export function Sidebar({ collapsed = false, onImportGoogleDrive }: SidebarProps) {
  const {
    projects,
    currentProject,
    documents,
    currentDocument,
    createProject,
    selectProject,
    selectDocument,
    createDocument,
    loadDocuments,
    loadProjects,
    uploadFile,
    loading,
  } = useStore()

  const [projectDropdownOpen, setProjectDropdownOpen] = useState(false)
  const [showNewProject, setShowNewProject] = useState(false)
  const [newProjectName, setNewProjectName] = useState('')
  const [search, setSearch] = useState('')
  const fileInputRef = useRef<HTMLInputElement>(null)
  const dropdownRef = useRef<HTMLDivElement>(null)
  const docListRef = useRef<HTMLDivElement>(null)

  // Close the project dropdown when clicking outside or pressing Escape.
  useEffect(() => {
    if (!projectDropdownOpen) return
    const clickHandler = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setProjectDropdownOpen(false)
      }
    }
    const keyHandler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        e.stopPropagation()
        setProjectDropdownOpen(false)
      }
    }
    document.addEventListener('mousedown', clickHandler)
    window.addEventListener('keydown', keyHandler)
    return () => {
      document.removeEventListener('mousedown', clickHandler)
      window.removeEventListener('keydown', keyHandler)
    }
  }, [projectDropdownOpen])

  // Load documents whenever the current project changes.
  useEffect(() => {
    if (currentProject) {
      loadDocuments()
    }
  }, [currentProject, loadDocuments])

  // Filtered + sorted documents (newest first by created_at).
  const visibleDocs = useMemo(() => {
    const filtered = search.trim()
      ? documents.filter((d) =>
          d.filename.toLowerCase().includes(search.trim().toLowerCase()),
        )
      : documents
    return [...filtered].sort(
      (a, b) =>
        new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
    )
  }, [documents, search])

  const handleCreateProject = async () => {
    const name = newProjectName.trim()
    if (!name) return
    // Use the name as the path too (simplified — the server resolves it).
    await createProject(name, name)
    setShowNewProject(false)
    setNewProjectName('')
    setProjectDropdownOpen(false)
  }

  const handleProjectSelect = (projectId: string) => {
    const p = projects.find((p) => p.id === projectId)
    if (p) {
      selectProject(p)
    }
    setProjectDropdownOpen(false)
  }

  const handleNewDocument = async () => {
    await createDocument()
  }

  const handleDocClick = (doc: Document) => {
    selectDocument(doc.id)
  }

  /** Arrow-key navigation within the document list.
   *
   * Up/Down move focus between document items (wrapping at the edges);
   * Enter opens the focused document (native button behaviour, but we
   * handle it explicitly so it works even when focus was moved via arrows). */
  const handleDocListKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    const list = docListRef.current
    if (!list) return
    const items = Array.from(
      list.querySelectorAll<HTMLButtonElement>('button.sidebar-doc-item'),
    )
    if (items.length === 0) return
    const currentIndex = items.findIndex(
      (item) => item === document.activeElement,
    )
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      const nextIndex = currentIndex < 0 ? 0 : (currentIndex + 1) % items.length
      items[nextIndex].focus()
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      const prevIndex =
        currentIndex <= 0 ? items.length - 1 : currentIndex - 1
      items[prevIndex].focus()
    } else if (e.key === 'Enter' && currentIndex >= 0) {
      // The focused button opens its document.
      e.preventDefault()
      const doc = visibleDocs[currentIndex]
      if (doc) selectDocument(doc.id)
    }
  }

  const handleFileImport = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files
    if (files && files.length > 0) {
      uploadFile(files[0])
    }
    // Reset so the same file can be selected again.
    e.target.value = ''
  }

  // ── Collapsed (icon-only) mode ──
  if (collapsed) {
    return (
      <div className="sidebar sidebar-collapsed" role="navigation" aria-label="Sidebar (collapsed)">
        <button
          className="sidebar-btn sidebar-btn-icon"
          onClick={() => setProjectDropdownOpen((o) => !o)}
          aria-label="Select project"
          title={currentProject?.name || 'Select project'}
        >
          <FolderPlus size={18} />
        </button>
        <button
          className="sidebar-btn sidebar-btn-icon"
          onClick={handleNewDocument}
          aria-label="New document"
          title="New document"
          disabled={!currentProject}
        >
          <FilePlus2 size={18} />
        </button>
        <button
          className="sidebar-btn sidebar-btn-icon"
          onClick={() => fileInputRef.current?.click()}
          aria-label="Import file"
          title="Import file"
          disabled={!currentProject}
        >
          <Upload size={18} />
        </button>
        <button
          className="sidebar-btn sidebar-btn-icon"
          onClick={onImportGoogleDrive}
          aria-label="Import from Google Drive"
          title="Import from Google Drive"
          disabled={!currentProject}
        >
          <CloudUpload size={18} />
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept=".txt,.text,.md,.markdown,.json"
          onChange={handleFileImport}
          style={{ display: 'none' }}
          aria-label="File input"
        />
      </div>
    )
  }

  // ── Expanded mode ──
  return (
    <div className="sidebar" role="navigation" aria-label="Sidebar">
      {/* ── Project selector ── */}
      <div className="sidebar-header" ref={dropdownRef}>
        <button
          className="sidebar-project-selector"
          onClick={() => setProjectDropdownOpen((o) => !o)}
          aria-haspopup="listbox"
          aria-expanded={projectDropdownOpen}
          aria-label="Select project"
        >
          <span className="sidebar-project-name">
            {currentProject ? currentProject.name : 'No project selected'}
          </span>
          <ChevronDown size={16} className="sidebar-project-chevron" />
        </button>

        {projectDropdownOpen && (
          <div className="sidebar-project-list" role="listbox" aria-label="Project list">
            {projects.length === 0 && (
              <div className="sidebar-project-empty">No projects yet</div>
            )}
            {projects.map((p) => (
              <button
                key={p.id}
                className={`sidebar-project-item ${currentProject?.id === p.id ? 'active' : ''}`}
                onClick={() => handleProjectSelect(p.id)}
                role="option"
                aria-selected={currentProject?.id === p.id}
              >
                {p.name}
              </button>
            ))}
            <div className="sidebar-project-divider" />
            <button
              className="sidebar-project-item sidebar-project-new"
              onClick={() => {
                setShowNewProject(true)
                setProjectDropdownOpen(false)
              }}
            >
              <FolderPlus size={14} />
              <span>New Project</span>
            </button>
          </div>
        )}

        {showNewProject && (
          <div className="sidebar-new-project" role="form" aria-label="Create new project">
            <input
              type="text"
              className="input sidebar-new-project-input"
              placeholder="Project name"
              value={newProjectName}
              onChange={(e) => setNewProjectName(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') handleCreateProject()
                if (e.key === 'Escape') {
                  setShowNewProject(false)
                  setNewProjectName('')
                }
              }}
              autoFocus
              aria-label="New project name"
            />
            <button
              className="btn btn-sm btn-primary"
              onClick={handleCreateProject}
              disabled={loading || !newProjectName.trim()}
              aria-label="Create project"
            >
              {loading ? '...' : 'Create'}
            </button>
            <button
              className="btn btn-sm"
              onClick={() => {
                setShowNewProject(false)
                setNewProjectName('')
              }}
              aria-label="Cancel new project"
            >
              Cancel
            </button>
          </div>
        )}

        <button
          className="sidebar-refresh"
          onClick={() => loadProjects()}
          aria-label="Refresh project list"
          title="Refresh projects"
        >
          <RefreshCw size={14} />
        </button>
      </div>

      {/* ── Document list ── */}
      <div className="sidebar-doc-section">
        <div className="sidebar-doc-toolbar">
          <div className="sidebar-search">
            <Search size={14} className="sidebar-search-icon" />
            <input
              type="text"
              className="input sidebar-search-input"
              placeholder="Search documents…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              aria-label="Search documents"
            />
          </div>
          <button
            className="btn btn-sm btn-primary sidebar-new-doc-btn"
            onClick={handleNewDocument}
            disabled={!currentProject || loading}
            aria-label="New document"
            title="New document"
          >
            <FilePlus2 size={14} />
            <span>New</span>
          </button>
        </div>

        <div
          className="sidebar-doc-list"
          ref={docListRef}
          role="list"
          aria-label="Document list"
          onKeyDown={handleDocListKeyDown}
        >
          {!currentProject ? (
            <div className="sidebar-empty">Select a project to view documents</div>
          ) : visibleDocs.length === 0 ? (
            <div className="sidebar-empty">
              {search.trim() ? 'No documents match your search' : 'No documents yet'}
            </div>
          ) : (
            visibleDocs.map((doc) => (
              <button
                key={doc.id}
                className={`sidebar-doc-item ${currentDocument?.id === doc.id ? 'active' : ''}`}
                onClick={() => handleDocClick(doc)}
                role="listitem"
                aria-current={currentDocument?.id === doc.id ? 'true' : undefined}
              >
                <FileText size={16} className="sidebar-doc-icon" />
                <div className="sidebar-doc-content">
                  <span className="sidebar-doc-title">{doc.filename}</span>
                  <span className="sidebar-doc-meta">
                    {formatModifiedDate(doc.created_at)}
                  </span>
                </div>
                <span className="sidebar-doc-kind">{kindLabel(doc.format)}</span>
              </button>
            ))
          )}
        </div>
      </div>

      {/* ── Import section ── */}
      <div className="sidebar-footer">
        <button
          className="btn btn-sm sidebar-btn"
          onClick={onImportGoogleDrive}
          disabled={!currentProject}
          aria-label="Import from Google Drive"
        >
          <CloudUpload size={14} />
          <span>Google Drive</span>
        </button>
        <button
          className="btn btn-sm sidebar-btn"
          onClick={() => fileInputRef.current?.click()}
          disabled={!currentProject}
          aria-label="Import file"
        >
          <Upload size={14} />
          <span>Import File</span>
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept=".txt,.text,.md,.markdown,.json"
          onChange={handleFileImport}
          style={{ display: 'none' }}
          aria-label="File input"
        />
      </div>
    </div>
  )
}

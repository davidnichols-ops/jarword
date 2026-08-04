/** TemplateSelector — browse, filter, preview, and switch document templates.
 *
 * Displays available templates (built-in + user-defined) as cards grouped by
 * category (Academic, Business, Creative, Minimal, Custom). Each card shows
 * the template name, description, a preview icon, and a "Preview" button that
 * expands a small in-card preview of the template's sections. Selecting a
 * template highlights it and calls `onSelect(templateId)`.
 *
 * Used inside the SettingsModal "Templates" section and reusable in the
 * ExportDialog.
 */

import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  GraduationCap,
  Briefcase,
  Palette,
  Minus,
  User,
  Eye,
  EyeOff,
  Check,
  FileText,
  Loader2,
} from 'lucide-react'
import { api, type TemplateInfo } from '../api/client'

/** Category metadata: display label + icon. */
interface CategoryMeta {
  label: string
  icon: typeof GraduationCap
}

/** Ordered category definitions for the filter chips. */
const CATEGORIES: CategoryMeta[] = [
  { label: 'All', icon: FileText },
  { label: 'Academic', icon: GraduationCap },
  { label: 'Business', icon: Briefcase },
  { label: 'Creative', icon: Palette },
  { label: 'Minimal', icon: Minus },
  { label: 'Custom', icon: User },
]

/** Map a template category to its icon (falls back to FileText). */
function categoryIcon(category: string): typeof GraduationCap {
  const meta = CATEGORIES.find((c) => c.label === category)
  return meta ? meta.icon : FileText
}

export interface TemplateSelectorProps {
  /** Currently selected template id (controlled). */
  selectedId?: string | null
  /** Called when the user selects a template. */
  onSelect: (templateId: string) => void
  /** Optional class name for the root element. */
  className?: string
}

export function TemplateSelector({ selectedId, onSelect, className }: TemplateSelectorProps) {
  const [templates, setTemplates] = useState<TemplateInfo[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [activeCategory, setActiveCategory] = useState<string>('All')
  const [previewingId, setPreviewingId] = useState<string | null>(null)

  // Load templates on mount.
  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    api
      .getTemplates()
      .then((data) => {
        if (!cancelled) setTemplates(data.templates)
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : 'Failed to load templates')
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  /** Toggle the in-card preview for a template. */
  const handleTogglePreview = useCallback((templateId: string) => {
    setPreviewingId((prev) => (prev === templateId ? null : templateId))
  }, [])

  /** Select a template card. */
  const handleSelect = useCallback(
    (templateId: string) => {
      onSelect(templateId)
    },
    [onSelect],
  )

  // Templates filtered by the active category chip.
  const filteredTemplates = useMemo(() => {
    if (activeCategory === 'All') return templates
    return templates.filter((t) => t.category === activeCategory)
  }, [templates, activeCategory])

  // Category counts for the filter chips.
  const categoryCounts = useMemo(() => {
    const counts: Record<string, number> = { All: templates.length }
    for (const t of templates) {
      counts[t.category] = (counts[t.category] ?? 0) + 1
    }
    return counts
  }, [templates])

  return (
    <div className={`template-selector ${className ?? ''}`} data-testid="template-selector">
      <div className="template-selector-header">
        <h3 className="template-selector-title">Templates</h3>
        <span className="template-selector-count" data-testid="template-count">
          {templates.length} available
        </span>
      </div>

      {/* Category filter chips */}
      <div className="template-selector-categories" role="tablist" aria-label="Template categories">
        {CATEGORIES.map(({ label, icon: Icon }) => {
          const isActive = activeCategory === label
          const count = categoryCounts[label] ?? 0
          // Hide categories that have no templates (except "All").
          if (label !== 'All' && count === 0) return null
          return (
            <button
              key={label}
              type="button"
              role="tab"
              aria-selected={isActive}
              className={`template-category-chip ${isActive ? 'active' : ''}`}
              onClick={() => setActiveCategory(label)}
              data-testid={`template-category-${label}`}
            >
              <Icon size={14} aria-hidden="true" />
              <span>{label}</span>
              <span className="template-category-count">{count}</span>
            </button>
          )
        })}
      </div>

      {loading && (
        <div className="template-selector-loading" data-testid="template-loading">
          <Loader2 size={18} className="spin" aria-hidden="true" /> Loading templates…
        </div>
      )}

      {error && (
        <div className="template-selector-error" role="alert" data-testid="template-error">
          {error}
        </div>
      )}

      {!loading && !error && filteredTemplates.length === 0 && (
        <div className="template-selector-empty" data-testid="template-empty">
          No templates in this category.
        </div>
      )}

      {/* Template cards */}
      <ul className="template-selector-list" data-testid="template-list">
        {filteredTemplates.map((tmpl) => {
          const isSelected = tmpl.id === selectedId
          const isPreviewing = previewingId === tmpl.id
          const Icon = categoryIcon(tmpl.category)
          return (
            <li
              key={tmpl.id}
              className={`template-card ${isSelected ? 'selected' : ''}`}
              data-testid={`template-card-${tmpl.id}`}
              aria-selected={isSelected}
              role="option"
            >
              <button
                type="button"
                className="template-card-main"
                onClick={() => handleSelect(tmpl.id)}
                aria-label={`Select template ${tmpl.name}`}
                aria-pressed={isSelected}
                data-testid={`template-select-${tmpl.id}`}
              >
                <span className="template-card-icon" aria-hidden="true">
                  <Icon size={20} />
                </span>
                <span className="template-card-text">
                  <span className="template-card-name">
                    {tmpl.name}
                    {tmpl.custom && (
                      <span className="template-card-custom-badge" title="Custom template">
                        Custom
                      </span>
                    )}
                  </span>
                  <span className="template-card-description">
                    {tmpl.description || 'No description.'}
                  </span>
                  <span className="template-card-meta">
                    <span className="template-card-category">{tmpl.category}</span>
                    <span className="template-card-format">{tmpl.export_format}</span>
                  </span>
                </span>
                {isSelected && (
                  <span className="template-card-check" aria-hidden="true">
                    <Check size={16} />
                  </span>
                )}
              </button>

              <button
                type="button"
                className="template-card-preview-btn"
                onClick={() => handleTogglePreview(tmpl.id)}
                aria-label={isPreviewing ? `Hide preview for ${tmpl.name}` : `Preview ${tmpl.name}`}
                aria-expanded={isPreviewing}
                data-testid={`template-preview-btn-${tmpl.id}`}
              >
                {isPreviewing ? <EyeOff size={14} aria-hidden="true" /> : <Eye size={14} aria-hidden="true" />}
                <span>{isPreviewing ? 'Hide' : 'Preview'}</span>
              </button>

              {isPreviewing && (
                <div className="template-card-preview" data-testid={`template-preview-${tmpl.id}`}>
                  <div className="template-card-preview-label">Sections</div>
                  {tmpl.sections.length === 0 ? (
                    <div className="template-card-preview-empty">No sections defined.</div>
                  ) : (
                    <ol className="template-card-preview-sections">
                      {tmpl.sections
                        .slice()
                        .sort((a, b) => a.order - b.order)
                        .map((s) => (
                          <li key={s.title} className="template-card-preview-section">
                            <span className="template-card-preview-section-title">
                              {s.required && <span className="template-card-preview-required" aria-label="Required">*</span>}
                              {s.title}
                            </span>
                            {s.node_kinds.length > 0 && (
                              <span className="template-card-preview-kinds">
                                {s.node_kinds.join(', ')}
                              </span>
                            )}
                          </li>
                        ))}
                    </ol>
                  )}
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}

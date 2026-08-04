/** EmptyState — reusable empty-state surface for all Jarword panes.
 *
 * Centered column: icon in a muted circle, a semibold title, an optional
 * muted description, and optional primary + secondary actions. Used by the
 * specific wrappers in `./empty-states/` so every surface shares the same
 * look and feel when there is no data to show.
 */

import type { ReactNode } from 'react'

export interface EmptyStateAction {
  label: string
  onClick: () => void
}

export interface EmptyStateProps {
  /** Lucide icon element rendered inside a muted circle. */
  icon: ReactNode
  /** Headline. */
  title: string
  /** Subtitle / explanation. */
  description?: string
  /** Primary CTA button. */
  action?: EmptyStateAction
  /** Secondary text link / button. */
  secondaryAction?: EmptyStateAction
  /** Optional sample prompt buttons (e.g. EmptyChat). */
  samples?: string[]
  /** Optional callback fired when a sample prompt is clicked. */
  onSampleClick?: (prompt: string) => void
}

export function EmptyState({
  icon,
  title,
  description,
  action,
  secondaryAction,
  samples,
  onSampleClick,
}: EmptyStateProps) {
  const hasActions = Boolean(action || secondaryAction)
  return (
    <div className="empty-state" role="status">
      <div className="empty-state-icon" aria-hidden="true">
        {icon}
      </div>
      <div className="empty-state-title">{title}</div>
      {description && <div className="empty-state-description">{description}</div>}
      {hasActions && (
        <div className="empty-state-actions">
          {action && (
            <button
              type="button"
              className="btn btn-primary empty-state-action"
              onClick={action.onClick}
            >
              {action.label}
            </button>
          )}
          {secondaryAction && (
            <button
              type="button"
              className="empty-state-secondary"
              onClick={secondaryAction.onClick}
            >
              {secondaryAction.label}
            </button>
          )}
        </div>
      )}
      {samples && samples.length > 0 && (
        <div className="empty-state-samples">
          {samples.map((prompt) => (
            <button
              key={prompt}
              type="button"
              className="empty-state-sample"
              onClick={() => onSampleClick?.(prompt)}
            >
              {prompt}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

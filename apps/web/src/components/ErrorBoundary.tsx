/** ErrorBoundary — catches render errors in its children subtree.
 *
 * React error boundaries are the only way to catch errors thrown during
 * rendering, in lifecycle methods, and in constructors of the whole tree
 * below them. This boundary:
 *
 * - Logs the error to the console tagged with its `name` for easy triage.
 * - Renders a friendly fallback (reload + report buttons) by default, or a
 *   custom `fallback` when provided.
 * - Resets its error state when the `name` prop changes (e.g. navigating
 *   to a different surface) so the user isn't stuck on the error screen.
 * - The Report button copies a detailed error summary to the clipboard and
 *   shows a success toast.
 */

import { Component, type ErrorInfo, type ReactNode } from 'react'
import { AlertTriangle } from 'lucide-react'
import { toast } from '../lib/toast'

interface ErrorBoundaryProps {
  children: ReactNode
  /** Custom fallback node rendered on error. */
  fallback?: ReactNode
  /** Identifies which boundary caught — used in logs and the default UI. */
  name?: string
}

interface ErrorBoundaryState {
  hasError: boolean
  error: Error | null
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false, error: null }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, error }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    const label = this.props.name ?? 'unknown'
    // eslint-disable-next-line no-console
    console.error(`[ErrorBoundary:${label}]`, error, info.componentStack)
  }

  componentDidUpdate(prevProps: ErrorBoundaryProps): void {
    // Reset when the boundary identity changes so navigating away clears
    // the error and re-mounts the children.
    if (this.state.hasError && prevProps.name !== this.props.name) {
      this.setState({ hasError: false, error: null })
    }
  }

  /** Reload the current page. */
  private handleReload = (): void => {
    window.location.reload()
  }

  /** Copy a detailed error report to the clipboard and notify via toast. */
  private handleReport = async (): Promise<void> => {
    const { error } = this.state
    const label = this.props.name ?? 'unknown'
    const detail = [
      `Jarword error report`,
      `Boundary: ${label}`,
      `Time: ${new Date().toISOString()}`,
      `URL: ${typeof window !== 'undefined' ? window.location.href : 'n/a'}`,
      ``,
      `Error: ${error?.name ?? 'Error'}: ${error?.message ?? 'Unknown error'}`,
      error?.stack ? `\n${error.stack}` : '',
    ].join('\n')
    try {
      await navigator.clipboard.writeText(detail)
      toast.success('Error details copied to clipboard')
    } catch {
      // Clipboard may be unavailable (permissions, non-secure context).
      toast.error('Could not copy to clipboard')
    }
  }

  render(): ReactNode {
    if (this.state.hasError) {
      if (this.props.fallback !== undefined) {
        return this.props.fallback
      }
      const label = this.props.name ?? 'this view'
      return (
        <div className="error-boundary" role="alert">
          <AlertTriangle className="error-boundary-icon" size={40} aria-hidden="true" />
          <h2 className="error-boundary-title">Something went wrong</h2>
          <p className="error-boundary-message">
            An unexpected error occurred in {label}. You can reload the page or
            copy the error details to report it.
          </p>
          {this.state.error && (
            <pre className="error-boundary-detail">{this.state.error.message}</pre>
          )}
          <div className="error-boundary-actions">
            <button
              type="button"
              className="error-boundary-btn error-boundary-btn-primary"
              onClick={this.handleReload}
            >
              Reload
            </button>
            <button
              type="button"
              className="error-boundary-btn"
              onClick={this.handleReport}
            >
              Report
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}

/** Tests for ErrorBoundary — catches render errors and shows fallback. */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { ErrorBoundary } from './ErrorBoundary'

/** Component that throws on render. */
function ThrowOnRender({ message = 'Test error' }: { message?: string }): JSX.Element {
  throw new Error(message)
}

/** Component that conditionally throws based on a prop. */
function MaybeThrow({ shouldThrow }: { shouldThrow: boolean }): JSX.Element {
  if (shouldThrow) throw new Error('Conditional error')
  return <div data-testid="safe-content">Safe</div>
}

describe('ErrorBoundary', () => {
  beforeEach(() => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders children normally when no error', () => {
    render(
      <ErrorBoundary name="test">
        <div data-testid="child">Hello</div>
      </ErrorBoundary>,
    )
    expect(screen.getByTestId('child')).toBeInTheDocument()
  })

  it('catches render errors and shows fallback', () => {
    render(
      <ErrorBoundary name="test">
        <ThrowOnRender />
      </ErrorBoundary>,
    )
    expect(screen.getByText('Something went wrong')).toBeInTheDocument()
  })

  it('renders custom fallback when provided', () => {
    render(
      <ErrorBoundary name="test" fallback={<div data-testid="custom">Custom fallback</div>}>
        <ThrowOnRender />
      </ErrorBoundary>,
    )
    expect(screen.getByTestId('custom')).toBeInTheDocument()
    expect(screen.queryByText('Something went wrong')).not.toBeInTheDocument()
  })

  it('shows the boundary name in the error message', () => {
    render(
      <ErrorBoundary name="graph-view">
        <ThrowOnRender />
      </ErrorBoundary>,
    )
    expect(screen.getByText(/graph-view/)).toBeInTheDocument()
  })

  it('shows the error message in a pre element', () => {
    render(
      <ErrorBoundary name="test">
        <ThrowOnRender message="Specific boom" />
      </ErrorBoundary>,
    )
    expect(screen.getByText('Specific boom')).toBeInTheDocument()
  })

  it('has a Reload button', () => {
    render(
      <ErrorBoundary name="test">
        <ThrowOnRender />
      </ErrorBoundary>,
    )
    expect(screen.getByText('Reload')).toBeInTheDocument()
  })

  it('has a Report button that copies to clipboard', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.assign(navigator, { clipboard: { writeText } })
    render(
      <ErrorBoundary name="test">
        <ThrowOnRender message="Report me" />
      </ErrorBoundary>,
    )
    fireEvent.click(screen.getByText('Report'))
    // Wait for the async clipboard call
    await new Promise((r) => setTimeout(r, 10))
    expect(writeText).toHaveBeenCalled()
    const copiedText = writeText.mock.calls[0][0] as string
    expect(copiedText).toContain('Report me')
    expect(copiedText).toContain('test')
  })

  it('has role="alert" on the error container', () => {
    render(
      <ErrorBoundary name="test">
        <ThrowOnRender />
      </ErrorBoundary>,
    )
    expect(screen.getByRole('alert')).toBeInTheDocument()
  })

  it('resets error state when name prop changes', () => {
    const { rerender } = render(
      <ErrorBoundary name="view-a">
        <MaybeThrow shouldThrow={true} />
      </ErrorBoundary>,
    )
    expect(screen.getByText('Something went wrong')).toBeInTheDocument()

    // Change the name prop — should reset and re-render children
    rerender(
      <ErrorBoundary name="view-b">
        <MaybeThrow shouldThrow={false} />
      </ErrorBoundary>,
    )
    expect(screen.getByTestId('safe-content')).toBeInTheDocument()
    expect(screen.queryByText('Something went wrong')).not.toBeInTheDocument()
  })

  it('logs error to console with boundary name', () => {
    const consoleSpy = vi.spyOn(console, 'error').mockImplementation(() => {})
    render(
      <ErrorBoundary name="my-surface">
        <ThrowOnRender />
      </ErrorBoundary>,
    )
    expect(consoleSpy).toHaveBeenCalled()
    // The boundary name appears in the first argument to console.error
    const allCalls = consoleSpy.mock.calls.map((c) => c.map(String).join(' ')).join('\n')
    expect(allCalls).toContain('my-surface')
  })
})

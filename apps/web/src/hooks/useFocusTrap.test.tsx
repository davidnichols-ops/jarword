/** Tests for the useFocusTrap hook. */

import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useRef } from 'react'
import { useFocusTrap } from './useFocusTrap'

/** A small test harness that toggles the trap on/off. */
function TrapHarness({ active }: { active: boolean }) {
  const ref = useRef<HTMLDivElement>(null)
  useFocusTrap(ref, active)
  return (
    <div ref={ref} data-testid="trap">
      <button type="button">First</button>
      <button type="button">Second</button>
      <button type="button">Third</button>
    </div>
  )
}

/** Harness with an outside button to verify focus restoration. */
function RestoreHarness({ active }: { active: boolean }) {
  const ref = useRef<HTMLDivElement>(null)
  useFocusTrap(ref, active)
  return (
    <div>
      <button type="button" data-testid="outside">Outside</button>
      <div ref={ref} data-testid="trap">
        <button type="button">Inside</button>
      </div>
    </div>
  )
}

describe('useFocusTrap', () => {
  let originalActive: Element | null

  beforeEach(() => {
    originalActive = document.activeElement
  })

  afterEach(() => {
    if (originalActive && originalActive !== document.body) {
      ;(originalActive as HTMLElement).focus?.()
    }
  })

  it('focuses the first focusable element when activated', async () => {
    render(<TrapHarness active />)
    await waitFor(() => expect(screen.getByText('First')).toHaveFocus())
  })

  it('traps Tab so focus cycles within the container', async () => {
    const user = userEvent.setup()
    render(<TrapHarness active />)
    await waitFor(() => expect(screen.getByText('First')).toHaveFocus())
    // First → Second → Third → wraps back to First
    await user.tab()
    expect(screen.getByText('Second')).toHaveFocus()
    await user.tab()
    expect(screen.getByText('Third')).toHaveFocus()
    await user.tab()
    expect(screen.getByText('First')).toHaveFocus()
  })

  it('traps Shift+Tab so focus cycles backwards within the container', async () => {
    const user = userEvent.setup()
    render(<TrapHarness active />)
    await waitFor(() => expect(screen.getByText('First')).toHaveFocus())
    // First → (shift+tab) → Third → Second → First
    await user.tab({ shift: true })
    expect(screen.getByText('Third')).toHaveFocus()
    await user.tab({ shift: true })
    expect(screen.getByText('Second')).toHaveFocus()
    await user.tab({ shift: true })
    expect(screen.getByText('First')).toHaveFocus()
  })

  it('does not trap focus when inactive', async () => {
    const user = userEvent.setup()
    render(<TrapHarness active={false} />)
    const first = screen.getByText('First')
    first.focus()
    expect(first).toHaveFocus()
    // Tab should move normally (no wrapping logic applied).
    await user.tab()
    expect(screen.getByText('Second')).toHaveFocus()
  })

  it('restores focus to the previously focused element when deactivated', async () => {
    const user = userEvent.setup()
    const { rerender } = render(<RestoreHarness active={false} />)
    const outside = screen.getByTestId('outside')
    await user.click(outside)
    expect(outside).toHaveFocus()
    // Activate the trap.
    rerender(<RestoreHarness active />)
    await waitFor(() => expect(screen.getByText('Inside')).toHaveFocus())
    // Deactivate the trap.
    rerender(<RestoreHarness active={false} />)
    await waitFor(() => expect(outside).toHaveFocus())
  })
})

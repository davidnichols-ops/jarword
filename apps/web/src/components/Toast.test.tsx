/** Tests for Toast notification system. */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { render, screen, fireEvent, act } from '@testing-library/react'
import { ToastContainer } from './Toast'
import { toast } from '../lib/toast'

describe('Toast notification system', () => {
  beforeEach(() => {
    toast.clear()
    vi.useFakeTimers()
  })

  afterEach(() => {
    toast.clear()
    vi.useRealTimers()
  })

  it('renders nothing when there are no toasts', () => {
    const { container } = render(<ToastContainer />)
    expect(container.firstChild).toBeNull()
  })

  it('shows a success toast', () => {
    render(<ToastContainer />)
    act(() => {
      toast.success('Saved successfully')
    })
    expect(screen.getByText('Saved successfully')).toBeInTheDocument()
    expect(screen.getByLabelText('Success')).toBeInTheDocument()
  })

  it('shows an error toast', () => {
    render(<ToastContainer />)
    act(() => {
      toast.error('Something failed')
    })
    expect(screen.getByText('Something failed')).toBeInTheDocument()
    expect(screen.getByLabelText('Error')).toBeInTheDocument()
  })

  it('shows a warning toast', () => {
    render(<ToastContainer />)
    act(() => {
      toast.warning('Be careful')
    })
    expect(screen.getByText('Be careful')).toBeInTheDocument()
    expect(screen.getByLabelText('Warning')).toBeInTheDocument()
  })

  it('shows an info toast', () => {
    render(<ToastContainer />)
    act(() => {
      toast.info('Did you know?')
    })
    expect(screen.getByText('Did you know?')).toBeInTheDocument()
    expect(screen.getByLabelText('Information')).toBeInTheDocument()
  })

  it('auto-dismisses after the duration', () => {
    render(<ToastContainer />)
    act(() => {
      toast.success('Temporary', 3000)
    })
    expect(screen.getByText('Temporary')).toBeInTheDocument()
    act(() => {
      vi.advanceTimersByTime(3100)
    })
    expect(screen.queryByText('Temporary')).not.toBeInTheDocument()
  })

  it('can be dismissed manually via close button', () => {
    render(<ToastContainer />)
    act(() => {
      toast.success('Dismiss me')
    })
    expect(screen.getByText('Dismiss me')).toBeInTheDocument()
    fireEvent.click(screen.getByLabelText('Dismiss notification'))
    expect(screen.queryByText('Dismiss me')).not.toBeInTheDocument()
  })

  it('stacks multiple toasts', () => {
    render(<ToastContainer />)
    act(() => {
      toast.success('First')
      toast.error('Second')
      toast.info('Third')
    })
    expect(screen.getByText('First')).toBeInTheDocument()
    expect(screen.getByText('Second')).toBeInTheDocument()
    expect(screen.getByText('Third')).toBeInTheDocument()
  })

  it('clear() removes all toasts', () => {
    render(<ToastContainer />)
    act(() => {
      toast.success('A')
      toast.error('B')
    })
    expect(screen.getByText('A')).toBeInTheDocument()
    expect(screen.getByText('B')).toBeInTheDocument()
    act(() => {
      toast.clear()
    })
    expect(screen.queryByText('A')).not.toBeInTheDocument()
    expect(screen.queryByText('B')).not.toBeInTheDocument()
  })

  it('has role="region" on the container', () => {
    render(<ToastContainer />)
    act(() => {
      toast.info('Test')
    })
    expect(screen.getByRole('region')).toHaveAttribute('aria-label', 'Notifications')
  })

  it('each toast has role="alert" and aria-live="polite"', () => {
    render(<ToastContainer />)
    act(() => {
      toast.success('Accessible')
    })
    const alert = screen.getByRole('alert')
    expect(alert).toHaveAttribute('aria-live', 'polite')
  })

  it('does not auto-dismiss when duration is 0', () => {
    render(<ToastContainer />)
    act(() => {
      toast.show('success', 'Sticky', 0)
    })
    expect(screen.getByText('Sticky')).toBeInTheDocument()
    act(() => {
      vi.advanceTimersByTime(10000)
    })
    expect(screen.getByText('Sticky')).toBeInTheDocument()
  })
})

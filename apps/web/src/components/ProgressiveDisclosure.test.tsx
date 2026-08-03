/** Tests for ProgressiveDisclosure — verifies level-based hiding. */

import { describe, it, expect, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { useStore } from '../store'
import { ProgressiveDisclosure } from './ProgressiveDisclosure'

describe('ProgressiveDisclosure', () => {
  beforeEach(() => {
    useStore.setState({ userLevel: 'beginner' })
  })

  it('hides children when user level is below required level', () => {
    useStore.setState({ userLevel: 'beginner' })
    render(
      <ProgressiveDisclosure level="intermediate">
        <div>Advanced Feature</div>
      </ProgressiveDisclosure>
    )
    expect(screen.queryByText('Advanced Feature')).not.toBeInTheDocument()
  })

  it('shows children when user level meets required level', () => {
    useStore.setState({ userLevel: 'intermediate' })
    render(
      <ProgressiveDisclosure level="intermediate">
        <div>Advanced Feature</div>
      </ProgressiveDisclosure>
    )
    expect(screen.getByText('Advanced Feature')).toBeInTheDocument()
  })

  it('shows children when user level exceeds required level', () => {
    useStore.setState({ userLevel: 'advanced' })
    render(
      <ProgressiveDisclosure level="intermediate">
        <div>Advanced Feature</div>
      </ProgressiveDisclosure>
    )
    expect(screen.getByText('Advanced Feature')).toBeInTheDocument()
  })

  it('shows beginner-level content for all user levels', () => {
    useStore.setState({ userLevel: 'beginner' })
    const { rerender } = render(
      <ProgressiveDisclosure level="beginner">
        <div>Basic Feature</div>
      </ProgressiveDisclosure>
    )
    expect(screen.getByText('Basic Feature')).toBeInTheDocument()

    useStore.setState({ userLevel: 'advanced' })
    rerender(
      <ProgressiveDisclosure level="beginner">
        <div>Basic Feature</div>
      </ProgressiveDisclosure>
    )
    expect(screen.getByText('Basic Feature')).toBeInTheDocument()
  })

  it('hides advanced-only content for intermediate users', () => {
    useStore.setState({ userLevel: 'intermediate' })
    render(
      <ProgressiveDisclosure level="advanced">
        <div>Expert Only</div>
      </ProgressiveDisclosure>
    )
    expect(screen.queryByText('Expert Only')).not.toBeInTheDocument()
  })

  it('renders fallback when available and level is too low', () => {
    useStore.setState({ userLevel: 'beginner' })
    render(
      <ProgressiveDisclosure level="advanced" fallback={<div>Upgrade to see this</div>}>
        <div>Expert Only</div>
      </ProgressiveDisclosure>
    )
    expect(screen.queryByText('Expert Only')).not.toBeInTheDocument()
    expect(screen.getByText('Upgrade to see this')).toBeInTheDocument()
  })

  it('renders nothing by default when level is too low (no fallback)', () => {
    useStore.setState({ userLevel: 'beginner' })
    const { container } = render(
      <ProgressiveDisclosure level="advanced">
        <div>Expert Only</div>
      </ProgressiveDisclosure>
    )
    expect(container.textContent).toBe('')
  })
})

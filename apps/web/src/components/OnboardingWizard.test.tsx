/** Tests for the first-run OnboardingWizard.
 *
 * Covers the three-step flow, skip behaviour, localStorage persistence, and
 * the guard that suppresses the wizard when already onboarded.
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { OnboardingWizard, ONBOARDED_KEY, SAMPLE_DOCUMENT, isOnboarded } from './OnboardingWizard'

// Mock the Zustand store so ingestText is a spy and doesn't hit the network.
vi.mock('../store', () => ({
  useStore: vi.fn(() => ({ ingestText: vi.fn().mockResolvedValue(undefined) })),
}))

beforeEach(() => {
  localStorage.clear()
})

describe('OnboardingWizard', () => {
  it('renders step 1 (welcome) by default', () => {
    render(<OnboardingWizard onComplete={vi.fn()} />)
    expect(screen.getByText('Jarword')).toBeInTheDocument()
    expect(
      screen.getByText('Jarword turns documents into understanding'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Get Started' })).toBeInTheDocument()
  })

  it('"Get Started" advances to step 2', async () => {
    const user = userEvent.setup()
    render(<OnboardingWizard onComplete={vi.fn()} />)
    await user.click(screen.getByRole('button', { name: 'Get Started' }))
    expect(
      screen.getByText('Create your first document'),
    ).toBeInTheDocument()
  })

  it('step 2 shows the sample text in the textarea', async () => {
    const user = userEvent.setup()
    render(<OnboardingWizard onComplete={vi.fn()} />)
    await user.click(screen.getByRole('button', { name: 'Get Started' }))
    const textarea = screen.getByRole('textbox', { name: 'Sample document text' })
    expect(textarea).toHaveValue(SAMPLE_DOCUMENT)
  })

  it('"Create Document" advances to step 3', async () => {
    const user = userEvent.setup()
    render(<OnboardingWizard onComplete={vi.fn()} />)
    await user.click(screen.getByRole('button', { name: 'Get Started' }))
    await user.click(screen.getByRole('button', { name: 'Create Document' }))
    expect(
      screen.getByText('This is your cognitive graph'),
    ).toBeInTheDocument()
  })

  it('step 3 shows the graph demo with extracted nodes', async () => {
    const user = userEvent.setup()
    render(<OnboardingWizard onComplete={vi.fn()} />)
    await user.click(screen.getByRole('button', { name: 'Get Started' }))
    await user.click(screen.getByRole('button', { name: 'Create Document' }))
    const demo = screen.getByLabelText('Cognitive graph demo')
    expect(demo).toBeInTheDocument()
    // Nodes extracted from the sample document should be rendered as labels.
    expect(screen.getByText('Neural Networks')).toBeInTheDocument()
    expect(screen.getByText('Neurons')).toBeInTheDocument()
    expect(screen.getByText('Backpropagation')).toBeInTheDocument()
  })

  it('"Start Using Jarword" completes onboarding and sets localStorage', async () => {
    const user = userEvent.setup()
    const onComplete = vi.fn()
    render(<OnboardingWizard onComplete={onComplete} />)
    await user.click(screen.getByRole('button', { name: 'Get Started' }))
    await user.click(screen.getByRole('button', { name: 'Create Document' }))
    await user.click(screen.getByRole('button', { name: 'Start Using Jarword' }))
    expect(onComplete).toHaveBeenCalledTimes(1)
    expect(localStorage.getItem(ONBOARDED_KEY)).toBe('true')
  })

  it('"Skip" completes onboarding without creating a document', async () => {
    const user = userEvent.setup()
    const onComplete = vi.fn()
    render(<OnboardingWizard onComplete={onComplete} />)
    await user.click(screen.getByRole('button', { name: 'Skip' }))
    expect(onComplete).toHaveBeenCalledTimes(1)
    expect(localStorage.getItem(ONBOARDED_KEY)).toBe('true')
    // Never advanced past the welcome step.
    expect(screen.queryByText('This is your cognitive graph')).not.toBeInTheDocument()
  })

  it('does not render if localStorage shows onboarded (App-level guard)', () => {
    // The wizard itself always renders when mounted; the App guards on mount.
    // Here we verify the isOnboarded helper used by App reflects localStorage.
    localStorage.setItem(ONBOARDED_KEY, 'true')
    expect(isOnboarded()).toBe(true)
  })

  it('progress dots reflect the current step', async () => {
    const user = userEvent.setup()
    render(<OnboardingWizard onComplete={vi.fn()} />)
    // Step 1: first dot is active.
    const dots = document.querySelectorAll('.onboarding-dot')
    expect(dots).toHaveLength(3)
    expect(dots[0]).toHaveClass('onboarding-dot-active')
    expect(dots[1]).not.toHaveClass('onboarding-dot-active')

    // Advance to step 2: second dot active.
    await user.click(screen.getByRole('button', { name: 'Get Started' }))
    const dots2 = document.querySelectorAll('.onboarding-dot')
    expect(dots2[1]).toHaveClass('onboarding-dot-active')
    expect(dots2[0]).not.toHaveClass('onboarding-dot-active')
  })

  it('"Back" button returns to the previous step', async () => {
    const user = userEvent.setup()
    render(<OnboardingWizard onComplete={vi.fn()} />)
    await user.click(screen.getByRole('button', { name: 'Get Started' }))
    await user.click(screen.getByRole('button', { name: 'Create Document' }))
    // Now on step 3.
    expect(screen.getByText('This is your cognitive graph')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Back' }))
    // Back on step 2.
    expect(
      screen.getByText('Create your first document'),
    ).toBeInTheDocument()
    expect(screen.queryByText('This is your cognitive graph')).not.toBeInTheDocument()
  })

  it('"Import from Google Drive" advances to the graph demo and fires callback', async () => {
    const user = userEvent.setup()
    const onImportDrive = vi.fn()
    render(<OnboardingWizard onComplete={vi.fn()} onImportDrive={onImportDrive} />)
    await user.click(screen.getByRole('button', { name: 'Get Started' }))
    await user.click(screen.getByRole('button', { name: 'Import from Google Drive' }))
    expect(onImportDrive).toHaveBeenCalledTimes(1)
    expect(
      screen.getByText('This is your cognitive graph'),
    ).toBeInTheDocument()
  })
})

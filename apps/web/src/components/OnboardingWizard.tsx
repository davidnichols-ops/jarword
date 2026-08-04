/** OnboardingWizard — first-run onboarding overlay for the Jarword web app.
 *
 * A full-screen, three-step wizard shown the first time a user opens Jarword:
 *   1. Welcome — value prop + "Get Started"
 *   2. Create or Import — sample document textarea + "Create Document" / GDrive
 *   3. Graph Demo — mini cognitive graph extracted from the sample document
 *
 * Completion (or skip) is persisted to localStorage under `jarword-onboarded`
 * so the wizard is not shown again. The App can clear that key to re-trigger
 * onboarding (e.g. a "Show Onboarding Again" button in settings).
 */

import { useEffect, useRef, useState } from 'react'
import { useStore } from '../store'
import { useFocusTrap } from '../hooks/useFocusTrap'
import {
  ONBOARDED_KEY,
  isOnboarded,
  markOnboarded,
  resetOnboarding,
} from '../lib/onboarding'

// Re-export for backward compatibility (tests import these from here).
export { ONBOARDED_KEY, isOnboarded, markOnboarded, resetOnboarding }

/** Sample document text pre-filled in step 2. */
export const SAMPLE_DOCUMENT = `# Understanding Neural Networks

Neural networks are computational models inspired by the human brain. They consist of layers of interconnected nodes that process information.

## Key Concepts

- **Neurons**: Basic processing units
- **Layers**: Input, hidden, and output layers
- **Weights**: Connection strengths between neurons
- **Activation functions**: Determine neuron output

Neural networks learn through backpropagation, adjusting weights to minimize error.`

/** Nodes extracted from the sample document (for the graph demo). */
const DEMO_NODES = [
  { id: 'nn', label: 'Neural Networks', x: 50, y: 100 },
  { id: 'neurons', label: 'Neurons', x: 220, y: 40 },
  { id: 'layers', label: 'Layers', x: 220, y: 100 },
  { id: 'weights', label: 'Weights', x: 220, y: 160 },
  { id: 'activation', label: 'Activation functions', x: 390, y: 70 },
  { id: 'backprop', label: 'Backpropagation', x: 390, y: 130 },
]

/** Edges extracted from the sample document (Neural Networks → has component → X). */
const DEMO_EDGES = [
  { from: 'nn', to: 'neurons', label: 'has component' },
  { from: 'nn', to: 'layers', label: 'has component' },
  { from: 'nn', to: 'weights', label: 'has component' },
  { from: 'nn', to: 'activation', label: 'has component' },
  { from: 'nn', to: 'backprop', label: 'learns via' },
]

export interface OnboardingWizardProps {
  /** Called when the user finishes (or skips) onboarding. */
  onComplete: () => void
  /** Called when the user picks the Google Drive import path. Optional. */
  onImportDrive?: () => void
}

type Step = 0 | 1 | 2

export function OnboardingWizard({ onComplete, onImportDrive }: OnboardingWizardProps) {
  const [step, setStep] = useState<Step>(0)
  const [text, setText] = useState(SAMPLE_DOCUMENT)
  const [creating, setCreating] = useState(false)
  const ingestText = useStore((s) => s.ingestText)
  const wizardRef = useRef<HTMLDivElement>(null)

  // Trap keyboard focus inside the wizard while it is open.
  useFocusTrap(wizardRef, true)

  // Escape completes (skips) the onboarding wizard.
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        e.stopPropagation()
        finish()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const finish = () => {
    markOnboarded()
    onComplete()
  }

  const handleCreate = async () => {
    setCreating(true)
    try {
      await ingestText(text, 'understanding-neural-networks.md', 'markdown')
    } catch {
      // Non-fatal for onboarding — the demo graph is static regardless.
    } finally {
      setCreating(false)
    }
    setStep(2)
  }

  const handleImportDrive = () => {
    if (onImportDrive) {
      onImportDrive()
    }
    // Still advance to the graph demo after kicking off import.
    setStep(2)
  }

  return (
    <div className="onboarding-overlay" role="dialog" aria-modal="true" aria-label="Jarword onboarding">
      <div className="onboarding-wizard" ref={wizardRef}>
        {/* Progress indicator */}
        <div className="onboarding-progress" aria-label="Onboarding progress">
          {[0, 1, 2].map((i) => (
            <span
              key={i}
              className={`onboarding-dot ${i === step ? 'onboarding-dot-active' : ''}`}
              aria-current={i === step ? 'step' : undefined}
            />
          ))}
        </div>

        {step === 0 && (
          <div className="onboarding-step onboarding-step-enter">
            <div className="onboarding-logo">Jarword</div>
            <h1 className="onboarding-title">Jarword turns documents into understanding</h1>
            <p className="onboarding-subtitle">
              Your documents become a living knowledge graph you can explore, query, and edit.
            </p>
            <div className="onboarding-buttons">
              <button
                type="button"
                className="onboarding-btn-primary"
                onClick={() => setStep(1)}
              >
                Get Started
              </button>
            </div>
          </div>
        )}

        {step === 1 && (
          <div className="onboarding-step onboarding-step-enter">
            <h1 className="onboarding-title">Create your first document</h1>
            <p className="onboarding-subtitle">
              We&apos;ve pre-filled a sample document. Edit it or create your own.
            </p>
            <textarea
              className="onboarding-textarea"
              value={text}
              onChange={(e) => setText(e.target.value)}
              aria-label="Sample document text"
            />
            <div className="onboarding-buttons">
              <button
                type="button"
                className="onboarding-btn-primary"
                onClick={handleCreate}
                disabled={creating}
              >
                {creating ? 'Creating…' : 'Create Document'}
              </button>
              <button
                type="button"
                className="onboarding-btn-secondary"
                onClick={handleImportDrive}
              >
                Import from Google Drive
              </button>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="onboarding-step onboarding-step-enter">
            <h1 className="onboarding-title">This is your cognitive graph</h1>
            <p className="onboarding-subtitle">
              You can edit the graph and your documents update automatically.
            </p>
            <div className="onboarding-graph-demo" aria-label="Cognitive graph demo">
              <svg width="100%" height="200" viewBox="0 0 480 200" role="img" aria-label="Mini cognitive graph">
                {/* Edges */}
                {DEMO_EDGES.map((edge, i) => {
                  const from = DEMO_NODES.find((n) => n.id === edge.from)!
                  const to = DEMO_NODES.find((n) => n.id === edge.to)!
                  return (
                    <g key={`edge-${i}`}>
                      <line
                        x1={from.x}
                        y1={from.y}
                        x2={to.x}
                        y2={to.y}
                        stroke="var(--border-strong, #94a3b8)"
                        strokeWidth="1.5"
                      />
                      <text
                        x={(from.x + to.x) / 2}
                        y={(from.y + to.y) / 2 - 4}
                        textAnchor="middle"
                        fontSize="9"
                        fill="var(--text-dim, #475569)"
                      >
                        {edge.label}
                      </text>
                    </g>
                  )
                })}
                {/* Nodes */}
                {DEMO_NODES.map((node) => (
                  <g key={node.id}>
                    <circle
                      cx={node.x}
                      cy={node.y}
                      r="6"
                      fill="var(--accent, #6366f1)"
                    />
                    <text
                      x={node.x}
                      y={node.y - 12}
                      textAnchor="middle"
                      fontSize="11"
                      fill="var(--text, #0f172a)"
                    >
                      {node.label}
                    </text>
                  </g>
                ))}
              </svg>
            </div>
            <div className="onboarding-buttons">
              <button
                type="button"
                className="onboarding-btn-secondary"
                onClick={() => setStep(1)}
              >
                Back
              </button>
              <button
                type="button"
                className="onboarding-btn-primary"
                onClick={finish}
              >
                Start Using Jarword
              </button>
            </div>
          </div>
        )}

        {/* Skip link — available on every step */}
        <button type="button" className="onboarding-skip" onClick={finish}>
          Skip
        </button>
      </div>
    </div>
  )
}

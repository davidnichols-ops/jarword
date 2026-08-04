/** Tests for LLMExtractorDialog — LLM-based extraction modal. */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { LLMExtractorDialog } from './LLMExtractorDialog'
import { useStore } from '../store'
import { api } from '../api/client'
import type { LLMExtractResult } from '../api/client'

// Mock the API client.
vi.mock('../api/client', () => ({
  api: {
    getLLMProviders: vi.fn(),
    extractWithLLM: vi.fn(),
    submitPatch: vi.fn(),
  },
}))

// Mock toast to avoid side effects.
vi.mock('../lib/toast', () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}))

// Mock store
vi.mock('../store', async () => {
  const actual = await vi.importActual<typeof import('../store')>('../store')
  return {
    ...actual,
    useStore: actual.useStore,
  }
})

const mockProviders = [
  { name: 'ollama', label: 'Ollama (local)', available: true, models: ['llama3.1:8b', 'qwen2.5:7b'] },
  { name: 'mlx', label: 'MLX (Apple Silicon)', available: false, models: [] },
  { name: 'openai', label: 'OpenAI-compatible', available: false, models: [] },
]

const mockExtractResult: LLMExtractResult = {
  nodes: [
    { id: 'n1', label: 'YOLO11', kind: 'concept', content: 'Detection model', provenance: [], confidence: 0.9, attributes: {}, created_at: '', updated_at: '' },
    { id: 'n2', label: 'CoreML', kind: 'tool', content: 'Inference framework', provenance: [], confidence: 0.8, attributes: {}, created_at: '', updated_at: '' },
  ],
  edges: [
    { id: 'e1', src: 'n1', dst: 'n2', kind: 'depends_on', provenance: [], confidence: 0.7, attributes: {}, created_at: '', updated_at: '' },
  ],
  confidence_scores: { n1: 0.9, n2: 0.8 },
  duration_ms: 42,
  provider: 'ollama',
  model: 'llama3.1:8b',
  used_fallback: true,
  graph_id: 'g1',
  node_count: 2,
  edge_count: 1,
}

const mockProject = { id: 'p1', name: 'Test', path: '/tmp/test', created_at: '2026-01-01' }
const mockDocument = {
  id: 'doc1',
  project_id: 'p1',
  filename: 'test.md',
  format: 'md',
  content: '# Test\n\nSome content.',
  chunks: [],
  created_at: '2026-01-01',
  lossy: false,
}
const mockGraph = {
  id: 'g1',
  project_id: 'p1',
  parent_id: null,
  document_ids: ['doc1'],
  nodes: [],
  edges: [],
  meta: { model: 'test', prompt_id: 'p', extracted_at: '2026-01-01', provider: 'test', method: 'rule' },
  created_at: '2026-01-01',
  node_count: 0,
  edge_count: 0,
}

describe('LLMExtractorDialog', () => {
  beforeEach(() => {
    vi.mocked(api.getLLMProviders).mockResolvedValue({ providers: mockProviders })
    vi.mocked(api.extractWithLLM).mockResolvedValue(mockExtractResult)
    vi.mocked(api.submitPatch).mockResolvedValue({ accepted: true, patch_id: 'patch1', new_graph_id: 'g2' })
    useStore.setState({
      currentProject: mockProject,
      currentDocument: mockDocument,
      currentGraph: mockGraph,
      documents: [mockDocument],
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders nothing when open is false', () => {
    render(<LLMExtractorDialog open={false} onClose={() => {}} />)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('renders the dialog when open is true', () => {
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByText('Extract with LLM')).toBeInTheDocument()
  })

  it('has aria-modal="true" on the dialog', () => {
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-modal', 'true')
  })

  it('closes on Escape key', () => {
    const onClose = vi.fn()
    render(<LLMExtractorDialog open={true} onClose={onClose} />)
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(onClose).toHaveBeenCalled()
  })

  it('closes on X button click', () => {
    const onClose = vi.fn()
    render(<LLMExtractorDialog open={true} onClose={onClose} />)
    fireEvent.click(screen.getByLabelText('Close LLM extractor dialog'))
    expect(onClose).toHaveBeenCalled()
  })

  it('closes on backdrop click', () => {
    const onClose = vi.fn()
    render(<LLMExtractorDialog open={true} onClose={onClose} />)
    fireEvent.click(screen.getByRole('dialog'))
    expect(onClose).toHaveBeenCalled()
  })

  it('loads providers from the API on open', async () => {
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.getLLMProviders).toHaveBeenCalledWith('p1')
    })
  })

  it('shows all 3 provider options in the dropdown', async () => {
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.getLLMProviders).toHaveBeenCalled()
    })
    // Wait for providers to load and auto-select the first available.
    await waitFor(() => {
      const select = screen.getByLabelText('LLM provider') as HTMLSelectElement
      expect(select.value).toBe('ollama')
    })
    const select = screen.getByLabelText('LLM provider') as HTMLSelectElement
    const options = Array.from(select.options)
    expect(options.length).toBe(3)
    const texts = options.map((o) => o.textContent ?? '')
    expect(texts.some((t) => t.startsWith('Ollama (local)'))).toBe(true)
    expect(texts.some((t) => t.startsWith('MLX (Apple Silicon)'))).toBe(true)
    expect(texts.some((t) => t.startsWith('OpenAI-compatible'))).toBe(true)
  })

  it('auto-selects the first available provider and its model', async () => {
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      const providerSelect = screen.getByLabelText('LLM provider') as HTMLSelectElement
      expect(providerSelect.value).toBe('ollama')
      const modelSelect = screen.getByLabelText('LLM model') as HTMLSelectElement
      expect(modelSelect.value).toBe('llama3.1:8b')
    })
  })

  it('shows unavailable hint when provider is not running', async () => {
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.getLLMProviders).toHaveBeenCalled()
    })
    // Switch to mlx (unavailable)
    fireEvent.change(screen.getByLabelText('LLM provider'), { target: { value: 'mlx' } })
    expect(screen.getByTestId('llm-provider-unavailable')).toBeInTheDocument()
  })

  it('starts extraction and shows results on button click', async () => {
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.getLLMProviders).toHaveBeenCalled()
    })
    fireEvent.click(screen.getByLabelText('Start LLM extraction'))
    await waitFor(() => {
      expect(api.extractWithLLM).toHaveBeenCalled()
    })
    await waitFor(() => {
      expect(screen.getByTestId('llm-results')).toBeInTheDocument()
    })
  })

  it('shows node count and duration in results summary', async () => {
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.getLLMProviders).toHaveBeenCalled()
    })
    fireEvent.click(screen.getByLabelText('Start LLM extraction'))
    await waitFor(() => {
      expect(screen.getByTestId('llm-results-summary')).toHaveTextContent('2 nodes')
      expect(screen.getByTestId('llm-results-summary')).toHaveTextContent('1 edges')
      expect(screen.getByTestId('llm-results-summary')).toHaveTextContent('42ms')
    })
  })

  it('shows fallback badge when used_fallback is true', async () => {
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.getLLMProviders).toHaveBeenCalled()
    })
    fireEvent.click(screen.getByLabelText('Start LLM extraction'))
    await waitFor(() => {
      expect(screen.getByTestId('llm-fallback-badge')).toBeInTheDocument()
    })
  })

  it('shows extracted nodes in the preview list', async () => {
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.getLLMProviders).toHaveBeenCalled()
    })
    fireEvent.click(screen.getByLabelText('Start LLM extraction'))
    await waitFor(() => {
      expect(screen.getByTestId('llm-node-list')).toBeInTheDocument()
    })
    expect(screen.getByText('YOLO11')).toBeInTheDocument()
    expect(screen.getByText('CoreML')).toBeInTheDocument()
  })

  it('shows error message when extraction fails', async () => {
    vi.mocked(api.extractWithLLM).mockRejectedValueOnce(new Error('Server error'))
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.getLLMProviders).toHaveBeenCalled()
    })
    fireEvent.click(screen.getByLabelText('Start LLM extraction'))
    await waitFor(() => {
      expect(screen.getByTestId('llm-error')).toHaveTextContent('Server error')
    })
  })

  it('shows no-project message when no project is loaded', () => {
    useStore.setState({ currentProject: null })
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    expect(screen.getByTestId('llm-no-project')).toBeInTheDocument()
    expect(screen.queryByLabelText('LLM provider')).not.toBeInTheDocument()
  })

  it('applies extracted graph via submitPatch on apply button click', async () => {
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.getLLMProviders).toHaveBeenCalled()
    })
    fireEvent.click(screen.getByLabelText('Start LLM extraction'))
    await waitFor(() => {
      expect(screen.getByTestId('llm-apply-btn')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByTestId('llm-apply-btn'))
    await waitFor(() => {
      expect(api.submitPatch).toHaveBeenCalledWith('p1', expect.objectContaining({
        author: 'llm-extractor-ui',
        intent: expect.stringContaining('LLM extraction'),
      }))
    })
  })

  it('shows Applied state after successful apply', async () => {
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.getLLMProviders).toHaveBeenCalled()
    })
    fireEvent.click(screen.getByLabelText('Start LLM extraction'))
    await waitFor(() => {
      expect(screen.getByTestId('llm-apply-btn')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByTestId('llm-apply-btn'))
    await waitFor(() => {
      expect(screen.getByText('Applied')).toBeInTheDocument()
    })
  })

  it('shows compare view when compare toggle is enabled', async () => {
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.getLLMProviders).toHaveBeenCalled()
    })
    // Enable compare mode
    const compareCheckbox = screen.getByLabelText('Compare with deterministic extractor')
    fireEvent.click(compareCheckbox)
    fireEvent.click(screen.getByLabelText('Start LLM extraction'))
    await waitFor(() => {
      expect(api.extractWithLLM).toHaveBeenCalledTimes(2)
    })
    await waitFor(() => {
      expect(screen.getByTestId('llm-compare')).toBeInTheDocument()
    })
  })

  it('disables extract button while extracting', async () => {
    // Make extraction hang to keep the button disabled.
    vi.mocked(api.extractWithLLM).mockReturnValueOnce(new Promise(() => {}))
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.getLLMProviders).toHaveBeenCalled()
    })
    const btn = screen.getByLabelText('Start LLM extraction') as HTMLButtonElement
    fireEvent.click(btn)
    await waitFor(() => {
      expect(btn.disabled).toBe(true)
    })
  })

  it('shows progress bar during extraction', async () => {
    vi.mocked(api.extractWithLLM).mockReturnValueOnce(new Promise((resolve) => {
      setTimeout(() => resolve(mockExtractResult), 100)
    }))
    render(<LLMExtractorDialog open={true} onClose={() => {}} />)
    await waitFor(() => {
      expect(api.getLLMProviders).toHaveBeenCalled()
    })
    fireEvent.click(screen.getByLabelText('Start LLM extraction'))
    await waitFor(() => {
      expect(screen.getByTestId('llm-progress')).toBeInTheDocument()
    })
  })
})

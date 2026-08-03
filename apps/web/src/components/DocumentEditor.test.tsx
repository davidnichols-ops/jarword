/** Component tests for DocumentEditor — TipTap editor with KaTeX math.
 *
 * Verifies: rendering, typing, toolbar buttons, math rendering, word count.
 */

import { describe, it, expect, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useStore } from '../store'
import { DocumentEditor } from './DocumentEditor'
import { MathRenderer } from './MathRenderer'
import type { Document } from '../types'

function makeDocument(overrides: Partial<Document> = {}): Document {
  return {
    id: 'd1',
    project_id: 'p1',
    filename: 'test.md',
    format: 'markdown',
    content: 'Hello world this is test content for the editor.',
    chunks: [],
    created_at: '2026-01-01',
    lossy: false,
    ...overrides,
  }
}

describe('DocumentEditor', () => {
  beforeEach(() => {
    useStore.setState({
      currentDocument: null,
      selectedNode: null,
      highlightedSpans: [],
      currentGraph: null,
      searchNodeIds: null,
    })
  })

  it('shows empty state when no document loaded', () => {
    render(<DocumentEditor />)
    expect(screen.getByText('No document loaded')).toBeInTheDocument()
    expect(
      screen.getByText('Ingest text to see it here with provenance highlights.')
    ).toBeInTheDocument()
  })

  it('renders the editor when a document is loaded', () => {
    useStore.setState({ currentDocument: makeDocument() })
    render(<DocumentEditor />)
    expect(screen.getByText('test.md')).toBeInTheDocument()
  })

  it('shows document format badge', () => {
    useStore.setState({ currentDocument: makeDocument() })
    render(<DocumentEditor />)
    expect(screen.getByText('markdown')).toBeInTheDocument()
  })

  it('shows toolbar buttons in edit mode', () => {
    useStore.setState({ currentDocument: makeDocument() })
    render(<DocumentEditor />)
    expect(screen.getByLabelText('Bold')).toBeInTheDocument()
    expect(screen.getByLabelText('Italic')).toBeInTheDocument()
    expect(screen.getByLabelText('Heading 1')).toBeInTheDocument()
    expect(screen.getByLabelText('Bullet list')).toBeInTheDocument()
    expect(screen.getByLabelText('Blockquote')).toBeInTheDocument()
    expect(screen.getByLabelText('Code block')).toBeInTheDocument()
  })

  it('shows undo and redo buttons', () => {
    useStore.setState({ currentDocument: makeDocument() })
    render(<DocumentEditor />)
    expect(screen.getByLabelText('Undo')).toBeInTheDocument()
    expect(screen.getByLabelText('Redo')).toBeInTheDocument()
  })

  it('shows export to markdown button', () => {
    useStore.setState({ currentDocument: makeDocument() })
    render(<DocumentEditor />)
    expect(screen.getByLabelText('Export to markdown')).toBeInTheDocument()
  })

  it('shows word count display', async () => {
    useStore.setState({ currentDocument: makeDocument() })
    render(<DocumentEditor />)
    await waitFor(() => {
      expect(screen.getByText(/words/)).toBeInTheDocument()
    })
  })

  it('typing produces content in the editor', async () => {
    const user = userEvent.setup()
    useStore.setState({ currentDocument: makeDocument({ content: '' }) })
    render(<DocumentEditor />)
    const editor = document.querySelector('.ProseMirror') as HTMLElement
    expect(editor).toBeTruthy()
    await user.click(editor)
    await user.type(editor, 'Hello typed content')
    await waitFor(() => {
      expect(editor.textContent).toContain('Hello typed content')
    })
  })

  it('shows search input with placeholder', () => {
    useStore.setState({ currentDocument: makeDocument() })
    render(<DocumentEditor />)
    expect(screen.getByLabelText('Search in document')).toBeInTheDocument()
  })

  it('shows selection info when a node is selected', () => {
    const doc = makeDocument()
    useStore.setState({
      currentDocument: doc,
      selectedNode: {
        id: 'n1',
        label: 'TestConcept',
        kind: 'concept',
        content: 'test',
        provenance: [
          {
            document_id: 'd1',
            chunk_id: 'c1',
            char_start: 0,
            char_end: 5,
            snippet: 'Hello',
          },
        ],
        confidence: 0.9,
        attributes: {},
        created_at: '2026-01-01',
        updated_at: '2026-01-01',
      },
      highlightedSpans: [{ start: 0, end: 5 }],
    })
    render(<DocumentEditor />)
    expect(screen.getByText('TestConcept')).toBeInTheDocument()
  })

  it('shows lossy badge when document is lossy', () => {
    useStore.setState({ currentDocument: makeDocument({ lossy: true }) })
    render(<DocumentEditor />)
    expect(screen.getByText('lossy')).toBeInTheDocument()
  })

  it('shows chunk count badge', () => {
    useStore.setState({
      currentDocument: makeDocument({
        chunks: [
          {
            id: 'c1',
            document_id: 'd1',
            kind: 'paragraph',
            content: 'chunk',
            char_start: 0,
            char_end: 5,
            section: '',
            section_level: 0,
            metadata: {},
          },
        ],
      }),
    })
    render(<DocumentEditor />)
    expect(screen.getByText('1 chunks')).toBeInTheDocument()
  })

  it('switches to read mode via toggle button', async () => {
    const user = userEvent.setup()
    useStore.setState({ currentDocument: makeDocument() })
    render(<DocumentEditor />)
    // In edit mode, toolbar is visible
    expect(screen.getByLabelText('Bold')).toBeInTheDocument()
    // Click read mode toggle
    const toggle = screen.getByLabelText('Switch to read mode')
    await user.click(toggle)
    // Toolbar should be hidden
    expect(screen.queryByLabelText('Bold')).not.toBeInTheDocument()
  })

  it('does not show toolbar in readOnly mode', () => {
    useStore.setState({ currentDocument: makeDocument() })
    render(<DocumentEditor readOnly />)
    expect(screen.queryByLabelText('Bold')).not.toBeInTheDocument()
  })
})

describe('MathRenderer', () => {
  it('renders valid inline LaTeX', () => {
    const { container } = render(<MathRenderer tex="E=mc^2" />)
    // KaTeX renders to .katex-html
    expect(container.querySelector('.katex')).toBeTruthy()
  })

  it('renders valid display mode LaTeX', () => {
    const { container } = render(<MathRenderer tex="\\sum_{i=1}^{n} i" displayMode />)
    expect(container.querySelector('.katex')).toBeTruthy()
    expect(container.querySelector('.math-display')).toBeTruthy()
  })

  it('shows error for invalid LaTeX', () => {
    render(<MathRenderer tex="\\invalidcommand{" />)
    expect(screen.getByText(/Math error/)).toBeInTheDocument()
  })

  it('renders inline mode by default', () => {
    const { container } = render(<MathRenderer tex="x^2" />)
    expect(container.querySelector('.math-inline')).toBeTruthy()
    expect(container.querySelector('.math-display')).toBeFalsy()
  })

  it('updates when tex prop changes', () => {
    const { container, rerender } = render(<MathRenderer tex="a+b" />)
    expect(container.querySelector('.katex')).toBeTruthy()
    rerender(<MathRenderer tex="c+d" />)
    expect(container.querySelector('.katex')).toBeTruthy()
  })
})

describe('EditorToolbar', () => {
  it('renders nothing when editor is null', async () => {
    const { EditorToolbar } = await import('./EditorToolbar')
    const { container } = render(<EditorToolbar editor={null} />)
    expect(container.firstChild).toBeNull()
  })
})

describe('Markdown utilities', () => {
  it('counts words correctly', async () => {
    const { countWords } = await import('../utils/markdown')
    expect(countWords('')).toBe(0)
    expect(countWords('hello')).toBe(1)
    expect(countWords('hello world foo')).toBe(3)
    expect(countWords('  hello   world  ')).toBe(2)
  })

  it('converts content to text', async () => {
    const { contentToText } = await import('../utils/markdown')
    const content = {
      type: 'doc',
      content: [
        { type: 'paragraph', content: [{ type: 'text', text: 'Hello' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'World' }] },
      ],
    }
    expect(contentToText(content)).toBe('HelloWorld')
  })

  it('converts content to markdown', async () => {
    const { contentToMarkdown } = await import('../utils/markdown')
    const content = {
      type: 'doc',
      content: [
        {
          type: 'heading',
          attrs: { level: 1 },
          content: [{ type: 'text', text: 'Title' }],
        },
        {
          type: 'paragraph',
          content: [
            { type: 'text', text: 'bold text', marks: [{ type: 'bold' }] },
          ],
        },
        {
          type: 'math',
          attrs: { tex: 'E=mc^2', displayMode: false },
        },
      ],
    }
    const md = contentToMarkdown(content)
    expect(md).toContain('# Title')
    expect(md).toContain('**bold text**')
    expect(md).toContain('$E=mc^2$')
  })
})

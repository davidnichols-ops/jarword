/** Tests for Feature 52: Table and image support in DocumentEditor.
 *
 * Verifies: editor renders with table/image extensions, toolbar buttons
 * exist, and clicking them invokes the correct editor commands.
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useStore } from '../store'
import { DocumentEditor } from './DocumentEditor'
import { EditorToolbar } from './EditorToolbar'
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

/** Build a mock editor with a chainable command API. */
function makeMockEditor() {
  const run = vi.fn()
  const chain = {
    focus: vi.fn().mockReturnThis(),
    insertTable: vi.fn().mockReturnThis(),
    setImage: vi.fn().mockReturnThis(),
    toggleBold: vi.fn().mockReturnThis(),
    toggleItalic: vi.fn().mockReturnThis(),
    toggleStrike: vi.fn().mockReturnThis(),
    toggleHeading: vi.fn().mockReturnThis(),
    toggleBulletList: vi.fn().mockReturnThis(),
    toggleOrderedList: vi.fn().mockReturnThis(),
    toggleTaskList: vi.fn().mockReturnThis(),
    toggleBlockquote: vi.fn().mockReturnThis(),
    toggleCodeBlock: vi.fn().mockReturnThis(),
    extendMarkRange: vi.fn().mockReturnThis(),
    setLink: vi.fn().mockReturnThis(),
    unsetLink: vi.fn().mockReturnThis(),
    insertContent: vi.fn().mockReturnThis(),
    undo: vi.fn().mockReturnThis(),
    redo: vi.fn().mockReturnThis(),
    run,
  }
  // can().chain() returns a chain-like object whose terminal .run() returns boolean
  const canChain = {
    focus: vi.fn().mockReturnThis(),
    insertTable: vi.fn().mockReturnThis(),
    toggleBold: vi.fn().mockReturnThis(),
    toggleItalic: vi.fn().mockReturnThis(),
    toggleStrike: vi.fn().mockReturnThis(),
    toggleHeading: vi.fn().mockReturnThis(),
    toggleBulletList: vi.fn().mockReturnThis(),
    toggleOrderedList: vi.fn().mockReturnThis(),
    toggleTaskList: vi.fn().mockReturnThis(),
    toggleBlockquote: vi.fn().mockReturnThis(),
    toggleCodeBlock: vi.fn().mockReturnThis(),
    undo: vi.fn().mockReturnThis(),
    redo: vi.fn().mockReturnThis(),
    run: vi.fn().mockReturnValue(true),
  }
  const canObj = {
    chain: vi.fn(() => canChain),
  }
  const editor = {
    isActive: vi.fn().mockReturnValue(false),
    chain: vi.fn(() => chain),
    can: vi.fn(() => canObj),
    getAttributes: vi.fn().mockReturnValue({}),
    isDestroyed: false,
    getText: vi.fn().mockReturnValue(''),
    getJSON: vi.fn().mockReturnValue({ type: 'doc', content: [] }),
    commands: { setContent: vi.fn() },
    view: { dom: document.createElement('div') },
  }
  return { editor: editor as any, chain, canChain }
}

describe('EditorTablesImages — DocumentEditor integration', () => {
  beforeEach(() => {
    useStore.setState({
      currentDocument: null,
      selectedNode: null,
      highlightedSpans: [],
      currentGraph: null,
      searchNodeIds: null,
    })
  })

  it('renders the editor with table and image extensions loaded', async () => {
    useStore.setState({ currentDocument: makeDocument() })
    render(<DocumentEditor />)
    await waitFor(() => {
      expect(screen.getByText('test.md')).toBeInTheDocument()
    })
    // The ProseMirror element should be present (editor initialized)
    const pm = document.querySelector('.ProseMirror')
    expect(pm).toBeTruthy()
  })

  it('shows the Insert Table toolbar button', async () => {
    useStore.setState({ currentDocument: makeDocument() })
    render(<DocumentEditor />)
    await waitFor(() => {
      expect(screen.getByLabelText('Insert table')).toBeInTheDocument()
    })
  })

  it('shows the Insert Image toolbar button', async () => {
    useStore.setState({ currentDocument: makeDocument() })
    render(<DocumentEditor />)
    await waitFor(() => {
      expect(screen.getByLabelText('Insert image')).toBeInTheDocument()
    })
  })

  it('clicking Insert Table calls the editor insertTable command', async () => {
    const user = userEvent.setup()
    const { editor, chain } = makeMockEditor()
    render(<EditorToolbar editor={editor} />)
    const btn = screen.getByLabelText('Insert table')
    await user.click(btn)
    expect(chain.insertTable).toHaveBeenCalledWith({
      rows: 3,
      cols: 3,
      withHeaderRow: true,
    })
    expect(chain.run).toHaveBeenCalled()
  })

  it('clicking Insert Image opens a prompt and calls setImage', async () => {
    const promptSpy = vi.spyOn(window, 'prompt').mockReturnValue('https://example.com/img.png')
    const user = userEvent.setup()
    const { editor, chain } = makeMockEditor()
    render(<EditorToolbar editor={editor} />)
    const btn = screen.getByLabelText('Insert image')
    await user.click(btn)
    expect(promptSpy).toHaveBeenCalledWith('Enter image URL:', 'https://')
    expect(chain.setImage).toHaveBeenCalledWith({ src: 'https://example.com/img.png' })
    expect(chain.run).toHaveBeenCalled()
    promptSpy.mockRestore()
  })

  it('clicking Insert Image does nothing when prompt is cancelled', async () => {
    const promptSpy = vi.spyOn(window, 'prompt').mockReturnValue(null)
    const user = userEvent.setup()
    const { editor, chain } = makeMockEditor()
    render(<EditorToolbar editor={editor} />)
    const btn = screen.getByLabelText('Insert image')
    await user.click(btn)
    expect(chain.setImage).not.toHaveBeenCalled()
    expect(chain.run).not.toHaveBeenCalled()
    promptSpy.mockRestore()
  })
})

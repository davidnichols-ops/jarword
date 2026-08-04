/** Component tests for ChatPanel — LLM chat surface.
 *
 * Verifies: empty state, sending a message, receiving a response, tool-use
 * display, typing indicator, quick actions, markdown rendering, chat history
 * persistence, error handling, and graph reference links.
 */

import { describe, it, expect, beforeEach, vi, afterEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {
  ChatPanel,
  QUICK_ACTIONS,
  loadChatHistory,
  saveChatHistory,
  chatStorageKey,
  splitGraphRefs,
  renderMarkdown,
  type ChatMessage,
} from './ChatPanel'
import { api } from '../api/client'
import { useStore } from '../store'
import type { Node, Edge, CogGraph } from '../types'

// Mock the API client — only `chat` is used by ChatPanel.
vi.mock('../api/client', () => ({
  api: {
    chat: vi.fn(),
  },
}))

// ─── Test helpers ─────────────────────────────────────────────────────────

function makeNode(overrides: Partial<Node> = {}): Node {
  return {
    id: 'n1',
    label: 'YOLO11',
    kind: 'tool',
    content: 'YOLO11 is a tool for object detection.',
    provenance: [
      { document_id: 'd1', chunk_id: 'c1', char_start: 0, char_end: 6, snippet: 'YOLO11' },
    ],
    confidence: 0.85,
    attributes: {},
    created_at: '2026-01-01',
    updated_at: '2026-01-01',
    ...overrides,
  }
}

function makeEdge(overrides: Partial<Edge> = {}): Edge {
  return {
    id: 'e1',
    src: 'n1',
    dst: 'n2',
    kind: 'depends_on',
    provenance: [],
    confidence: 0.9,
    attributes: {},
    created_at: '2026-01-01',
    updated_at: '2026-01-01',
    ...overrides,
  }
}

function makeGraph(nodes: Node[] = [], edges: Edge[] = []): CogGraph {
  return {
    id: 'g1',
    project_id: 'p1',
    parent_id: null,
    document_ids: ['d1'],
    nodes,
    edges,
    meta: {
      model: 'test',
      prompt_id: 'p',
      extracted_at: '2026-01-01',
      provider: 'test',
      method: 'regex',
    },
    created_at: '2026-01-01',
    node_count: nodes.length,
    edge_count: edges.length,
  }
}

/** Mock the api.chat response. */
function mockChatResponse(overrides: Partial<{
  message: string
  tool_calls: any[]
  patch_proposals: any[]
  error: string | null
}> = {}) {
  vi.mocked(api.chat).mockResolvedValueOnce({
    message: 'Here is a summary of your graph.',
    tool_calls: [],
    patch_proposals: [],
    error: null,
    ...overrides,
  })
}

// ─── Tests ────────────────────────────────────────────────────────────────

describe('ChatPanel', () => {
  beforeEach(() => {
    localStorage.clear()
    useStore.setState({
      currentGraph: null,
      selectedNode: null,
      focusedNodeId: null,
      view: 'document',
    })
    vi.restoreAllMocks()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  // 1. Empty state — no project
  it('shows empty state when no project is selected', () => {
    render(<ChatPanel projectId={null} />)
    expect(screen.getByText('Chat with your graph')).toBeInTheDocument()
    expect(
      screen.getByText('Open a project to start a conversation with the Jarword assistant.'),
    ).toBeInTheDocument()
  })

  // 2. Welcome state — project selected, no messages
  it('shows welcome message when a project is selected but no messages', () => {
    render(<ChatPanel projectId="p1" />)
    expect(screen.getByText('Ask about your graph')).toBeInTheDocument()
    expect(screen.getByPlaceholderText(/Ask about your graph/)).toBeInTheDocument()
  })

  // 3. Sending a message
  it('sends a user message and displays it in the list', async () => {
    mockChatResponse()
    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    const input = screen.getByLabelText('Chat message input')
    await user.type(input, 'What is in my graph?')
    await user.click(screen.getByLabelText('Send message'))
    // The user message appears right-aligned.
    await waitFor(() => {
      expect(screen.getByText('What is in my graph?')).toBeInTheDocument()
    })
  })

  // 4. Receiving a response
  it('displays the assistant response after sending', async () => {
    mockChatResponse({ message: 'Your graph has 5 nodes and 3 edges.' })
    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    const input = screen.getByLabelText('Chat message input')
    await user.type(input, 'Summarize')
    await user.click(screen.getByLabelText('Send message'))
    await waitFor(() => {
      expect(screen.getByText('Your graph has 5 nodes and 3 edges.')).toBeInTheDocument()
    })
  })

  // 5. Tool-use display
  it('displays tool-use results when the assistant used tools', async () => {
    mockChatResponse({
      message: 'I queried the graph.',
      tool_calls: [{ name: 'query_graph', args: { query: 'kind:tool' } }],
    })
    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    const input = screen.getByLabelText('Chat message input')
    await user.type(input, 'What tools are in the graph?')
    await user.click(screen.getByLabelText('Send message'))
    await waitFor(() => {
      expect(screen.getByText('Tools used (1)')).toBeInTheDocument()
      expect(screen.getByText('Query Graph')).toBeInTheDocument()
    })
  })

  // 6. Typing indicator
  it('shows a typing indicator while waiting for a response', async () => {
    // Create a promise we control so we can assert the typing indicator
    // before the response resolves.
    let resolveChat: (val: any) => void = () => {}
    const chatPromise = new Promise((resolve) => {
      resolveChat = resolve
    })
    vi.mocked(api.chat).mockReturnValueOnce(chatPromise as any)

    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    const input = screen.getByLabelText('Chat message input')
    await user.type(input, 'Hello')
    await user.click(screen.getByLabelText('Send message'))

    await waitFor(() => {
      expect(screen.getByLabelText('Assistant is typing')).toBeInTheDocument()
    })

    // Resolve so the component unmounts cleanly.
    resolveChat({
      message: 'Hi there!',
      tool_calls: [],
      patch_proposals: [],
      error: null,
    })
    await waitFor(() => {
      expect(screen.getByText('Hi there!')).toBeInTheDocument()
    })
  })

  // 7. Quick actions
  it('renders the three quick-action buttons', () => {
    render(<ChatPanel projectId="p1" />)
    expect(screen.getByText('Summarize graph')).toBeInTheDocument()
    expect(screen.getByText('Find contradictions')).toBeInTheDocument()
    expect(screen.getByText('Suggest patches')).toBeInTheDocument()
  })

  // 8. Quick actions send the correct message
  it('clicking a quick-action button sends the corresponding message', async () => {
    mockChatResponse()
    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    await user.click(screen.getByText('Summarize graph'))
    // The quick action message should appear as a user message.
    await waitFor(() => {
      expect(
        screen.getByText(QUICK_ACTIONS[0].message),
      ).toBeInTheDocument()
    })
  })

  // 9. Markdown rendering — bold and code
  it('renders markdown bold and inline code in assistant messages', async () => {
    mockChatResponse({ message: 'This is **bold** and `code` text.' })
    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    const input = screen.getByLabelText('Chat message input')
    await user.type(input, 'test')
    await user.click(screen.getByLabelText('Send message'))
    await waitFor(() => {
      // The bold text is wrapped in <strong><span>bold</span></strong>.
      expect(screen.getByText('bold').closest('strong')).not.toBeNull()
      expect(screen.getByText('code').tagName).toBe('CODE')
    })
  })

  // 10. Markdown rendering — lists
  it('renders markdown bullet and ordered lists', async () => {
    mockChatResponse({
      message: 'Here are the nodes:\n- Node A\n- Node B\n\n1. First\n2. Second',
    })
    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    const input = screen.getByLabelText('Chat message input')
    await user.type(input, 'list')
    await user.click(screen.getByLabelText('Send message'))
    await waitFor(() => {
      expect(screen.getByText('Node A')).toBeInTheDocument()
      expect(screen.getByText('Node B')).toBeInTheDocument()
      expect(screen.getByText('First')).toBeInTheDocument()
      expect(screen.getByText('Second')).toBeInTheDocument()
    })
  })

  // 11. Chat history persistence
  it('persists chat history to localStorage per project', async () => {
    mockChatResponse()
    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    const input = screen.getByLabelText('Chat message input')
    await user.type(input, 'Persist me')
    await user.click(screen.getByLabelText('Send message'))
    await waitFor(() => {
      expect(screen.getByText('Persist me')).toBeInTheDocument()
    })
    // The history should be saved to localStorage under the project key.
    const stored = localStorage.getItem(chatStorageKey('p1'))
    expect(stored).not.toBeNull()
    const parsed = JSON.parse(stored!) as ChatMessage[]
    expect(parsed.length).toBeGreaterThanOrEqual(1)
    expect(parsed[0].content).toBe('Persist me')
  })

  // 12. Chat history persistence — loads on mount
  it('loads persisted chat history on mount', () => {
    const history: ChatMessage[] = [
      {
        id: 'msg-1',
        role: 'user',
        content: 'Previous question',
        timestamp: '2026-01-01T00:00:00.000Z',
      },
      {
        id: 'msg-2',
        role: 'assistant',
        content: 'Previous answer',
        timestamp: '2026-01-01T00:00:01.000Z',
      },
    ]
    saveChatHistory('p1', history)
    render(<ChatPanel projectId="p1" />)
    expect(screen.getByText('Previous question')).toBeInTheDocument()
    expect(screen.getByText('Previous answer')).toBeInTheDocument()
  })

  // 13. Error handling — API error
  it('displays an error message when the chat request fails', async () => {
    vi.mocked(api.chat).mockRejectedValueOnce(new Error('Network failure'))
    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    const input = screen.getByLabelText('Chat message input')
    await user.type(input, 'error test')
    await user.click(screen.getByLabelText('Send message'))
    await waitFor(() => {
      expect(screen.getByText('Network failure')).toBeInTheDocument()
    })
  })

  // 14. Error handling — server-side error in response
  it('displays server-side error from the response', async () => {
    mockChatResponse({
      message: '',
      error: 'no_provider',
    })
    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    const input = screen.getByLabelText('Chat message input')
    await user.type(input, 'hello')
    await user.click(screen.getByLabelText('Send message'))
    await waitFor(() => {
      expect(screen.getByText('no_provider')).toBeInTheDocument()
    })
  })

  // 15. Graph reference links — explicit [[node:ID]] syntax
  it('makes explicit [[node:ID]] references clickable', async () => {
    const node = makeNode({ id: 'n1', label: 'YOLO11' })
    useStore.setState({ currentGraph: makeGraph([node]) })
    mockChatResponse({
      message: 'The key tool is [[node:n1|YOLO11]] for detection.',
    })
    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    const input = screen.getByLabelText('Chat message input')
    await user.type(input, 'test')
    await user.click(screen.getByLabelText('Send message'))
    await waitFor(() => {
      const ref = screen.getByText('YOLO11')
      expect(ref.tagName).toBe('BUTTON')
      expect(ref).toHaveClass('chat-node-ref')
    })
  })

  // 16. Graph reference links — clicking jumps to graph view
  it('clicking a graph reference switches to graph view and selects the node', async () => {
    const node = makeNode({ id: 'n1', label: 'YOLO11' })
    useStore.setState({ currentGraph: makeGraph([node]) })
    mockChatResponse({
      message: 'Check [[node:n1|YOLO11]] for details.',
    })
    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    const input = screen.getByLabelText('Chat message input')
    await user.type(input, 'test')
    await user.click(screen.getByLabelText('Send message'))
    await waitFor(() => {
      expect(screen.getByText('YOLO11')).toBeInTheDocument()
    })
    // Click the node reference.
    await user.click(screen.getByText('YOLO11'))
    // The store should now have the node selected and view set to graph.
    expect(useStore.getState().selectedNode?.id).toBe('n1')
    expect(useStore.getState().view).toBe('graph')
  })

  // 17. Graph reference links — implicit label matching
  it('makes known node labels clickable via implicit matching', () => {
    const node = makeNode({ id: 'n1', label: 'YOLO11' })
    useStore.setState({ currentGraph: makeGraph([node]) })
    const segments = splitGraphRefs('The YOLO11 model is fast.', [node])
    const refSeg = segments.find((s) => s.type === 'nodeRef')
    expect(refSeg).toBeDefined()
    expect(refSeg?.nodeId).toBe('n1')
    expect(refSeg?.text).toBe('YOLO11')
  })

  // 18. Enter to send
  it('sends on Enter without Shift', async () => {
    mockChatResponse()
    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    const input = screen.getByLabelText('Chat message input') as HTMLTextAreaElement
    await user.type(input, 'Enter to send')
    fireEvent.keyDown(input, { key: 'Enter' })
    await waitFor(() => {
      expect(screen.getByText('Enter to send')).toBeInTheDocument()
    })
  })

  // 19. Clear button removes history
  it('clear button removes all messages and persisted history', async () => {
    mockChatResponse()
    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    const input = screen.getByLabelText('Chat message input')
    await user.type(input, 'To be cleared')
    await user.click(screen.getByLabelText('Send message'))
    await waitFor(() => {
      expect(screen.getByText('To be cleared')).toBeInTheDocument()
    })
    // Click clear.
    await user.click(screen.getByLabelText('Clear conversation'))
    expect(screen.queryByText('To be cleared')).not.toBeInTheDocument()
    expect(localStorage.getItem(chatStorageKey('p1'))).toBeNull()
  })

  // 20. Send button is disabled when input is empty
  it('disables the send button when input is empty', () => {
    render(<ChatPanel projectId="p1" />)
    expect(screen.getByLabelText('Send message')).toBeDisabled()
  })

  // 21. Patch proposals display
  it('displays patch proposals when the assistant proposes patches', async () => {
    mockChatResponse({
      message: 'I propose a patch.',
      patch_proposals: [{ intent: 'Add edge', reason: 'Missing link', verification: 'Checked' }],
    })
    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    const input = screen.getByLabelText('Chat message input')
    await user.type(input, 'suggest')
    await user.click(screen.getByLabelText('Send message'))
    await waitFor(() => {
      expect(screen.getByText(/1 patch proposal/)).toBeInTheDocument()
    })
  })

  // 22. splitGraphRefs — no refs in plain text
  it('splitGraphRefs returns a single text segment when no refs present', () => {
    const segments = splitGraphRefs('Just plain text.', [])
    expect(segments).toHaveLength(1)
    expect(segments[0].type).toBe('text')
  })

  // 23. renderMarkdown — code block
  it('renderMarkdown renders fenced code blocks', () => {
    const { container } = render(
      <>{renderMarkdown('```python\nprint("hi")\n```', [], vi.fn())}</>,
    )
    const pre = container.querySelector('pre.chat-md-codeblock')
    expect(pre).not.toBeNull()
    expect(pre?.querySelector('code')?.textContent).toBe('print("hi")')
  })

  // 24. loadChatHistory returns empty for unknown project
  it('loadChatHistory returns empty array for unknown project', () => {
    expect(loadChatHistory('unknown')).toEqual([])
  })

  // 25. Quick actions are disabled while loading
  it('disables quick-action buttons while loading', async () => {
    let resolveChat: (val: any) => void = () => {}
    const chatPromise = new Promise((resolve) => {
      resolveChat = resolve
    })
    vi.mocked(api.chat).mockReturnValueOnce(chatPromise as any)

    const user = userEvent.setup()
    render(<ChatPanel projectId="p1" />)
    await user.click(screen.getByText('Summarize graph'))
    await waitFor(() => {
      expect(screen.getByText('Summarize graph')).toBeDisabled()
    })
    resolveChat({
      message: 'Done',
      tool_calls: [],
      patch_proposals: [],
      error: null,
    })
  })
})

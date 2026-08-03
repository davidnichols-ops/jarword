/** Component tests for DocumentOutline — TipTap heading outline sidebar.
 *
 * Verifies: empty states, heading extraction, indentation, click-to-scroll,
 * active section highlight, collapsible sections, and live updates.
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react'
import { DocumentOutline } from './DocumentOutline'

// ─── Mock TipTap editor helpers ────────────────────────────────────────

interface MockEditorOptions {
  json?: unknown
  headingEls?: HTMLElement[]
}

/** Build a mock TipTap Editor with the minimal surface area DocumentOutline uses. */
function makeMockEditor(opts: MockEditorOptions = {}) {
  const json: Record<string, unknown> =
    (opts.json as Record<string, unknown>) ?? {
      type: 'doc',
      content: [
        { type: 'paragraph', content: [{ type: 'text', text: 'intro' }] },
      ],
    }
  const listeners = new Map<string, Set<(props: unknown) => void>>()
  const dom = document.createElement('div')
  if (opts.headingEls) {
    for (const el of opts.headingEls) dom.appendChild(el)
  }
  const editor = {
    getJSON: vi.fn(() => json),
    on: vi.fn((event: string, cb: (props: unknown) => void) => {
      if (!listeners.has(event)) listeners.set(event, new Set())
      listeners.get(event)!.add(cb)
    }),
    off: vi.fn((event: string, cb: (props: unknown) => void) => {
      listeners.get(event)?.delete(cb)
    }),
    emit: vi.fn((event: string, props?: unknown) => {
      listeners.get(event)?.forEach((cb) => cb(props))
    }),
    view: { dom },
  }
  return editor
}

/** Build a heading DOM element (h1/h2/h3) for IntersectionObserver/scroll tests. */
function makeHeadingEl(tag: 'h1' | 'h2' | 'h3', text: string): HTMLElement {
  const el = document.createElement(tag)
  el.textContent = text
  el.scrollIntoView = vi.fn()
  return el
}

/** Build a doc JSON with the given headings. */
function docWithHeadings(
  ...headings: { level: number; text: string }[]
): Record<string, unknown> {
  return {
    type: 'doc',
    content: headings.map((h) => ({
      type: 'heading',
      attrs: { level: h.level },
      content: [{ type: 'text', text: h.text }],
    })),
  }
}

describe('DocumentOutline', () => {
  beforeEach(() => {
    vi.useRealTimers()
  })

  it('renders empty state when no editor is provided', () => {
    render(<DocumentOutline editor={null} />)
    expect(screen.getByText('Add headings to see outline')).toBeInTheDocument()
  })

  it('renders empty state when the document has no headings', () => {
    const editor = makeMockEditor({
      json: {
        type: 'doc',
        content: [
          { type: 'paragraph', content: [{ type: 'text', text: 'just text' }] },
        ],
      },
    })
    render(<DocumentOutline editor={editor as never} />)
    expect(screen.getByText('Add headings to see outline')).toBeInTheDocument()
  })

  it('shows headings extracted from the document JSON', () => {
    const editor = makeMockEditor({
      json: docWithHeadings(
        { level: 1, text: 'Introduction' },
        { level: 2, text: 'Background' },
        { level: 3, text: 'Details' },
      ),
    })
    render(<DocumentOutline editor={editor as never} />)
    expect(screen.getByText('Introduction')).toBeInTheDocument()
    expect(screen.getByText('Background')).toBeInTheDocument()
    expect(screen.getByText('Details')).toBeInTheDocument()
  })

  it('renders H1 with no extra indent (h1 class)', () => {
    const editor = makeMockEditor({
      json: docWithHeadings({ level: 1, text: 'Top Heading' }),
    })
    const { container } = render(<DocumentOutline editor={editor as never} />)
    const item = container.querySelector('[data-level="1"]')
    expect(item).toBeTruthy()
    expect(item?.classList.contains('document-outline-item-h1')).toBe(true)
  })

  it('renders H2 with indent (h2 class)', () => {
    const editor = makeMockEditor({
      json: docWithHeadings(
        { level: 1, text: 'Top' },
        { level: 2, text: 'Sub Heading' },
      ),
    })
    const { container } = render(<DocumentOutline editor={editor as never} />)
    const item = container.querySelector('[data-level="2"]')
    expect(item).toBeTruthy()
    expect(item?.classList.contains('document-outline-item-h2')).toBe(true)
  })

  it('renders H3 with more indent (h3 class)', () => {
    const editor = makeMockEditor({
      json: docWithHeadings(
        { level: 1, text: 'Top' },
        { level: 2, text: 'Sub' },
        { level: 3, text: 'Sub Sub' },
      ),
    })
    const { container } = render(<DocumentOutline editor={editor as never} />)
    const item = container.querySelector('[data-level="3"]')
    expect(item).toBeTruthy()
    expect(item?.classList.contains('document-outline-item-h3')).toBe(true)
  })

  it('scrolls to the heading section when clicked', async () => {
    const h1 = makeHeadingEl('h1', 'Introduction')
    const h2 = makeHeadingEl('h2', 'Background')
    const editor = makeMockEditor({
      json: docWithHeadings(
        { level: 1, text: 'Introduction' },
        { level: 2, text: 'Background' },
      ),
      headingEls: [h1, h2],
    })
    render(<DocumentOutline editor={editor as never} />)
    const bgItem = await screen.findByText('Background')
    fireEvent.click(bgItem)
    expect(h2.scrollIntoView).toHaveBeenCalled()
  })

  it('highlights the current section based on scroll position', async () => {
    // Mock IntersectionObserver to immediately mark the second heading visible.
    const observers: {
      cb: IntersectionObserverCallback
      els: Element[]
    }[] = []
    class IO {
      cb: IntersectionObserverCallback
      els: Element[] = []
      constructor(cb: IntersectionObserverCallback) {
        this.cb = cb
        observers.push(this)
      }
      observe(el: Element) {
        this.els.push(el)
      }
      unobserve() {}
      disconnect() {}
      takeRecords() {
        return []
      }
    }
    const origIO = globalThis.IntersectionObserver
    globalThis.IntersectionObserver = IO as never

    const h1 = makeHeadingEl('h1', 'Intro')
    const h2 = makeHeadingEl('h2', 'Body')
    const editor = makeMockEditor({
      json: docWithHeadings(
        { level: 1, text: 'Intro' },
        { level: 2, text: 'Body' },
      ),
      headingEls: [h1, h2],
    })
    const { container } = render(<DocumentOutline editor={editor as never} />)

    // Wait for the observer effect to register elements.
    await waitFor(() => {
      expect(observers.length).toBeGreaterThan(0)
      expect(observers[observers.length - 1].els.length).toBe(2)
    })

    const lastObserver = observers[observers.length - 1]
    // Simulate the second heading (Body) being intersecting near the top.
    act(() => {
      lastObserver.cb(
        [
          {
            target: h2,
            isIntersecting: true,
            intersectionRatio: 1,
            boundingClientRect: {} as DOMRectReadOnly,
            intersectionRect: {} as DOMRectReadOnly,
            rootBounds: null,
            time: 0,
          } as IntersectionObserverEntry,
        ],
        lastObserver as never
      )
    })

    const activeItem = container.querySelector('.document-outline-item-active')
    expect(activeItem).toBeTruthy()
    expect(activeItem?.textContent).toContain('Body')

    globalThis.IntersectionObserver = origIO
  })

  it('collapses and expands H1 sections via the chevron', async () => {
    const editor = makeMockEditor({
      json: docWithHeadings(
        { level: 1, text: 'Chapter One' },
        { level: 2, text: 'Section A' },
        { level: 3, text: 'Detail X' },
      ),
    })
    render(<DocumentOutline editor={editor as never} />)
    // Children visible initially
    expect(await screen.findByText('Section A')).toBeInTheDocument()
    expect(screen.getByText('Detail X')).toBeInTheDocument()

    // Click the collapse chevron on the H1
    const chevron = screen.getByLabelText('Collapse section')
    fireEvent.click(chevron)

    // Children should now be hidden
    expect(screen.queryByText('Section A')).not.toBeInTheDocument()
    expect(screen.queryByText('Detail X')).not.toBeInTheDocument()

    // Expand again
    const expandBtn = screen.getByLabelText('Expand section')
    fireEvent.click(expandBtn)
    expect(screen.getByText('Section A')).toBeInTheDocument()
  })

  it('live-updates headings when the editor emits an update event', async () => {
    vi.useFakeTimers()
    const editor = makeMockEditor({
      json: docWithHeadings({ level: 1, text: 'Initial' }),
    })
    render(<DocumentOutline editor={editor as never} />)
    expect(screen.getByText('Initial')).toBeInTheDocument()

    // Change the JSON returned by getJSON and emit an update.
    editor.getJSON.mockReturnValue(
      docWithHeadings(
        { level: 1, text: 'Initial' },
        { level: 2, text: 'New Section' },
      ) as Record<string, unknown>
    )
    act(() => {
      editor.emit('update')
    })
    // Debounced 300ms — advance past the debounce window.
    act(() => {
      vi.advanceTimersByTime(350)
    })

    expect(screen.getByText('New Section')).toBeInTheDocument()
    vi.useRealTimers()
  })

  it('toggles visibility with Cmd+Shift+O', async () => {
    const editor = makeMockEditor({
      json: docWithHeadings({ level: 1, text: 'Heading' }),
    })
    render(<DocumentOutline editor={editor as never} />)
    expect(await screen.findByText('Heading')).toBeInTheDocument()

    // Press Cmd+Shift+O
    fireEvent.keyDown(window, {
      key: 'o',
      shiftKey: true,
      metaKey: true,
    })

    // Outline should be hidden — only the "Show outline" button remains.
    expect(screen.queryByText('Heading')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Show outline')).toBeInTheDocument()
  })
})

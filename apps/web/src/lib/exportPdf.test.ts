/** Tests for exportPdf — document to PDF via browser print API. */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { exportDocumentToPdf, PRINT_STYLES } from './exportPdf'

describe('exportPdf', () => {
  let originalCreateElement: typeof document.createElement
  let mockIframe: any
  let mockDoc: any
  let mockContentWindow: any
  let appendChildSpy: any
  let removeChildSpy: any

  beforeEach(() => {
    vi.useFakeTimers()

    mockDoc = {
      open: vi.fn(),
      write: vi.fn(),
      close: vi.fn(),
      _content: '',
    }

    mockContentWindow = {
      document: mockDoc,
      focus: vi.fn(),
      print: vi.fn(),
    }

    mockIframe = {
      style: {},
      contentWindow: mockContentWindow,
      parentNode: document.body,
    }

    originalCreateElement = document.createElement
    appendChildSpy = vi.spyOn(document.body, 'appendChild').mockImplementation(() => mockIframe)
    removeChildSpy = vi.spyOn(document.body, 'removeChild').mockImplementation(() => mockIframe)
    vi.spyOn(document, 'createElement').mockReturnValue(mockIframe as any)
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('creates an iframe and appends it to the body', async () => {
    const content = document.createElement('div')
    content.innerHTML = '<p>Test</p>'

    const promise = exportDocumentToPdf('My Doc', content)
    vi.advanceTimersByTime(50)
    await promise

    expect(document.createElement).toHaveBeenCalledWith('iframe')
    expect(appendChildSpy).toHaveBeenCalledWith(mockIframe)
  })

  it('writes the title into the iframe document', async () => {
    const content = document.createElement('div')
    content.innerHTML = '<p>Hello</p>'

    const promise = exportDocumentToPdf('Test Title', content)
    vi.advanceTimersByTime(50)
    await promise

    expect(mockDoc.open).toHaveBeenCalled()
    expect(mockDoc.write).toHaveBeenCalled()
    const writtenHtml = mockDoc.write.mock.calls[0][0] as string
    expect(writtenHtml).toContain('<title>Test Title</title>')
  })

  it('clones the content innerHTML into the iframe', async () => {
    const content = document.createElement('div')
    content.innerHTML = '<h1>Heading</h1><p>Body text</p>'

    const promise = exportDocumentToPdf('Doc', content)
    vi.advanceTimersByTime(50)
    await promise

    const writtenHtml = mockDoc.write.mock.calls[0][0] as string
    expect(writtenHtml).toContain('<h1>Heading</h1>')
    expect(writtenHtml).toContain('<p>Body text</p>')
  })

  it('includes print styles with @page margins', async () => {
    const content = document.createElement('div')
    content.innerHTML = '<p>Test</p>'

    const promise = exportDocumentToPdf('Doc', content)
    vi.advanceTimersByTime(50)
    await promise

    const writtenHtml = mockDoc.write.mock.calls[0][0] as string
    expect(writtenHtml).toContain('@page')
    expect(writtenHtml).toContain('margin: 2cm')
  })

  it('includes font sizing in print styles', async () => {
    const content = document.createElement('div')

    const promise = exportDocumentToPdf('Doc', content)
    vi.advanceTimersByTime(50)
    await promise

    const writtenHtml = mockDoc.write.mock.calls[0][0] as string
    expect(writtenHtml).toContain('font-size: 12pt')
    expect(writtenHtml).toContain('font-size: 24pt')
  })

  it('calls print() on the iframe contentWindow', async () => {
    const content = document.createElement('div')

    const promise = exportDocumentToPdf('Doc', content)
    vi.advanceTimersByTime(50)
    await promise

    expect(mockContentWindow.focus).toHaveBeenCalled()
    expect(mockContentWindow.print).toHaveBeenCalled()
  })

  it('cleans up the iframe after printing', async () => {
    const content = document.createElement('div')

    const promise = exportDocumentToPdf('Doc', content)
    vi.advanceTimersByTime(50)
    await promise

    // iframe should still be in the DOM right after print
    // After 1000ms cleanup timer, it should be removed
    vi.advanceTimersByTime(1100)
    expect(removeChildSpy).toHaveBeenCalledWith(mockIframe)
  })

  it('escapes HTML in the title', async () => {
    const content = document.createElement('div')

    const promise = exportDocumentToPdf('<script>alert("xss")</script>', content)
    vi.advanceTimersByTime(50)
    await promise

    const writtenHtml = mockDoc.write.mock.calls[0][0] as string
    expect(writtenHtml).not.toContain('<script>alert')
    expect(writtenHtml).toContain('&lt;script&gt;')
  })

  it('PRINT_STYLES contains KaTeX CSS reference', () => {
    // The print styles should include katex class definitions
    expect(PRINT_STYLES).toContain('.katex')
  })

  it('PRINT_STYLES includes page-break rules for headings', () => {
    expect(PRINT_STYLES).toContain('page-break-before')
    expect(PRINT_STYLES).toContain('page-break-after')
    expect(PRINT_STYLES).toContain('page-break-inside')
  })

  it('PRINT_STYLES includes link URL printing', () => {
    expect(PRINT_STYLES).toContain('attr(href)')
  })
})

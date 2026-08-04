import '@testing-library/jest-dom'

// Polyfill Element.scrollIntoView for jsdom (required by cmdk command palette)
if (typeof Element !== 'undefined' && !Element.prototype.scrollIntoView) {
  Element.prototype.scrollIntoView = function () {}
}

// Polyfill ResizeObserver for jsdom (required by React Flow)
class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}
;(globalThis as any).ResizeObserver = ResizeObserverMock

// Polyfill IntersectionObserver for jsdom (required by DocumentOutline)
class IntersectionObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
  takeRecords() {
    return []
  }
}
;(globalThis as any).IntersectionObserver = IntersectionObserverMock

// Polyfill DOMMatrix for jsdom (required by React Flow)
if (!(globalThis as any).DOMMatrix) {
  ;(globalThis as any).DOMMatrix = class {
    constructor() {}
    multiply() { return this }
    translate() { return this }
    scale() { return this }
  }
}

// Polyfill window.matchMedia for jsdom (required by scroll/reduced-motion checks)
if (typeof window !== 'undefined' && !window.matchMedia) {
  window.matchMedia = ((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  })) as unknown as typeof window.matchMedia
}

// Polyfill URL.createObjectURL / revokeObjectURL for jsdom (required by download tests)
if (typeof URL !== 'undefined' && !URL.createObjectURL) {
  URL.createObjectURL = (() => 'blob:mock-url') as typeof URL.createObjectURL
  URL.revokeObjectURL = (() => {}) as typeof URL.revokeObjectURL
}

// Polyfill File.text for jsdom (required by markdown import preview)
if (typeof File !== 'undefined' && !File.prototype.text) {
  File.prototype.text = function (this: File): Promise<string> {
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(reader.result as string)
      reader.onerror = () => reject(reader.error)
      reader.readAsText(this)
    })
  }
}

// Polyfill getClientRects / getBoundingClientRect for jsdom (required by TipTap / ProseMirror)
const emptyRect = () => ({ x: 0, y: 0, width: 0, height: 0, top: 0, left: 0, right: 0, bottom: 0, toJSON: () => ({}) } as DOMRect)
if (typeof Element !== 'undefined' && !Element.prototype.getClientRects) {
  Element.prototype.getClientRects = () => [] as any
  Element.prototype.getBoundingClientRect = emptyRect as any
}
if (typeof Range !== 'undefined' && !Range.prototype.getClientRects) {
  Range.prototype.getClientRects = () => [] as any
  Range.prototype.getBoundingClientRect = emptyRect as any
}

// Polyfill document.elementFromPoint for jsdom (required by TipTap / ProseMirror mouse handlers)
if (typeof document !== 'undefined' && !document.elementFromPoint) {
  document.elementFromPoint = () => null
}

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

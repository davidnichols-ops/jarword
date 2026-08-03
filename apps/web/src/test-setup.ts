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

// Polyfill DOMMatrix for jsdom (required by React Flow)
if (!(globalThis as any).DOMMatrix) {
  ;(globalThis as any).DOMMatrix = class {
    constructor() {}
    multiply() { return this }
    translate() { return this }
    scale() { return this }
  }
}

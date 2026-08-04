/** useFocusTrap — trap keyboard focus within a container element.
 *
 * When `active` is true:
 *   - The first focusable element inside the ref is focused on activation.
 *   - Tab / Shift+Tab cycle through the focusable elements within the ref,
 *     never escaping to the rest of the document.
 *   - Focus that leaves the container (e.g. via a programmatic call) is
 *     pulled back inside.
 *
 * When `active` becomes false:
 *   - Focus is restored to the element that was focused just before the
 *     trap was activated.
 *
 * Usage:
 *   const ref = useRef<HTMLDivElement>(null)
 *   useFocusTrap(ref, open)
 *   return <div ref={ref}>…</div>
 */

import { useEffect, type RefObject } from 'react'

/** CSS selector for elements that are keyboard-focusable. */
const FOCUSABLE_SELECTOR = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled]):not([type="hidden"])',
  'textarea:not([disabled])',
  'select:not([disabled])',
  'iframe',
  '[tabindex]:not([tabindex="-1"])',
]
  .join(',')

/** Return all focusable elements within `root`, in DOM order. */
function getFocusable(root: HTMLElement): HTMLElement[] {
  return Array.from(
    root.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR),
  ).filter((el) => {
    // Skip elements that are rendered off-screen / hidden.
    if (el.hasAttribute('hidden')) return false
    if (el.getAttribute('aria-hidden') === 'true') return false
    const style = window.getComputedStyle(el)
    if (style.display === 'none' || style.visibility === 'hidden') return false
    return true
  })
}

export function useFocusTrap(
  ref: RefObject<HTMLElement | null>,
  active: boolean,
): void {
  useEffect(() => {
    if (!active) return
    const node = ref.current
    if (!node) return

    // Remember the element that had focus before we trapped it.
    const previouslyFocused = document.activeElement as HTMLElement | null

    // Focus the first focusable element (or the container itself).
    // Defer one frame so conditionally-rendered children are present.
    const focusFirst = () => {
      const target = ref.current
      if (!target) return
      const items = getFocusable(target)
      ;(items[0] ?? target).focus()
    }
    if (typeof requestAnimationFrame === 'function') {
      requestAnimationFrame(focusFirst)
    } else {
      focusFirst()
    }

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== 'Tab') return
      const current = ref.current
      if (!current) return
      // If focus has somehow escaped, pull it back.
      if (!current.contains(document.activeElement)) {
        e.preventDefault()
        const items = getFocusable(current)
        ;(items[0] ?? current).focus()
        return
      }
      const items = getFocusable(current)
      if (items.length === 0) {
        e.preventDefault()
        current.focus()
        return
      }
      const firstEl = items[0]
      const lastEl = items[items.length - 1]
      const activeEl = document.activeElement as HTMLElement | null

      if (e.shiftKey) {
        // Shift+Tab on the first element wraps to the last.
        if (activeEl === firstEl || !current.contains(activeEl)) {
          e.preventDefault()
          lastEl.focus()
        }
      } else {
        // Tab on the last element wraps to the first.
        if (activeEl === lastEl) {
          e.preventDefault()
          firstEl.focus()
        }
      }
    }

    // If focus leaves the container (programmatic / click), pull it back.
    const onFocusIn = (e: FocusEvent) => {
      const current = ref.current
      if (!current) return
      const target = e.target as HTMLElement | null
      if (target && !current.contains(target)) {
        const items = getFocusable(current)
        ;(items[0] ?? current).focus()
      }
    }

    document.addEventListener('keydown', onKeyDown, true)
    document.addEventListener('focusin', onFocusIn)

    return () => {
      document.removeEventListener('keydown', onKeyDown, true)
      document.removeEventListener('focusin', onFocusIn)
      // Restore focus to whatever had it before the trap activated.
      if (previouslyFocused && typeof previouslyFocused.focus === 'function') {
        previouslyFocused.focus()
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active])
}

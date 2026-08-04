/** useViewport — detect viewport size for responsive layout.
 *
 * Returns 'desktop', 'tablet', or 'mobile' based on window width.
 * Listens to resize events (debounced) and updates accordingly.
 */

import { useEffect, useState } from 'react'

export type Viewport = 'desktop' | 'tablet' | 'mobile'

const BREAKPOINTS = {
  mobile: 768,
  tablet: 1024,
} as const

function getViewport(width: number): Viewport {
  if (width < BREAKPOINTS.mobile) return 'mobile'
  if (width < BREAKPOINTS.tablet) return 'tablet'
  return 'desktop'
}

export function useViewport(): Viewport {
  const [viewport, setViewport] = useState<Viewport>(() => {
    if (typeof window === 'undefined') return 'desktop'
    return getViewport(window.innerWidth)
  })

  useEffect(() => {
    let timeout: ReturnType<typeof setTimeout> | null = null

    const handler = () => {
      if (timeout) clearTimeout(timeout)
      timeout = setTimeout(() => {
        setViewport(getViewport(window.innerWidth))
      }, 100)
    }

    window.addEventListener('resize', handler)
    return () => {
      window.removeEventListener('resize', handler)
      if (timeout) clearTimeout(timeout)
    }
  }, [])

  return viewport
}

export { BREAKPOINTS }

/** ProgressiveDisclosure — conditionally renders children based on the user's level.
 *
 * Wrap complex/advanced features in this component. If the user's level
 * is below the required level, the children are not rendered.
 *
 * Usage:
 *   <ProgressiveDisclosure level="intermediate">
 *     <FormulaBar />
 *   </ProgressiveDisclosure>
 *
 *   <ProgressiveDisclosure level="advanced">
 *     <RawGraphJSON />
 *   </ProgressiveDisclosure>
 */

import type { ReactNode } from 'react'
import { useStore, type UserLevel } from '../store'

const LEVEL_ORDER: Record<UserLevel, number> = {
  beginner: 0,
  intermediate: 1,
  advanced: 2,
}

interface ProgressiveDisclosureProps {
  /** Minimum level required to see the children. */
  level: UserLevel
  children: ReactNode
  /** Optional fallback to render when the user level is too low. */
  fallback?: ReactNode
}

export function ProgressiveDisclosure({ level, children, fallback = null }: ProgressiveDisclosureProps) {
  const userLevel = useStore((s) => s.userLevel)

  if (LEVEL_ORDER[userLevel] >= LEVEL_ORDER[level]) {
    return <>{children}</>
  }

  return <>{fallback}</>
}

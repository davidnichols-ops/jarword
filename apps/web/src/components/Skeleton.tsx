/** Skeleton — placeholder loading blocks with a subtle pulse.
 *
 * Used for lazy-loaded surfaces, project lists, and document lists to
 * provide instant feedback while data is fetched.
 */

export interface SkeletonProps {
  /** Number of placeholder rows to render. */
  lines?: number
  /** Optional label rendered above the skeleton bars. */
  label?: string
}

export function Skeleton({ lines = 3, label }: SkeletonProps) {
  return (
    <div className="skeleton" role="status" aria-label={label || 'Loading'}>
      {label && <div className="skeleton-label">{label}</div>}
      {Array.from({ length: lines }).map((_, i) => (
        <div key={i} className="skeleton-line" />
      ))}
    </div>
  )
}

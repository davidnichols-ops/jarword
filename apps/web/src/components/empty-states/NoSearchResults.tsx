/** NoSearchResults — empty state shown when a search returns nothing. */

import { Search } from 'lucide-react'
import { EmptyState, type EmptyStateAction } from '../EmptyState'

export interface NoSearchResultsProps {
  query: string
  onClearSearch?: () => void
}

export function NoSearchResults({ query, onClearSearch }: NoSearchResultsProps) {
  const action: EmptyStateAction | undefined = onClearSearch
    ? { label: 'Clear Search', onClick: onClearSearch }
    : undefined
  return (
    <EmptyState
      icon={<Search size={24} />}
      title={`No results for "${query}"`}
      description="Try different keywords or clear filters."
      action={action}
    />
  )
}

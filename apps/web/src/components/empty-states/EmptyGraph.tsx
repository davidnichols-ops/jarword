/** EmptyGraph — empty state shown when no cognitive graph has been extracted. */

import { Share2 } from 'lucide-react'
import { EmptyState, type EmptyStateAction } from '../EmptyState'

export interface EmptyGraphProps {
  onIngest?: () => void
}

export function EmptyGraph({ onIngest }: EmptyGraphProps) {
  const action: EmptyStateAction | undefined = onIngest
    ? { label: 'Ingest Document', onClick: onIngest }
    : undefined
  return (
    <EmptyState
      icon={<Share2 size={24} />}
      title="No graph yet"
      description="Ingest a document to extract its cognitive graph."
      action={action}
    />
  )
}

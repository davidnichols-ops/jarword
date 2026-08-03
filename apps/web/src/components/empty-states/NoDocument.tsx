/** NoDocument — empty state shown when no document is open. */

import { FileText } from 'lucide-react'
import { EmptyState, type EmptyStateAction } from '../EmptyState'

export interface NoDocumentProps {
  onNewDocument?: () => void
}

export function NoDocument({ onNewDocument }: NoDocumentProps) {
  const action: EmptyStateAction | undefined = onNewDocument
    ? { label: 'New Document', onClick: onNewDocument }
    : undefined
  return (
    <EmptyState
      icon={<FileText size={24} />}
      title="No document open"
      description="Create a new document or select one from the sidebar."
      action={action}
    />
  )
}

/** EmptyGrid — empty state shown when the grid surface has no data. */

import { Table } from 'lucide-react'
import { EmptyState, type EmptyStateAction } from '../EmptyState'

export interface EmptyGridProps {
  onImportCsv?: () => void
}

export function EmptyGrid({ onImportCsv }: EmptyGridProps) {
  const action: EmptyStateAction | undefined = onImportCsv
    ? { label: 'Import CSV', onClick: onImportCsv }
    : undefined
  return (
    <EmptyState
      icon={<Table size={24} />}
      title="No grid data"
      description="Import a spreadsheet or ingest a document to populate the grid."
      action={action}
    />
  )
}

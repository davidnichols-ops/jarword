/** EmptyCanvas — empty state shown when the spatial canvas has no nodes. */

import { Layout } from 'lucide-react'
import { EmptyState, type EmptyStateAction } from '../EmptyState'

export interface EmptyCanvasProps {
  onGoToGraph?: () => void
}

export function EmptyCanvas({ onGoToGraph }: EmptyCanvasProps) {
  const action: EmptyStateAction | undefined = onGoToGraph
    ? { label: 'Go to Graph', onClick: onGoToGraph }
    : undefined
  return (
    <EmptyState
      icon={<Layout size={24} />}
      title="Canvas is empty"
      description="Add nodes from the graph or double-click to create one."
      action={action}
    />
  )
}

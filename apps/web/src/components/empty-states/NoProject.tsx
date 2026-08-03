/** NoProject — empty state shown when no project is loaded. */

import { FolderPlus } from 'lucide-react'
import { EmptyState, type EmptyStateAction } from '../EmptyState'

export interface NoProjectProps {
  onNewProject?: () => void
  onImportDrive?: () => void
}

export function NoProject({ onNewProject, onImportDrive }: NoProjectProps) {
  const action: EmptyStateAction | undefined = onNewProject
    ? { label: 'New Project', onClick: onNewProject }
    : undefined
  const secondaryAction: EmptyStateAction | undefined = onImportDrive
    ? { label: 'Or import from Google Drive', onClick: onImportDrive }
    : undefined
  return (
    <EmptyState
      icon={<FolderPlus size={24} />}
      title="Create your first project"
      description="Projects organize your documents and graphs."
      action={action}
      secondaryAction={secondaryAction}
    />
  )
}

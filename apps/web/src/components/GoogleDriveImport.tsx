/** GoogleDriveImport — orchestrates the Google Drive import flow.
 *
 * State machine: disconnected → connected → picking → importing → done.
 * Renders GoogleDriveConnect until connected, then GoogleDrivePicker.
 * ImportProgress is shown inside the picker during the import phase.
 */

import { useState, useCallback, useEffect, useRef } from 'react'
import { getClientId } from '../api/client'
import { GoogleDriveConnect } from './GoogleDriveConnect'
import { GoogleDrivePicker } from './GoogleDrivePicker'
import { useFocusTrap } from '../hooks/useFocusTrap'

export interface GoogleDriveImportProps {
  userId?: string
  projectId: string
  onClose?: () => void
  onImported?: (results: { document_id: string; graph_id: string }[]) => void
}

export function GoogleDriveImport({ userId = getClientId(), projectId, onClose, onImported }: GoogleDriveImportProps) {
  const [connected, setConnected] = useState(false)
  const importRef = useRef<HTMLDivElement>(null)

  // Trap keyboard focus inside the import dialog while it is open.
  useFocusTrap(importRef, true)

  // Escape closes the import dialog.
  useEffect(() => {
    if (!onClose) return
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        e.stopPropagation()
        onClose()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [onClose])

  const handleConnected = useCallback(() => {
    setConnected(true)
  }, [])

  const handleDisconnected = useCallback(() => {
    setConnected(false)
  }, [])

  return (
    <div className="gdrive-import" ref={importRef} role="dialog" aria-modal="true" aria-label="Import from Google Drive">
      {!connected ? (
        <div className="gdrive-import-connect">
          <div className="gdrive-import-header">
            <h3>Import from Google Drive</h3>
            <button className="gdrive-picker-close" onClick={onClose} aria-label="Close">×</button>
          </div>
          <p className="gdrive-import-help">
            Connect your Google account to browse and import documents.
          </p>
          <GoogleDriveConnect
            userId={userId}
            onConnected={handleConnected}
            onDisconnected={handleDisconnected}
          />
        </div>
      ) : (
        <GoogleDrivePicker
          userId={userId}
          projectId={projectId}
          onClose={onClose}
          onImported={onImported}
        />
      )}
    </div>
  )
}

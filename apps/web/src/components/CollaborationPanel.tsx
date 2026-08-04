/**
 * CollaborationPanel — manage real-time collaboration sessions.
 *
 * Shows a "Create Session" button, lists active sessions with participant
 * counts, and allows adding/removing participants and closing sessions.
 * Includes loading, error, and empty states.
 */

import { useCallback, useEffect, useState } from 'react'
import { api, type CollaborationSession } from '../api/client'

interface CollaborationPanelProps {
  projectId: string | null
}

export function CollaborationPanel({ projectId }: CollaborationPanelProps) {
  const [sessions, setSessions] = useState<CollaborationSession[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  // Per-session participant input values.
  const [inputs, setInputs] = useState<Record<string, string>>({})

  const reload = useCallback(async () => {
    if (!projectId) return
    setLoading(true)
    setError(null)
    try {
      const resp = await api.listCollaborationSessions(projectId)
      setSessions(resp.sessions)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load sessions')
      setSessions([])
    } finally {
      setLoading(false)
    }
  }, [projectId])

  useEffect(() => {
    void reload()
  }, [reload])

  const handleCreate = useCallback(async () => {
    if (!projectId) return
    setBusy(true)
    setError(null)
    try {
      await api.createCollaborationSession(projectId)
      await reload()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to create session')
    } finally {
      setBusy(false)
    }
  }, [projectId, reload])

  const handleAddParticipant = useCallback(
    async (sessionId: string) => {
      if (!projectId) return
      const name = (inputs[sessionId] ?? '').trim()
      if (!name) return
      setBusy(true)
      setError(null)
      try {
        await api.addCollaborationParticipant(projectId, sessionId, name)
        setInputs((prev) => ({ ...prev, [sessionId]: '' }))
        await reload()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to add participant')
      } finally {
        setBusy(false)
      }
    },
    [projectId, inputs, reload],
  )

  const handleRemoveParticipant = useCallback(
    async (sessionId: string, participantId: string) => {
      if (!projectId) return
      setBusy(true)
      setError(null)
      try {
        await api.removeCollaborationParticipant(projectId, sessionId, participantId)
        await reload()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to remove participant')
      } finally {
        setBusy(false)
      }
    },
    [projectId, reload],
  )

  const handleClose = useCallback(
    async (sessionId: string) => {
      if (!projectId) return
      setBusy(true)
      setError(null)
      try {
        await api.closeCollaborationSession(projectId, sessionId)
        await reload()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to close session')
      } finally {
        setBusy(false)
      }
    },
    [projectId, reload],
  )

  if (!projectId) {
    return (
      <div className="collab-panel empty" data-testid="collab-empty">
        <p>Select a project to manage collaboration sessions.</p>
      </div>
    )
  }

  return (
    <div className="collab-panel" data-testid="collab-panel">
      <div className="collab-header">
        <h3>Collaboration</h3>
        <button
          type="button"
          className="collab-create-btn"
          onClick={() => void handleCreate()}
          disabled={busy}
          data-testid="collab-create-btn"
        >
          Create Session
        </button>
      </div>

      {error && (
        <div className="collab-error" role="alert" data-testid="collab-error">
          {error}
        </div>
      )}

      {loading && <p className="collab-loading">Loading…</p>}

      {!loading && sessions.length === 0 && !error && (
        <p className="collab-none" data-testid="collab-none">
          No active collaboration sessions.
        </p>
      )}

      {!loading && sessions.length > 0 && (
        <ul className="collab-list" role="list" data-testid="collab-list">
          {sessions.map((session) => (
            <li
              key={session.session_id}
              className="collab-session"
              data-testid={`collab-session-${session.session_id}`}
            >
              <div className="collab-session-header">
                <span className="collab-session-id">{session.session_id}</span>
                <span
                  className={`collab-status ${session.closed ? 'closed' : 'active'}`}
                  data-testid={`collab-status-${session.session_id}`}
                >
                  {session.closed ? 'closed' : 'active'}
                </span>
                <span
                  className="collab-participant-count"
                  data-testid={`collab-count-${session.session_id}`}
                >
                  {session.participants.length} participant
                  {session.participants.length === 1 ? '' : 's'}
                </span>
                {!session.closed && (
                  <button
                    type="button"
                    className="collab-close-btn"
                    onClick={() => void handleClose(session.session_id)}
                    disabled={busy}
                    data-testid={`collab-close-${session.session_id}`}
                  >
                    Close
                  </button>
                )}
              </div>

              {!session.closed && (
                <div className="collab-add">
                  <input
                    type="text"
                    placeholder="Participant id"
                    value={inputs[session.session_id] ?? ''}
                    onChange={(e) =>
                      setInputs((prev) => ({
                        ...prev,
                        [session.session_id]: e.target.value,
                      }))
                    }
                    data-testid={`collab-input-${session.session_id}`}
                  />
                  <button
                    type="button"
                    onClick={() => void handleAddParticipant(session.session_id)}
                    disabled={busy}
                    data-testid={`collab-add-${session.session_id}`}
                  >
                    Add
                  </button>
                </div>
              )}

              {session.participants.length > 0 && (
                <ul className="collab-participants" role="list">
                  {session.participants.map((p) => (
                    <li key={p} className="collab-participant">
                      <span>{p}</span>
                      {!session.closed && (
                        <button
                          type="button"
                          className="collab-remove-btn"
                          onClick={() =>
                            void handleRemoveParticipant(session.session_id, p)
                          }
                          disabled={busy}
                          data-testid={`collab-remove-${session.session_id}-${p}`}
                        >
                          Remove
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export default CollaborationPanel

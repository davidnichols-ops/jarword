/**
 * CommentsPanel — threaded inline comments on document text selections.
 *
 * Displays comment threads with replies, resolve/unresolve, and delete.
 */

import { useCallback, useEffect, useState } from 'react'
import { api, type CommentThread } from '../api/client'

interface CommentsPanelProps {
  projectId: string | null
  documentId: string | null
}

export function CommentsPanel({ projectId, documentId }: CommentsPanelProps) {
  const [threads, setThreads] = useState<CommentThread[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [replyText, setReplyText] = useState<Record<string, string>>({})

  const reload = useCallback(async () => {
    if (!projectId || !documentId) return
    setLoading(true)
    setError(null)
    try {
      const resp = await api.listComments(projectId, documentId)
      setThreads(resp.threads)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load comments')
      setThreads([])
    } finally {
      setLoading(false)
    }
  }, [projectId, documentId])

  useEffect(() => {
    void reload()
  }, [reload])

  const handleReply = useCallback(
    async (threadId: string) => {
      if (!projectId || !documentId) return
      const text = replyText[threadId]
      if (!text?.trim()) return
      try {
        await api.replyToComment(projectId, documentId, threadId, {
          author: 'user',
          text: text.trim(),
        })
        setReplyText((prev) => ({ ...prev, [threadId]: '' }))
        await reload()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to reply')
      }
    },
    [projectId, documentId, replyText, reload],
  )

  const handleResolve = useCallback(
    async (threadId: string) => {
      if (!projectId || !documentId) return
      try {
        await api.resolveComment(projectId, documentId, threadId)
        await reload()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to resolve')
      }
    },
    [projectId, documentId, reload],
  )

  const handleDeleteThread = useCallback(
    async (threadId: string) => {
      if (!projectId || !documentId) return
      try {
        await api.deleteCommentThread(projectId, documentId, threadId)
        await reload()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to delete')
      }
    },
    [projectId, documentId, reload],
  )

  if (!projectId || !documentId) {
    return (
      <div className="comments-panel empty" data-testid="comments-empty">
        <p>Select a document to view comments.</p>
      </div>
    )
  }

  return (
    <div className="comments-panel" data-testid="comments-panel">
      <div className="comments-header">
        <h3>Comments</h3>
      </div>

      {error && (
        <div className="comments-error" role="alert">
          {error}
        </div>
      )}

      {loading && <p className="comments-loading">Loading…</p>}

      {!loading && threads.length === 0 && (
        <p className="comments-none" data-testid="no-comments">
          No comments yet.
        </p>
      )}

      <ul className="comments-list" role="list">
        {threads.map((thread) => (
          <li
            key={thread.thread_id}
            className={`comment-thread ${thread.resolved ? 'resolved' : ''}`}
            data-testid="comment-thread"
          >
            <div className="comment-thread-header">
              <span className="comment-author">{thread.author}</span>
              <span className="comment-range">
                @{thread.char_start}-{thread.char_end}
              </span>
              {thread.resolved && (
                <span className="comment-resolved-badge" data-testid="resolved-badge">
                  Resolved
                </span>
              )}
            </div>

            <div className="comment-replies">
              {thread.comments.map((c) => (
                <div key={c.id} className="comment-reply" data-testid="comment-reply">
                  <div className="comment-reply-meta">
                    <strong>{c.author}</strong>
                  </div>
                  <div className="comment-reply-text">{c.text}</div>
                </div>
              ))}
            </div>

            {!thread.resolved && (
              <div className="comment-reply-form">
                <input
                  type="text"
                  value={replyText[thread.thread_id] || ''}
                  onChange={(e) =>
                    setReplyText((prev) => ({ ...prev, [thread.thread_id]: e.target.value }))
                  }
                  placeholder="Reply…"
                  data-testid={`reply-input-${thread.thread_id}`}
                />
                <button
                  onClick={() => handleReply(thread.thread_id)}
                  data-testid={`reply-btn-${thread.thread_id}`}
                >
                  Reply
                </button>
              </div>
            )}

            <div className="comment-thread-actions">
              {!thread.resolved ? (
                <button
                  onClick={() => handleResolve(thread.thread_id)}
                  data-testid={`resolve-btn-${thread.thread_id}`}
                >
                  Resolve
                </button>
              ) : null}
              <button
                onClick={() => handleDeleteThread(thread.thread_id)}
                data-testid={`delete-btn-${thread.thread_id}`}
              >
                Delete
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** EmptyChat — empty state shown when the cognitive chat has no messages. */

import { MessageSquare } from 'lucide-react'
import { EmptyState } from '../EmptyState'

export const EMPTY_CHAT_SAMPLES = [
  'Summarize this document',
  'What are the key concepts?',
  'Show me the evidence chain',
]

export interface EmptyChatProps {
  onSampleClick?: (prompt: string) => void
}

export function EmptyChat({ onSampleClick }: EmptyChatProps) {
  return (
    <EmptyState
      icon={<MessageSquare size={24} />}
      title="Start a conversation"
      description="Ask about your documents or the graph."
      samples={EMPTY_CHAT_SAMPLES}
      onSampleClick={onSampleClick}
    />
  )
}

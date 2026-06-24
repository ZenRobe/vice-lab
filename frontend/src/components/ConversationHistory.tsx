import type { Message } from '../hooks/useChat'

interface Props {
  messages: Message[]
}

export function ConversationHistory({ messages }: Props) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      {messages.map((m, i) => (
        <div
          key={i}
          style={{
            alignSelf: m.role === 'user' ? 'flex-end' : 'flex-start',
            background: m.role === 'user' ? '#dcf8c6' : '#eee',
            padding: '8px 12px',
            borderRadius: 12,
            maxWidth: '80%',
          }}
        >
          {m.content}
        </div>
      ))}
    </div>
  )
}

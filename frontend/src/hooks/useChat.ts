import { useCallback, useRef, useState } from 'react'

export interface Message {
  role: 'user' | 'assistant'
  content: string
}

export interface UseChatResult {
  messages: Message[]
  loading: boolean
  error: string | null
  sessionId: string
  send: (text: string) => Promise<void>
}

async function playAudio(url: string) {
  if (!url) return
  const audio = new Audio(url)
  await audio.play().catch(() => {
    /* 自动播放被拦截时静默；用户后续可手动点 */
  })
}

export function useChat(): UseChatResult {
  const [messages, setMessages] = useState<Message[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // session_id 整个页面生命周期固定（一次会话）
  const sessionIdRef = useRef<string>(
    typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID()
      : `s-${Date.now()}`,
  )

  const send = useCallback(async (text: string) => {
    const t = text.trim()
    if (!t) return
    setError(null)
    setMessages((prev) => [...prev, { role: 'user', content: t }])
    setLoading(true)
    try {
      const resp = await fetch('/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sessionIdRef.current, text: t }),
      })
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}))
        throw new Error(body.error || `HTTP ${resp.status}`)
      }
      const data = await resp.json()
      setMessages((prev) => [...prev, { role: 'assistant', content: data.reply_text }])
      await playAudio(data.audio_url)
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }, [])

  return { messages, loading, error, sessionId: sessionIdRef.current, send }
}

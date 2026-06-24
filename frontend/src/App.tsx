import { useEffect, useRef } from 'react'
import { useVoice } from './hooks/useVoice'
import { useChat } from './hooks/useChat'
import { PushToTalkButton } from './components/PushToTalkButton'
import { LiveTranscript } from './components/LiveTranscript'
import { ConversationHistory } from './components/ConversationHistory'

export default function App() {
  const voice = useVoice()
  const chat = useChat()
  const sentRef = useRef('')

  // useVoice 收到服务端 done 后 status 切回 idle，此时 finalText 已是完整转写。
  // 用 sentRef 去重，避免重复渲染重发 / 重复发送同一段转写。
  useEffect(() => {
    if (voice.status === 'idle' && voice.finalText && voice.finalText !== sentRef.current) {
      sentRef.current = voice.finalText
      void chat.send(voice.finalText)
    }
  }, [voice.status, voice.finalText, chat])

  return (
    <div style={{ maxWidth: 720, margin: '0 auto', padding: 24, fontFamily: 'sans-serif' }}>
      <h2>实时语音对话助手</h2>
      <ConversationHistory messages={chat.messages} />
      <div style={{ marginTop: 16 }}>
        <LiveTranscript live={voice.liveText} final={voice.finalText} />
      </div>
      <div style={{ marginTop: 16, display: 'flex', gap: 12, alignItems: 'center' }}>
        <PushToTalkButton
          status={voice.status}
          loading={chat.loading}
          onHoldStart={voice.start}
          onHoldEnd={voice.stop}
        />
        {chat.loading && <span>思考中…</span>}
      </div>
      {(voice.error || chat.error) && (
        <div style={{ marginTop: 12, color: '#e74c3c' }}>{voice.error || chat.error}</div>
      )}
    </div>
  )
}

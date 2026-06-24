import { useVoice } from './hooks/useVoice'

export default function App() {
  const v = useVoice()
  return (
    <div style={{ padding: 24, fontFamily: 'sans-serif' }}>
      <button onPointerDown={v.start} onPointerUp={v.stop}>
        按住说话（{v.status}）
      </button>
      <div>实时：{v.liveText}</div>
      <div>最终：{v.finalText}</div>
      <div style={{ color: 'red' }}>{v.error}</div>
    </div>
  )
}

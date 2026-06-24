import { useCallback, useRef, useState } from 'react'

export type VoiceStatus = 'idle' | 'listening' | 'finalizing' | 'error'

export interface UseVoiceResult {
  status: VoiceStatus
  liveText: string
  finalText: string
  error: string | null
  start: () => Promise<void>
  stop: () => void
}

const WS_URL = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/asr/stream`

export function useVoice(): UseVoiceResult {
  const [status, setStatus] = useState<VoiceStatus>('idle')
  const [liveText, setLiveText] = useState('')
  const [finalText, setFinalText] = useState('')
  const [error, setError] = useState<string | null>(null)

  const wsRef = useRef<WebSocket | null>(null)
  const ctxRef = useRef<AudioContext | null>(null)
  const nodeRef = useRef<AudioWorkletNode | null>(null)
  const streamRef = useRef<MediaStream | null>(null)

  const start = useCallback(async () => {
    try {
      setError(null)
      setLiveText('')
      setFinalText('')
      setStatus('listening')

      const media = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, sampleRate: 16000 },
      })
      streamRef.current = media

      const ctx = new AudioContext({ sampleRate: 16000 })
      ctxRef.current = ctx
      await ctx.audioWorklet.addModule(
        new URL('../worklets/pcm-worklet.ts', import.meta.url),
      )

      const source = ctx.createMediaStreamSource(media)
      const node = new AudioWorkletNode(ctx, 'pcm-processor')
      nodeRef.current = node
      node.port.onmessage = (e: MessageEvent) => {
        const ws = wsRef.current
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send(e.data as ArrayBuffer)
        }
      }
      source.connect(node)
      // Worklet 不必连到 destination；连过去仅为保持节点活跃（避免被 GC 回收）
      node.connect(ctx.destination)

      const ws = new WebSocket(WS_URL)
      wsRef.current = ws
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data)
          if (msg.event === 'partial') setLiveText(msg.text ?? '')
          else if (msg.event === 'final') setFinalText((prev) => prev + (msg.text ?? ''))
          else if (msg.event === 'done') {
            // 服务端确认收尾；本地状态切回 idle
            setStatus('idle')
          } else if (msg.event === 'error') {
            setError(msg.message ?? '识别出错')
            setStatus('error')
          }
        } catch {
          /* 忽略非 JSON */
        }
      }
      ws.onerror = () => {
        setError('WebSocket 连接失败')
        setStatus('error')
      }
    } catch (e) {
      setError(String(e))
      setStatus('error')
    }
  }, [])

  const stop = useCallback(() => {
    setStatus('finalizing')
    const ws = wsRef.current
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: 'stop' }))
    }
    // 停止本地采集：断节点、关麦克风轨、关 AudioContext（source 随 ctx 一并释放）
    nodeRef.current?.disconnect()
    streamRef.current?.getTracks().forEach((t) => t.stop())
    ctxRef.current?.close().catch(() => {})
    nodeRef.current = null
    streamRef.current = null
    ctxRef.current = null
    // ws 等 done 后由服务端关闭；收到 done 时状态切回 idle
  }, [])

  return { status, liveText, finalText, error, start, stop }
}

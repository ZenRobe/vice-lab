// AudioWorkletProcessor：在 16kHz AudioContext 下把 Float32 采样转为 Int16 PCM。
// 注意：本文件作为独立 Worklet 上下文运行，不能用 ES 模块导入运行时 API。
class PcmProcessor extends AudioWorkletProcessor {
  process(inputs: Float32Array[][]): boolean {
    const input = inputs[0]
    if (input && input[0]) {
      const channel = input[0]
      const pcm = new Int16Array(channel.length)
      for (let i = 0; i < channel.length; i++) {
        let s = Math.max(-1, Math.min(1, channel[i]))
        pcm[i] = s < 0 ? s * 0x8000 : s * 0x7fff
      }
      // transferable，避免拷贝
      this.port.postMessage(pcm.buffer, [pcm.buffer])
    }
    return true
  }
}

registerProcessor('pcm-processor', PcmProcessor)

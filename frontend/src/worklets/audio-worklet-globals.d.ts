// AudioWorkletGlobalScope 里的全局符号（主 tsc 上下文不识别，这里补声明）。
// 仅用于让 pcm-worklet.ts 在主 app 的 tsc 检查下通过类型校验。
declare function registerProcessor(
  name: string,
  processorCtor: new () => unknown,
): void

declare class AudioWorkletProcessor {
  port: MessagePort
  process(
    inputs: Float32Array[][],
    outputs: Float32Array[][],
    parameters: Record<string, Float32Array>,
  ): boolean
}

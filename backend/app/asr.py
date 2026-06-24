import asyncio
from typing import AsyncIterator

from dashscope.audio.asr import Recognition, RecognitionCallback, RecognitionResult

MODEL = "paraformer-realtime-v2"
FORMAT = "pcm"
SAMPLE_RATE = 16000
LANGUAGE_HINTS = ["zh", "en"]


class _AsyncCallback(RecognitionCallback):
    """把 dashscope 后台线程的回调安全投递到 asyncio 队列。"""

    def __init__(self, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue):
        self._loop = loop
        self._queue = queue

    def _put(self, item: dict) -> None:
        self._loop.call_soon_threadsafe(self._queue.put_nowait, item)

    def on_open(self) -> None:
        pass

    def on_close(self) -> None:
        pass

    def on_event(self, result) -> None:
        sentence = result.get_sentence()
        text = sentence.get("text", "") if sentence else ""
        if not text:
            return
        is_end = RecognitionResult.is_sentence_end(sentence)
        self._put({"type": "final" if is_end else "partial", "text": text})

    def on_complete(self) -> None:
        self._put({"type": "done"})

    def on_error(self, result) -> None:
        message = getattr(result, "message", str(result))
        self._put({"type": "error", "message": message})


class AsrStream:
    """单次流式识别会话。Recognition 不可复用，每次 new 一个。"""

    def __init__(self) -> None:
        self._loop = asyncio.get_event_loop()
        self._queue: asyncio.Queue = asyncio.Queue()
        self._recognition = None

    def start(self) -> None:
        self._recognition = Recognition(
            model=MODEL,
            format=FORMAT,
            sample_rate=SAMPLE_RATE,
            language_hints=LANGUAGE_HINTS,
            callback=_AsyncCallback(self._loop, self._queue),
        )
        self._recognition.start()  # 非阻塞

    def feed(self, pcm: bytes) -> None:
        if self._recognition is None:
            raise RuntimeError("AsrStream 未 start")
        self._recognition.send_audio_frame(pcm)

    async def stop(self) -> None:
        # stop() 阻塞当前线程直到 on_complete/on_error 触发，放线程池跑
        if self._recognition is not None:
            await asyncio.to_thread(self._recognition.stop)

    async def _next_event(self) -> dict:
        return await self._queue.get()

    async def events(self) -> AsyncIterator[dict]:
        while True:
            ev = await self._queue.get()
            yield ev
            if ev["type"] in ("done", "error"):
                return

import asyncio
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import main


client = TestClient(main.app)


def test_chat_returns_reply_and_audio_url():
    with patch.object(main.llm, "chat", return_value="你好呀"), \
         patch.object(main.tts, "synthesize", return_value="https://x/a.wav"):
        resp = client.post("/chat", json={"session_id": "s1", "text": "你好"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["reply_text"] == "你好呀"
    assert body["audio_url"] == "https://x/a.wav"


def test_chat_empty_text_skips_llm():
    with patch.object(main.llm, "chat") as mock_chat, \
         patch.object(main.tts, "synthesize") as mock_tts:
        resp = client.post("/chat", json={"session_id": "s1", "text": ""})
    assert resp.status_code == 200
    assert resp.json() == {"reply_text": "", "audio_url": ""}
    mock_chat.assert_not_called()
    mock_tts.assert_not_called()


def test_chat_on_error_returns_500_with_error():
    with patch.object(main.llm, "chat", side_effect=RuntimeError("boom")):
        resp = client.post("/chat", json={"session_id": "s1", "text": "hi"})
    assert resp.status_code == 500
    assert "error" in resp.json()


class _FakeAsrStream:
    """可编程的假 AsrStream，用于 WS 契约测试。

    events() 在首次 feed()/stop() 之前阻塞，建模真实 AsrStream「事件由音频
    输入驱动、无输入则阻塞在 queue.get()」的语义——真实实现里事件来自
    dashscope 后台线程回调，没有 send_audio_frame 就不会有 partial/final/done。
    首次触发后脚本事件按序产出，模拟一次 feed 引发多次流式回调。
    """
    def __init__(self, scripted_events):
        self._events = list(scripted_events)
        self.fed = []
        self.stopped = False
        self._started = asyncio.Event()

    def start(self):
        pass

    def feed(self, pcm):
        self.fed.append(pcm)
        self._started.set()

    async def stop(self):
        self.stopped = True
        self._started.set()

    async def events(self):
        await self._started.wait()
        for ev in self._events:
            yield ev


def test_asr_stream_ws_sends_partial_then_final_then_done():
    fake = _FakeAsrStream([
        {"type": "partial", "text": "你"},
        {"type": "partial", "text": "你好"},
        {"type": "final", "text": "你好世界"},
        {"type": "done"},
    ])
    with patch.object(main.asr, "AsrStream", return_value=fake):
        with client.websocket_connect("/asr/stream") as ws:
            ws.send_bytes(b"\x00\x01")
            ws.send_json({"action": "stop"})
            received = []
            for _ in range(4):
                received.append(ws.receive_json())
    events = [m["event"] for m in received]
    assert events == ["partial", "partial", "final", "done"]
    assert received[2]["text"] == "你好世界"
    assert fake.stopped is True


def test_asr_stream_ws_forwards_audio_bytes_to_feed():
    fake = _FakeAsrStream([{"type": "done"}])
    with patch.object(main.asr, "AsrStream", return_value=fake):
        with client.websocket_connect("/asr/stream") as ws:
            ws.send_bytes(b"\x10\x20")
            ws.send_bytes(b"\x30\x40")
            ws.send_json({"action": "stop"})
            ws.receive_json()  # done
    assert fake.fed == [b"\x10\x20", b"\x30\x40"]


def test_asr_stream_ws_rejects_odd_length_bytes():
    """规格 §6：音频格式不对齐（非偶数字节 = 非 int16 PCM 帧）经 WS 下发 error。"""
    fake = _FakeAsrStream([{"type": "done"}])
    with patch.object(main.asr, "AsrStream", return_value=fake):
        with client.websocket_connect("/asr/stream") as ws:
            ws.send_bytes(b"\x10")  # 1 字节，奇数，非法 int16 帧
            err = ws.receive_json()
            ws.send_json({"action": "stop"})
            ws.receive_json()  # done
    assert err["event"] == "error"
    assert fake.fed == []  # 非法帧未喂入


def test_asr_stream_ws_sends_error_when_feed_raises():
    """规格 §6：feed 抛异常时经 WS 下发 error 事件，而非静默断开。"""
    class _RaisingFake(_FakeAsrStream):
        def feed(self, pcm):
            raise RuntimeError("recognition closed")

    fake = _RaisingFake([{"type": "done"}])
    with patch.object(main.asr, "AsrStream", return_value=fake):
        with client.websocket_connect("/asr/stream") as ws:
            ws.send_bytes(b"\x10\x20")  # 偶数合法帧 → feed 抛异常
            err = ws.receive_json()
    assert err["event"] == "error"
    assert "recognition closed" in err["message"]

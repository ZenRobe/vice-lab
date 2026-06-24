import asyncio
from unittest.mock import MagicMock, patch

import pytest

from app import asr


class _FakeRecognition:
    """模拟 dashscope Recognition：记录调用，expose callback 供测试驱动。"""
    def __init__(self, **kwargs):
        self.callback = kwargs["callback"]
        self.started = False
        self.stopped = False
        self.frames = []

    def start(self):
        self.started = True

    def send_audio_frame(self, frame: bytes):
        self.frames.append(frame)

    def stop(self):
        self.stopped = True
        # stop() 在真实 SDK 中会触发 on_complete；这里同步触发以模拟
        self.callback.on_complete()


def _make_sentence(text, is_end):
    s = {"text": text}
    return s, is_end


@pytest.mark.asyncio
async def test_feed_forwards_frames_to_recognition():
    with patch("app.asr.Recognition", _FakeRecognition):
        stream = asr.AsrStream()
        stream.start()
        stream.feed(b"\x00\x01")
        stream.feed(b"\x02\x03")
    assert stream._recognition.frames == [b"\x00\x01", b"\x02\x03"]


@pytest.mark.asyncio
async def test_partial_event_forwarded(monkeypatch):
    monkeypatch.setattr(asr.RecognitionResult, "is_sentence_end", staticmethod(lambda s: s["_end"]))
    with patch("app.asr.Recognition", _FakeRecognition):
        stream = asr.AsrStream()
        stream.start()
        stream._recognition.callback.on_event(
            MagicMock(get_sentence=lambda: {"text": "你", "_end": False})
        )
        ev = await stream._next_event()
    assert ev == {"type": "partial", "text": "你"}


@pytest.mark.asyncio
async def test_final_event_then_done(monkeypatch):
    monkeypatch.setattr(asr.RecognitionResult, "is_sentence_end", staticmethod(lambda s: s["_end"]))
    with patch("app.asr.Recognition", _FakeRecognition):
        stream = asr.AsrStream()
        stream.start()
        stream._recognition.callback.on_event(
            MagicMock(get_sentence=lambda: {"text": "你好世界", "_end": True})
        )
        stream._recognition.callback.on_complete()
        got = []
        async for ev in stream.events():
            got.append(ev)
    types = [e["type"] for e in got]
    assert "final" in types and types[-1] == "done"
    final_ev = next(e for e in got if e["type"] == "final")
    assert final_ev["text"] == "你好世界"


@pytest.mark.asyncio
async def test_stop_calls_recognition_stop(monkeypatch):
    monkeypatch.setattr(asr.RecognitionResult, "is_sentence_end", staticmethod(lambda s: False))
    with patch("app.asr.Recognition", _FakeRecognition):
        stream = asr.AsrStream()
        stream.start()
        await stream.stop()
    assert stream._recognition.stopped is True


@pytest.mark.asyncio
async def test_error_event_ends_iteration(monkeypatch):
    monkeypatch.setattr(asr.RecognitionResult, "is_sentence_end", staticmethod(lambda s: False))
    with patch("app.asr.Recognition", _FakeRecognition):
        stream = asr.AsrStream()
        stream.start()
        stream._recognition.callback.on_error(MagicMock(message="boom"))
        got = []
        async for ev in stream.events():
            got.append(ev)
    assert got[-1] == {"type": "error", "message": "boom"}

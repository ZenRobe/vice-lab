from unittest.mock import MagicMock, patch

from app import tts


def _fake_response(url="https://example.com/a.wav"):
    audio = {"url": url}
    output = MagicMock()
    output.__getitem__ = lambda self, key: {"audio": audio}[key]
    resp = MagicMock()
    resp.output = output
    return resp


def test_synthesize_returns_audio_url():
    with patch("app.tts.dashscope") as mock_ds:
        mock_ds.MultiModalConversation.call.return_value = _fake_response("https://x/y.wav")
        url = tts.synthesize("你好")
    assert url == "https://x/y.wav"


def test_synthesize_passes_voice_and_text():
    with patch("app.tts.dashscope") as mock_ds:
        mock_ds.MultiModalConversation.call.return_value = _fake_response()
        tts.synthesize("测试文本", voice="Cherry")
    kwargs = mock_ds.MultiModalConversation.call.call_args.kwargs
    assert kwargs["text"] == "测试文本"
    assert kwargs["voice"] == "Cherry"
    assert kwargs["model"] == "qwen3-tts-instruct-flash"
    assert kwargs["stream"] is False


def test_synthesize_uses_api_key():
    with patch("app.tts.dashscope") as mock_ds:
        mock_ds.MultiModalConversation.call.return_value = _fake_response()
        tts.synthesize("hi")
    assert mock_ds.MultiModalConversation.call.call_args.kwargs["api_key"]

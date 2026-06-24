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

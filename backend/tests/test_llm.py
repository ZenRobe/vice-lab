from unittest.mock import MagicMock

from app import llm, sessions


class _FakeChoice:
    def __init__(self, content):
        self.message = MagicMock(content=content)


class _FakeResp:
    def __init__(self, content):
        self.choices = [_FakeChoice(content)]


def _fake_client(content="这是回复"):
    client = MagicMock()
    client.chat.completions.create.return_value = _FakeResp(content)
    return client


def test_chat_returns_reply_text():
    sessions.reset()
    client = _fake_client("你好呀")
    reply = llm.chat("s1", "你好", client=client)
    assert reply == "你好呀"


def test_chat_appends_user_and_assistant_to_history():
    sessions.reset()
    client = _fake_client("回复1")
    llm.chat("s1", "第一句", client=client)
    history = sessions.get_history("s1")
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["content"] == "第一句"
    assert history[1]["content"] == "回复1"


def test_chat_sends_history_plus_new_message():
    sessions.reset()
    sessions.append_message("s1", "user", "历史问")
    sessions.append_message("s1", "assistant", "历史答")
    client = _fake_client("新答")
    llm.chat("s1", "新问", client=client)
    sent = client.chat.completions.create.call_args.kwargs["messages"]
    assert sent[0]["role"] == "system"
    roles = [m["role"] for m in sent]
    assert roles == ["system", "user", "assistant", "user"]
    assert sent[-1]["content"] == "新问"
    # ts 等内部字段不应泄进发给 LLM 的 messages
    assert all("ts" not in m for m in sent)


def test_chat_uses_qwen_plus_model():
    sessions.reset()
    client = _fake_client()
    llm.chat("s1", "hi", client=client)
    assert client.chat.completions.create.call_args.kwargs["model"] == "qwen-plus"


def test_chat_injects_default_system_prompt():
    sessions.reset()
    client = _fake_client()
    llm.chat("s1", "hi", client=client)
    sent = client.chat.completions.create.call_args.kwargs["messages"]
    assert sent[0]["role"] == "system"
    assert isinstance(sent[0]["content"], str) and sent[0]["content"]

from app import sessions


def test_new_session_returns_empty():
    sessions.reset()
    assert sessions.get_history("s1") == []


def test_append_and_get_preserves_order():
    sessions.reset()
    sessions.append_message("s1", "user", "你好")
    sessions.append_message("s1", "assistant", "你好，有什么可以帮你？")
    history = sessions.get_history("s1")
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["content"] == "你好"
    assert history[1]["content"] == "你好，有什么可以帮你？"


def test_get_history_returns_copy_not_reference():
    sessions.reset()
    sessions.append_message("s1", "user", "hi")
    got = sessions.get_history("s1")
    got.clear()
    assert sessions.get_history("s1") != []


def test_sessions_are_isolated():
    sessions.reset()
    sessions.append_message("s1", "user", "a")
    sessions.append_message("s2", "user", "b")
    assert len(sessions.get_history("s1")) == 1
    assert sessions.get_history("s2")[0]["content"] == "b"

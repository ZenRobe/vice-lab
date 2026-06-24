import os

from openai import OpenAI

from . import config, sessions

DEFAULT_SYSTEM = "你是一个友好的中文语音助手，回答要简洁、口语化，适合用语音播报。"
MODEL = "qwen-plus"


def _default_client() -> OpenAI:
    return OpenAI(
        api_key=config.DASHSCOPE_API_KEY,
        base_url=f"https://{config.WORKSPACE_ID}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
    )


def chat(session_id: str, text: str, system: str = DEFAULT_SYSTEM, client=None) -> str:
    """多轮对话：取历史 → 调 qwen-plus → 追加历史 → 返回回复。"""
    client = client or _default_client()
    history = [
        {"role": m["role"], "content": m["content"]}
        for m in sessions.get_history(session_id)
    ]
    messages = [{"role": "system", "content": system}] + history
    messages.append({"role": "user", "content": text})

    resp = client.chat.completions.create(model=MODEL, messages=messages)
    reply = resp.choices[0].message.content

    sessions.append_message(session_id, "user", text)
    sessions.append_message(session_id, "assistant", reply)
    return reply

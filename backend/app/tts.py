import dashscope

from . import config

MODEL = "qwen3-tts-instruct-flash"
DEFAULT_VOICE = "Cherry"


def synthesize(text: str, voice: str = DEFAULT_VOICE) -> str:
    """非流式 TTS，返回合成音频的 wav 直链 URL（24h 有效）。"""
    resp = dashscope.MultiModalConversation.call(
        model=MODEL,
        api_key=config.DASHSCOPE_API_KEY,
        text=text,
        voice=voice,
        stream=False,
    )
    return resp.output["audio"]["url"]

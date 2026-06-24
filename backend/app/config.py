import os

from dotenv import load_dotenv

load_dotenv()  # 读取 backend/.env

WORKSPACE_ID = os.getenv("WORKSPACE_ID", "llm-atr0l5xhe05o1ie6")
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")

import dashscope  # noqa: E402

dashscope.api_key = DASHSCOPE_API_KEY
# 注意：此全局 base url 只作用于 dashscope SDK（TTS/ASR）。
# LLM 走 openai 兼容模式，在 llm.py 里单独用 compatible-mode/v1 endpoint，不受此处影响。
dashscope.base_http_api_url = (
    f"https://{WORKSPACE_ID}.cn-beijing.maas.aliyuncs.com/api/v1"
)

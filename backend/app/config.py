import os

from dotenv import load_dotenv

load_dotenv()  # 读取 backend/.env

WORKSPACE_ID = os.getenv("WORKSPACE_ID", "llm-atr0l5xhe05o1ie6")
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")

import dashscope  # noqa: E402

dashscope.api_key = DASHSCOPE_API_KEY
dashscope.base_http_api_url = (
    f"https://{WORKSPACE_ID}.cn-beijing.maas.aliyuncs.com/api/v1"
)

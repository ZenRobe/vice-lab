import os

# 必须在任何 `from app import ...` 之前执行（conftest 会被 pytest 最先加载）
os.environ.setdefault("DASHSCOPE_API_KEY", "test-key")
os.environ.setdefault("WORKSPACE_ID", "llm-atr0l5xhe05o1ie6")

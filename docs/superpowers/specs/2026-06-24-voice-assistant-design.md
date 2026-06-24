# 实时语音对话助手 Lab — 设计规格

- 日期：2026-06-24
- 平台：阿里云百炼（WorkspaceId: `llm-atr0l5xhe05o1ie6`，北京地域）
- 形态：按抢说话（push-to-talk）的语音对话助手，单设备本地 lab

## 1. 目标与非目标

### 目标
- 用户按住按钮说话，**边说边流式出实时转写文本**（流式 ASR）
- 松开后，将完整转写发给 LLM 生成回复，并 TTS 合成语音播放
- 支持多轮对话记忆（按 session 保存历史）
- 跑通 ASR → LLM → TTS 全链路，链路清晰、可在本地启动

### 非目标（YAGNI，本期不做）
- 全双工可打断对话
- 用户身份/登录、持久化数据库
- 多音色切换 UI、耗时打点、system prompt 可视化编辑等实验性功能
- 流式 LLM / 流式 TTS（本期 LLM、TTS 均为非流式整段）

## 2. 架构总览

```
浏览器 (React + Vite + TypeScript)
  │  按住按钮：AudioWorklet 采集 16kHz 单声道 PCM 分片
  │  ↓ WebSocket /asr/stream（上行音频分片，下行实时识别文本）
Python 后端 (FastAPI)
  ├─ ASR 网关：将音频分片透传给 dashscope Recognition（paraformer-realtime-v2）
  │    → 收到 final 句子后汇成完整转写
  ├─ LLM：dashscope Qwen 多轮对话（session 内存历史）
  └─ TTS：qwen3-tts-instruct-flash 合成整段语音字节
  │  ↑ HTTP POST /chat（final 文本进 → reply 文本 + 音频出）
浏览器
  └─ 播放音频，把 user/assistant 消息追加到对话历史
```

两条通道：
- **WebSocket `/asr/stream`**：按住期间双向流（音频上行 / 实时文本下行）
- **HTTP POST `/chat`**：松开后，final 文本 → LLM 文本 + TTS 音频（一次返回）

地域配置：后端统一设置
`dashscope.base_http_api_url = 'https://llm-atr0l5xhe05o1ie6.cn-beijing.maas.aliyuncs.com/api/v1'`。

## 3. 目录结构

```
voice-coding-lab/
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI 入口，挂载 WS + HTTP 路由 + CORS
│   │   ├── asr.py           # dashscope Recognition 流式封装
│   │   ├── llm.py           # Qwen 多轮对话（session 历史）
│   │   ├── tts.py           # qwen3-tts 封装
│   │   ├── sessions.py      # 内存 session 历史管理 + 清理
│   │   └── schemas.py       # pydantic 模型
│   ├── tests/
│   │   ├── test_asr.py
│   │   ├── test_llm.py
│   │   ├── test_tts.py
│   │   └── test_sessions.py
│   ├── requirements.txt
│   └── .env.example         # DASHSCOPE_API_KEY、WORKSPACE_ID
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── hooks/useVoice.ts        # 录音 + WS + 音频播放
│   │   ├── hooks/useChat.ts         # /chat 调用 + 对话历史状态
│   │   └── components/
│   │       ├── PushToTalkButton.tsx
│   │       ├── LiveTranscript.tsx
│   │       └── ConversationHistory.tsx
│   └── package.json
├── docs/superpowers/specs/2026-06-24-voice-assistant-design.md
└── README.md
```

## 4. 模块职责与接口

### 4.1 `asr.py` — 流式 ASR 封装
- 职责：包装 `dashscope.audio.asr.Recognition`（paraformer-realtime-v2），提供"喂分片 / 取 partial / 停止并取 final"的接口。
- 接口（供 WS 路由调用）：
  - `class AsrStream: async def feed(pcm: bytes) -> None`  # 透传分片
  - `async def partials() -> AsyncIterator[str]`           # 实时片段
  - `async def stop() -> str`                              # 关闭并返回完整 final 文本
- 依赖：dashscope、`DASHSCOPE_API_KEY`。

### 4.2 `llm.py` — Qwen 多轮对话
- 职责：给定 session_id 与新 user 文本，读取历史、调用 Qwen、追加历史、返回回复文本。
- 接口：`async def chat(session_id: str, text: str, system: str = DEFAULT_SYSTEM) -> str`
- 默认模型：`qwen-plus`。
- 历史存内存（见 4.4）。
- **接入方式：OpenAI 兼容模式 + `openai` SDK**（非 dashscope 原生 SDK）：
  ```python
  from openai import OpenAI
  client = OpenAI(
      api_key=os.getenv("DASHSCOPE_API_KEY"),
      base_url=f"https://{WORKSPACE_ID}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
  )
  resp = client.chat.completions.create(
      model="qwen-plus",
      messages=[{"role": "system", "content": system}, *history, {"role": "user", "content": text}],
  )
  reply = resp.choices[0].message.content
  ```
- 注意：LLM 走 `compatible-mode/v1`（openai SDK），而 ASR/TTS 走 `dashscope` SDK + `dashscope.base_http_api_url`，两者 base_url 形态不同，不要混用。

### 4.3 `tts.py` — 文本转语音
- 职责：调用 `dashscope.MultiModalConversation.call(model="qwen3-tts-instruct-flash", ...)`，返回合成音频的 URL。
- 接口：`async def synthesize(text: str, voice: str = "Cherry") -> str`
- 非流式（`stream=False`）。非流式响应返回的是**音频 URL**（`response.output.audio.url`，wav 格式，24h 有效），后端直接把 URL 回传前端，前端用 `<audio src>` 播放。无需 base64、无需后端下载。

### 4.4 `sessions.py` — 内存会话历史
- 职责：`{session_id: [messages]}` 字典 + 简易清理（空闲超时删除）。
- 接口：`get(session_id) -> list`、`append(session_id, role, content)`、`cleanup()`。
- 不引入数据库。

### 4.5 `main.py` — 路由
- `WS /asr/stream`：每条连接创建一个 `AsrStream`；收音频分片 → `feed()`；收 `{"action":"stop"}` → `stop()` 拿 final 后下发 `{"event":"final","text":...}` 并关闭。
- `POST /chat`：入参 `{session_id, text}` → `llm.chat()` → `tts.synthesize()` → 返回 `{reply_text, audio_url}`（audio_url 为 wav 直链，前端 `<audio>` 播放）。空 text 直接返回 `{reply_text:"", audio_url:""}`，不调 LLM。
- 启用 CORS 允许前端 dev server。

## 5. 数据流（一轮对话）

1. 用户**按住**按钮 → 前端开 WS，AudioWorklet 采集 16kHz mono PCM 分片上行
2. 后端为该 WS 起一个 `AsrStream`，分片透传给 Recognition；partial 文本经 WS 下行（`{"event":"partial","text":...}`），前端实时显示"正在说：…"
3. 用户**松开** → 前端发 `{"action":"stop"}` 并停止采集；后端 `stop()` 取 final，下发 `{"event":"final","text":...}` 后关闭 WS
4. 前端发 `POST /chat {session_id, text: final}`
5. 后端：取历史 → Qwen 生成 → 追加历史 → TTS 合成 → 返回 `{reply_text, audio_url}`
6. 前端：用 `<audio src=audio_url>` 播放，把 user/assistant 两条消息追加到对话历史

## 6. 错误处理

- **音频格式不对齐**：浏览器必须采 16kHz 单声道 PCM；不符则在后端 `feed()` 前校验并经 WS 下发 `{"event":"error","message":"audio must be 16k mono pcm"}`，关闭连接。不静默。
- **WS / Recognition 异常**：捕获后下发 error 事件并关闭 WS；前端显示"识别出错，请重试"。
- **TTS / LLM 失败**：`/chat` 返回 `{"error": "..."}`（HTTP 5xx），前端显示文字错误，不崩溃。
- **空转写**：final 为空时直接返回，不调 LLM（见 4.5）。
- **缺 API Key**：后端启动时检查 `DASHSCOPE_API_KEY`，缺失则启动失败并提示。

## 7. 配置与环境

- `.env.example`：`DASHSCOPE_API_KEY=`、`WORKSPACE_ID=llm-atr0l5xhe05o1ie6`
- Python 依赖：`openai`（LLM）、`dashscope`（ASR + TTS）、`fastapi`、`uvicorn`、`pytest`、`httpx`（测试 WS/HTTP）
- 默认值：LLM=`qwen-plus`、TTS voice=`Cherry`、ASR=`paraformer-real-time-v2`（以 dashscope 实际支持的实时模型名为准，实现时确认）
- `dashscope.base_http_api_url` 统一设为北京地域 maas 地址

## 8. 测试策略（TDD）

后端先写测试再写实现（pytest）：
- `test_asr.py`：mock dashscope Recognition，验证分片透传、partial 下发、stop 后 final 汇总、空输入处理。
- `test_llm.py`：mock dashscope，验证历史累加、system prompt 注入、模型名传参。
- `test_tts.py`：mock，验证入参（voice/instructions/stream=False）与返回字节。
- `test_sessions.py`：验证 append/get/清理。
- WS 契约测试：用伪造 WS 客户端跑一遍 按住→喂分片→松开→final 流程。

前端（lab 性质）以手动验证为主，暂不强制单测。

## 9. 验收标准

1. 按住按钮说话时，界面实时滚动显示识别文本。
2. 松开后，助手用语音回复，且回复内容考虑上下文（多轮）。
3. 三处失败（ASR/LLM/TTS）均有可读的错误提示，不白屏。
4. `pytest` 全绿；前后端可按 README 步骤本地启动。

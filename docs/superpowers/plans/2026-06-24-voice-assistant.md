# 实时语音对话助手 Lab 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 实现一个按抢说话（push-to-talk）的中文语音对话助手：按住说话时流式 ASR 实时出字，松开后 Qwen 生成回复并由 qwen3-tts 合成语音播放。

**架构：** FastAPI 后端（两条通道：WebSocket `/asr/stream` 流式识别 + HTTP `/chat` 跑 LLM/TTS）+ React/Vite 前端（AudioWorklet 采 16k PCM、按抢按钮、实时字幕、对话历史）。后端用 `asyncio.Queue` + `call_soon_threadsafe` 把 dashscope 的同步线程回调桥接到异步 WebSocket。session 历史存内存。

**技术栈：** Python 3.10+ / FastAPI / uvicorn / openai SDK（LLM）/ dashscope SDK（ASR+TTS）/ pytest；React 18 + Vite + TypeScript（前端）。

---

## 关键接口事实（已查证，实现时严格遵循）

- **ASR 流式**（dashscope SDK）：
  ```python
  from dashscope.audio.asr import Recognition, RecognitionCallback, RecognitionResult
  rec = Recognition(model='paraformer-realtime-v2', format='pcm', sample_rate=16000,
                    language_hints=['zh', 'en'], callback=cb)
  rec.start()                    # 非阻塞
  rec.send_audio_frame(bytes)    # 每包约 100ms、1KB~16KB；格式须为 16k 单声道 PCM
  rec.stop()                     # 阻塞当前线程，直到 on_complete 或 on_error 回调触发
  # 回调中：result.get_sentence()['text'] 取文本；
  #         RecognitionResult.is_sentence_end(sentence) 为 True 表示该句为最终句
  # 注意：Recognition 不可复用；回调跑在后台线程，需用 loop.call_soon_threadsafe 跨线程传回异步侧
  ```
- **LLM**（openai SDK 兼容模式，**非** dashscope）：
  ```python
  from openai import OpenAI
  client = OpenAI(api_key=os.getenv("DASHSCOPE_API_KEY"),
                  base_url=f"https://{os.getenv('WORKSPACE_ID')}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1")
  resp = client.chat.completions.create(model="qwen-plus", messages=[...])
  reply = resp.choices[0].message.content
  ```
- **TTS**（dashscope SDK，非流式）：
  ```python
  import dashscope
  resp = dashscope.MultiModalConversation.call(
      model="qwen3-tts-instruct-flash", api_key=os.getenv("DASHSCOPE_API_KEY"),
      text=text, voice="Cherry", stream=False)
  url = resp.output['audio']['url']   # wav 直链，24h 有效
  ```
- dashscope 全局基址：`dashscope.base_http_api_url = f"https://{WORKSPACE_ID}.cn-beijing.maas.aliyuncs.com/api/v1"`（ASR + TTS 共用；LLM 用的是 `compatible-mode/v1`，二者不同，勿混）。

---

## 文件结构

```
voice-coding-lab/
├── .gitignore
├── README.md
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py        # 加载 .env、设置 dashscope 全局 key/base_http_api_url、WORKSPACE_ID
│   │   ├── sessions.py      # 内存 session 历史（线程安全 dict）
│   │   ├── llm.py           # Qwen 多轮对话（openai SDK 兼容模式）
│   │   ├── tts.py           # qwen3-tts 合成（返回音频 URL）
│   │   ├── asr.py           # dashscope Recognition 流式封装（asyncio.Queue 桥接）
│   │   ├── schemas.py       # pydantic 请求/响应模型
│   │   └── main.py          # FastAPI 应用：WS /asr/stream + POST /chat
│   ├── tests/
│   │   ├── __init__.py
│   │   ├── test_sessions.py
│   │   ├── test_llm.py
│   │   ├── test_tts.py
│   │   ├── test_asr.py
│   │   └── test_main.py
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    ├── package.json
    ├── vite.config.ts
    ├── tsconfig.json
    ├── index.html
    └── src/
        ├── main.tsx
        ├── App.tsx
        ├── vite-env.d.ts
        ├── hooks/
        │   ├── useVoice.ts   # getUserMedia + AudioWorklet + WebSocket + 实时文本状态
        │   └── useChat.ts    # POST /chat + 对话历史 + 音频播放
        ├── worklets/
        │   └── pcm-worklet.ts  # AudioWorkletProcessor：Float32 → 16k 单声道 Int16
        └── components/
            ├── PushToTalkButton.tsx
            ├── LiveTranscript.tsx
            └── ConversationHistory.tsx
```

**职责边界：** 每个后端模块单一职责（sessions 仅管历史、llm 仅对话、tts 仅合成、asr 仅流式识别、main 仅路由）。前端 hook 各管一域（useVoice 管录音+WS，useChat 管聊天+播放）。AudioWorklet 只做采样格式转换。

---

## 任务 0：项目初始化与脚手架

**文件：**
- 创建：`.gitignore`、`README.md`
- 创建：`backend/requirements.txt`、`backend/.env.example`、`backend/app/__init__.py`、`backend/tests/__init__.py`
- 创建：`backend/app/config.py`

- [ ] **步骤 1：git 初始化与 .gitignore**

运行：
```bash
cd e:/voice-coding-lab
git init
```
创建 `e:/voice-coding-lab/.gitignore`：
```
# Python
__pycache__/
*.py[cod]
.venv/
venv/
.env
.pytest_cache/

# Node
node_modules/
dist/

# 编辑器
.vscode/
.idea/
```

- [ ] **步骤 2：创建 requirements.txt**

创建 `e:/voice-coding-lab/backend/requirements.txt`：
```
fastapi>=0.110
uvicorn[standard]>=0.27
openai>=1.30
dashscope>=1.20
python-dotenv>=1.0
pytest>=8.0
httpx>=0.27
websockets>=12.0
```
> 说明：`websockets` 供 Starlette TestClient 测试 WebSocket 路由使用。

- [ ] **步骤 3：创建 .env.example**

创建 `e:/voice-coding-lab/backend/.env.example`：
```
DASHSCOPE_API_KEY=
WORKSPACE_ID=llm-atr0l5xhe05o1ie6
```
然后复制一份为 `backend/.env`（真实 key 留到任务 7 真实冒烟前再填，.env 已被 gitignore 不会提交）：
```bash
cp backend/.env.example backend/.env
```

- [ ] **步骤 4：创建包标记文件**

创建空文件 `e:/voice-coding-lab/backend/app/__init__.py` 和 `e:/voice-coding-lab/backend/tests/__init__.py`（内容为空）。

- [ ] **步骤 5：创建 config.py**

创建 `e:/voice-coding-lab/backend/app/config.py`：
```python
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
```
> **注意：** 这里**不**在 import 时校验 key（否则单测和 import 会因空 key 而失败）。key 的 fail-fast 校验放在 `main.py` 的 FastAPI 启动事件里（见任务 5）。
> **故障排查提示（实现时若 ASR 报 404/鉴权失败再用）：** paraformer-realtime-v2 走的是 dashscope 默认网关而非 workspace maas 网关。若任务 7 真实调用 ASR 报错，把上面 `dashscope.base_http_api_url = ...` 那行注释掉（用默认网关）再试。TTS 则确认走 maas 网关正常。

- [ ] **步骤 6：创建 README 骨架**

创建 `e:/voice-coding-lab/README.md`：
```markdown
# 实时语音对话助手 Lab

按抢说话的中文语音助手：流式 ASR（边说边出字）→ Qwen 多轮对话 → qwen3-tts 语音回复。

## 架构
- 后端：FastAPI，`POST /chat`（LLM+TTS）+ `WS /asr/stream`（流式 ASR）
- 前端：React + Vite，AudioWorklet 采集 16k PCM

## 快速开始
（任务 11 完善）

## 技术栈
Python / FastAPI / openai SDK / dashscope / React / Vite / TypeScript
```

- [ ] **步骤 7：安装依赖并验证 import**

运行：
```bash
cd e:/voice-coding-lab/backend
python -m venv .venv
# Windows Git Bash:
source .venv/Scripts/activate
pip install -r requirements.txt
```
验证：
```bash
python -c "from app import config; print(config.WORKSPACE_ID)"
```
预期：打印 `llm-atr0l5xhe05o1ie6`，无报错（说明 key 已加载）。

- [ ] **步骤 8：Commit**

```bash
cd e:/voice-coding-lab
git add .gitignore README.md backend/
git commit -m "chore: 项目初始化与后端脚手架"
```

---

## 任务 1：sessions.py — 内存会话历史（TDD）

**文件：**
- 创建：`backend/app/sessions.py`
- 测试：`backend/tests/test_sessions.py`

**接口约定（后续任务依赖，勿改名）：**
- `get_history(session_id: str) -> list[dict]`：返回该 session 的历史消息副本（每条 `{"role","content","ts"}`），新 session 返回 `[]`。
- `append_message(session_id: str, role: str, content: str) -> None`：追加一条。
- `reset() -> None`：清空全部（测试用）。

- [ ] **步骤 1：编写失败的测试**

创建 `e:/voice-coding-lab/backend/tests/test_sessions.py`：
```python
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
```

- [ ] **步骤 2：运行测试验证失败**

运行：
```bash
cd e:/voice-coding-lab/backend
python -m pytest tests/test_sessions.py -v
```
预期：FAIL，`ImportError: cannot import name 'sessions'`（模块尚未创建）。

- [ ] **步骤 3：编写最少实现**

创建 `e:/voice-coding-lab/backend/app/sessions.py`：
```python
import threading
import time

_lock = threading.Lock()
_history: dict[str, list[dict]] = {}


def get_history(session_id: str) -> list[dict]:
    """返回该 session 的历史副本，避免外部修改内部状态。"""
    with _lock:
        return [dict(m) for m in _history.get(session_id, [])]


def append_message(session_id: str, role: str, content: str) -> None:
    with _lock:
        _history.setdefault(session_id, []).append(
            {"role": role, "content": content, "ts": time.time()}
        )


def reset() -> None:
    """清空所有历史（测试用）。"""
    with _lock:
        _history.clear()
```

- [ ] **步骤 4：运行测试验证通过**

运行：
```bash
python -m pytest tests/test_sessions.py -v
```
预期：4 passed。

- [ ] **步骤 5：Commit**

```bash
cd e:/voice-coding-lab
git add backend/app/sessions.py backend/tests/test_sessions.py
git commit -m "feat(sessions): 内存会话历史管理"
```

---

## 任务 2：llm.py — Qwen 多轮对话（TDD）

**文件：**
- 创建：`backend/app/llm.py`
- 测试：`backend/tests/test_llm.py`

**接口约定：**
- `DEFAULT_SYSTEM`：默认 system prompt 常量。
- `chat(session_id: str, text: str, system: str = DEFAULT_SYSTEM, client=None) -> str`：读取历史 → 拼 messages（system + 历史 + 本次 user）→ 调用 `qwen-plus` → 追加 user/assistant 到历史 → 返回回复文本。`client` 可注入用于测试。

- [ ] **步骤 1：编写失败的测试**

创建 `e:/voice-coding-lab/backend/tests/test_llm.py`：
```python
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
    # 检查传给 create 的 messages 结构
    sent = client.chat.completions.create.call_args.kwargs["messages"]
    assert sent[0]["role"] == "system"
    roles = [m["role"] for m in sent]
    # system + 历史两条 + 本次 user
    assert roles == ["system", "user", "assistant", "user"]
    assert sent[-1]["content"] == "新问"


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
```

- [ ] **步骤 2：运行测试验证失败**

运行：
```bash
cd e:/voice-coding-lab/backend
python -m pytest tests/test_llm.py -v
```
预期：FAIL，`cannot import name 'llm'`。

- [ ] **步骤 3：编写最少实现**

创建 `e:/voice-coding-lab/backend/app/llm.py`：
```python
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
    messages = [{"role": "system", "content": system}] + sessions.get_history(session_id)
    messages.append({"role": "user", "content": text})

    resp = client.chat.completions.create(model=MODEL, messages=messages)
    reply = resp.choices[0].message.content

    sessions.append_message(session_id, "user", text)
    sessions.append_message(session_id, "assistant", reply)
    return reply
```

- [ ] **步骤 4：运行测试验证通过**

运行：
```bash
python -m pytest tests/test_llm.py -v
```
预期：5 passed。

- [ ] **步骤 5：Commit**

```bash
cd e:/voice-coding-lab
git add backend/app/llm.py backend/tests/test_llm.py
git commit -m "feat(llm): Qwen 多轮对话（openai 兼容模式）"
```

---

## 任务 3：tts.py — qwen3-tts 合成（TDD）

**文件：**
- 创建：`backend/app/tts.py`
- 测试：`backend/tests/test_tts.py`

**接口约定：**
- `synthesize(text: str, voice: str = "Cherry") -> str`：调用 qwen3-tts-instruct-flash 非流式合成，返回音频 URL（`response.output['audio']['url']`）。

- [ ] **步骤 1：编写失败的测试**

创建 `e:/voice-coding-lab/backend/tests/test_tts.py`：
```python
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


def test_synthesize_uses_api_key(monkeypatch):
    # 自包含：注入假 key，断言 synthesize 把 config 的 key 透传给 dashscope
    # （不依赖真实 key，避免任务 7 前 .env 为空时本测试失败）
    monkeypatch.setattr(tts.config, "DASHSCOPE_API_KEY", "fake-key-xyz")
    with patch("app.tts.dashscope") as mock_ds:
        mock_ds.MultiModalConversation.call.return_value = _fake_response()
        tts.synthesize("hi")
    assert mock_ds.MultiModalConversation.call.call_args.kwargs["api_key"] == "fake-key-xyz"
```

- [ ] **步骤 2：运行测试验证失败**

运行：
```bash
cd e:/voice-coding-lab/backend
python -m pytest tests/test_tts.py -v
```
预期：FAIL，`cannot import name 'tts'`。

- [ ] **步骤 3：编写最少实现**

创建 `e:/voice-coding-lab/backend/app/tts.py`：
```python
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
```

- [ ] **步骤 4：运行测试验证通过**

运行：
```bash
python -m pytest tests/test_tts.py -v
```
预期：3 passed。

- [ ] **步骤 5：Commit**

```bash
cd e:/voice-coding-lab
git add backend/app/tts.py backend/tests/test_tts.py
git commit -m "feat(tts): qwen3-tts 合成（返回音频 URL）"
```

---

## 任务 4：asr.py — 流式 ASR 封装（TDD）

**文件：**
- 创建：`backend/app/asr.py`
- 测试：`backend/tests/test_asr.py`

**接口约定（main.py 依赖）：**
- `class AsrStream`：
  - `start() -> None`：创建并启动 Recognition。
  - `feed(pcm: bytes) -> None`：喂一帧 16k PCM。
  - `async def stop() -> None`：阻塞调用 Recognition.stop（在线程池中），等所有回调结束。
  - `async def events() -> AsyncIterator[dict]`：异步产出事件 `{"type":"partial"|"final","text":...}` 与结束事件 `{"type":"done"}` / `{"type":"error","message":...}`，遇到结束事件后停止迭代。
- 事件通过 `asyncio.Queue` 从后台线程回调传回，回调用 `loop.call_soon_threadsafe` 安全投递。

- [ ] **步骤 1：编写失败的测试**

创建 `e:/voice-coding-lab/backend/tests/test_asr.py`：
```python
import asyncio
from unittest.mock import MagicMock, patch

import pytest

from app import asr


class _FakeRecognition:
    """模拟 dashscope Recognition：记录调用，expose callback 供测试驱动。"""
    def __init__(self, **kwargs):
        self.callback = kwargs["callback"]
        self.started = False
        self.stopped = False
        self.frames = []

    def start(self):
        self.started = True

    def send_audio_frame(self, frame: bytes):
        self.frames.append(frame)

    def stop(self):
        self.stopped = True
        # stop() 在真实 SDK 中会触发 on_complete；这里同步触发以模拟
        self.callback.on_complete()


def _make_sentence(text, is_end):
    s = {"text": text}
    return s, is_end


@pytest.mark.asyncio
async def test_feed_forwards_frames_to_recognition():
    with patch("app.asr.Recognition", _FakeRecognition):
        stream = asr.AsrStream()
        stream.start()
        stream.feed(b"\x00\x01")
        stream.feed(b"\x02\x03")
    assert stream._recognition.frames == [b"\x00\x01", b"\x02\x03"]


@pytest.mark.asyncio
async def test_partial_event_forwarded(monkeypatch):
    # 让 is_sentence_end 按我们给的标志返回
    monkeypatch.setattr(asr.RecognitionResult, "is_sentence_end", staticmethod(lambda s: s["_end"]))
    with patch("app.asr.Recognition", _FakeRecognition):
        stream = asr.AsrStream()
        stream.start()
        # 模拟服务端回调一个非最终句
        stream._recognition.callback.on_event(
            MagicMock(get_sentence=lambda: {"text": "你", "_end": False})
        )
        ev = await stream._next_event()
    assert ev == {"type": "partial", "text": "你"}


@pytest.mark.asyncio
async def test_final_event_then_done(monkeypatch):
    monkeypatch.setattr(asr.RecognitionResult, "is_sentence_end", staticmethod(lambda s: s["_end"]))
    with patch("app.asr.Recognition", _FakeRecognition):
        stream = asr.AsrStream()
        stream.start()
        stream._recognition.callback.on_event(
            MagicMock(get_sentence=lambda: {"text": "你好世界", "_end": True})
        )
        stream._recognition.callback.on_complete()
        got = []
        async for ev in stream.events():
            got.append(ev)
    types = [e["type"] for e in got]
    assert "final" in types and types[-1] == "done"
    final_ev = next(e for e in got if e["type"] == "final")
    assert final_ev["text"] == "你好世界"


@pytest.mark.asyncio
async def test_stop_calls_recognition_stop(monkeypatch):
    monkeypatch.setattr(asr.RecognitionResult, "is_sentence_end", staticmethod(lambda s: False))
    with patch("app.asr.Recognition", _FakeRecognition):
        stream = asr.AsrStream()
        stream.start()
        await stream.stop()
    assert stream._recognition.stopped is True


@pytest.mark.asyncio
async def test_error_event_ends_iteration(monkeypatch):
    monkeypatch.setattr(asr.RecognitionResult, "is_sentence_end", staticmethod(lambda s: False))
    with patch("app.asr.Recognition", _FakeRecognition):
        stream = asr.AsrStream()
        stream.start()
        stream._recognition.callback.on_error(MagicMock(message="boom"))
        got = []
        async for ev in stream.events():
            got.append(ev)
    assert got[-1] == {"type": "error", "message": "boom"}
```

> 说明：测试用 `_next_event()`（内部辅助，从队列取一个事件）和 `stream._recognition.callback` 直接驱动回调，避免依赖真实网络。`_end` 标志用于控制 `is_sentence_end` 返回值。

- [ ] **步骤 2：安装 pytest-asyncio 并运行验证失败**

`requirements.txt` 中没有 pytest-asyncio，需补充。编辑 `e:/voice-coding-lab/backend/requirements.txt`，在末尾追加：
```
pytest-asyncio>=0.23
```
并在 `backend/` 下创建 `e:/voice-coding-lab/backend/pytest.ini`：
```ini
[pytest]
asyncio_mode = auto
```
运行：
```bash
cd e:/voice-coding-lab/backend
pip install pytest-asyncio
python -m pytest tests/test_asr.py -v
```
预期：FAIL，`cannot import name 'asr'`（以及 `_next_event` 不存在）。

- [ ] **步骤 3：编写最少实现**

创建 `e:/voice-coding-lab/backend/app/asr.py`：
```python
import asyncio
from typing import AsyncIterator

from dashscope.audio.asr import Recognition, RecognitionCallback, RecognitionResult

MODEL = "paraformer-realtime-v2"
FORMAT = "pcm"
SAMPLE_RATE = 16000
LANGUAGE_HINTS = ["zh", "en"]


class _AsyncCallback(RecognitionCallback):
    """把 dashscope 后台线程的回调安全投递到 asyncio 队列。"""

    def __init__(self, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue):
        self._loop = loop
        self._queue = queue

    def _put(self, item: dict) -> None:
        self._loop.call_soon_threadsafe(self._queue.put_nowait, item)

    def on_open(self) -> None:
        pass

    def on_close(self) -> None:
        pass

    def on_event(self, result) -> None:
        sentence = result.get_sentence()
        text = sentence.get("text", "") if sentence else ""
        if not text:
            return
        is_end = RecognitionResult.is_sentence_end(sentence)
        self._put({"type": "final" if is_end else "partial", "text": text})

    def on_complete(self) -> None:
        self._put({"type": "done"})

    def on_error(self, result) -> None:
        message = getattr(result, "message", str(result))
        self._put({"type": "error", "message": message})


class AsrStream:
    """单次流式识别会话。Recognition 不可复用，每次 new 一个。"""

    def __init__(self) -> None:
        self._loop = asyncio.get_event_loop()
        self._queue: asyncio.Queue = asyncio.Queue()
        self._recognition = None

    def start(self) -> None:
        self._recognition = Recognition(
            model=MODEL,
            format=FORMAT,
            sample_rate=SAMPLE_RATE,
            language_hints=LANGUAGE_HINTS,
            callback=_AsyncCallback(self._loop, self._queue),
        )
        self._recognition.start()  # 非阻塞

    def feed(self, pcm: bytes) -> None:
        if self._recognition is None:
            raise RuntimeError("AsrStream 未 start")
        self._recognition.send_audio_frame(pcm)

    async def stop(self) -> None:
        # stop() 阻塞当前线程直到 on_complete/on_error 触发，放线程池跑
        if self._recognition is not None:
            await asyncio.to_thread(self._recognition.stop)

    async def _next_event(self) -> dict:
        return await self._queue.get()

    async def events(self) -> AsyncIterator[dict]:
        while True:
            ev = await self._queue.get()
            yield ev
            if ev["type"] in ("done", "error"):
                return
```

- [ ] **步骤 4：运行测试验证通过**

运行：
```bash
python -m pytest tests/test_asr.py -v
```
预期：5 passed。

- [ ] **步骤 5：Commit**

```bash
cd e:/voice-coding-lab
git add backend/app/asr.py backend/tests/test_asr.py backend/requirements.txt backend/pytest.ini
git commit -m "feat(asr): dashscope Recognition 流式封装（asyncio 桥接）"
```

---

## 任务 5：schemas.py + POST /chat 路由（TDD）

**文件：**
- 创建：`backend/app/schemas.py`
- 创建：`backend/app/main.py`（初版，仅 app + /chat）
- 测试：`backend/tests/test_main.py`

**接口约定：**
- `POST /chat`：请求 `{"session_id": str, "text": str}` → 响应 `{"reply_text": str, "audio_url": str}`。空 text 返回 `{"reply_text":"","audio_url":""}` 不调 LLM。出错返回 `{"error": str}`（HTTP 500）。

- [ ] **步骤 1：编写失败的测试**

创建 `e:/voice-coding-lab/backend/tests/test_main.py`：
```python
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
```

- [ ] **步骤 2：运行测试验证失败**

运行：
```bash
cd e:/voice-coding-lab/backend
python -m pytest tests/test_main.py -v
```
预期：FAIL（main 不存在或 app 未定义）。

- [ ] **步骤 3：编写最少实现**

创建 `e:/voice-coding-lab/backend/app/schemas.py`：
```python
from pydantic import BaseModel


class ChatRequest(BaseModel):
    session_id: str
    text: str


class ChatResponse(BaseModel):
    reply_text: str
    audio_url: str
```

创建 `e:/voice-coding-lab/backend/tests/conftest.py`（在导入 config 前注入 dummy key，使 startup 校验在测试中通过；python-dotenv 默认不覆盖已存在的环境变量）：
```python
import os

# 必须在任何 `from app import ...` 之前执行（conftest 会被 pytest 最先加载）
os.environ.setdefault("DASHSCOPE_API_KEY", "test-key")
os.environ.setdefault("WORKSPACE_ID", "llm-atr0l5xhe05o1ie6")
```

创建 `e:/voice-coding-lab/backend/app/main.py`：
```python
import asyncio
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import config  # noqa: F401  导入即初始化 dashscope 全局配置
from . import llm, tts
from .schemas import ChatRequest, ChatResponse

logger = logging.getLogger("voice-lab")
logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Voice Coding Lab")


@app.on_event("startup")
def _check_api_key() -> None:
    # 规格 §6：缺 API Key 在启动期 fail-fast，避免运行时神秘失败
    if not config.DASHSCOPE_API_KEY:
        raise RuntimeError("缺少环境变量 DASHSCOPE_API_KEY，请在 backend/.env 中配置")


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    text = (req.text or "").strip()
    if not text:
        return ChatResponse(reply_text="", audio_url="")
    try:
        # llm.chat / tts.synthesize 是同步 SDK 调用，放到线程池避免阻塞事件循环
        reply = await asyncio.to_thread(llm.chat, req.session_id, text)
        audio_url = await asyncio.to_thread(tts.synthesize, reply)
    except Exception as e:  # noqa: BLE001
        logger.exception("chat 失败")
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=500, content={"error": str(e)})
    return ChatResponse(reply_text=reply, audio_url=audio_url)
```

- [ ] **步骤 4：运行测试验证通过**

运行：
```bash
python -m pytest tests/test_main.py -v
```
预期：3 passed。

- [ ] **步骤 5：Commit**

```bash
cd e:/voice-coding-lab
git add backend/app/schemas.py backend/app/main.py backend/tests/test_main.py
git commit -m "feat(api): POST /chat 路由（LLM + TTS）"
```

---

## 任务 6：WS /asr/stream 路由（TDD）

**文件：**
- 修改：`backend/app/main.py`（新增 WS 路由）
- 测试：在 `backend/tests/test_main.py` 追加

**协议约定（前端依赖）：**
- 客户端 → 服务端：二进制帧 = 16k PCM；文本帧 `{"action":"stop"}` = 结束本次说话。
- 服务端 → 客户端：`{"event":"partial","text":...}`、`{"event":"final","text":...}`、`{"event":"done"}`、`{"event":"error","message":...}`。

- [ ] **步骤 1：编写失败的测试**

在 `e:/voice-coding-lab/backend/tests/test_main.py` 末尾追加：
```python
class _FakeAsrStream:
    """可编程的假 AsrStream，用于 WS 契约测试。
    events() 在首次 feed()/stop() 之前阻塞，建模真实 AsrStream「事件由音频
    输入驱动、无输入则阻塞在 queue.get()」的语义——真实实现里事件来自
    dashscope 后台线程回调，没有 send_audio_frame 就不会有 partial/final/done。"""
    def __init__(self, scripted_events):
        self._events = list(scripted_events)
        self.fed = []
        self.stopped = False
        self._started = asyncio.Event()

    def start(self):
        pass

    def feed(self, pcm):
        self.fed.append(pcm)
        self._started.set()

    async def stop(self):
        self.stopped = True
        self._started.set()

    async def events(self):
        await self._started.wait()
        for ev in self._events:
            yield ev


def test_asr_stream_ws_sends_partial_then_final_then_done():
    fake = _FakeAsrStream([
        {"type": "partial", "text": "你"},
        {"type": "partial", "text": "你好"},
        {"type": "final", "text": "你好世界"},
        {"type": "done"},
    ])
    with patch.object(main.asr, "AsrStream", return_value=fake):
        with client.websocket_connect("/asr/stream") as ws:
            ws.send_bytes(b"\x00\x01")
            ws.send_json({"action": "stop"})
            received = []
            for _ in range(4):
                received.append(ws.receive_json())
    events = [m["event"] for m in received]
    assert events == ["partial", "partial", "final", "done"]
    assert received[2]["text"] == "你好世界"
    assert fake.stopped is True


def test_asr_stream_ws_forwards_audio_bytes_to_feed():
    fake = _FakeAsrStream([{"type": "done"}])
    with patch.object(main.asr, "AsrStream", return_value=fake):
        with client.websocket_connect("/asr/stream") as ws:
            ws.send_bytes(b"\x10\x20")
            ws.send_bytes(b"\x30\x40")
            ws.send_json({"action": "stop"})
            ws.receive_json()  # done
    assert fake.fed == [b"\x10\x20", b"\x30\x40"]


def test_asr_stream_ws_rejects_odd_length_bytes():
    """规格 §6：音频格式不对齐（非偶数字节 = 非 int16 PCM 帧）经 WS 下发 error。"""
    fake = _FakeAsrStream([{"type": "done"}])
    with patch.object(main.asr, "AsrStream", return_value=fake):
        with client.websocket_connect("/asr/stream") as ws:
            ws.send_bytes(b"\x10")  # 1 字节，奇数，非法 int16 帧
            err = ws.receive_json()
            ws.send_json({"action": "stop"})
            ws.receive_json()  # done
    assert err["event"] == "error"
    assert fake.fed == []  # 非法帧未喂入
```

- [ ] **步骤 2：运行测试验证失败**

运行：
```bash
cd e:/voice-coding-lab/backend
python -m pytest tests/test_main.py -v
```
预期：FAIL（无 `/asr/stream` 路由 / `main.asr` 不存在）。

- [ ] **步骤 3：编写最少实现**

修改 `e:/voice-coding-lab/backend/app/main.py`：在顶部 import 增加 `asr`，并新增 WS 路由。

把 import 段改为：
```python
from . import asr, config, llm, tts  # noqa: F401
```
在文件末尾追加：
```python
from fastapi import WebSocket, WebSocketDisconnect  # noqa: E402


async def _drain_asr_events(stream, ws: WebSocket) -> None:
    """把 AsrStream 的事件持续转发给前端，直到 done/error。"""
    async for ev in stream.events():
        msg = {"event": ev["type"]}
        if "text" in ev:
            msg["text"] = ev["text"]
        if "message" in ev:
            msg["message"] = ev["message"]
        await ws.send_json(msg)


@app.websocket("/asr/stream")
async def asr_stream(ws: WebSocket):
    await ws.accept()
    stream = asr.AsrStream()
    stream.start()
    drain = asyncio.create_task(_drain_asr_events(stream, ws))
    try:
        while True:
            msg = await ws.receive()
            if msg.get("bytes") is not None:
                data = msg["bytes"]
                # 规格 §6：16k 单声道 int16 PCM 帧必须是偶数字节长度
                if len(data) == 0 or len(data) % 2 != 0:
                    await ws.send_json({
                        "event": "error",
                        "message": "audio must be 16k mono int16 pcm (even-length bytes)",
                    })
                    continue
                stream.feed(data)
            elif msg.get("text") is not None:
                import json
                if json.loads(msg["text"]).get("action") == "stop":
                    await stream.stop()
                    await drain  # 放完剩余事件（含 final/done）再退出
                    break
    except WebSocketDisconnect:
        pass
    finally:
        if not drain.done():
            drain.cancel()
```

- [ ] **步骤 4：运行测试验证通过**

运行：
```bash
python -m pytest tests/test_main.py -v
```
预期：5 passed（3 个 /chat + 2 个 WS）。

- [ ] **步骤 5：全量测试**

运行：
```bash
python -m pytest -v
```
预期：所有后端测试 passed。

- [ ] **步骤 6：Commit**

```bash
cd e:/voice-coding-lab
git add backend/app/main.py backend/tests/test_main.py
git commit -m "feat(api): WS /asr/stream 流式识别路由"
```

---

## 任务 7：后端真实调用验证（手动）

> 目的：在接前端前，确认三套真实 API（ASR/LLM/TTS）确实跑通，特别是 ASR 网关地址。这不是自动化测试，而是端到端冒烟。

- [ ] **步骤 1：编写临时冒烟脚本**

创建 `e:/voice-coding-lab/backend/smoke.py`：
```python
"""真实 API 冒烟测试，跑通即删。"""
from app import config, llm, tts, sessions  # noqa: F401


def test_llm():
    sid = "smoke"
    sessions.reset()
    reply = llm.chat(sid, "用一句话介绍你自己")
    print("[LLM]", reply)
    assert reply


def test_tts():
    url = tts.synthesize("这是一段语音合成测试。")
    print("[TTS]", url)
    assert url.startswith("http")


def test_asr():
    import asyncio
    from app import asr

    async def run():
        # 用一段 16k 单声道静音 PCM 触发连接（不出字但验证链路）
        stream = asr.AsrStream()
        stream.start()
        silence = b"\x00\x00" * 1600  # 100ms 静音
        stream.feed(silence)
        await stream.stop()
        print("[ASR] 链路 OK（stop 已返回，无异常）")

    asyncio.run(run())


if __name__ == "__main__":
    test_llm()
    test_tts()
    test_asr()
    print("ALL SMOKE PASSED")
```

- [ ] **步骤 2：运行冒烟脚本**

运行：
```bash
cd e:/voice-coding-lab/backend
python smoke.py
```
预期：打印 `[LLM] ...`、`[TTS] https://...wav`、`[ASR] 链路 OK`、`ALL SMOKE PASSED`。
- 若 `[ASR]` 报 404/鉴权错误：按任务 0 步骤 5 的提示，注释 `config.py` 里的 `dashscope.base_http_api_url` 那行，重跑。
- 若 `[TTS]` 报错：确认 `DASHSCOPE_API_KEY` 是北京地域 key，且 workspace id 正确。

- [ ] **步骤 3：删除冒烟脚本并 Commit 记录**

```bash
rm backend/smoke.py
cd e:/voice-coding-lab
git add -A
git commit --allow-empty -m "chore: 后端三套 API 真实调用冒烟通过"
```

---

## 任务 8：前端脚手架（Vite + React + TS）

**文件：**
- 创建：`frontend/` 全套（package.json、vite.config.ts、tsconfig.json、index.html、src/main.tsx、src/vite-env.d.ts、src/App.tsx 占位）

- [ ] **步骤 1：用 Vite 脚手架初始化**

运行：
```bash
cd e:/voice-coding-lab
npm create vite@latest frontend -- --template react-ts
cd frontend
npm install
```
> 若 `npm create vite` 交互卡住，改用 `npm create vite@latest frontend -- --template react-ts --yes` 或手动建文件（见步骤 2-4）。

- [ ] **步骤 2：配置 Vite 代理（避免跨域）**

覆盖 `e:/voice-coding-lab/frontend/vite.config.ts`：
```ts
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/chat': { target: 'http://localhost:8000', changeOrigin: true },
      '/asr': { target: 'ws://localhost:8000', ws: true, changeOrigin: true },
    },
  },
})
```

- [ ] **步骤 3：确认 tsconfig 包含 worklet 类型**

确保 `e:/voice-coding-lab/frontend/tsconfig.json` 的 `include` 含 `"src"`（默认即可，跳过）。创建 `e:/voice-coding-lab/frontend/src/vite-env.d.ts`：
```ts
/// <reference types="vite/client" />
```

- [ ] **步骤 4：最小 App 占位，验证可启动**

覆盖 `e:/voice-coding-lab/frontend/src/App.tsx`：
```tsx
export default function App() {
  return <div style={{ padding: 24, fontFamily: 'sans-serif' }}>Voice Lab（脚手架就绪）</div>
}
```

- [ ] **步骤 5：启动验证**

运行（前台）：
```bash
cd e:/voice-coding-lab/frontend
npm run dev
```
预期：浏览器打开 `http://localhost:5173` 看到 "Voice Lab（脚手架就绪）"。确认后 Ctrl+C 停止。

- [ ] **步骤 6：Commit**

```bash
cd e:/voice-coding-lab
git add frontend/
git commit -m "chore(frontend): Vite + React + TS 脚手架与代理配置"
```

---

## 任务 9：AudioWorklet + useVoice hook

**文件：**
- 创建：`frontend/src/worklets/pcm-worklet.ts`
- 创建：`frontend/src/hooks/useVoice.ts`

**职责：**
- `pcm-worklet.ts`：AudioWorkletProcessor，把 16k Float32 转 Int16 PCM，经 `port.postMessage` 传回主线程。
- `useVoice.ts`：封装录音（getUserMedia + AudioContext@16k + AudioWorkletNode）+ WebSocket 连接 + 实时文本状态，暴露 `start()` / `stop()` / `liveText` / `finalText` / `status` / `error`。

- [ ] **步骤 1：编写 AudioWorklet**

创建 `e:/voice-coding-lab/frontend/src/worklets/pcm-worklet.ts`：
```ts
// AudioWorkletProcessor：在 16kHz AudioContext 下把 Float32 采样转为 Int16 PCM。
// 注意：本文件作为独立 Worklet 上下文运行，不能用 ES 模块导入运行时 API。
class PcmProcessor extends AudioWorkletProcessor {
  process(inputs: Float32Array[][]): boolean {
    const input = inputs[0]
    if (input && input[0]) {
      const channel = input[0]
      const pcm = new Int16Array(channel.length)
      for (let i = 0; i < channel.length; i++) {
        let s = Math.max(-1, Math.min(1, channel[i]))
        pcm[i] = s < 0 ? s * 0x8000 : s * 0x7fff
      }
      // transferable，避免拷贝
      this.port.postMessage(pcm.buffer, [pcm.buffer])
    }
    return true
  }
}

registerProcessor('pcm-processor', PcmProcessor)
```

- [ ] **步骤 2：编写 useVoice hook**

创建 `e:/voice-coding-lab/frontend/src/hooks/useVoice.ts`：
```ts
import { useCallback, useRef, useState } from 'react'

export type VoiceStatus = 'idle' | 'listening' | 'finalizing' | 'error'

export interface UseVoiceResult {
  status: VoiceStatus
  liveText: string
  finalText: string
  error: string | null
  start: () => Promise<void>
  stop: () => void
}

const WS_URL = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/asr/stream`

export function useVoice(): UseVoiceResult {
  const [status, setStatus] = useState<VoiceStatus>('idle')
  const [liveText, setLiveText] = useState('')
  const [finalText, setFinalText] = useState('')
  const [error, setError] = useState<string | null>(null)

  const wsRef = useRef<WebSocket | null>(null)
  const ctxRef = useRef<AudioContext | null>(null)
  const nodeRef = useRef<AudioWorkletNode | null>(null)
  const streamRef = useRef<MediaStream | null>(null)

  const start = useCallback(async () => {
    try {
      setError(null)
      setLiveText('')
      setFinalText('')
      setStatus('listening')

      const media = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, sampleRate: 16000 },
      })
      streamRef.current = media

      const ctx = new AudioContext({ sampleRate: 16000 })
      ctxRef.current = ctx
      await ctx.audioWorklet.addModule(
        new URL('../worklets/pcm-worklet.ts', import.meta.url),
      )

      const source = ctx.createMediaStreamSource(media)
      const node = new AudioWorkletNode(ctx, 'pcm-processor')
      node.port.onmessage = (e: MessageEvent) => {
        const ws = wsRef.current
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send(e.data as ArrayBuffer)
        }
      }
      source.connect(node)
      // Worklet 不必连到 destination；保持节点活跃即可
      node.connect(ctx.destination)

      const ws = new WebSocket(WS_URL)
      wsRef.current = ws
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data)
          if (msg.event === 'partial') setLiveText(msg.text ?? '')
          else if (msg.event === 'final') setFinalText((prev) => prev + (msg.text ?? ''))
          else if (msg.event === 'error') {
            setError(msg.message ?? '识别出错')
            setStatus('error')
          }
        } catch {
          /* 忽略非 JSON */
        }
      }
      ws.onerror = () => {
        setError('WebSocket 连接失败')
        setStatus('error')
      }
    } catch (e) {
      setError(String(e))
      setStatus('error')
    }
  }, [])

  const stop = useCallback(() => {
    setStatus('finalizing')
    const ws = wsRef.current
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: 'stop' }))
    }
    // 停止采集
    nodeRef.current?.disconnect()
    streamRef.current?.getTracks().forEach((t) => t.stop())
    ctxRef.current?.close().catch(() => {})
    nodeRef.current = null
    streamRef.current = null
    ctxRef.current = null
    // ws 等 done 后由服务端关闭；本地状态切回 idle 由调用方在拿到结果后处理
    setStatus('idle')
  }, [])

  return { status, liveText, finalText, error, start, stop }
}
```

- [ ] **步骤 3：在 App 临时挂载，手动验证录音链路**

临时覆盖 `e:/voice-coding-lab/frontend/src/App.tsx`：
```tsx
import { useVoice } from './hooks/useVoice'

export default function App() {
  const v = useVoice()
  return (
    <div style={{ padding: 24, fontFamily: 'sans-serif' }}>
      <button onPointerDown={v.start} onPointerUp={v.stop}>
        按住说话（{v.status}）
      </button>
      <div>实时：{v.liveText}</div>
      <div>最终：{v.finalText}</div>
      <div style={{ color: 'red' }}>{v.error}</div>
    </div>
  )
}
```

- [ ] **步骤 4：手动验证**

启动后端：`cd backend && source .venv/Scripts/activate && uvicorn app.main:app --reload --port 8000`
另起终端启动前端：`cd frontend && npm run dev`
浏览器打开 `http://localhost:5173`：
- 允许麦克风权限。
- 按住按钮说一句话（如"你好世界"）。
- 预期："实时"区随说话滚动出字，松开后"最终"区出现完整转写。
- 若报 `audioWorklet.addModule` 失败：确认浏览器为 Chrome/Edge（AudioContext@16k 与 Worklet 需现代浏览器）。

- [ ] **步骤 5：Commit**

```bash
cd e:/voice-coding-lab
git add frontend/src/worklets/pcm-worklet.ts frontend/src/hooks/useVoice.ts frontend/src/App.tsx
git commit -m "feat(frontend): AudioWorklet 16k PCM 采集与 useVoice hook"
```

---

## 任务 10：useChat hook + 组件 + App 组装

**文件：**
- 创建：`frontend/src/hooks/useChat.ts`
- 创建：`frontend/src/components/PushToTalkButton.tsx`、`LiveTranscript.tsx`、`ConversationHistory.tsx`
- 修改：`frontend/src/App.tsx`（正式版）
- 修改：`frontend/src/main.tsx`（确认默认即可）

- [ ] **步骤 1：编写 useChat hook**

创建 `e:/voice-coding-lab/frontend/src/hooks/useChat.ts`：
```ts
import { useCallback, useRef, useState } from 'react'

export interface Message {
  role: 'user' | 'assistant'
  content: string
}

export interface UseChatResult {
  messages: Message[]
  loading: boolean
  error: string | null
  sessionId: string
  send: (text: string) => Promise<void>
}

async function playAudio(url: string) {
  if (!url) return
  const audio = new Audio(url)
  await audio.play().catch(() => {
    /* 自动播放被拦截时静默；用户后续可手动点 */
  })
}

export function useChat(): UseChatResult {
  const [messages, setMessages] = useState<Message[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // session_id 整个页面生命周期固定（一次会话）
  const sessionIdRef = useRef<string>(
    typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID()
      : `s-${Date.now()}`,
  )

  const send = useCallback(async (text: string) => {
    const t = text.trim()
    if (!t) return
    setError(null)
    setMessages((prev) => [...prev, { role: 'user', content: t }])
    setLoading(true)
    try {
      const resp = await fetch('/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sessionIdRef.current, text: t }),
      })
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}))
        throw new Error(body.error || `HTTP ${resp.status}`)
      }
      const data = await resp.json()
      setMessages((prev) => [...prev, { role: 'assistant', content: data.reply_text }])
      await playAudio(data.audio_url)
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }, [])

  return { messages, loading, error, sessionId: sessionIdRef.current, send }
}
```

- [ ] **步骤 2：编写三个组件**

创建 `e:/voice-coding-lab/frontend/src/components/PushToTalkButton.tsx`：
```tsx
interface Props {
  status: string
  loading: boolean
  onHoldStart: () => void
  onHoldEnd: () => void
}

export function PushToTalkButton({ status, loading, onHoldStart, onHoldEnd }: Props) {
  const disabled = loading || status === 'finalizing'
  return (
    <button
      onPointerDown={onHoldStart}
      onPointerUp={onHoldEnd}
      onPointerLeave={onHoldEnd}
      disabled={disabled}
      style={{
        padding: '16px 32px',
        fontSize: 18,
        borderRadius: 999,
        border: 'none',
        background: status === 'listening' ? '#e74c3c' : '#3498db',
        color: '#fff',
        cursor: disabled ? 'not-allowed' : 'pointer',
        opacity: disabled ? 0.6 : 1,
        userSelect: 'none',
      }}
    >
      {status === 'listening' ? '松开发送' : '按住说话'}
    </button>
  )
}
```

创建 `e:/voice-coding-lab/frontend/src/components/LiveTranscript.tsx`：
```tsx
interface Props {
  live: string
  final: string
}

export function LiveTranscript({ live, final }: Props) {
  return (
    <div style={{ minHeight: 48, padding: 12, background: '#f5f5f5', borderRadius: 8 }}>
      <span style={{ color: '#888' }}>{final}</span>
      <span style={{ color: '#3498db' }}>{live}</span>
      {!final && !live && <span style={{ color: '#bbb' }}>按住按钮开始说话…</span>}
    </div>
  )
}
```

创建 `e:/voice-coding-lab/frontend/src/components/ConversationHistory.tsx`：
```tsx
import type { Message } from '../hooks/useChat'

interface Props {
  messages: Message[]
}

export function ConversationHistory({ messages }: Props) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      {messages.map((m, i) => (
        <div
          key={i}
          style={{
            alignSelf: m.role === 'user' ? 'flex-end' : 'flex-start',
            background: m.role === 'user' ? '#dcf8c6' : '#eee',
            padding: '8px 12px',
            borderRadius: 12,
            maxWidth: '80%',
          }}
        >
          {m.content}
        </div>
      ))}
    </div>
  )
}
```

- [ ] **步骤 3：组装正式 App**

覆盖 `e:/voice-coding-lab/frontend/src/App.tsx`：
```tsx
import { useEffect, useState } from 'react'
import { useVoice } from './hooks/useVoice'
import { useChat } from './hooks/useChat'
import { PushToTalkButton } from './components/PushToTalkButton'
import { LiveTranscript } from './components/LiveTranscript'
import { ConversationHistory } from './components/ConversationHistory'

export default function App() {
  const voice = useVoice()
  const chat = useChat()
  const [pendingText, setPendingText] = useState('')

  // 松开后若拿到最终文本，发起一轮对话
  useEffect(() => {
    if (voice.status === 'idle' && pendingText) {
      const text = pendingText
      setPendingText('')
      void chat.send(text)
    }
  }, [voice.status, pendingText, chat])

  const handleHoldEnd = () => {
    voice.stop()
    // 最终文本可能稍后才到（服务端发 final 后我们置 idle）；用定时器兜底读取
    setTimeout(() => {
      setPendingText(voice.finalText)
    }, 0)
  }

  return (
    <div style={{ maxWidth: 720, margin: '0 auto', padding: 24, fontFamily: 'sans-serif' }}>
      <h2>实时语音对话助手</h2>
      <ConversationHistory messages={chat.messages} />
      <div style={{ marginTop: 16 }}>
        <LiveTranscript live={voice.liveText} final={voice.finalText} />
      </div>
      <div style={{ marginTop: 16, display: 'flex', gap: 12, alignItems: 'center' }}>
        <PushToTalkButton
          status={voice.status}
          loading={chat.loading}
          onHoldStart={voice.start}
          onHoldEnd={handleHoldEnd}
        />
        {chat.loading && <span>思考中…</span>}
      </div>
      {(voice.error || chat.error) && (
        <div style={{ marginTop: 12, color: '#e74c3c' }}>{voice.error || chat.error}</div>
      )}
    </div>
  )
}
```

> **设计说明（避免误读）：** `handleHoldEnd` 里用 `setTimeout(...,0)` 兜底读取 `voice.finalText`，是因为 `voice.stop()` 是同步设置状态、而服务端的 `final` 事件可能在此之后才到达。`useEffect` 监听 `pendingText` 变化触发 `chat.send`。若发现松开后偶发"没发出"，可改为在 `useVoice` 的 `final` 事件里直接回调 `chat.send`（见任务 12 验证后决定是否优化）。

- [ ] **步骤 4：TypeScript 编译检查**

运行：
```bash
cd e:/voice-coding-lab/frontend
npx tsc --noEmit
```
预期：无类型错误。

- [ ] **步骤 5：Commit**

```bash
cd e:/voice-coding-lab
git add frontend/src/
git commit -m "feat(frontend): useChat hook、对话组件与 App 组装"
```

---

## 任务 11：完善 README

**文件：**
- 修改：`README.md`

- [ ] **步骤 1：补全 README**

覆盖 `e:/voice-coding-lab/README.md`：
```markdown
# 实时语音对话助手 Lab

按抢说话（push-to-talk）的中文语音助手：按住说话时流式 ASR 实时出字，松开后 Qwen 多轮生成回复，并由 qwen3-tts 合成语音播放。

## 架构
- 后端：FastAPI
  - `WS /asr/stream`：流式 ASR（dashscope paraformer-realtime-v2），边说边出字
  - `POST /chat`：LLM（Qwen，openai 兼容模式）+ TTS（qwen3-tts-instruct-flash）
- 前端：React + Vite + TypeScript，AudioWorklet 采集 16k 单声道 PCM

## 前置条件
1. Python 3.10+、Node.js 18+
2. 阿里云百炼 API Key（北京地域）
3. 现代浏览器（Chrome/Edge，需麦克风权限）

## 配置
```bash
cp backend/.env.example backend/.env
# 编辑 backend/.env，填入 DASHSCOPE_API_KEY
```

## 运行
后端：
```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate   # Windows Git Bash
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
前端（另起终端）：
```bash
cd frontend
npm install
npm run dev
```
打开 http://localhost:5173 ，按住按钮说话即可。

## 测试
```bash
cd backend
source .venv/Scripts/activate
python -m pytest -v
```

## 技术栈
Python / FastAPI / openai SDK / dashscope / React / Vite / TypeScript
```

- [ ] **步骤 2：Commit**

```bash
cd e:/voice-coding-lab
git add README.md
git commit -m "docs: 完善快速开始与运行说明"
```

---

## 任务 12：端到端验证

- [ ] **步骤 1：后端全量测试**

运行：
```bash
cd e:/voice-coding-lab/backend
source .venv/Scripts/activate
python -m pytest -v
```
预期：全部 passed（sessions 4 + llm 5 + tts 3 + asr 5 + main 6 = 23 项，实际数以测试体量为准，0 failed）。

- [ ] **步骤 2：前后端联调（真实多轮）**

后端：`uvicorn app.main:app --reload --port 8000`
前端：`npm run dev`（frontend 目录）
浏览器 http://localhost:5173 验收清单（对应规格 §9）：
1. 按住说话，"实时字幕"随说话滚动出字 ✓
2. 松开后助手用语音回复（`<audio>` 自动播放）✓
3. 紧接着再问一句依赖上文的话（如"刚才那句再用英文说一遍"），助手能理解上下文 ✓
4. 模拟失败：停掉后端后按住说话/发送，前端显示可读错误而非白屏 ✓

- [ ] **步骤 3：若松开后没自动发对话，做一次小优化**

若任务 10 步骤 3 提到的兜底时序不稳，改为：在 `useVoice` 收到 `final` 事件时直接累积，并在 App 里监听 `voice.status==='idle'` 后用最终的累计文本触发 `chat.send`。具体：把 `App.tsx` 的 `handleHoldEnd` 改为不读 finalText，而是新增一个 `onFinal` 回调注入 useVoice——若此步需要，记录改动并 Commit：
```bash
git add frontend/src/
git commit -m "fix(frontend): 稳定化松开后触发对话的时序"
```

- [ ] **步骤 4：最终 Commit（标记完成）**

```bash
cd e:/voice-coding-lab
git add -A
git commit --allow-empty -m "chore: 端到端验证通过，lab 完成"
```

---

## 备注

- **ASR 网关地址**：paraformer-realtime-v2 与 workspace maas 网关的兼容性需在任务 7 真实确认；若不通则注释 `config.py` 的 base_http_api_url（已在任务 0/7 标注）。
- **浏览器要求**：AudioContext@16k + AudioWorklet 需 Chrome/Edge/Firefox 现代版本。
- **未做（YAGNI）**：全双工可打断、流式 LLM/TTS、用户登录、数据库持久化、耗时打点等——均不在本期范围。

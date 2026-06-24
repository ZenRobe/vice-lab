# 实时语音对话助手 Lab

按抢说话（push-to-talk）的中文语音助手：按住说话时**流式 ASR 边说边出字**，松开后 Qwen 多轮生成回复，并由 qwen3-tts 合成语音播放。

## 架构

```
浏览器 (React + Vite + TS)
  │  按住按钮：AudioWorklet 采集 16kHz 单声道 PCM
  │  ↓ WebSocket /asr/stream（上行 PCM，下行实时识别文本）
Python 后端 (FastAPI)
  ├─ ASR：dashscope Recognition（paraformer-realtime-v2），流式
  ├─ LLM：Qwen（qwen-plus，openai 兼容模式），多轮
  └─ TTS：qwen3-tts-instruct-flash，非流式，返回音频 URL
  │  ↑ HTTP POST /chat（final 文本进 → reply 文本 + 音频 URL 出）
浏览器：播放音频，对话历史追加
```

- 后端：FastAPI，`POST /chat`（LLM+TTS）+ `WS /asr/stream`（流式 ASR）
- 前端：React + Vite + TypeScript，AudioWorklet 采集 16k PCM，Vite 代理转发到后端

## 前置条件

1. Python 3.10+、Node.js 18+
2. 阿里云百炼 API Key（北京地域）
3. 现代浏览器（Chrome / Edge，需麦克风权限）

## 配置

```bash
cp backend/.env.example backend/.env
# 编辑 backend/.env，填入 DASHSCOPE_API_KEY
```

## 运行

后端（终端 1）：
```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate   # Windows Git Bash（其它平台用 .venv/bin/activate）
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

前端（终端 2）：
```bash
cd frontend
npm install
npm run dev
```

打开 http://localhost:5173 ，**按住按钮说话**，松开后助手语音回复。多轮对话共享同一个 session，助手能理解上下文。

## 测试

```bash
cd backend
source .venv/Scripts/activate
python -m pytest -v
```

## 技术栈

Python / FastAPI / openai SDK / dashscope / React / Vite / TypeScript

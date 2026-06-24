# 实时语音对话助手 Lab

按抢说话的中文语音助手：流式 ASR（边说边出字）→ Qwen 多轮对话 → qwen3-tts 语音回复。

## 架构
- 后端：FastAPI，`POST /chat`（LLM+TTS）+ `WS /asr/stream`（流式 ASR）
- 前端：React + Vite，AudioWorklet 采集 16k PCM

## 快速开始
（任务 11 完善）

## 技术栈
Python / FastAPI / openai SDK / dashscope / React / Vite / TypeScript

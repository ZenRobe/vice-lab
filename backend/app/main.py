import asyncio
import json
import logging

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from . import asr, config, llm, tts  # noqa: F401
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
                if json.loads(msg["text"]).get("action") == "stop":
                    await stream.stop()
                    await drain  # 放完剩余事件（含 final/done）再退出
                    break
    except WebSocketDisconnect:
        pass
    except Exception as e:  # noqa: BLE001  规格 §6：异常下发 error 事件再关闭
        try:
            await ws.send_json({"event": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        if not drain.done():
            drain.cancel()

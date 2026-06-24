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

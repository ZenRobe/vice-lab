from pydantic import BaseModel


class ChatRequest(BaseModel):
    session_id: str
    text: str


class ChatResponse(BaseModel):
    reply_text: str
    audio_url: str

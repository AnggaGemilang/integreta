from fastapi import APIRouter

from app.core.domain.chat import ChatAskRequest, ChatAskResponse
from app.wiring import container

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/ask", response_model=ChatAskResponse)
def ask_question(body: ChatAskRequest):
    """Ask a question directly, without WhatsApp - used by the frontend and
    Postman.

    session_id is yours to choose (a simulated WhatsApp number, say); it ties
    the conversation history together exactly as sender_id does on the WhatsApp
    path. It passes through the same gate as /webhook, so if this session_id is
    new or has expired, the first response is a greeting
    (status="greeted"/"not_registered"), NOT a RAG answer to the question
    sent."""
    return container().chat.handle_incoming_message(body.session_id, body.question)

from fastapi import APIRouter, Depends

from app.adapter.rest.deps import tenant_container
from app.core.domain.chat import ChatAskRequest, ChatAskResponse
from app.wiring import Container

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/ask", response_model=ChatAskResponse)
def ask_question(body: ChatAskRequest, c: Container = Depends(tenant_container)):
    """Ask a question directly, without WhatsApp - used by the frontend and
    Postman.

    session_id is yours to choose (a simulated WhatsApp number, say); it ties
    the conversation history together exactly as sender_id does on the WhatsApp
    path. It passes through the same gate as /webhook, so if this session_id is
    new or has expired, the first response is a greeting
    (status="greeted"/"not_registered"), NOT a RAG answer to the question
    sent.

    This endpoint had no authentication at all until tenancy arrived. It needs
    some now for a reason beyond tidiness: with one tenant it was an open door
    into one corpus, but with several there is no other way for it to know
    whose corpus to search. The frontend already reaches it through a proxy
    that attaches the key server-side, so nothing visible changes."""
    return c.chat.handle_incoming_message(body.session_id, body.question)

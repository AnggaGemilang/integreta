from fastapi import APIRouter, Depends, HTTPException, Query

from app.adapter.rest.deps import tenant_container
from app.core.domain.chat import ConversationLogOut, ConversationLogPage
from app.wiring import Container

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("", response_model=ConversationLogPage)
def read_conversations(
    sender_id: str | None = None,
    limit: int = Query(default=50, le=200),
    offset: int = 0,
    c: Container = Depends(tenant_container),
):
    logs = c.conversations
    return ConversationLogPage(
        items=logs.list_conversation_logs(sender_id=sender_id, limit=limit, offset=offset),
        total=logs.count_conversation_logs(sender_id=sender_id),
        limit=limit,
        offset=offset,
    )


@router.get("/{log_id}", response_model=ConversationLogOut)
def read_conversation_detail(log_id: int, c: Container = Depends(tenant_container)):
    log = c.conversations.get_conversation_log(log_id)
    if log is None:
        raise HTTPException(status_code=404, detail="Log tidak ditemukan")
    return log

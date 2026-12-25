from fastapi import APIRouter, Depends, HTTPException, Query

from app.adapter.rest.deps import require_admin_key
from app.core.domain.chat import ConversationLogOut, ConversationLogPage
from app.wiring import container

router = APIRouter(prefix="/conversations", tags=["conversations"], dependencies=[Depends(require_admin_key)])


@router.get("", response_model=ConversationLogPage)
def read_conversations(sender_id: str | None = None, limit: int = Query(default=50, le=200), offset: int = 0):
    logs = container().conversations
    return ConversationLogPage(
        items=logs.list_conversation_logs(sender_id=sender_id, limit=limit, offset=offset),
        total=logs.count_conversation_logs(sender_id=sender_id),
        limit=limit,
        offset=offset,
    )


@router.get("/{log_id}", response_model=ConversationLogOut)
def read_conversation_detail(log_id: int):
    log = container().conversations.get_conversation_log(log_id)
    if log is None:
        raise HTTPException(status_code=404, detail="Log tidak ditemukan")
    return log

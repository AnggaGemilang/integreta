from fastapi import APIRouter, Depends

from app.adapter.rest.deps import require_admin_key
from app.core.domain.chat import SessionOut, SessionSummary
from app.wiring import container

router = APIRouter(prefix="/sessions", tags=["sessions"], dependencies=[Depends(require_admin_key)])


@router.get("", response_model=list[SessionSummary])
def read_sessions():
    """The sessions currently active. A session disappears on its own once its
    TTL runs out, so this list changes with nobody doing anything."""
    return container().sessions.list_sessions()


@router.get("/{session_id}", response_model=SessionOut)
def read_session(session_id: str):
    return container().sessions.get_session(session_id)


@router.delete("/{session_id}", status_code=204)
def reset_session(session_id: str):
    container().sessions.delete_session(session_id)

from fastapi import APIRouter, Depends

from app.adapter.rest.deps import tenant_container
from app.core.domain.chat import SessionOut, SessionSummary
from app.wiring import Container

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.get("", response_model=list[SessionSummary])
def read_sessions(c: Container = Depends(tenant_container)):
    """The sessions currently active. A session disappears on its own once its
    TTL runs out, so this list changes with nobody doing anything."""
    return c.sessions.list_sessions()


@router.get("/{session_id}", response_model=SessionOut)
def read_session(session_id: str, c: Container = Depends(tenant_container)):
    return c.sessions.get_session(session_id)


@router.delete("/{session_id}", status_code=204)
def reset_session(session_id: str, c: Container = Depends(tenant_container)):
    c.sessions.delete_session(session_id)

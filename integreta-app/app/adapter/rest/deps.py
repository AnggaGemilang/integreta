from fastapi import Header, HTTPException

from app.infra.config import get_settings


def require_admin_key(x_admin_key: str | None = Header(default=None)) -> None:
    """Shared dependency for the admin endpoints (documents, sessions, logs).

    A simple shared secret for the development stage - replace it with
    per-user auth once the frontend has a login."""
    settings = get_settings()
    if x_admin_key != settings.admin_api_key:
        raise HTTPException(status_code=401, detail="X-Admin-Key tidak valid")

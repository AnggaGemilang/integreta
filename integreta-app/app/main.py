from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapter.rest.routes import agents, broadcasts, chat, conversations, documents, health, registered_numbers, sessions, webhook
from app.infra.config import get_settings
from app.infra.logging_config import setup_logging

settings = get_settings()
setup_logging(settings.log_level)

app = FastAPI(title="Integreta Company Regulations - WhatsApp AI Assistant", version="0.1.0")

_cors_origins = [o.strip() for o in settings.cors_allow_origins.split(",") if o.strip()]
if _cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        # X-Admin-Key has to be named explicitly - custom headers are not part
        # of the CORS safe-list.
        allow_headers=["X-Admin-Key", "Content-Type"],
    )

app.include_router(health.router)
app.include_router(agents.router)
app.include_router(broadcasts.router)
app.include_router(webhook.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(sessions.router)
app.include_router(conversations.router)
app.include_router(registered_numbers.router)

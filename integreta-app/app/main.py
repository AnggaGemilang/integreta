from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapter.rest.deps import require_authenticated
from app.adapter.rest.routes import agents, broadcasts, chat, conversations, documents, health, registered_numbers, sessions, tenants, webhook
from app.infra.config import get_settings
from app.infra.logging_config import setup_logging

settings = get_settings()
setup_logging(settings.log_level)

app = FastAPI(
    title="Integreta Company Regulations - WhatsApp AI Assistant",
    version="0.1.0",
    # Tertutup secara BAWAAN. Dependency ini berlaku untuk setiap rute yang
    # terdaftar di bawah, termasuk rute yang belum ditulis - jadi endpoint baru
    # aman tanpa ada yang perlu mengingat apa pun. Yang boleh publik disebut
    # namanya di PUBLIC_PATHS/PUBLIC_PREFIXES (app/adapter/rest/deps.py), dan
    # tests/test_route_protection.py menjaga daftar itu tidak diam-diam
    # bertambah.
    #
    dependencies=[Depends(require_authenticated)],
    # KECUALI /docs, /redoc, dan /openapi.json. Rute itu didaftarkan FastAPI
    # langsung ke aplikasi, di luar rantai dependency di atas - jadi gerbangnya
    # TIDAK berlaku padanya, dan /openapi.json menjawab 200 tanpa kredensial
    # apa pun. Ketahuan oleh tests/test_route_protection.py, bukan dengan
    # membaca kode. Karena tidak bisa dijaga, ia dimatikan; menyalakannya harus
    # jadi tindakan sadar lewat API_DOCS_ENABLED.
    docs_url="/docs" if settings.api_docs_enabled else None,
    redoc_url="/redoc" if settings.api_docs_enabled else None,
    openapi_url="/openapi.json" if settings.api_docs_enabled else None,
)

_cors_origins = [o.strip() for o in settings.cors_allow_origins.split(",") if o.strip()]
if _cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        # Header non-standar harus disebut satu per satu - tidak ada yang masuk
        # CORS safe-list. Authorization pun termasuk.
        allow_headers=["Authorization", "X-Admin-Key", "X-Tenant-Slug", "Content-Type"],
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
app.include_router(tenants.router)

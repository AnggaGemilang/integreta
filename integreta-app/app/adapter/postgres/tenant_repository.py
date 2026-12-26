"""Who the tenants are, and what is configured for each of them.

This is the one repository that is NOT bound to a tenant - it is what resolves
one. So it stays a module of functions, while the six repositories that read
per-tenant data became classes carrying the tenant they belong to.

It lives in the adapter layer rather than in app/core/domain/ on purpose:
nothing under app/core/ ever handles a tenant. Use cases receive repositories
that are already bound to one, which is exactly what keeps their signatures -
and the 549 tests around them - unchanged. A tenant is a composition-root
concern, and a domain type that the domain never uses would only look like one.
"""

import hashlib
import logging
from dataclasses import dataclass, field

from app.infra.database import get_pool

logger = logging.getLogger(__name__)

_COLUMNS = [
    "id", "slug", "display_name", "company_name", "is_active", "admin_api_key_hash",
    "whatsapp_provider", "green_api_url", "green_api_id_instance", "green_api_token",
    "green_api_webhook_token", "whatsapp_phone_number_id", "whatsapp_access_token",
    "whatsapp_verify_token", "whatsapp_app_secret",
    "retrieval_top_k", "relevance_threshold", "session_ttl_seconds", "max_history_turns",
    "test_whatsapp_numbers", "response_structure_enabled", "response_wa_normalization_enabled",
    "response_closing_enabled", "response_bold_char", "response_italic_char",
    "response_max_chars", "report_timezone",
]
_SELECT = ", ".join(_COLUMNS)

#: Columns scripts and the admin API may change. slug is not among them: it is
#: in the webhook URL that has already been registered with a third party, so
#: changing it silently stops every incoming message.
UPDATABLE = (
    "display_name", "company_name", "is_active", "admin_api_key_hash",
    "whatsapp_provider", "green_api_url", "green_api_id_instance", "green_api_token",
    "green_api_webhook_token", "whatsapp_phone_number_id", "whatsapp_access_token",
    "whatsapp_verify_token", "whatsapp_app_secret",
    "retrieval_top_k", "relevance_threshold", "session_ttl_seconds", "max_history_turns",
    "test_whatsapp_numbers", "response_structure_enabled", "response_wa_normalization_enabled",
    "response_closing_enabled", "response_bold_char", "response_italic_char",
    "response_max_chars", "report_timezone",
)

#: Never log, never return over the API, never put in an error message.
_SECRET = frozenset({
    "admin_api_key_hash", "green_api_token", "whatsapp_access_token",
    "green_api_webhook_token", "whatsapp_verify_token", "whatsapp_app_secret",
})


def hash_admin_key(key: str) -> str:
    """The digest stored in tenants.admin_api_key_hash.

    The key itself is never stored. Lookup is BY this digest, so authenticating
    is a single index probe and a wrong key reveals nothing beyond "no match" -
    there is no per-tenant comparison loop to time."""
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class TenantRecord:
    """One row of `tenants`, credentials included.

    The secret fields carry repr=False so that printing or logging a record -
    which happens by accident far more often than on purpose - cannot spill an
    access token into a log file.
    """

    id: int
    slug: str
    display_name: str
    company_name: str
    is_active: bool
    admin_api_key_hash: str | None = field(repr=False, default=None)

    whatsapp_provider: str = "green_api"
    green_api_url: str = "https://api.green-api.com"
    green_api_id_instance: str | None = None
    green_api_token: str | None = field(repr=False, default=None)
    green_api_webhook_token: str | None = field(repr=False, default=None)
    whatsapp_phone_number_id: str | None = None
    whatsapp_access_token: str | None = field(repr=False, default=None)
    whatsapp_verify_token: str | None = field(repr=False, default=None)
    whatsapp_app_secret: str | None = field(repr=False, default=None)

    retrieval_top_k: int = 5
    relevance_threshold: float = 0.15
    session_ttl_seconds: int = 1800
    max_history_turns: int = 4
    test_whatsapp_numbers: str = ""

    response_structure_enabled: bool = True
    response_wa_normalization_enabled: bool = True
    response_closing_enabled: bool = True
    response_bold_char: str = "*"
    response_italic_char: str = "_"
    response_max_chars: int = 0
    report_timezone: str = "Asia/Jakarta"

    @property
    def test_numbers(self) -> frozenset[str]:
        """Numbers whose traffic is marked as test data and left out of reports."""
        return frozenset(n.strip() for n in self.test_whatsapp_numbers.split(",") if n.strip())

    def public(self) -> dict:
        """The record with every secret removed, safe to return over the API."""
        return {k: v for k, v in self.__dict__.items() if k not in _SECRET}


def _record(row) -> TenantRecord | None:
    return TenantRecord(**dict(zip(_COLUMNS, row))) if row else None


def get_by_id(tenant_id: int) -> TenantRecord | None:
    pool = get_pool()
    with pool.connection() as conn:
        return _record(
            conn.execute(f"SELECT {_SELECT} FROM tenants WHERE id = %s", (tenant_id,)).fetchone()
        )


def get_by_slug(slug: str) -> TenantRecord | None:
    pool = get_pool()
    with pool.connection() as conn:
        return _record(
            conn.execute(f"SELECT {_SELECT} FROM tenants WHERE slug = %s", (slug,)).fetchone()
        )


def get_by_admin_key(key: str) -> TenantRecord | None:
    """The tenant this admin key belongs to, or None.

    Inactive tenants do not authenticate: deactivating one has to actually shut
    the door, not merely hide it from listings."""
    if not key:
        return None
    pool = get_pool()
    with pool.connection() as conn:
        return _record(
            conn.execute(
                f"SELECT {_SELECT} FROM tenants WHERE admin_api_key_hash = %s AND is_active",
                (hash_admin_key(key),),
            ).fetchone()
        )


def list_tenants() -> list[TenantRecord]:
    pool = get_pool()
    with pool.connection() as conn:
        rows = conn.execute(f"SELECT {_SELECT} FROM tenants ORDER BY slug").fetchall()
        return [_record(row) for row in rows]


class SlugTaken(ValueError):
    """Sudah ada tenant dengan slug itu.

    Dibedakan dari kegagalan lain karena ini satu-satunya yang bisa diperbaiki
    pemanggil dengan memilih nama lain - sisanya bug."""


def create(slug: str, display_name: str, **columns) -> TenantRecord:
    """Tenant baru. Hanya ini jalan membuatnya lewat kode.

    Sebelum ini tidak ada: satu-satunya baris tenant yang pernah ada dibuat oleh
    migrasi 009, dan klien kedua berarti menulis INSERT dengan tangan.

    Kolom yang tidak disebut dibiarkan memakai DEFAULT dari skema, bukan diisi
    nilai dari sini - supaya hanya ada satu tempat yang menentukan bawaannya.
    `slug` tidak ikut UPDATABLE dan memang tidak bisa diubah setelah ini: ia ada
    di URL webhook yang sudah didaftarkan ke pihak ketiga."""
    extra = {k: v for k, v in columns.items() if k in UPDATABLE and v is not None}

    names = ["slug", "display_name", *extra]
    values = [slug, display_name, *extra.values()]
    placeholders = ", ".join(["%s"] * len(names))

    pool = get_pool()
    with pool.connection() as conn:
        # Slug diperiksa oleh UNIQUE di database, bukan dengan SELECT lebih
        # dulu. Pola "cek lalu insert" punya celah di antara keduanya, dan
        # satu-satunya yang benar-benar menjamin keunikan memang indexnya.
        try:
            row = conn.execute(
                f"INSERT INTO tenants ({', '.join(names)}) VALUES ({placeholders}) "
                f"RETURNING {_SELECT}",
                tuple(values),
            ).fetchone()
        except Exception as exc:
            if "tenants_slug_key" in str(exc) or "duplicate key" in str(exc).lower():
                raise SlugTaken(f"Tenant '{slug}' sudah ada") from exc
            raise

    logger.info(
        "Tenant dibuat | slug=%s | kolom=%s", slug, sorted(set(extra) - _SECRET)
    )
    return _record(row)


def update(tenant_id: int, changes: dict) -> TenantRecord | None:
    """Change some columns, leaving the rest alone."""
    clean = {k: v for k, v in changes.items() if k in UPDATABLE}
    if not clean:
        return get_by_id(tenant_id)

    set_clause = ", ".join(f"{k} = %s" for k in clean)
    pool = get_pool()
    with pool.connection() as conn:
        row = conn.execute(
            f"UPDATE tenants SET {set_clause}, updated_at = now() WHERE id = %s "
            f"RETURNING {_SELECT}",
            (*clean.values(), tenant_id),
        ).fetchone()
    logger.info(
        "Tenant updated | id=%s | fields=%s", tenant_id, sorted(set(clean) - _SECRET)
    )
    return _record(row)

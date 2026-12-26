"""Mengelola tenant. Khusus superuser.

Bedanya dengan seluruh route lain di folder ini: yang lain bekerja DI DALAM
satu tenant dan memakai tenant_container, sedangkan yang ini bekerja DI ATAS
tenant dan memakai tenant_repository langsung. Karena itu tidak ada Container
di mana pun di berkas ini - meminta satu akan berarti "tenant mana", dan
pertanyaan itu tidak punya arti di sini.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException

from app.adapter.postgres import tenant_repository
from app.adapter.rest.deps import AuthContext, require_superuser
from app.adapter.rest.dto_tenant import TenantIn, TenantOut, TenantUpdate
from app.wiring import reset_containers

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/tenants",
    tags=["tenants"],
    # Dipasang di router, bukan diulang di tiap handler: satu endpoint baru di
    # berkas ini tidak bisa lupa menjaganya.
    dependencies=[Depends(require_superuser)],
)


def _atau_404(slug: str):
    tenant = tenant_repository.get_by_slug(slug)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant tidak ditemukan")
    return tenant


@router.get("", response_model=list[TenantOut])
def list_tenants():
    """Semua tenant, termasuk yang nonaktif.

    Yang nonaktif ikut DENGAN SENGAJA: menyembunyikannya akan membuat satu-
    satunya cara menghidupkan kembali adalah lewat database."""
    return [TenantOut.dari(t) for t in tenant_repository.list_tenants()]


@router.post("", response_model=TenantOut, status_code=201)
def create_tenant(payload: TenantIn, ctx: AuthContext = Depends(require_superuser)):
    body = payload.to_columns()
    slug = body.pop("slug")
    display_name = body.pop("display_name")
    try:
        tenant = tenant_repository.create(slug, display_name, **body)
    except tenant_repository.SlugTaken as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    logger.info("Tenant dibuat | slug=%s | oleh=%s", tenant.slug, ctx.actor)
    return TenantOut.dari(tenant)


@router.get("/{slug}", response_model=TenantOut)
def read_tenant(slug: str):
    return TenantOut.dari(_atau_404(slug))


@router.patch("/{slug}", response_model=TenantOut)
def update_tenant(
    slug: str, payload: TenantUpdate, ctx: AuthContext = Depends(require_superuser)
):
    """Ubah sebagian kolom. Yang tidak disebut dibiarkan apa adanya.

    Lihat dto_tenant.py untuk kenapa itu bukan sekadar kenyamanan."""
    tenant = _atau_404(slug)
    changes = payload.to_columns()
    if not changes:
        return TenantOut.dari(tenant)

    diubah = tenant_repository.update(tenant.id, changes)

    # WAJIB. Container menyimpan kredensial gerbang WhatsApp yang sudah dirakit,
    # jadi tanpa baris ini urutan yang persis akan terjadi adalah: ganti token,
    # dapat 200, lalu pesan berikutnya tetap dikirim pakai token lama - tanpa
    # error di mana pun. Ini hanya membersihkan PROSES INI; worker punya
    # cachenya sendiri dan ikut segar lewat CONTAINER_TTL_SECONDS.
    reset_containers()

    logger.info(
        "Tenant diubah | slug=%s | kolom=%s | oleh=%s",
        slug, sorted(changes), ctx.actor,
    )
    return TenantOut.dari(diubah)

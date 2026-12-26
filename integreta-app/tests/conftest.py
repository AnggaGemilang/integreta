"""Perkakas bersama untuk tes.

Sejak gerbang autentikasi dipasang di tingkat aplikasi (FastAPI(dependencies=
[...]) di app/main.py), ia berjalan SEBELUM dependency milik rute - termasuk
sebelum tenant_container yang biasa dipalsukan tes API. Jadi tes yang hanya
mengganti tenant_container akan berhenti di 401 dan tidak pernah sampai ke
handler yang sedang diuji.

lewati_gerbang() di bawah ini melewati gerbang itu untuk tes yang memang
sedang menguji hal lain. Yang menguji gerbangnya sendiri ada di
tests/test_route_protection.py, dan file itu TIDAK memakai helper ini.
"""

from app.adapter.rest.deps import AuthContext, require_authenticated
from app.main import app


def lewati_gerbang(slug: str = "default", tenant_id: int = 1) -> None:
    """Anggap permintaan sudah terautentikasi sebagai tenant ini.

    Dipasang bersama override tenant_container, dan ikut terhapus oleh
    app.dependency_overrides.clear() yang sudah ada di tiap fixture."""
    from types import SimpleNamespace

    tenant = SimpleNamespace(id=tenant_id, slug=slug, is_active=True)
    app.dependency_overrides[require_authenticated] = lambda: None
    # Sebagian rute membaca ctx lewat auth_context; isi juga supaya tidak ada
    # yang bergantung pada request.state yang tidak pernah diisi.
    from app.adapter.rest.deps import auth_context, current_tenant

    app.dependency_overrides[auth_context] = lambda: AuthContext(admin_tenant=tenant)
    app.dependency_overrides[current_tenant] = lambda: tenant

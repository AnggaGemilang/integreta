"""Siapa yang boleh masuk, dan data tenant mana yang dilihatnya.

Dulu berkas ini opt-in: setiap endpoint menjaga dirinya sendiri dengan menulis
`Depends(tenant_container)` di tanda tangannya, 35 kali di 9 berkas. Endpoint
baru yang lupa menulisnya terbuka tanpa error, tanpa tes merah, tanpa apa pun
yang kelihatan - kamu baru tahu kalau ada yang memberitahu.

Sekarang terbalik: `require_authenticated` dipasang di tingkat aplikasi
(app/main.py), jadi berlaku untuk SEMUA rute termasuk yang belum ditulis, dan
yang publik harus disebut namanya di PUBLIC_PATHS/PUBLIC_PREFIXES di bawah.
tests/test_route_protection.py memastikan daftar itu tidak diam-diam bertambah.

Dua jalur masuk diterima selama masa peralihan:

  Bearer <jwt>    token Keycloak, diverifikasi tanda tangannya (app/infra/
                  jwt_verifier.py). Ini yang akan tersisa.
  X-Admin-Key     satu kunci bersama per tenant. Dipensiunkan di Fase 5,
                  setelah jalur Bearer terbukti jalan - bukan sebelumnya, biar
                  tidak ada hari-H.
"""

import logging
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, Request

from app.adapter.postgres import tenant_repository
from app.adapter.postgres.tenant_repository import TenantRecord
from app.infra.jwt_verifier import InvalidToken, Principal, get_verifier
from app.wiring import Container, container

logger = logging.getLogger(__name__)

#: Rute yang boleh dibuka tanpa kredensial. Daftar ini pendek dengan sengaja -
#: tiap tambahan adalah lubang yang dibuat sadar-sadar, jadi harus ada
#: alasannya tertulis.
PUBLIC_PATHS = frozenset({
    # Dipanggil indikator status tiap 15 detik dari browser, yang tidak punya
    # tempat menyimpan token. Jawabannya tidak memuat data siapa pun.
    "/health",
})

#: Rute publik yang path-nya mengandung parameter.
PUBLIC_PREFIXES = (
    # Yang memanggil ini WhatsApp, bukan orang - tidak ada sesi, tidak ada
    # token. Keasliannya dijaga mekanisme lain: tanda tangan HMAC dari gerbang
    # (POST) dan verify_token milik tenant (GET). Lihat routes/webhook.py.
    "/webhook/",
)

#: Dikirim Next untuk memberi tahu tenant mana yang sedang dibuka superuser.
#: Next mengisinya dari sesi terenkripsi di sisi server, BUKAN dari header yang
#: dikirim browser - lihat catatan di bawah require_tenant().
TENANT_HEADER = "X-Tenant-Slug"


@dataclass(frozen=True)
class AuthContext:
    """Hasil satu kali kerja autentikasi, dipakai ulang sepanjang permintaan."""

    tenant: TenantRecord
    #: None berarti permintaan ini masuk lewat X-Admin-Key, bukan lewat token.
    #: Hilang dengan sendirinya di Fase 5.
    principal: Principal | None = None

    @property
    def actor(self) -> str:
        """Siapa yang bertindak, untuk log. Bukan untuk keputusan apa pun."""
        if self.principal is None:
            return "admin-key"
        return self.principal.username or self.principal.subject


def is_public(path: str) -> bool:
    return path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES)


def _unauthorised() -> HTTPException:
    """Satu kalimat untuk semua kegagalan autentikasi.

    Alasan sebenarnya (kedaluwarsa? audience salah? kunci tidak dikenal?) hanya
    masuk log. Membedakannya di jawaban berarti memberi tahu penyerang bagian
    mana yang sudah benar."""
    return HTTPException(
        status_code=401,
        detail="Kredensial tidak sah",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _from_bearer(token: str) -> Principal:
    verifier = get_verifier()
    if verifier is None:
        # KEYCLOAK_ISSUER belum disetel. Token tidak bisa diperiksa, jadi tidak
        # bisa dipercaya - bukan "ya sudah, anggap benar".
        logger.warning("Bearer dikirim tapi Keycloak belum disetel")
        raise _unauthorised()
    try:
        return verifier.verify(token)
    except InvalidToken as exc:
        logger.warning("Token ditolak | alasan=%s", exc)
        raise _unauthorised() from exc


def _tenant_for(principal: Principal, header_slug: str | None) -> TenantRecord:
    """Tenant mana yang boleh dilihat principal ini.

    Dua aturan di sini yang kalau salah berarti satu klien bisa membaca data
    klien lain, jadi keduanya punya tes sendiri di tests/test_tenant_access.py.
    """
    if principal.is_superuser:
        # Superuser memilih tenant lewat header. Header itu diisi Next dari
        # sesi terenkripsi di sisi server - browser tidak bisa mengarangnya,
        # karena proxy Next menyusun headernya dari nol (new Headers()) dan
        # tidak pernah meneruskan apa yang datang dari luar.
        slug = (header_slug or "").strip()
        if not slug:
            raise HTTPException(
                status_code=400,
                detail=f"Superuser harus menyebut tenant lewat {TENANT_HEADER}",
            )
    else:
        slug = principal.tenant or ""
        if not slug:
            # TIDAK jatuh ke header, dan TIDAK jatuh ke tenant 'default'.
            # Pengguna yang dibuat lewat konsol Keycloak tanpa atribut 'tenant'
            # adalah cara paling wajar keadaan ini terjadi, dan baris longgar
            # yang biasa ditulis di sini - `slug = klaim or header` - adalah
            # pengambilalihan tenant utuh. Migrasi 009 masih menyisakan tenant
            # bernama 'default', jadi fallback apa pun mendarat tepat di data
            # klien yang hidup.
            logger.warning(
                "Pengguna tanpa atribut tenant | sub=%s | user=%s",
                principal.subject, principal.username,
            )
            raise HTTPException(
                status_code=403,
                detail="Akun ini belum ditautkan ke tenant mana pun",
            )
        if header_slug and header_slug.strip() != slug:
            # Bukan sekadar diabaikan: kalau header menyebut tenant lain, ada
            # yang salah - entah bug di dashboard atau percobaan sungguhan -
            # dan keduanya layak terlihat.
            logger.warning(
                "Header tenant tidak cocok dengan klaim | sub=%s | klaim=%s | header=%s",
                principal.subject, slug, header_slug,
            )
            raise HTTPException(status_code=403, detail="Tenant tidak sesuai")

    tenant = tenant_repository.get_by_slug(slug)
    if tenant is None or not tenant.is_active:
        # Jawaban yang sama untuk "tidak ada" dan "dinonaktifkan": selisihnya
        # bukan urusan pemanggil. Pemeriksaan is_active HARUS di sini - sampai
        # sekarang satu-satunya yang menegakkannya adalah get_by_admin_key,
        # fungsi yang justru sedang dipensiunkan.
        logger.warning(
            "Tenant ditolak | slug=%s | ada=%s | sub=%s",
            slug, tenant is not None, principal.subject,
        )
        raise HTTPException(status_code=403, detail="Tenant tidak tersedia")
    return tenant


def require_authenticated(
    request: Request,
    authorization: str | None = Header(default=None),
    x_admin_key: str | None = Header(default=None),
    x_tenant_slug: str | None = Header(default=None),
) -> None:
    """Gerbang untuk SETIAP rute. Dipasang di app/main.py, bukan per endpoint.

    Hasilnya disimpan di request.state supaya tenant_container() tidak perlu
    mengerjakan ulang - satu permintaan, satu kali pencarian tenant."""
    if is_public(request.url.path):
        return

    if authorization and authorization.lower().startswith("bearer "):
        principal = _from_bearer(authorization[7:].strip())
        tenant = _tenant_for(principal, x_tenant_slug)
        ctx = AuthContext(tenant=tenant, principal=principal)
    elif x_admin_key:
        # Jalur lama. get_by_admin_key sudah menyaring is_active sendiri.
        tenant = tenant_repository.get_by_admin_key(x_admin_key)
        if tenant is None:
            logger.warning("X-Admin-Key tidak dikenal | path=%s", request.url.path)
            raise _unauthorised()
        ctx = AuthContext(tenant=tenant, principal=None)
    else:
        raise _unauthorised()

    request.state.auth = ctx
    # Satu baris per permintaan. Sebelum ini, satu-satunya jejak tenant adalah
    # log saat cache container meleset - jadi setelah permintaan pertama tidak
    # ada catatan sama sekali tentang siapa menyentuh apa.
    logger.info(
        "%s %s | aktor=%s | tenant=%s | superuser=%s",
        request.method, request.url.path, ctx.actor, tenant.slug,
        ctx.principal.is_superuser if ctx.principal else False,
    )


def auth_context(request: Request) -> AuthContext:
    ctx = getattr(request.state, "auth", None)
    if ctx is None:
        # Hanya bisa terjadi kalau require_authenticated dilepas dari
        # app/main.py tapi rutenya masih meminta tenant. Lebih baik 500 yang
        # berisik daripada diam-diam melayani tanpa tenant.
        logger.error("auth_context dipanggil tanpa require_authenticated")
        raise HTTPException(status_code=500, detail="Konfigurasi autentikasi salah")
    return ctx


def tenant_container(ctx: AuthContext = Depends(auth_context)) -> Container:
    """Dunia yang sudah dirakit untuk tenant pada permintaan ini.

    Rute memakai ini, bukan memanggil container() sendiri, supaya "tenant mana"
    diputuskan satu kali di sini - bukan diulang, dan diulang dengan benar, di
    setiap handler."""
    return container(ctx.tenant.id)


def require_superuser(ctx: AuthContext = Depends(auth_context)) -> AuthContext:
    """Untuk endpoint yang mengelola tenant lain, bukan isi satu tenant.

    Jalur X-Admin-Key TIDAK pernah lolos di sini: kunci itu milik satu tenant
    dan tidak membawa peran apa pun, jadi memperlakukannya sebagai superuser
    akan menjadikan setiap klien administrator seluruh sistem."""
    if ctx.principal is None or not ctx.principal.is_superuser:
        logger.warning("Akses superuser ditolak | aktor=%s", ctx.actor)
        raise HTTPException(status_code=403, detail="Khusus superuser")
    return ctx

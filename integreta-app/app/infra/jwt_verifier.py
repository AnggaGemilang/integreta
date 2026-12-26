"""Memverifikasi access token Keycloak, dan tidak lebih dari itu.

Letaknya di app/infra/ karena di sinilah hal-hal yang membaca konfigurasi
deployment tinggal - tests/test_architecture.py melarang app/adapter/ membaca
Settings kecuali dari berkas yang sudah terdaftar, dan aturan itu memang benar:
adapter seharusnya menerima apa yang dibutuhkannya lewat constructor.

Yang dihasilkan modul ini satu benda kecil, Principal: siapa pengirimnya, apa
perannya, tenant apa yang ditulis di tokennya. Keputusan "boleh atau tidak"
BUKAN urusannya - itu ada di app/adapter/rest/deps.py. Pemisahan ini disengaja
supaya aturan otorisasi bisa dibaca di satu tempat, tanpa harus ikut membaca
urusan kriptografi.

Tiga pemeriksaan di bawah ini tidak boleh dilonggarkan. Tanpa salah satunya,
berkas ini berhenti jadi autentikasi dan berubah jadi dekoder yang mahal.
"""

import logging
from dataclasses import dataclass, field
from functools import lru_cache

import jwt
from jwt import PyJWKClient

logger = logging.getLogger(__name__)


class InvalidToken(Exception):
    """Token tidak bisa dipercaya. Pesannya untuk log, bukan untuk pengguna.

    Pemanggil menerjemahkannya jadi 401 dengan kalimat yang seragam - alasan
    spesifiknya (kedaluwarsa? audience salah? tanda tangan tidak cocok?) tidak
    pernah dikirim ke luar, karena itu memberi tahu penyerang persis bagian
    mana yang perlu diperbaiki."""


@dataclass(frozen=True)
class Principal:
    """Siapa yang mengirim permintaan ini, menurut tokennya.

    `tenant` adalah apa yang TERTULIS di token, bukan tenant yang akhirnya
    dipakai. Memilih tenant adalah keputusan otorisasi dan tempatnya di deps.py;
    membaca klaim adalah keputusan parsing dan tempatnya di sini."""

    subject: str
    roles: frozenset[str] = field(default_factory=frozenset)
    tenant: str | None = None
    username: str | None = None

    @property
    def is_superuser(self) -> bool:
        return "superuser" in self.roles


@lru_cache(maxsize=4)
def _jwk_client(jwks_url: str) -> PyJWKClient:
    """Satu klien JWKS per URL, dipakai bersama seluruh proses.

    PyJWKClient menyimpan kunci di cache dan mengambil ulang hanya kalau token
    menyebut `kid` yang belum dikenalnya - jadi rotasi kunci di Keycloak terurus
    sendiri, tanpa restart, dan permintaan normal tidak menyentuh jaringan sama
    sekali.

    Tanpa cache ini setiap permintaan akan memanggil Keycloak lebih dulu, yang
    mengubah Keycloak dari penerbit token jadi titik tunggal kegagalan untuk
    setiap klik di dashboard."""
    return PyJWKClient(jwks_url, cache_keys=True, max_cached_keys=8)


class JwtVerifier:
    def __init__(
        self,
        issuer: str,
        audience: str,
        jwks_url: str,
        leeway_seconds: int = 30,
    ) -> None:
        if not issuer:
            raise ValueError("issuer wajib diisi")
        if not audience:
            # Bukan kecerewetan. Keycloak menyertakan "account" di aud setiap
            # token yang diterbitkannya, jadi audience kosong (atau
            # verify_aud=False) berarti token milik client MANA PUN di realm
            # yang sama diterima di sini.
            raise ValueError("audience wajib diisi - lihat catatan di config.py")
        if not jwks_url:
            raise ValueError("jwks_url wajib diisi")

        self._issuer = issuer
        self._audience = audience
        self._jwks_url = jwks_url
        self._leeway = leeway_seconds

    def verify(self, token: str) -> Principal:
        """Kembalikan Principal kalau token sah; lempar InvalidToken kalau tidak."""
        try:
            signing_key = _jwk_client(self._jwks_url).get_signing_key_from_jwt(token)
        except Exception as exc:
            # Termasuk kasus Keycloak tidak bisa dihubungi. Sengaja TIDAK jatuh
            # ke "ya sudah, terima saja": gagal mengambil kunci berarti kita
            # tidak tahu token ini sah atau tidak, dan jawaban yang benar untuk
            # "tidak tahu" adalah menolak.
            raise InvalidToken(f"tidak bisa mendapatkan kunci penanda tangan: {exc}") from exc

        try:
            claims = jwt.decode(
                token,
                signing_key.key,
                # Dipatok, bukan dibaca dari header token. Membiarkan token
                # memilih algoritmanya sendiri adalah lubang klasik: "alg":
                # "none" meloloskan token tanpa tanda tangan, dan "HS256"
                # mengubah kunci PUBLIK yang kita sebar jadi kunci simetris
                # yang bisa dipakai siapa saja untuk menandatangani.
                algorithms=["RS256"],
                audience=self._audience,
                issuer=self._issuer,
                leeway=self._leeway,
                options={
                    "require": ["exp", "iat", "iss", "aud", "sub"],
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_iss": True,
                    "verify_aud": True,
                },
            )
        except jwt.PyJWTError as exc:
            raise InvalidToken(str(exc)) from exc

        return _to_principal(claims)


def _to_principal(claims: dict) -> Principal:
    realm_roles = claims.get("realm_access", {}).get("roles", [])
    if not isinstance(realm_roles, list):
        realm_roles = []

    tenant = claims.get("tenant")
    # Keycloak mengirim atribut multivalued sebagai list. Atribut 'tenant'
    # dideklarasikan single-valued di realm, tapi itu bisa diubah lewat konsol
    # admin tanpa ada yang menyadarinya - dan bentuk ['a','b'] yang masuk apa
    # adanya akan jadi slug yang tidak pernah cocok dengan tenant mana pun.
    # Lebih baik ditolak di sini daripada jadi 403 yang membingungkan nanti.
    if isinstance(tenant, list):
        tenant = tenant[0] if len(tenant) == 1 else None
    if tenant is not None and not isinstance(tenant, str):
        tenant = None
    if isinstance(tenant, str):
        tenant = tenant.strip() or None

    return Principal(
        subject=claims["sub"],
        roles=frozenset(r for r in realm_roles if isinstance(r, str)),
        tenant=tenant,
        username=claims.get("preferred_username"),
    )


@lru_cache(maxsize=1)
def get_verifier() -> JwtVerifier | None:
    """Verifier yang dirakit dari Settings, atau None kalau Keycloak belum disetel.

    None BUKAN "silakan masuk" - sejak X-Admin-Key dicabut, tidak ada jalur
    cadangan sama sekali, jadi None berarti SETIAP permintaan dijawab 401.
    Itu memang yang benar: API yang tidak bisa memverifikasi siapa pun tidak
    punya dasar untuk melayani siapa pun. Yang perlu dipastikan hanya satu -
    sebabnya kelihatan di log, bukan ditebak dari gejala."""
    from app.infra.config import get_settings

    settings = get_settings()
    if not settings.keycloak_issuer:
        logger.error(
            "KEYCLOAK_ISSUER kosong - TIDAK ADA permintaan yang bisa diautentikasi, "
            "seluruh API akan menjawab 401. Isi KEYCLOAK_ISSUER di .env."
        )
        return None

    jwks_url = settings.keycloak_jwks_url or (
        f"{settings.keycloak_issuer.rstrip('/')}/protocol/openid-connect/certs"
    )
    logger.info(
        "Verifikasi token aktif | issuer=%s | audience=%s | jwks=%s",
        settings.keycloak_issuer, settings.keycloak_audience, jwks_url,
    )
    return JwtVerifier(
        issuer=settings.keycloak_issuer,
        audience=settings.keycloak_audience,
        jwks_url=jwks_url,
        leeway_seconds=settings.keycloak_leeway_seconds,
    )

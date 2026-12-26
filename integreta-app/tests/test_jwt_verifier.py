"""Tes verifier token.

Yang diuji di sini bukan "token yang benar diterima" - itu bagian yang mudah
dan yang pasti dicoba orang secara manual. Yang diuji adalah token yang SALAH
ditolak, satu jenis kesalahan per tes, karena setiap satu yang lolos membuat
seluruh berkasnya tidak ada gunanya.

Kuncinya dibuat di sini dan JWKS-nya dipalsukan: yang sedang diuji adalah
aturan verifikasi, bukan kemampuan menghubungi Keycloak.
"""

import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.infra.jwt_verifier import InvalidToken, JwtVerifier, Principal

ISSUER = "http://keycloak.uji/realms/integreta"
AUDIENCE = "integreta-api"
JWKS = "http://keycloak.uji/certs"


def _keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key, key.public_key()


@pytest.fixture(scope="module")
def keys():
    return _keypair()


@pytest.fixture
def verifier(keys, monkeypatch):
    _, public_key = keys
    monkeypatch.setattr(
        "app.infra.jwt_verifier._jwk_client",
        lambda url: SimpleNamespace(
            get_signing_key_from_jwt=lambda token: SimpleNamespace(key=public_key)
        ),
    )
    return JwtVerifier(issuer=ISSUER, audience=AUDIENCE, jwks_url=JWKS)


def make_token(keys, *, alg="RS256", key=None, **overrides) -> str:
    private_key, _ = keys
    now = int(time.time())
    claims = {
        "sub": "user-123",
        "iss": ISSUER,
        "aud": [AUDIENCE, "account"],
        "iat": now,
        "exp": now + 900,
        "preferred_username": "demo",
        "realm_access": {"roles": ["company", "offline_access"]},
        "tenant": "klien-a",
    }
    claims.update(overrides)
    for k in [k for k, v in overrides.items() if v is None]:
        claims.pop(k, None)
    return jwt.encode(claims, key or private_key, algorithm=alg)


class TestTokenSah:
    def test_diterima_dan_klaimnya_terbaca(self, verifier, keys):
        p = verifier.verify(make_token(keys))
        assert p == Principal(
            subject="user-123",
            roles=frozenset({"company", "offline_access"}),
            tenant="klien-a",
            username="demo",
        )
        assert not p.is_superuser

    def test_superuser_dikenali(self, verifier, keys):
        p = verifier.verify(make_token(keys, realm_access={"roles": ["superuser"]}))
        assert p.is_superuser

    def test_token_tanpa_klaim_tenant_menghasilkan_none(self, verifier, keys):
        """Superuser normalnya tidak punya atribut tenant. Yang dilarang adalah
        menebak penggantinya di sini - deps.py yang memutuskan artinya."""
        assert verifier.verify(make_token(keys, tenant=None)).tenant is None

    def test_exp_lewat_sedikit_masih_lolos_karena_leeway(self, verifier, keys):
        now = int(time.time())
        p = verifier.verify(make_token(keys, iat=now - 60, exp=now - 5))
        assert p.subject == "user-123"


class TestTokenDitolak:
    """Satu jenis kesalahan per tes. Kalau salah satu dari ini berubah jadi
    hijau tanpa disengaja, verifier berhenti memverifikasi apa pun."""

    def test_issuer_lain(self, verifier, keys):
        with pytest.raises(InvalidToken):
            verifier.verify(make_token(keys, iss="http://keycloak.palsu/realms/integreta"))

    def test_audience_lain(self, verifier, keys):
        with pytest.raises(InvalidToken):
            verifier.verify(make_token(keys, aud=["layanan-lain"]))

    def test_hanya_audience_account(self, verifier, keys):
        """Inilah kenapa audience TIDAK boleh dikosongkan. Keycloak memberi
        'account' pada setiap token yang diterbitkannya, termasuk token milik
        client lain di realm yang sama. Tanpa pemeriksaan audience spesifik,
        token ini akan lolos."""
        with pytest.raises(InvalidToken):
            verifier.verify(make_token(keys, aud=["account"]))

    def test_sudah_kedaluwarsa(self, verifier, keys):
        now = int(time.time())
        with pytest.raises(InvalidToken):
            verifier.verify(make_token(keys, iat=now - 7200, exp=now - 3600))

    def test_tanda_tangan_dari_kunci_asing(self, verifier, keys):
        asing, _ = _keypair()
        with pytest.raises(InvalidToken):
            verifier.verify(make_token(keys, key=asing))

    def test_alg_none(self, verifier, keys):
        """Token tanpa tanda tangan sama sekali. Ditolak karena algoritmanya
        dipatok di sisi kita, bukan dibaca dari header token."""
        now = int(time.time())
        telanjang = jwt.encode(
            {
                "sub": "penyusup", "iss": ISSUER, "aud": [AUDIENCE],
                "iat": now, "exp": now + 900,
                "realm_access": {"roles": ["superuser"]},
            },
            key="", algorithm="none",
        )
        with pytest.raises(InvalidToken):
            verifier.verify(telanjang)

    def test_bukan_token_sama_sekali(self, verifier):
        with pytest.raises(InvalidToken):
            verifier.verify("ini-jelas-bukan-jwt")

    @pytest.mark.parametrize("hilang", ["exp", "iat", "iss", "aud", "sub"])
    def test_klaim_wajib_hilang(self, verifier, keys, hilang):
        with pytest.raises(InvalidToken):
            verifier.verify(make_token(keys, **{hilang: None}))

    def test_jwks_tidak_bisa_dihubungi_berarti_ditolak(self, keys, monkeypatch):
        """Gagal mengambil kunci berarti kita TIDAK TAHU token ini sah atau
        tidak. Jawaban yang benar untuk tidak tahu adalah menolak - bukan
        melewatkan permintaan supaya dashboard tetap terlihat hidup."""
        def meledak(url):
            raise ConnectionError("Keycloak tidak bisa dihubungi")

        monkeypatch.setattr("app.infra.jwt_verifier._jwk_client", meledak)
        v = JwtVerifier(issuer=ISSUER, audience=AUDIENCE, jwks_url=JWKS)
        with pytest.raises(InvalidToken):
            v.verify(make_token(keys))


class TestKlaimTenantBentukAneh:
    """Atribut Keycloak bisa berubah jadi multivalued lewat konsol admin tanpa
    ada yang menyadarinya. Bentuk list yang masuk apa adanya akan jadi slug yang
    tidak pernah cocok, dan gejalanya 403 yang membingungkan."""

    def test_list_satu_isi_diratakan(self, verifier, keys):
        assert verifier.verify(make_token(keys, tenant=["klien-a"])).tenant == "klien-a"

    def test_list_banyak_isi_dianggap_tidak_ada(self, verifier, keys):
        assert verifier.verify(make_token(keys, tenant=["a", "b"])).tenant is None

    def test_string_kosong_dianggap_tidak_ada(self, verifier, keys):
        assert verifier.verify(make_token(keys, tenant="   ")).tenant is None

    def test_bukan_string_dianggap_tidak_ada(self, verifier, keys):
        assert verifier.verify(make_token(keys, tenant=42)).tenant is None

    def test_role_bukan_list_tidak_meledak(self, verifier, keys):
        assert verifier.verify(make_token(keys, realm_access={"roles": "company"})).roles == frozenset()


class TestPenyetelan:
    """Verifier yang disetel setengah-setengah harus gagal saat dirakit, bukan
    diam-diam menerima semuanya saat permintaan pertama masuk."""

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"issuer": "", "audience": AUDIENCE, "jwks_url": JWKS},
            {"issuer": ISSUER, "audience": "", "jwks_url": JWKS},
            {"issuer": ISSUER, "audience": AUDIENCE, "jwks_url": ""},
        ],
    )
    def test_setelan_kosong_ditolak(self, kwargs):
        with pytest.raises(ValueError):
            JwtVerifier(**kwargs)

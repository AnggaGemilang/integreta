"""Tenant mana yang dilihat siapa.

Ini berkas tes terpenting di repo ini. Setiap baris di sini mewakili satu cara
seorang klien bisa membaca data klien lain, dan satu-satunya yang berdiri di
antaranya adalah _tenant_for() di app/adapter/rest/deps.py.

Permintaannya dikirim lewat HTTP sungguhan ke endpoint sungguhan, bukan dengan
memanggil _tenant_for() langsung: yang perlu dibuktikan adalah perilaku yang
dialami pemanggil, bukan perilaku satu fungsi yang mungkin saja tidak terpasang
di jalurnya.
"""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.adapter.rest import deps
from app.infra.jwt_verifier import InvalidToken, Principal
from app.main import app

URL = "/conversations"

#: Tenant yang ada di "database". 'default' sengaja ikut: migrasi 009
#: menyisakannya di instalasi sungguhan, jadi setiap bug berbentuk fallback
#: akan mendarat di sana - tepat di data klien yang hidup.
TENANTS = {
    "default": SimpleNamespace(id=1, slug="default", is_active=True),
    "klien-a": SimpleNamespace(id=2, slug="klien-a", is_active=True),
    "klien-b": SimpleNamespace(id=3, slug="klien-b", is_active=True),
    "mantan": SimpleNamespace(id=4, slug="mantan", is_active=False),
}

SUPERUSER = Principal(subject="s-1", roles=frozenset({"superuser"}), username="super")
KLIEN_A = Principal(subject="c-1", roles=frozenset({"company"}), tenant="klien-a", username="a")
TANPA_TENANT = Principal(subject="c-2", roles=frozenset({"company"}), username="lupa-diisi")
TANPA_PERAN = Principal(subject="c-3", roles=frozenset(), tenant="klien-a", username="hampa")


@pytest.fixture
def dunia(monkeypatch):
    """Token dipalsukan, pencarian tenant dipalsukan, container dipalsukan.

    Yang TIDAK dipalsukan adalah deps.py itu sendiri - itulah yang diuji."""
    state = {"principal": KLIEN_A, "dipakai": None}

    monkeypatch.setattr(
        deps, "get_verifier",
        lambda: SimpleNamespace(verify=lambda token: state["principal"]),
    )
    monkeypatch.setattr(
        deps.tenant_repository, "get_by_slug", lambda slug: TENANTS.get(slug)
    )

    def catat(tenant_id):
        state["dipakai"] = tenant_id
        return SimpleNamespace(
            conversations=SimpleNamespace(
                list_conversation_logs=lambda **kw: [],
                count_conversation_logs=lambda **kw: 0,
            ),
        )

    monkeypatch.setattr(deps, "container", catat)
    return state


@pytest.fixture
def client():
    return TestClient(app)


def panggil(client, headers=None, token="token-palsu"):
    h = {"Authorization": f"Bearer {token}"}
    h.update(headers or {})
    return client.get(URL, headers=h)


class TestPenggunaPerusahaan:
    def test_mendapat_tenant_dari_klaim_tokennya(self, client, dunia):
        assert panggil(client).status_code == 200
        assert dunia["dipakai"] == TENANTS["klien-a"].id

    def test_header_tenant_lain_ditolak_bukan_diabaikan(self, client, dunia):
        """Kalau header menyebut tenant lain, ada yang salah - entah bug di
        dashboard atau percobaan sungguhan. Mengabaikannya diam-diam membuat
        keduanya tidak pernah ketahuan."""
        r = panggil(client, {"X-Tenant-Slug": "klien-b"})
        assert r.status_code == 403
        assert dunia["dipakai"] is None

    def test_header_tenant_sendiri_tidak_apa_apa(self, client, dunia):
        assert panggil(client, {"X-Tenant-Slug": "klien-a"}).status_code == 200
        assert dunia["dipakai"] == TENANTS["klien-a"].id

    def test_tanpa_klaim_tenant_adalah_403_bukan_fallback(self, client, dunia):
        """Pengguna yang dibuat lewat konsol Keycloak tanpa mengisi atribut
        'tenant'. Baris longgar yang biasa ditulis - `slug = klaim or header` -
        akan menjadikan ini pengambilalihan tenant utuh."""
        dunia["principal"] = TANPA_TENANT
        assert panggil(client).status_code == 403
        assert dunia["dipakai"] is None

    def test_tanpa_klaim_tenant_tidak_bisa_ditolong_header(self, client, dunia):
        dunia["principal"] = TANPA_TENANT
        assert panggil(client, {"X-Tenant-Slug": "klien-b"}).status_code == 403
        assert dunia["dipakai"] is None

    def test_tanpa_klaim_tenant_tidak_jatuh_ke_default(self, client, dunia):
        dunia["principal"] = TANPA_TENANT
        panggil(client, {"X-Tenant-Slug": "default"})
        assert dunia["dipakai"] is None, "jatuh ke tenant 'default' - data klien hidup"

    def test_tenant_yang_dinonaktifkan_ditolak(self, client, dunia):
        """Satu-satunya yang menegakkan is_active sampai sekarang adalah
        get_by_admin_key - fungsi yang justru sedang dipensiunkan."""
        dunia["principal"] = Principal(
            subject="x", roles=frozenset({"company"}), tenant="mantan"
        )
        assert panggil(client).status_code == 403
        assert dunia["dipakai"] is None

    def test_tenant_yang_tidak_ada_ditolak(self, client, dunia):
        dunia["principal"] = Principal(
            subject="x", roles=frozenset({"company"}), tenant="tidak-pernah-ada"
        )
        assert panggil(client).status_code == 403


class TestSuperuser:
    def test_memilih_tenant_lewat_header(self, client, dunia):
        dunia["principal"] = SUPERUSER
        assert panggil(client, {"X-Tenant-Slug": "klien-b"}).status_code == 200
        assert dunia["dipakai"] == TENANTS["klien-b"].id

    def test_bisa_berpindah_antar_tenant(self, client, dunia):
        dunia["principal"] = SUPERUSER
        panggil(client, {"X-Tenant-Slug": "klien-a"})
        assert dunia["dipakai"] == TENANTS["klien-a"].id
        panggil(client, {"X-Tenant-Slug": "klien-b"})
        assert dunia["dipakai"] == TENANTS["klien-b"].id

    def test_tanpa_header_adalah_400_bukan_tenant_sembarang(self, client, dunia):
        dunia["principal"] = SUPERUSER
        assert panggil(client).status_code == 400
        assert dunia["dipakai"] is None

    def test_header_kosong_juga_400(self, client, dunia):
        dunia["principal"] = SUPERUSER
        assert panggil(client, {"X-Tenant-Slug": "   "}).status_code == 400

    def test_tetap_tidak_bisa_masuk_tenant_nonaktif(self, client, dunia):
        dunia["principal"] = SUPERUSER
        assert panggil(client, {"X-Tenant-Slug": "mantan"}).status_code == 403

    def test_tenant_tak_dikenal_ditolak(self, client, dunia):
        dunia["principal"] = SUPERUSER
        assert panggil(client, {"X-Tenant-Slug": "karangan"}).status_code == 403


class TestTanpaPeran:
    """Akun yang ada di Keycloak tapi belum diberi peran apa pun. Ia bukan
    superuser, jadi diperlakukan sebagai pengguna perusahaan - dan hanya bisa
    masuk kalau atribut tenantnya memang terisi."""

    def test_diperlakukan_sebagai_perusahaan(self, client, dunia):
        dunia["principal"] = TANPA_PERAN
        assert panggil(client).status_code == 200
        assert dunia["dipakai"] == TENANTS["klien-a"].id

    def test_tidak_bisa_memilih_tenant_lewat_header(self, client, dunia):
        dunia["principal"] = TANPA_PERAN
        assert panggil(client, {"X-Tenant-Slug": "klien-b"}).status_code == 403


class TestGerbangSuperuser:
    """require_superuser menjaga endpoint yang mengelola tenant LAIN."""

    def test_perusahaan_ditolak(self, dunia):
        with pytest.raises(Exception) as e:
            deps.require_superuser(deps.AuthContext(tenant=TENANTS["klien-a"], principal=KLIEN_A))
        assert e.value.status_code == 403

    def test_superuser_lolos(self, dunia):
        ctx = deps.AuthContext(tenant=TENANTS["klien-a"], principal=SUPERUSER)
        assert deps.require_superuser(ctx) is ctx

    def test_jalur_admin_key_tidak_pernah_jadi_superuser(self, dunia):
        """X-Admin-Key milik SATU tenant dan tidak membawa peran apa pun.
        Memperlakukannya sebagai superuser akan menjadikan setiap klien
        administrator seluruh sistem."""
        with pytest.raises(Exception) as e:
            deps.require_superuser(deps.AuthContext(tenant=TENANTS["klien-a"], principal=None))
        assert e.value.status_code == 403


class TestTokenTidakSah:
    def test_token_ditolak_verifier_jadi_401(self, client, dunia, monkeypatch):
        def menolak(token):
            raise InvalidToken("kedaluwarsa")

        monkeypatch.setattr(
            deps, "get_verifier", lambda: SimpleNamespace(verify=menolak)
        )
        assert panggil(client).status_code == 401

    def test_keycloak_belum_disetel_berarti_bearer_ditolak(self, client, dunia, monkeypatch):
        """Verifier None BUKAN 'silakan masuk'. Token yang tidak bisa diperiksa
        adalah token yang tidak bisa dipercaya."""
        monkeypatch.setattr(deps, "get_verifier", lambda: None)
        assert panggil(client).status_code == 401

    def test_alasan_penolakan_tidak_bocor_ke_pemanggil(self, client, dunia, monkeypatch):
        """Membedakan 'kedaluwarsa' dari 'audience salah' di jawaban berarti
        memberi tahu penyerang bagian mana yang sudah benar."""
        monkeypatch.setattr(
            deps, "get_verifier",
            lambda: SimpleNamespace(
                verify=lambda t: (_ for _ in ()).throw(InvalidToken("audience salah"))
            ),
        )
        r = panggil(client)
        assert "audience" not in r.text.lower()
        assert r.json()["detail"] == "Kredensial tidak sah"

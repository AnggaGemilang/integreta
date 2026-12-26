"""API kelola tenant, dan janji bahwa rahasianya tidak pernah keluar.

Dua hal yang diuji di sini dan tidak di tempat lain:

- Hanya superuser yang bisa masuk. Pengguna perusahaan yang memanggil endpoint
  ini dari konsol browser harus 403, apa pun yang digambar UI.
- PATCH yang tidak menyebut sebuah kolom tidak boleh mengubahnya. Itu bukan
  kenyamanan: UI memuat formulir dengan kolom rahasia kosong (benar - nilainya
  memang tidak pernah dikirim), dan tanpa aturan ini menyimpan perubahan nama
  perusahaan akan ikut mengosongkan token WhatsApp klien.
"""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.adapter.rest import deps
from app.adapter.rest.routes import tenants as route
from app.infra.jwt_verifier import Principal
from app.main import app

SUPERUSER = Principal(subject="s-1", roles=frozenset({"superuser"}), username="super")
PERUSAHAAN = Principal(
    subject="c-1", roles=frozenset({"company"}), tenant="klien-a", username="a"
)

RAHASIA = (
    "green_api_token", "green_api_webhook_token", "whatsapp_access_token",
    "whatsapp_verify_token", "whatsapp_app_secret",
)

#: Nilai yang tidak boleh pernah muncul di jawaban API mana pun.
TOKEN_ASLI = "rahasia-token-green-api-jangan-bocor"


def tenant_palsu(slug="klien-a", **ubah):
    nilai = dict(
        id=2, slug=slug, display_name="Klien A", company_name="PT Klien A",
        is_active=True, admin_api_key_hash="a" * 64,
        whatsapp_provider="green_api", green_api_url="https://api.green-api.com",
        green_api_id_instance="123", green_api_token=TOKEN_ASLI,
        green_api_webhook_token=None, whatsapp_phone_number_id=None,
        whatsapp_access_token=None, whatsapp_verify_token=None,
        whatsapp_app_secret=None,
        retrieval_top_k=5, relevance_threshold=0.15, session_ttl_seconds=1800,
        max_history_turns=4, test_whatsapp_numbers="",
        response_structure_enabled=True, response_wa_normalization_enabled=True,
        response_closing_enabled=True, response_bold_char="*",
        response_italic_char="_", response_max_chars=0,
        report_timezone="Asia/Jakarta",
    )
    nilai.update(ubah)
    t = SimpleNamespace(**nilai)
    t.public = lambda: {k: v for k, v in nilai.items() if k not in {
        "admin_api_key_hash", *RAHASIA}}
    return t


@pytest.fixture
def dunia(monkeypatch):
    state = {
        "principal": SUPERUSER,
        "rows": {"klien-a": tenant_palsu(), "mantan": tenant_palsu("mantan", id=3, is_active=False)},
        "dibuat": None,
        "diubah": None,
        "cache_dibersihkan": 0,
    }

    monkeypatch.setattr(
        deps, "get_verifier",
        lambda: SimpleNamespace(verify=lambda token: state["principal"]),
    )

    def buat(slug, display_name, **kolom):
        if slug in state["rows"]:
            raise route.tenant_repository.SlugTaken(f"Tenant '{slug}' sudah ada")
        state["dibuat"] = {"slug": slug, "display_name": display_name, **kolom}
        baru = tenant_palsu(slug, display_name=display_name, **{
            k: v for k, v in kolom.items() if hasattr(tenant_palsu(), k)
        })
        state["rows"][slug] = baru
        return baru

    def ubah(tenant_id, changes):
        state["diubah"] = changes
        return tenant_palsu("klien-a", **{
            k: v for k, v in changes.items() if k != "slug"
        })

    monkeypatch.setattr(route.tenant_repository, "get_by_slug", lambda s: state["rows"].get(s))
    monkeypatch.setattr(route.tenant_repository, "list_tenants", lambda: list(state["rows"].values()))
    monkeypatch.setattr(route.tenant_repository, "create", buat)
    monkeypatch.setattr(route.tenant_repository, "update", ubah)

    def bersihkan():
        state["cache_dibersihkan"] += 1

    monkeypatch.setattr(route, "reset_containers", bersihkan)
    return state


@pytest.fixture
def client():
    return TestClient(app)


def sebagai(client, method, path, **kw):
    return client.request(method, path, headers={"Authorization": "Bearer t"}, **kw)


class TestSiapaYangBoleh:
    def test_pengguna_perusahaan_ditolak(self, client, dunia):
        dunia["principal"] = PERUSAHAAN
        for method, path in [
            ("GET", "/tenants"), ("POST", "/tenants"),
            ("GET", "/tenants/klien-a"), ("PATCH", "/tenants/klien-a"),
        ]:
            r = sebagai(client, method, path, json={})
            assert r.status_code == 403, f"{method} {path} tembus"

    def test_jalur_admin_key_ditolak(self, client, dunia, monkeypatch):
        """X-Admin-Key milik SATU tenant dan tidak membawa peran. Kalau ia bisa
        masuk ke sini, setiap klien jadi administrator seluruh sistem."""
        monkeypatch.setattr(
            deps.tenant_repository, "get_by_admin_key", lambda k: tenant_palsu()
        )
        r = client.get("/tenants", headers={"X-Admin-Key": "kunci-klien"})
        assert r.status_code == 403

    def test_tanpa_kredensial_adalah_401(self, client, dunia):
        assert client.get("/tenants").status_code == 401

    def test_superuser_tidak_perlu_memilih_tenant_dulu(self, client, dunia):
        """Halaman daftar tenant justru dibuka SEBELUM ada tenant yang dipilih.

        Saat autentikasi dan pemilihan tenant masih digabung dalam satu
        dependency, endpoint ini menjawab 400 'superuser harus menyebut tenant'
        dan tidak pernah bisa dibuka sama sekali."""
        r = sebagai(client, "GET", "/tenants")
        assert r.status_code == 200
        assert {t["slug"] for t in r.json()} == {"klien-a", "mantan"}


class TestRahasiaTidakPernahKeluar:
    def test_nilai_rahasia_tidak_ada_di_jawaban(self, client, dunia):
        r = sebagai(client, "GET", "/tenants/klien-a")
        assert r.status_code == 200
        assert TOKEN_ASLI not in r.text
        for kolom in RAHASIA:
            assert kolom not in r.json(), f"{kolom} ikut terkirim"

    def test_hash_kunci_admin_juga_tidak(self, client, dunia):
        r = sebagai(client, "GET", "/tenants/klien-a")
        assert "a" * 64 not in r.text
        assert r.json()["admin_key_set"] is True

    def test_secrets_set_menjawab_sudah_diisi_belum(self, client, dunia):
        body = sebagai(client, "GET", "/tenants/klien-a").json()
        assert body["secrets_set"]["green_api_token"] is True
        assert body["secrets_set"]["whatsapp_app_secret"] is False

    def test_daftar_juga_bersih(self, client, dunia):
        assert TOKEN_ASLI not in sebagai(client, "GET", "/tenants").text

    def test_tenant_nonaktif_tetap_terlihat_di_daftar(self, client, dunia):
        """Menyembunyikannya akan membuat satu-satunya cara menghidupkan
        kembali adalah lewat database."""
        rows = sebagai(client, "GET", "/tenants").json()
        assert any(t["slug"] == "mantan" and t["is_active"] is False for t in rows)


class TestPatchTidakMerusakYangTidakDisentuh:
    def test_kolom_yang_tidak_disebut_tidak_ikut_berubah(self, client, dunia):
        """Skenario yang hampir pasti terjadi: pengguna menyunting nama
        perusahaan di formulir yang kolom rahasianya kosong, lalu menyimpan."""
        r = sebagai(client, "PATCH", "/tenants/klien-a", json={"company_name": "PT Baru"})
        assert r.status_code == 200
        assert dunia["diubah"] == {"company_name": "PT Baru"}
        assert "green_api_token" not in dunia["diubah"]

    @pytest.mark.parametrize("kolom", RAHASIA)
    def test_rahasia_kosong_ditolak_422(self, client, dunia, kolom):
        r = sebagai(client, "PATCH", "/tenants/klien-a", json={kolom: ""})
        assert r.status_code == 422
        assert dunia["diubah"] is None, "sempat menulis padahal ditolak"

    @pytest.mark.parametrize("kolom", RAHASIA)
    def test_rahasia_hanya_spasi_juga_ditolak(self, client, dunia, kolom):
        assert sebagai(client, "PATCH", "/tenants/klien-a", json={kolom: "   "}).status_code == 422

    def test_rahasia_berisi_diterima(self, client, dunia):
        r = sebagai(client, "PATCH", "/tenants/klien-a", json={"green_api_token": "token-baru"})
        assert r.status_code == 200
        assert dunia["diubah"] == {"green_api_token": "token-baru"}

    def test_pesan_error_tidak_memuat_nilai_rahasia(self, client, dunia):
        """SecretStr membuat Pydantic menyamarkannya otomatis di pesan validasi."""
        r = sebagai(client, "PATCH", "/tenants/klien-a",
                    json={"green_api_token": "x", "retrieval_top_k": 999})
        assert r.status_code == 422
        assert "token" not in r.text or "rahasia" not in r.text
        assert '"x"' not in r.text

    def test_body_kosong_tidak_menulis_apa_pun(self, client, dunia):
        assert sebagai(client, "PATCH", "/tenants/klien-a", json={}).status_code == 200
        assert dunia["diubah"] is None

    def test_slug_tidak_bisa_diubah(self, client, dunia):
        """slug ada di URL webhook yang sudah didaftarkan ke pihak ketiga."""
        sebagai(client, "PATCH", "/tenants/klien-a", json={"slug": "nama-lain"})
        assert dunia["diubah"] is None or "slug" not in dunia["diubah"]

    def test_cache_container_dibersihkan_setelah_perubahan(self, client, dunia):
        """Tanpa ini: ganti token, dapat 200, pesan berikutnya tetap memakai
        token lama - tanpa error di mana pun."""
        sebagai(client, "PATCH", "/tenants/klien-a", json={"green_api_token": "baru"})
        assert dunia["cache_dibersihkan"] == 1

    def test_tenant_tak_dikenal_adalah_404(self, client, dunia):
        assert sebagai(client, "PATCH", "/tenants/karangan", json={}).status_code == 404


class TestMembuatTenant:
    def test_tenant_baru_dibuat(self, client, dunia):
        r = sebagai(client, "POST", "/tenants",
                    json={"slug": "klien-c", "display_name": "Klien C"})
        assert r.status_code == 201
        assert dunia["dibuat"]["slug"] == "klien-c"
        assert r.json()["webhook_path"] == "/webhook/klien-c"

    def test_slug_yang_sudah_dipakai_adalah_409(self, client, dunia):
        r = sebagai(client, "POST", "/tenants",
                    json={"slug": "klien-a", "display_name": "Bentrok"})
        assert r.status_code == 409

    @pytest.mark.parametrize(
        "slug", ["", "A-Besar", "-awalan", "spasi di tengah", "a", "pakai_garis_bawah", "x" * 64]
    )
    def test_slug_tidak_sah_ditolak(self, client, dunia, slug):
        """Slug masuk URL webhook, jadi bentuknya dikunci sejak di DTO -
        bukan baru ketahuan oleh CHECK constraint di database."""
        r = sebagai(client, "POST", "/tenants", json={"slug": slug, "display_name": "X"})
        assert r.status_code == 422, f"'{slug}' lolos"

    def test_display_name_wajib(self, client, dunia):
        assert sebagai(client, "POST", "/tenants", json={"slug": "klien-d"}).status_code == 422

    def test_rahasia_bisa_diisi_sejak_awal(self, client, dunia):
        r = sebagai(client, "POST", "/tenants", json={
            "slug": "klien-e", "display_name": "Klien E", "green_api_token": "token-awal",
        })
        assert r.status_code == 201
        assert dunia["dibuat"]["green_api_token"] == "token-awal"
        assert "token-awal" not in r.text

    def test_provider_di_luar_daftar_ditolak(self, client, dunia):
        r = sebagai(client, "POST", "/tenants", json={
            "slug": "klien-f", "display_name": "F", "whatsapp_provider": "telegram",
        })
        assert r.status_code == 422

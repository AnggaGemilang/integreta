"""Setiap rute tertutup, kecuali yang memang disebut namanya.

Tes ini ada karena bentuk kesalahannya tidak kelihatan. Endpoint yang lupa
dijaga tetap jalan, tetap mengembalikan data yang benar, dan tidak membuat satu
pun tes lain merah - sampai ada yang memberitahu dari luar.

Jadi di sini rutenya BENAR-BENAR DIPANGGIL tanpa kredensial, bukan diperiksa
daftar dependency-nya. Memeriksa daftar hanya membuktikan ada yang terpasang;
memanggil membuktikan ia menolak.
"""

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.adapter.rest import deps
from app.main import app

#: Contoh nilai untuk path parameter. Nilainya tidak pernah dipakai - semua
#: permintaan ini harus berhenti di gerbang jauh sebelum ada yang membaca ID.
_CONTOH = {"int": "1", "float": "1", "str": "x"}


def _url(route: APIRoute) -> str:
    path = route.path
    for name, konverter in route.param_convertors.items():
        jenis = type(konverter).__name__.replace("Convertor", "").lower()
        path = path.replace(f"{{{name}}}", _CONTOH.get(jenis, "x"))
    return path


def _semua_rute(routes=None):
    """Telusuri rute secara rekursif.

    Sejak FastAPI 0.168, include_router TIDAK lagi meratakan rutenya ke
    app.routes - yang tersimpan di sana adalah objek _IncludedRouter, dan
    APIRouter aslinya ada di atribut `original_router`. Iterasi satu tingkat
    menghasilkan NOL APIRoute, dan daftar parametrize yang kosong membuat pytest
    melaporkan 'skipped', yang gampang terbaca sebagai hijau. Jadi penelusuran
    ini bukan kerapian: tanpa rekursi, tes ini tidak menguji apa pun sambil
    terlihat lulus - dan itu persis jenis kegagalan yang berkas ini dibuat untuk
    mencegah. test_daftarnya_tidak_kosong di bawah menjaga kemungkinan itu."""
    for route in app.routes if routes is None else routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):
            yield from _semua_rute(route.original_router.routes)
        elif hasattr(route, "routes"):
            yield from _semua_rute(route.routes)


def _rute_privat():
    for route in _semua_rute():
        if deps.is_public(route.path):
            continue
        for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
            yield route, method


def _id(param):
    route, method = param
    return f"{method} {route.path}"


@pytest.fixture
def client():
    return TestClient(app)


_PRIVAT = list(_rute_privat())


def test_daftarnya_tidak_kosong():
    """Penjaga untuk penjaganya. Daftar parametrize yang kosong membuat pytest
    melaporkan 'skipped', bukan merah - jadi tes di bawah bisa berhenti menguji
    apa pun tanpa ada yang menyadarinya. Pernah terjadi, lihat _semua_rute()."""
    assert len(_PRIVAT) > 20, f"hanya {len(_PRIVAT)} rute privat yang terbaca"


@pytest.mark.parametrize("rute", _PRIVAT, ids=_id)
def test_tanpa_kredensial_ditolak(client, rute):
    """Kalau tes ini merah untuk endpoint yang baru kamu tulis, endpoint itu
    memang terbuka - bukan tesnya yang perlu disesuaikan."""
    route, method = rute
    r = client.request(method, _url(route), json={})
    assert r.status_code == 401, (
        f"{method} {route.path} menjawab {r.status_code}, bukan 401. "
        f"Endpoint ini bisa dipanggil siapa saja. Kalau memang disengaja, "
        f"tambahkan ke PUBLIC_PATHS/PUBLIC_PREFIXES di app/adapter/rest/deps.py "
        f"beserta alasannya."
    )


def test_kredensial_ngawur_juga_ditolak(client):
    """Bukan hanya ketiadaan header yang ditolak."""
    for headers in (
        # Mekanisme lama yang sudah dicabut - sekarang header tak dikenal.
        {"X-Admin-Key": "kunci-apa-pun"},
        {"Authorization": "Bearer bukan-token"},
        {"Authorization": "Basic YWRtaW46YWRtaW4="},
        {"Authorization": "Bearer"},
        {"Authorization": ""},
    ):
        r = client.get("/conversations", headers=headers)
        assert r.status_code == 401, f"{headers} menembus gerbang"


class TestDaftarPublik:
    """Daftar rute publik adalah satu-satunya lubang yang disengaja, jadi ia
    dikunci di sini. Menambah satu entri berarti tes ini merah, dan itu memang
    maksudnya: keputusan membuka rute harus disadari, bukan tersisip."""

    def test_isi_daftarnya_persis_ini(self):
        assert deps.PUBLIC_PATHS == frozenset({"/health"})
        assert deps.PUBLIC_PREFIXES == ("/webhook/",)

    def test_rute_publik_memang_bisa_dibuka(self, client):
        assert client.get("/health").status_code == 200

    @pytest.mark.parametrize(
        "path",
        [
            "/conversations",
            "/healthz",          # mirip, tapi bukan yang didaftarkan
            "/health/detail",
            "/webhook",          # tanpa garis miring - bukan prefix yang sama
            "/webhookx/abc",
        ],
    )
    def test_yang_mirip_tidak_ikut_terbuka(self, path):
        assert not deps.is_public(path)

    def test_dokumentasi_tidak_terbuka(self, client):
        """Rute docs didaftarkan FastAPI di luar rantai dependency aplikasi,
        jadi require_authenticated tidak berlaku padanya - /openapi.json
        menjawab 200 tanpa kredensial. Karena tidak bisa dijaga, ia dimatikan
        (API_DOCS_ENABLED=false), dan 404 adalah hasil yang benar di sini."""
        for path in ("/openapi.json", "/docs", "/redoc"):
            assert client.get(path).status_code == 404, f"{path} masih terbuka"


def test_gerbangnya_terpasang_di_tingkat_aplikasi():
    """Kalau dependency ini dilepas dari app/main.py, tes di atas akan merah
    semua - tapi pesannya akan membingungkan. Ini menyebut sebabnya langsung."""
    terpasang = [
        d.dependency for d in app.router.dependencies if hasattr(d, "dependency")
    ]
    assert deps.require_authenticated in terpasang, (
        "require_authenticated tidak lagi terpasang di FastAPI(dependencies=[...]). "
        "Tanpa itu endpoint baru terbuka secara bawaan."
    )

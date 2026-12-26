"""Test endpoint admin yang dikonsumsi dashboard web.

Run through TestClient with the repositories replaced by fakes, so neither
Postgres nor Redis is needed. What is tested is the shape of the contract -
the part the parallel frontend session depends on.
"""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.adapter.rest.deps import tenant_container
from tests.conftest import lewati_gerbang
from app.main import app

# Nilainya tidak diperiksa di test yang memasang container palsu - di situ
# dependency-nya di-override sebelum kunci sempat dilihat. Yang memeriksanya
# sungguhan cuma TestAuth, dan itu justru dengan TIDAK mengirim kunci.
#: Dulu header X-Admin-Key. Mekanismenya sudah dicabut; dibiarkan sebagai
#: dict kosong supaya pemanggilan di bawah tidak perlu diubah satu per satu -
#: yang menguji gerbangnya tests/test_route_protection.py.
ADMIN: dict[str, str] = {}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def install_container():
    """Ganti rakitan satu tenant dengan port palsu.

    Lewat dependency_overrides, bukan monkeypatch per modul route: sejak
    multi-tenant setiap route menerima container-nya lewat Depends, jadi satu
    override berlaku untuk semuanya sekaligus - dan sekalian melewati
    resolve_tenant, yang kalau tidak akan mencari tenant di Postgres."""
    def install(**bagian):
        # Gerbang auth jalan sebelum dependency rute; yang diuji di sini
        # bukan gerbangnya (lihat tests/test_route_protection.py).
        lewati_gerbang()
        app.dependency_overrides[tenant_container] = lambda: SimpleNamespace(**bagian)

    yield install
    app.dependency_overrides.clear()


class TestAuth:
    @pytest.mark.parametrize(
        "path", ["/registered-numbers", "/conversations", "/sessions"]
    )
    def test_refused_without_a_key(self, client, path):
        assert client.get(path).status_code == 401

    def test_health_needs_no_key(self, client):
        assert client.get("/health").status_code == 200


class TestRegisteredNumbers:
    def test_the_listing_carries_the_employee_columns(self, client, install_container):
        install_container(employees=SimpleNamespace(
            list_registered_numbers=lambda include_inactive, limit, offset: [{
                "phone_number": "6281234567890", "name": "Budi", "employee_id": "E-1",
                "department": "HR", "position": "Staff", "area": "Bandung",
                "is_active": True, "created_at": "2026-12-25T00:00:00Z",
            }],
            count_registered_numbers=lambda include_inactive: 1,
        ))
        data = client.get("/registered-numbers", headers=ADMIN).json()
        assert data["total"] == 1
        assert data["items"][0]["department"] == "HR"
        assert data["items"][0]["is_active"] is True

    def test_patch_sends_only_the_fields_given(self, client, install_container):
        captured = {}

        def fake_update(phone, changes):
            captured["changes"] = changes
            return {
                "phone_number": phone, "name": None, "employee_id": None,
                "department": "IT", "position": None, "area": None,
                "is_active": True, "created_at": "2026-12-25T00:00:00Z",
            }

        install_container(employees=SimpleNamespace(update_number=fake_update))
        r = client.patch("/registered-numbers/6281234567890", json={"department": "IT"}, headers=ADMIN)
        assert r.status_code == 200
        # Fields that were not sent must not be set to None.
        assert captured["changes"] == {"department": "IT"}

    def test_patching_an_unknown_number_is_404(self, client, install_container):
        install_container(employees=SimpleNamespace(update_number=lambda p, c: None))
        r = client.patch("/registered-numbers/628999", json={"name": "x"}, headers=ADMIN)
        assert r.status_code == 404


class TestConversationLog:
    def test_wrapped_with_a_total(self, client, install_container):
        install_container(conversations=SimpleNamespace(
            list_conversation_logs=lambda **k: [],
            count_conversation_logs=lambda **k: 137,
        ))
        data = client.get("/conversations?limit=50&offset=100", headers=ADMIN).json()
        assert data == {"items": [], "total": 137, "limit": 50, "offset": 100}

    def test_the_limit_is_capped_at_200(self, client, install_container):
        # Container palsu tetap dipasang walau 422 terjadi sebelum route-nya
        # jalan: tanpa itu resolve_tenant akan mencari kunci ini di Postgres,
        # yang tidak ada di test mana pun.
        install_container()
        assert client.get("/conversations?limit=500", headers=ADMIN).status_code == 422


class TestSessions:
    def test_listing_active_sessions(self, client, install_container):
        install_container(sessions=SimpleNamespace(list_sessions=lambda: [
            {"sender_id": "6281234567890", "turn_count": 4, "ttl_seconds": 1500},
        ]))
        data = client.get("/sessions", headers=ADMIN).json()
        assert data == [{"sender_id": "6281234567890", "turn_count": 4, "ttl_seconds": 1500}]

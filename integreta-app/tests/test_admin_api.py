"""Test endpoint admin yang dikonsumsi dashboard web.

Run through TestClient with the repositories replaced by fakes, so neither
Postgres nor Redis is needed. What is tested is the shape of the contract -
the part the parallel frontend session depends on.
"""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.infra.config import get_settings
from app.main import app

ADMIN = {"X-Admin-Key": get_settings().admin_api_key}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def install_container(monkeypatch):
    """Ganti rakitan yang used satu route dengan port palsu.

    Route memanggil container(), bukan meng-import repository langsung - jadi
    satu titik ini cukup untuk memutus seluruh sambungan ke Postgres dan
    Redis."""
    def install(route, **bagian):
        monkeypatch.setattr(route, "container", lambda: SimpleNamespace(**bagian))

    return install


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
        from app.adapter.rest.routes import registered_numbers as route

        install_container(route, employees=SimpleNamespace(
            list_registered_numbers=lambda include_inactive: [{
                "phone_number": "6281234567890", "name": "Budi", "employee_id": "E-1",
                "department": "HR", "cohort": "2026-A", "area": "Bandung",
                "is_active": True, "created_at": "2026-12-25T00:00:00Z",
            }],
        ))
        data = client.get("/registered-numbers", headers=ADMIN).json()
        assert data[0]["department"] == "HR"
        assert data[0]["is_active"] is True

    def test_patch_sends_only_the_fields_given(self, client, install_container):
        from app.adapter.rest.routes import registered_numbers as route

        captured = {}

        def fake_update(phone, changes):
            captured["changes"] = changes
            return {
                "phone_number": phone, "name": None, "employee_id": None,
                "department": "IT", "cohort": None, "area": None,
                "is_active": True, "created_at": "2026-12-25T00:00:00Z",
            }

        install_container(route, employees=SimpleNamespace(update_number=fake_update))
        r = client.patch("/registered-numbers/6281234567890", json={"department": "IT"}, headers=ADMIN)
        assert r.status_code == 200
        # Fields that were not sent must not be set to None.
        assert captured["changes"] == {"department": "IT"}

    def test_patching_an_unknown_number_is_404(self, client, install_container):
        from app.adapter.rest.routes import registered_numbers as route

        install_container(route, employees=SimpleNamespace(update_number=lambda p, c: None))
        r = client.patch("/registered-numbers/628999", json={"name": "x"}, headers=ADMIN)
        assert r.status_code == 404


class TestConversationLog:
    def test_wrapped_with_a_total(self, client, install_container):
        from app.adapter.rest.routes import conversations as route

        install_container(route, conversations=SimpleNamespace(
            list_conversation_logs=lambda **k: [],
            count_conversation_logs=lambda **k: 137,
        ))
        data = client.get("/conversations?limit=50&offset=100", headers=ADMIN).json()
        assert data == {"items": [], "total": 137, "limit": 50, "offset": 100}

    def test_the_limit_is_capped_at_200(self, client):
        assert client.get("/conversations?limit=500", headers=ADMIN).status_code == 422


class TestSessions:
    def test_listing_active_sessions(self, client, install_container):
        from app.adapter.rest.routes import sessions as route

        install_container(route, sessions=SimpleNamespace(list_sessions=lambda: [
            {"sender_id": "6281234567890", "turn_count": 4, "ttl_seconds": 1500},
        ]))
        data = client.get("/sessions", headers=ADMIN).json()
        assert data == [{"sender_id": "6281234567890", "turn_count": 4, "ttl_seconds": 1500}]

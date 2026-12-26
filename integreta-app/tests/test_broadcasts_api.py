"""Test the broadcast endpoints.

A blast replaces the trigger message a participant would otherwise type. What
is checked here is mostly what it REFUSES to do, because a blast is the one
thing in this system that reaches hundreds of people without anyone having
asked for it - and the damage from getting it wrong is not a failed request,
it is a banned WhatsApp number or someone losing the flow they were halfway
through.
"""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.adapter.rest.deps import tenant_container
from tests.conftest import lewati_gerbang
from app.main import app

#: Dulu header X-Admin-Key. Mekanismenya sudah dicabut; dibiarkan sebagai
#: dict kosong supaya pemanggilan di bawah tidak perlu diubah satu per satu -
#: yang menguji gerbangnya tests/test_route_protection.py.
ADMIN: dict[str, str] = {}

AGENT = {
    "agent_id": 4, "slug": "ONBOARDING", "name": "Onboarding", "kind": "script",
    "trigger_text": "ONBOARDING", "trigger_norm": "ONBOARDING", "day": 0,
    "enabled": True, "current_version": 1, "blast_template_name": None,
    "blast_template_language": "id", "in_progress": 0,
    "created_at": "2026-12-26T00:00:00Z", "updated_at": "2026-12-26T00:00:00Z",
}

BLAST = {
    "id": 1, "kind": "agent", "agent_id": 4, "message": None, "status": "queued",
    "created_by": "uji", "created_at": "2026-12-26T00:00:00Z",
    "started_at": None, "finished_at": None,
    "counts": {"total": 2, "pending": 2, "sent": 0, "failed": 0, "skipped": 0},
}


class FakeBroadcasts:
    def __init__(self):
        self.created = []

    def create(self, **kwargs):
        self.created.append(kwargs)
        return dict(BLAST)

    def get(self, broadcast_id):
        return dict(BLAST) if broadcast_id == 1 else None

    def list_broadcasts(self, limit=50):
        return [dict(BLAST)]

    def recipients(self, broadcast_id, status=None):
        return [{"phone_number": "628111", "status": "sent",
                 "detail": None, "sent_at": "2026-12-26T00:00:00Z"}]


@pytest.fixture
def world(monkeypatch):
    state = {
        "aktif": {"62800000020", "62800000021"},
        "sedang_di_alur": set(),
        "agent": dict(AGENT),
        "enqueued": [],
    }

    class FakeQueue:
        def __init__(self, *a, **k):
            pass

        def enqueue(self, fn, **kwargs):
            state["enqueued"].append(kwargs)
            return SimpleNamespace(id="job-1")

    from app.adapter.rest.routes import broadcasts as route

    monkeypatch.setattr(route, "Queue", FakeQueue)
    monkeypatch.setattr(route, "get_redis_raw", lambda: None)

    state["broadcasts"] = FakeBroadcasts()
    # Gerbang auth jalan sebelum dependency rute; yang diuji di sini
    # bukan gerbangnya (lihat tests/test_route_protection.py).
    lewati_gerbang()
    app.dependency_overrides[tenant_container] = lambda: SimpleNamespace(
        tenant=SimpleNamespace(id=1, slug="default"),
        broadcasts=state["broadcasts"],
        agents=SimpleNamespace(get_agent=lambda slug: state["agent"] if slug == "ONBOARDING" else None),
        employees=SimpleNamespace(is_registered=lambda n: n in state["aktif"]),
        attempts=SimpleNamespace(
            get_open_attempt=lambda n: {"x": 1} if n in state["sedang_di_alur"] else None
        ),
    )
    yield state
    app.dependency_overrides.clear()


@pytest.fixture
def client():
    return TestClient(app)


BODY = {
    "kind": "agent", "agent_slug": "ONBOARDING",
    "recipients": ["62800000020", "62800000021"],
}


class TestPreview:
    def test_it_says_who_will_actually_be_reached(self, client, world):
        world["aktif"] = {"62800000020"}
        r = client.post("/broadcasts/preview", headers=ADMIN, json=BODY).json()
        assert (r["total"], r["will_send"]) == (2, 1)
        assert r["inactive"] == ["62800000021"]

    def test_people_mid_flow_are_listed_separately(self, client, world):
        """Skipped rather than interrupted: a blast must not cost someone the
        progress they were in the middle of. The admin sees the number first
        and decides."""
        world["sedang_di_alur"] = {"62800000021"}
        r = client.post("/broadcasts/preview", headers=ADMIN, json=BODY).json()
        assert r["in_another_flow"] == ["62800000021"]
        assert r["will_send"] == 1

    def test_preview_sends_nothing(self, client, world):
        client.post("/broadcasts/preview", headers=ADMIN, json=BODY)
        assert world["enqueued"] == []
        assert world["broadcasts"].created == []


class TestCreating:
    def test_a_blast_is_queued_not_sent_inline(self, client, world):
        # 500 numbers paced at more than a second each would hold the request
        # open for ten minutes.
        r = client.post("/broadcasts", headers=ADMIN, json=BODY)
        assert r.status_code == 201
        assert len(world["enqueued"]) == 1
        assert world["enqueued"][0]["tenant_id"] == 1

    def test_the_job_timeout_grows_with_the_recipient_count(self, client, world):
        # A paced blast legitimately runs far longer than a reply, and a job
        # killed halfway leaves people messaged and people not.
        body = dict(BODY, recipients=[f"628{i:09d}" for i in range(300)])
        client.post("/broadcasts", headers=ADMIN, json=body)
        assert world["enqueued"][0]["job_timeout"] >= 3000

    def test_an_unknown_agent_is_404(self, client, world):
        body = dict(BODY, agent_slug="TIDAKADA")
        assert client.post("/broadcasts", headers=ADMIN, json=body).status_code == 404

    def test_a_disabled_agent_is_refused(self, client, world):
        """Otherwise every recipient gets an intro for a flow that will not
        answer them - the blast succeeds and the people are stranded."""
        world["agent"]["enabled"] = False
        r = client.post("/broadcasts", headers=ADMIN, json=BODY)
        assert r.status_code == 409

    def test_an_unpublished_agent_is_refused(self, client, world):
        world["agent"]["current_version"] = None
        assert client.post("/broadcasts", headers=ADMIN, json=BODY).status_code == 409


class TestTheRequestShape:
    @pytest.mark.parametrize("body,why", [
        ({"kind": "agent", "recipients": ["628111"]}, "agent tanpa slug"),
        ({"kind": "text", "recipients": ["628111"]}, "teks tanpa pesan"),
        ({"kind": "text", "message": "   ", "recipients": ["628111"]}, "pesan kosong"),
        ({"kind": "agent", "agent_slug": "X", "message": "halo",
          "recipients": ["628111"]}, "agent dengan pesan sendiri"),
        ({"kind": "text", "message": "halo", "recipients": []}, "tanpa penerima"),
    ], ids=lambda v: v if isinstance(v, str) else "")
    def test_a_malformed_blast_is_refused(self, client, world, body, why):
        assert client.post("/broadcasts", headers=ADMIN, json=body).status_code == 422

    @pytest.mark.parametrize("number", ["083195008217", "+6283195008217", "62-811"])
    def test_a_number_that_is_not_international_is_refused(self, client, world, number):
        """A leading 0 never matches an incoming sender, so the reply would go
        nowhere and the failure would look like the bot ignoring someone."""
        body = dict(BODY, recipients=[number])
        r = client.post("/broadcasts", headers=ADMIN, json=body)
        assert r.status_code == 422

    def test_nothing_is_recorded_when_the_request_is_refused(self, client, world):
        client.post("/broadcasts", headers=ADMIN, json={"kind": "agent", "recipients": []})
        assert world["broadcasts"].created == []
        assert world["enqueued"] == []


class TestStatus:
    def test_the_per_recipient_outcome_is_readable(self, client, world):
        # "7 failed" has to be able to answer "which seven".
        r = client.get("/broadcasts/1/recipients", headers=ADMIN).json()
        assert r[0]["status"] == "sent"

    def test_an_unknown_blast_is_404(self, client, world):
        assert client.get("/broadcasts/999", headers=ADMIN).status_code == 404

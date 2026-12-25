"""Test route webhook.

Verifikasi keaslian dan parsing didelegasikan ke provider aktif, jadi yang
diuji di sini adalah bahwa route-nya benar-benar mendelegasikan - bukan
mengandung logika khas gerbang tertentu.
"""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.adapter.rest.routes import webhook as route
from app.main import app

PAYLOAD = {
    "typeWebhook": "incomingMessageReceived",
    "idMessage": "ABC",
    "senderData": {"chatId": "6281234567890@c.us"},
    "messageData": {"typeMessage": "textMessage", "textMessageData": {"textMessage": "halo"}},
}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def fake_provider(monkeypatch):
    state = {"verify": True, "messages": [], "enqueued": []}

    provider = SimpleNamespace(
        name="uji",
        verify_webhook=lambda headers, raw_body: state["verify"],
        parse_incoming=lambda payload: state["messages"],
    )
    monkeypatch.setattr(route, "get_provider", lambda: provider)

    from app.adapter.whatsapp import sender as whatsapp_service

    monkeypatch.setattr(whatsapp_service, "get_provider", lambda: provider)

    class FakeQueue:
        name = "messages"

        def __init__(self, *a, **k):
            pass

        def enqueue(self, fn, **kwargs):
            state["enqueued"].append(kwargs)
            return SimpleNamespace(id="job-1")

    monkeypatch.setattr(route, "Queue", FakeQueue)
    monkeypatch.setattr(route, "get_redis_raw", lambda: None)

    # How many workers are listening on the queue. 1 is the normal state.
    state["worker_count"] = 1
    monkeypatch.setattr(
        route, "Worker", SimpleNamespace(count=lambda queue: state["worker_count"])
    )
    return state


class TestVerification:
    def test_refused_when_the_provider_says_it_is_invalid(self, client, fake_provider):
        fake_provider["verify"] = False
        assert client.post("/webhook", json=PAYLOAD).status_code == 403

    def test_accepted_when_genuine(self, client, fake_provider):
        assert client.post("/webhook", json=PAYLOAD).status_code == 200

    def test_a_non_message_payload_still_returns_200(self, client, fake_provider):
        # Delivery and read receipts are normal traffic - they must not fail
        # the webhook, or the gateway redelivers them forever.
        fake_provider["messages"] = []
        r = client.post("/webhook", json={"typeWebhook": "outgoingMessageStatus"})
        assert r.status_code == 200
        assert fake_provider["enqueued"] == []


class TestForwardingToTheQueue:
    def test_a_text_message_is_forwarded(self, client, fake_provider):
        from app.core.domain.whatsapp import IncomingMessage

        fake_provider["messages"] = [
            IncomingMessage(sender_id="6281234567890", message_id="ABC", text="halo")
        ]
        client.post("/webhook", json=PAYLOAD)
        assert fake_provider["enqueued"] == [{
            "sender_id": "6281234567890", "message_id": "ABC",
            "text": "halo", "voice_media_url": None,
        }]

    def test_a_voice_note_forwards_the_media_url(self, client, fake_provider):
        # Tanpa ini, voice note lewat webhook sampai ke worker tanpa audionya
        # dan diproses sebagai message empty.
        from app.core.domain.whatsapp import IncomingMessage

        fake_provider["messages"] = [
            IncomingMessage(
                sender_id="6281234567890", message_id="ABC", text="",
                is_voice=True, media_url="https://sw-media.storage.greenapi.net/a.ogg",
            )
        ]
        client.post("/webhook", json=PAYLOAD)
        assert fake_provider["enqueued"][0]["voice_media_url"] == "https://sw-media.storage.greenapi.net/a.ogg"


class TestWorkerWarning:
    """Salah sambung antara API dan worker - beda name queue atau beda nomor DB
    Redis database - raises no error anywhere. The message is enqueued
    sukses, webhook membalas 200, lalu pesannya mengendap selamanya dan
    pengguna cuma melihat bot yang diam. Pernah terjadi 25 Des 2026."""

    def test_warns_when_no_worker_is_listening(self, client, fake_provider, caplog):
        fake_provider["messages"] = [
            SimpleNamespace(sender_id="6281234567890", message_id="ABC", text="halo", media_url=None)
        ]
        fake_provider["worker_count"] = 0
        with caplog.at_level("WARNING"):
            assert client.post("/webhook", json=PAYLOAD).status_code == 200
        assert any("No worker is listening" in r.message for r in caplog.records)

    def test_no_warning_in_the_normal_case(self, client, fake_provider, caplog):
        fake_provider["messages"] = [
            SimpleNamespace(sender_id="6281234567890", message_id="ABC", text="halo", media_url=None)
        ]
        with caplog.at_level("WARNING"):
            client.post("/webhook", json=PAYLOAD)
        assert not any("No worker is listening" in r.message for r in caplog.records)

    def test_a_failed_check_does_not_fail_the_webhook(self, client, fake_provider, monkeypatch):
        # Pemeriksaan ini alat diagnosa, bukan syarat menerima message. Kalau
        # ikut menggagalkan webhook, gerbang WhatsApp akan mengirim ulang
        # the same message over and over.
        def explode(queue):
            raise RuntimeError("Redis tidak bisa dihubungi")

        monkeypatch.setattr(route, "Worker", SimpleNamespace(count=explode))
        fake_provider["messages"] = [
            SimpleNamespace(sender_id="6281234567890", message_id="ABC", text="halo", media_url=None)
        ]
        assert client.post("/webhook", json=PAYLOAD).status_code == 200
        assert len(fake_provider["enqueued"]) == 1

"""Test route webhook.

Verifikasi keaslian dan parsing didelegasikan ke provider aktif, jadi yang
diuji di sini adalah bahwa route-nya benar-benar mendelegasikan - bukan
mengandung logika khas gerbang tertentu.

Sejak multi-tenant, tenant-nya ada di path (/webhook/{slug}) dan provider
diambil dari container tenant itu. Jadi yang dipalsukan di sini adalah
pencarian tenant dan container-nya, bukan lagi satu provider global.
"""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.adapter.rest.routes import webhook as route
from app.main import app

SLUG = "uji"
URL = f"/webhook/{SLUG}"
TENANT_ID = 7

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
    tenant = SimpleNamespace(
        id=TENANT_ID, slug=SLUG, is_active=True, whatsapp_verify_token="token-uji"
    )
    monkeypatch.setattr(
        route.tenant_repository, "get_by_slug",
        lambda slug: tenant if slug == SLUG else None,
    )
    monkeypatch.setattr(route, "container", lambda tid: SimpleNamespace(whatsapp=provider))
    state["tenant"] = tenant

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


class TestTenantInThePath:
    def test_an_unknown_slug_is_404(self, client, fake_provider):
        r = client.post("/webhook/tidak-ada", json=PAYLOAD)
        assert r.status_code == 404
        assert fake_provider["enqueued"] == []

    def test_a_deactivated_tenant_is_also_404(self, client, fake_provider):
        # Jawaban yang sama dengan "tidak ada": URL webhook itu setengah
        # publik, dan bedanya bukan urusan siapa pun di luar.
        fake_provider["tenant"].is_active = False
        assert client.post(URL, json=PAYLOAD).status_code == 404

    def test_nothing_is_verified_before_the_slug_resolves(self, client, fake_provider):
        # Kalau urutannya terbalik, payload tenant tak dikenal sempat
        # diverifikasi memakai token tenant lain.
        fake_provider["verify"] = False
        assert client.post("/webhook/tidak-ada", json=PAYLOAD).status_code == 404


class TestVerification:
    def test_refused_when_the_provider_says_it_is_invalid(self, client, fake_provider):
        fake_provider["verify"] = False
        assert client.post(URL, json=PAYLOAD).status_code == 403

    def test_accepted_when_genuine(self, client, fake_provider):
        assert client.post(URL, json=PAYLOAD).status_code == 200

    def test_a_non_message_payload_still_returns_200(self, client, fake_provider):
        # Delivery and read receipts are normal traffic - they must not fail
        # the webhook, or the gateway redelivers them forever.
        fake_provider["messages"] = []
        r = client.post(URL, json={"typeWebhook": "outgoingMessageStatus"})
        assert r.status_code == 200
        assert fake_provider["enqueued"] == []


class TestForwardingToTheQueue:
    def test_a_text_message_is_forwarded(self, client, fake_provider):
        from app.core.domain.whatsapp import IncomingMessage

        fake_provider["messages"] = [
            IncomingMessage(sender_id="6281234567890", message_id="ABC", text="halo")
        ]
        client.post(URL, json=PAYLOAD)
        # tenant_id ikut ke payload job: worker melayani semua tenant dari satu
        # proses, dan argumen inilah yang menentukan lewat nomor WhatsApp milik
        # siapa jawabannya nanti keluar.
        assert fake_provider["enqueued"] == [{
            "tenant_id": TENANT_ID,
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
        client.post(URL, json=PAYLOAD)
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
            assert client.post(URL, json=PAYLOAD).status_code == 200
        assert any("No worker is listening" in r.message for r in caplog.records)

    def test_no_warning_in_the_normal_case(self, client, fake_provider, caplog):
        fake_provider["messages"] = [
            SimpleNamespace(sender_id="6281234567890", message_id="ABC", text="halo", media_url=None)
        ]
        with caplog.at_level("WARNING"):
            client.post(URL, json=PAYLOAD)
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
        assert client.post(URL, json=PAYLOAD).status_code == 200
        assert len(fake_provider["enqueued"]) == 1


class TestVerifikasiSubscribe:
    """GET /webhook/{slug} - mekanisme hub.challenge milik Meta.

    Yang paling penting di sini adalah kasus token NULL. Perbandingannya dulu
    ditulis `hub_verify_token == tenant.whatsapp_verify_token`, dan untuk tenant
    yang kolomnya belum terisi itu berarti None == None: permintaan yang tidak
    menyertakan token sama sekali justru LOLOS. Tenant baru adalah tepat tenant
    yang kolomnya masih kosong, jadi bawaannya terbuka - kebalikan dari maksud
    baris itu.
    """

    def test_token_cocok_mengembalikan_challenge(self, client, fake_provider):
        r = client.get(
            URL,
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "token-uji",
                "hub.challenge": "12345",
            },
        )
        assert r.status_code == 200
        assert r.text == "12345"

    def test_token_salah_ditolak(self, client, fake_provider):
        r = client.get(
            URL,
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "bukan-token-itu",
                "hub.challenge": "12345",
            },
        )
        assert r.status_code == 403

    def test_tenant_tanpa_token_menolak_permintaan_tanpa_token(self, client, fake_provider):
        """Inilah lubangnya. Tenant belum punya token, dan penyerang tidak
        mengirim token - dua None yang dulu dianggap cocok."""
        fake_provider["tenant"].whatsapp_verify_token = None
        r = client.get(URL, params={"hub.mode": "subscribe", "hub.challenge": "12345"})
        assert r.status_code == 403
        assert "12345" not in r.text

    def test_tenant_tanpa_token_menolak_token_kosong(self, client, fake_provider):
        fake_provider["tenant"].whatsapp_verify_token = None
        r = client.get(
            URL,
            params={"hub.mode": "subscribe", "hub.verify_token": "", "hub.challenge": "12345"},
        )
        assert r.status_code == 403

    def test_mode_selain_subscribe_ditolak(self, client, fake_provider):
        r = client.get(
            URL,
            params={"hub.verify_token": "token-uji", "hub.challenge": "12345"},
        )
        assert r.status_code == 403

    def test_slug_tak_dikenal_tetap_404_sebelum_apa_pun_dibandingkan(self, client, fake_provider):
        r = client.get(
            "/webhook/tidak-ada",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "token-uji",
                "hub.challenge": "12345",
            },
        )
        assert r.status_code == 404

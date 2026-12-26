"""Tests for parsing Green API notifications.

The payload shapes here are not invented - they were taken from the Cloudflare
bridge that spent a year processing real messages from this same Green API
instance.
"""

import pytest

from app.adapter.whatsapp.green_api import (
    GreenApiProvider,
    chat_id_from_phone,
    parse_incoming,
    phone_from_chat_id,
)


def _provider(webhook_token: str = "") -> GreenApiProvider:
    return GreenApiProvider(
        url="https://contoh.test",
        id_instance="1",
        token="t",
        webhook_token=webhook_token,
    )


def notification(message_data, chat_id="6281234567890@c.us", id_message="ABC123"):
    return {
        "typeWebhook": "incomingMessageReceived",
        "idMessage": id_message,
        "senderData": {"chatId": chat_id},
        "messageData": message_data,
    }


class TestNumberConversion:
    def test_chat_id_to_number(self):
        assert phone_from_chat_id("6281234567890@c.us") == "6281234567890"

    def test_number_to_chat_id(self):
        assert chat_id_from_phone("6281234567890") == "6281234567890@c.us"

    def test_the_suffix_is_not_added_twice(self):
        assert chat_id_from_phone("6281234567890@c.us") == "6281234567890@c.us"


class TestTextMessages:
    def test_plain_text(self):
        [message] = parse_incoming(
            notification({"typeMessage": "textMessage", "textMessageData": {"textMessage": "Berapa plafon MCU?"}})
        )
        assert message.sender_id == "6281234567890"
        assert message.message_id == "ABC123"
        assert message.text == "Berapa plafon MCU?"
        assert message.is_voice is False

    def test_extended_text_is_used_for_links_and_quotes(self):
        [message] = parse_incoming(
            notification({"typeMessage": "extendedTextMessage", "extendedTextMessageData": {"text": "lihat ini"}})
        )
        assert message.text == "lihat ini"

    def test_outer_whitespace_is_dropped(self):
        [message] = parse_incoming(
            notification({"typeMessage": "textMessage", "textMessageData": {"textMessage": "  SUDAH  "}})
        )
        assert message.text == "SUDAH"

    @pytest.mark.parametrize("text", ["", "   "])
    def test_empty_text_is_ignored(self, text):
        assert parse_incoming(
            notification({"typeMessage": "textMessage", "textMessageData": {"textMessage": text}})
        ) == []

    def test_overly_long_text_is_ignored(self):
        # Bukan pertanyaan sungguhan; meneruskannya hanya membakar kuota embedding.
        panjang = "a" * 4001
        assert parse_incoming(
            notification({"typeMessage": "textMessage", "textMessageData": {"textMessage": panjang}})
        ) == []


class TestVoiceNote:
    def test_a_voice_note_carries_a_media_url(self):
        [message] = parse_incoming(
            notification({
                "typeMessage": "audioMessage",
                "fileMessageData": {"downloadUrl": "https://sw-media.storage.greenapi.net/x.ogg"},
            })
        )
        assert message.is_voice is True
        assert message.media_url == "https://sw-media.storage.greenapi.net/x.ogg"
        assert message.text == ""

    def test_a_voice_note_without_a_download_url_is_ignored(self):
        assert parse_incoming(notification({"typeMessage": "audioMessage", "fileMessageData": {}})) == []


class TestWhatIsIgnored:
    @pytest.mark.parametrize(
        "type_webhook",
        ["outgoingMessageStatus", "outgoingAPIMessageReceived", "stateInstanceChanged", "incomingCall"],
    )
    def test_notifications_that_are_not_incoming_messages(self, type_webhook):
        # Normal traffic, not an error - it must never fail the webhook.
        assert parse_incoming({"typeWebhook": type_webhook}) == []

    def test_group_messages_are_ignored(self):
        # Groups use @g.us and are deliberately not served.
        assert parse_incoming(
            notification(
                {"typeMessage": "textMessage", "textMessageData": {"textMessage": "halo"}},
                chat_id="628123-1234567890@g.us",
            )
        ) == []

    def test_an_unknown_message_type_is_ignored(self):
        assert parse_incoming(notification({"typeMessage": "stickerMessage"})) == []

    def test_a_message_without_an_id_is_ignored(self):
        payload = notification({"typeMessage": "textMessage", "textMessageData": {"textMessage": "halo"}})
        del payload["idMessage"]
        assert parse_incoming(payload) == []

    def test_an_empty_payload_does_not_explode(self):
        assert parse_incoming({}) == []


class TestReceiveNotification:
    """Antrian empty adalah keadaan normal, bukan error.

    Green API membalasnya dengan body empty - bukan "null", bukan "{}" - jadi
    memanggil .json() langsung akan melempar JSONDecodeError. Ini pernah
    benar-benar terjadi saat uji pertama.
    """

    @pytest.mark.parametrize("body", ["", "   ", "\n"])
    def test_an_empty_body_becomes_none(self, body, monkeypatch):
        from app.adapter.whatsapp import green_api

        monkeypatch.setattr(green_api.httpx, "get", lambda *a, **k: _Resp(body))
        assert _provider().receive_notification() is None

    def test_null_json_becomes_none(self, monkeypatch):
        from app.adapter.whatsapp import green_api

        monkeypatch.setattr(green_api.httpx, "get", lambda *a, **k: _Resp("null"))
        assert _provider().receive_notification() is None

    def test_the_notification_is_returned_as_is(self, monkeypatch):
        from app.adapter.whatsapp import green_api

        monkeypatch.setattr(
            green_api.httpx, "get",
            lambda *a, **k: _Resp('{"receiptId": 7, "body": {"typeWebhook": "incomingMessageReceived"}}'),
        )
        assert _provider().receive_notification()["receiptId"] == 7


class _Resp:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        return None

    def json(self):
        import json

        return json.loads(self.text)


class TestWebhookVerification:
    """Green API mengirim token apa adanya di header Authorization.

    Tokennya sekarang argumen konstruktor, bukan nilai .env yang di-patch:
    tiap tenant punya instance Green API sendiri, jadi tokennya milik baris
    tenant, bukan milik proses."""

    def test_a_matching_token_is_accepted(self):
        g = _provider(webhook_token="rahasia")
        assert g.verify_webhook({"authorization": "Bearer rahasia"}, b"") is True

    def test_without_the_bearer_prefix_is_also_accepted(self):
        g = _provider(webhook_token="rahasia")
        assert g.verify_webhook({"authorization": "rahasia"}, b"") is True

    def test_a_wrong_token_is_refused(self):
        g = _provider(webhook_token="rahasia")
        assert g.verify_webhook({"authorization": "Bearer salah"}, b"") is False

    def test_a_missing_header_is_refused(self):
        g = _provider(webhook_token="rahasia")
        assert g.verify_webhook({}, b"") is False

    def test_an_empty_token_skips_verification(self):
        # Hanya untuk development lokal - recorded sebagai peringatan.
        g = _provider(webhook_token="")
        assert g.verify_webhook({}, b"") is True

    def test_one_tenants_token_does_not_open_anothers_webhook(self):
        # Dua instance berdampingan di satu proses: inilah yang membuat satu
        # worker boleh melayani semua tenant.
        a = _provider(webhook_token="punya-a")
        b = _provider(webhook_token="punya-b")
        assert a.verify_webhook({"authorization": "punya-a"}, b"") is True
        assert b.verify_webhook({"authorization": "punya-a"}, b"") is False

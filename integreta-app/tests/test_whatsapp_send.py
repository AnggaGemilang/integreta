"""Tests for sending one turn of replies made of several messages.

A lesson turn sends the image and then its question as two separate messages.
What is tested here: the order, the file name, and what happens when one of
them fails to send.
"""

import pytest

from app.core.domain.chat import ChatAskResponse
from app.core.domain.lesson import MediaMessage, TextMessage
from app.adapter.whatsapp import sender as whatsapp_service


class FakeProvider:
    name = "palsu"

    def __init__(self, gagal_media: bool = False):
        self.terkirim = []
        self.gagal_media = gagal_media

    def send_text(self, to, body):
        self.terkirim.append(("text", to, body))

    def send_file_by_url(self, to, url, filename, caption=None):
        if self.gagal_media:
            raise RuntimeError("URL mati")
        self.terkirim.append(("file", to, url, filename, caption))


@pytest.fixture
def provider():
    # Handed to reply_messages rather than patched in. Since tenancy, "which
    # gateway" is the caller's decision - the sender looks nothing up, so there
    # is nothing left to patch.
    return FakeProvider()


class TestFilename:
    @pytest.mark.parametrize(
        "url,tipe,harapan",
        [
            ("https://x.test/materi/quiz01.png", "image", "quiz01.png"),
            ("https://x.test/a/Quiz%2001.png", "image", "Quiz 01.png"),
            # A URL with no obvious file name: the extension must still match
            # the media type, because the recipient's app uses it to decide
            # between showing an image and showing an attachment.
            ("https://x.test/report_file?id=3", "video", "video.mp4"),
            ("https://x.test/", "image", "gambar.jpg"),
        ],
    )
    def test_guessed_from_the_url(self, url, tipe, harapan):
        assert whatsapp_service._filename_from_url(url, tipe) == harapan


class TestSendingSeveralMessages:
    def test_the_order_is_preserved(self, provider):
        whatsapp_service.reply_messages(
            provider,
            "628111",
            [
                MediaMessage(type="image", url="https://x.test/quiz.png", caption="Soal 1"),
                TextMessage(text="Pilih A atau B."),
            ],
        )
        assert [p[0] for p in provider.terkirim] == ["file", "text"]
        assert provider.terkirim[0][3] == "quiz.png"
        assert provider.terkirim[0][4] == "Soal 1"

    def test_failed_media_does_not_swallow_the_question(self):
        # Kalau satu kegagalan menghentikan sisanya, peserta menunggu
        # a question that would never arrive.
        palsu = FakeProvider(gagal_media=True)
        whatsapp_service.reply_messages(
            palsu,
            "628111",
            [
                MediaMessage(type="image", url="https://x.test/mati.png"),
                TextMessage(text="Pilih A atau B."),
            ],
        )
        assert palsu.terkirim == [("text", "628111", "Pilih A atau B.")]


class TestOutgoing:
    def test_a_plain_text_reply_becomes_one_message(self):
        result = ChatAskResponse(reply="HALO", status="answered")
        assert [p.text for p in result.outgoing()] == ["HALO"]

    def test_the_message_list_wins_over_reply(self):
        result = ChatAskResponse(
            reply="A\n\nB",
            messages=[TextMessage(text="A"), TextMessage(text="B")],
            status="lesson_step",
        )
        assert len(result.outgoing()) == 2

    def test_an_empty_reply_sends_nothing(self):
        result = ChatAskResponse(reply="   ", status="answered")
        assert result.outgoing() == []

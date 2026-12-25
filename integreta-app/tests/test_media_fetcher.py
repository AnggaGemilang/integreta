"""Tests for fetching voice-note media.

The download URL comes from a third party inside a webhook payload, so this
layer is a security boundary rather than a utility. Its rules and allowlist
were ported from the Cloudflare bridge that spent a year handling real media.

Since the hexagonal split the fetcher lives in an adapter (its shape really is
HTTP: scheme, host, redirect status, body length) and its limits arrive as a
value - so these tests patch no .env at all.
"""

import httpx
import pytest

from app.adapter.http import media_fetcher
from app.adapter.http.media_fetcher import HttpMediaFetcher, MediaRules
from app.core.port import MediaFetchError

HOSTS = (
    "https://sw-media.storage.greenapi.net",
    "https://sw-media.storage.yandexcloud.net",
)
SAH = "https://sw-media.storage.greenapi.net/download/x.ogg"


@pytest.fixture
def fetcher():
    def build(**ubah):
        bawaan = {"allowed_hosts": HOSTS, "max_bytes": 1000}
        bawaan.update(ubah)
        return HttpMediaFetcher(MediaRules(**bawaan))

    return build


class _Resp:
    def __init__(self, status=200, content=b"audio"):
        self.status_code = status
        self.content = content


def _patch_get(monkeypatch, resp):
    used = {}

    def fake_get(url, **kwargs):
        used["url"] = url
        used["kwargs"] = kwargs
        return resp

    monkeypatch.setattr(media_fetcher.httpx, "get", fake_get)
    return used


class TestHostAllowlist:
    def test_a_host_on_the_allowlist_is_accepted(self, fetcher, monkeypatch):
        _patch_get(monkeypatch, _Resp())
        assert fetcher().fetch(SAH) == b"audio"

    @pytest.mark.parametrize(
        "url",
        [
            "https://evil.example.com/x.ogg",
            "https://sw-media.storage.greenapi.net.evil.com/x.ogg",
            "https://169.254.169.254/latest/meta-data/",
            "https://localhost:8000/x.ogg",
            "https://127.0.0.1/x.ogg",
        ],
    )
    def test_any_other_host_is_refused(self, fetcher, url):
        # Termasuk alamat metadata cloud dan localhost - inti kerentanan SSRF.
        with pytest.raises(MediaFetchError, match="tidak dikenal"):
            fetcher().fetch(url)

    def test_plain_http_is_refused(self, fetcher):
        with pytest.raises(MediaFetchError, match="tidak dikenal"):
            fetcher().fetch("http://sw-media.storage.greenapi.net/x.ogg")

    def test_credentials_in_the_url_are_refused(self, fetcher):
        with pytest.raises(MediaFetchError, match="kredensial"):
            fetcher().fetch("https://user:pass@sw-media.storage.greenapi.net/x.ogg")

    def test_an_empty_allowlist_refuses_everything(self, fetcher):
        with pytest.raises(MediaFetchError, match="belum diisi"):
            fetcher(allowed_hosts=()).fetch(SAH)


class TestRedirectsAndSize:
    @pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
    def test_a_redirect_is_refused(self, fetcher, monkeypatch, status):
        # Redirect bisa mengarah ke host mana pun dan melewati allowlist.
        _patch_get(monkeypatch, _Resp(status=status))
        with pytest.raises(MediaFetchError, match="mengalihkan"):
            fetcher().fetch(SAH)

    def test_redirects_are_not_followed(self, fetcher, monkeypatch):
        used = _patch_get(monkeypatch, _Resp())
        fetcher().fetch(SAH)
        assert used["kwargs"]["follow_redirects"] is False

    def test_too_large_is_refused(self, fetcher, monkeypatch):
        _patch_get(monkeypatch, _Resp(content=b"x" * 11))
        with pytest.raises(MediaFetchError, match="terlalu panjang"):
            fetcher(max_bytes=10).fetch(SAH)

    def test_an_empty_file_is_refused(self, fetcher, monkeypatch):
        _patch_get(monkeypatch, _Resp(content=b""))
        with pytest.raises(MediaFetchError, match="kosong"):
            fetcher().fetch(SAH)

    def test_a_failure_status_is_refused(self, fetcher, monkeypatch):
        _patch_get(monkeypatch, _Resp(status=404))
        with pytest.raises(MediaFetchError, match="HTTP 404"):
            fetcher().fetch(SAH)

    def test_a_network_error_is_translated(self, fetcher, monkeypatch):
        def fake_get(url, **kwargs):
            raise httpx.ConnectError("putus")

        monkeypatch.setattr(media_fetcher.httpx, "get", fake_get)
        with pytest.raises(MediaFetchError, match="Gagal mengunduh"):
            fetcher().fetch(SAH)

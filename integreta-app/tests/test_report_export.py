"""Test pembentukan laporan dan pengirimannya.

Yang dijaga di sini terutama satu hal: ekspor TIDAK BOLEH pernah menghasilkan
a report silently cut short. Better to stop with a clear message - a half
report is indistinguishable from a whole one to whoever reads it.
"""

from datetime import datetime, timezone

import pytest

from app.adapter.report import ReportError
from app.adapter.postgres import export_repository
from app.core.usecase import report_export
from app.core.usecase.report_export import (
    TABS,
    ReportExportUseCase,
    Tab,
    _number,
    _answers_cell,
    _text,
    _timestamp,
)


class TestFormatting:
    def test_timestamps_use_the_report_timezone(self):
        # Stored in UTC, read by people working in WIB.
        utc = datetime(2026, 12, 25, 9, 56, 33, tzinfo=timezone.utc)
        assert _timestamp(utc, "Asia/Jakarta") == "2026-12-25 16:56:33"

    def test_a_missing_timestamp_becomes_an_empty_cell(self):
        assert _timestamp(None, "Asia/Jakarta") == ""

    def test_setiap_tenant_memakai_zonanya_sendiri(self):
        """Zonanya dioper, bukan state modul.

        Sebelumnya ada use_timezone() yang menyetel variabel global proses,
        jadi tenant TERAKHIR yang dirakit menentukan zona waktu laporan semua
        tenant. Dua pemanggilan berurutan di bawah ini akan menghasilkan jam
        yang sama kalau globalnya kembali."""
        utc = datetime(2026, 12, 25, 9, 56, 33, tzinfo=timezone.utc)
        assert _timestamp(utc, "Asia/Jakarta") == "2026-12-25 16:56:33"
        assert _timestamp(utc, "Asia/Jayapura") == "2026-12-25 18:56:33"
        assert _timestamp(utc, "UTC") == "2026-12-25 09:56:33"

    def test_zona_kosong_jatuh_ke_bawaan(self):
        utc = datetime(2026, 12, 25, 9, 56, 33, tzinfo=timezone.utc)
        assert _timestamp(utc, "") == "2026-12-25 16:56:33"

    def test_booleans_read_as_words(self):
        assert (_text(True), _text(False)) == ("ya", "tidak")

    def test_similarity_is_rounded(self):
        # 0.38056234 bukan ketelitian, cuma kebisingan.
        assert _number(0.38056234) == "0.3806"
        assert _number(None) == ""

    def test_lesson_answers_become_one_sorted_cell(self):
        # The keys differ between lessons, so they cannot be fixed columns.
        assert _answers_cell({"b": "2", "a": "1"}) == "a=1; b=2"
        assert _answers_cell(None) == ""


class TestSheetShape:
    """Jumlah kolom tiap row HARUS sama dengan count header.

    Kalau meleset, kolom laporan bergeser diam-diam: nilai jatuh ke bawah
    the wrong heading, and the reader has no way to tell. Better to find out
    in a test."""

    KOLOM = {
        "HR_Sessions": export_repository._SESSION_COLUMNS,
        "HR_Questions": export_repository._QUESTION_COLUMNS,
        "Lesson_Attempts": export_repository._LESSON_COLUMNS,
    }

    @pytest.mark.parametrize("tab_name", sorted(TABS))
    def test_row_width_matches_the_header(self, tab_name):
        empty = dict.fromkeys(self.KOLOM[tab_name])
        assert len(TABS[tab_name].row(empty, "Asia/Jakarta")) == len(TABS[tab_name].header)

    @pytest.mark.parametrize("tab_name", sorted(TABS))
    def test_an_empty_row_does_not_raise(self, tab_name):
        empty = dict.fromkeys(self.KOLOM[tab_name])
        assert all(isinstance(sel, str) for sel in TABS[tab_name].row(empty, "Asia/Jakarta"))


class FakeExporter:
    name = "uji"

    def __init__(self):
        self.sent = []

    def replace_tab(self, tab, header, rows):
        self.sent.append((tab, header, rows))
        return len(rows)


class FakeReportQuery:
    """Sumber data laporan. Disuntikkan lewat port, jadi seluruh pembentukan
    laporan bisa diuji tanpa Postgres."""

    def __init__(self, row: int = 3):
        self.row = row

    def load(self, limit):
        return [{"n": i} for i in range(min(self.row, limit))]

    hr_sessions_for_export = hr_questions_for_export = lesson_attempts_for_export = load


class FakeHrSessionLog:
    def __init__(self):
        self.swept = 0

    def close_stale_hr_sessions(self, ttl_seconds):
        self.swept += 1
        return 0


@pytest.fixture
def export_harness(monkeypatch):
    """Satu tab uji berisi tiga row, dengan destination ekspor pencatat."""
    monkeypatch.setattr(
        report_export, "TABS",
        {"UJI": Tab(
            name="UJI", header=["N"],
            load=lambda q, limit: q.load(limit),
            row=lambda r, tz: [_text(r["n"])],
        )},
    )
    queries, destination, hr_log = FakeReportQuery(), FakeExporter(), FakeHrSessionLog()

    class Assembled:
        def __init__(self):
            self.queries = queries
            self.destination = destination
            self.hr_log = hr_log

        @property
        def sent(self):
            return destination.sent

        @property
        def swept(self):
            return hr_log.swept

        def usecase(self, max_rows=5000):
            return ReportExportUseCase(
                queries=queries, exporter=destination, hr_log=hr_log, max_rows=max_rows
            )

    return Assembled()


class TestExport:
    def test_sends_the_sheet_and_reports_the_count(self, export_harness):
        result = export_harness.usecase().export()
        assert result == {"UJI": 3}
        tab, header, rows = export_harness.sent[0]
        assert (tab, header) == ("UJI", ["N"])
        assert rows == [["0"], ["1"], ["2"]]

    def test_stale_sessions_are_swept_first(self, export_harness):
        # An expired Redis session tells nobody. Without this sweep the
        # duration column in the report means nothing.
        export_harness.usecase().export()
        assert export_harness.swept == 1

    def test_an_unknown_sheet_is_refused_before_sending(self, export_harness):
        with pytest.raises(ValueError, match="Unknown tab"):
            export_harness.usecase().export(["TIDAK_ADA"])
        assert export_harness.sent == []

    def test_data_beyond_the_cap_stops_the_export(self, export_harness):
        export_harness.queries.row = 10
        with pytest.raises(ReportError, match="row cap"):
            export_harness.usecase().export(limit=10)
        # Nothing is sent: a truncated report is more dangerous than an
        # export that stops.
        assert export_harness.sent == []

    def test_running_twice_does_not_duplicate(self, export_harness):
        export_harness.usecase().export()
        export_harness.usecase().export()
        # Both send exactly the same contents - the sheet is replaced, not appended to.
        assert export_harness.sent[0][2] == export_harness.sent[1][2]

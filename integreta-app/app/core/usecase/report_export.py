"""Building the report contents and sending them to an export destination.

The spreadsheet is a READ-ONLY COPY of Postgres, not a place of storage. The
difference matters: an export that fails, is delayed, or runs twice never means
lost or duplicated data - the result always lands back on what the tables say.
The old system wrote straight to a Sheet, and one silent Apps Script error
stopped the recording for days without anyone noticing. This shape rules that
out.

Column headings stay in Indonesian: HR reads the exported file.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from app.core.port import HrSessionLog, ReportError, ReportExporter, ReportQuery

logger = logging.getLogger(__name__)


#: Dipakai kalau tenant tidak menyebut zona waktunya sendiri.
DEFAULT_TIMEZONE = "Asia/Jakarta"


def _timestamp(value: datetime | None, tz: str) -> str:
    """Waktu setempat, tanpa akhiran zona.

    Disimpan dalam UTC, dibaca orang yang bekerja dengan WIB. Mencetak UTC
    mentah membuat setiap pembaca harus mengurangi tujuh jam di kepalanya, dan
    cepat atau lambat ada yang lupa.

    Zonanya dioper, bukan dibaca dari variabel modul. Sebelumnya ada
    `use_timezone()` yang menyetel state global proses, dan artinya tenant
    TERAKHIR yang dirakit menentukan zona waktu laporan semua tenant. Itu belum
    terlihat selama hanya CLI ekspor yang memakainya dan semua klien di
    Asia/Jakarta - tapi superuser yang berpindah-pindah tenant membuatnya hidup,
    dan gejalanya laporan dengan jam yang salah tanpa error di mana pun."""
    if value is None:
        return ""
    return value.astimezone(ZoneInfo(tz or DEFAULT_TIMEZONE)).strftime("%Y-%m-%d %H:%M:%S")


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "ya" if value else "tidak"
    return str(value)


def _number(value: float | None, decimals: int = 4) -> str:
    """Similarity written to a sensible precision. A raw 0.38056234 is not
    accuracy, it is noise - what a reader takes from it is the magnitude."""
    return "" if value is None else f"{value:.{decimals}f}"


def _answers_cell(value: dict | None) -> str:
    """Lesson answers flattened into one readable cell.

    The keys differ between lessons, so they cannot become fixed columns
    without the report breaking every time new material is added."""
    if not value:
        return ""
    return "; ".join(f"{k}={v}" for k, v in sorted(value.items()))


@dataclass(frozen=True)
class Tab:
    """One sheet of the report: its name, its column headings, where the data
    comes from, and how one row is built.

    ``load`` receives the port rather than calling a repository directly - that
    is what lets the whole report shape be tested with invented data."""

    name: str
    header: list[str]
    load: Callable[[ReportQuery, int], list[dict]]
    #: Menerima barisnya DAN zona waktu tenant. Zonanya ikut sebagai argumen
    #: supaya tidak ada satu pun nilai per-tenant yang tersimpan di modul.
    row: Callable[[dict, str], list[str]]


TABS: dict[str, Tab] = {
    "HR_Sessions": Tab(
        name="HR_Sessions",
        header=[
            "ID Sesi", "WhatsApp", "NIK", "Nama", "Mulai", "Selesai",
            "Durasi (detik)", "Jumlah Pertanyaan", "Ditutup Oleh", "Status", "Data Uji",
        ],
        load=lambda q, limit: q.hr_sessions_for_export(limit),
        row=lambda r, tz: [
            _text(r["session_id"]), _text(r["whatsapp"]), _text(r["employee_id"]),
            _text(r["name"]), _timestamp(r["started_at"], tz), _timestamp(r["ended_at"], tz),
            _text(r["duration_seconds"]), _text(r["question_count"]),
            _text(r["ended_by"]), _text(r["status"]), _text(r["is_test"]),
        ],
    ),
    "HR_Questions": Tab(
        name="HR_Questions",
        header=[
            "ID", "ID Sesi", "WhatsApp", "Nama", "Waktu", "Pertanyaan", "Jawaban",
            "Hasil", "Dieskalasi", "Kemiripan", "Model", "Token Prompt",
            "Token Jawaban", "Token Berpikir",
        ],
        load=lambda q, limit: q.hr_questions_for_export(limit),
        row=lambda r, tz: [
            _text(r["id"]), _text(r["session_id"]), _text(r["sender_id"]), _text(r["name"]),
            _timestamp(r["created_at"], tz), _text(r["question"]), _text(r["answer"]),
            _text(r["outcome"]), _text(r["escalated"]), _number(r["top_similarity"]),
            _text(r["model_used"]),
            _text(r["prompt_tokens"]), _text(r["completion_tokens"]),
            _text(r["reasoning_tokens"]),
        ],
    ),
    "Lesson_Attempts": Tab(
        name="Lesson_Attempts",
        header=[
            "ID Attempt", "WhatsApp", "NIK", "Nama", "Lesson", "Hari", "Status",
            "Mulai", "Selesai", "Langkah Terakhir", "Jawaban", "Data Uji",
        ],
        load=lambda q, limit: q.lesson_attempts_for_export(limit),
        row=lambda r, tz: [
            _text(r["attempt_id"]), _text(r["whatsapp"]), _text(r["employee_id"]),
            _text(r["name"]), _text(r["lesson_id"]), _text(r["day"]), _text(r["status"]),
            _timestamp(r["started_at"], tz), _timestamp(r["completed_at"], tz), _text(r["current_step"]),
            _answers_cell(r["answers"]), _text(r["is_test"]),
        ],
    ),
}


class ReportExportUseCase:
    def __init__(
        self,
        *,
        queries: ReportQuery,
        exporter: ReportExporter,
        hr_log: HrSessionLog,
        max_rows: int = 5000,
        session_ttl_seconds: int = 1800,
        timezone: str = DEFAULT_TIMEZONE,
    ) -> None:
        self._queries = queries
        self._exporter = exporter
        self._hr_log = hr_log
        self._max_rows = max_rows
        self._session_ttl_seconds = session_ttl_seconds
        self._timezone = timezone or DEFAULT_TIMEZONE

    def build_rows(self, tab: Tab, limit: int) -> list[list[str]]:
        """Read one tab's data and turn it into text rows.

        Separated from sending so the shape of the report can be inspected and
        tested with no export destination at all."""
        return [tab.row(r, self._timezone) for r in tab.load(self._queries, limit)]

    def export(
        self, tab_names: list[str] | None = None, *, limit: int | None = None
    ) -> dict[str, int]:
        """Replace the report tabs with the current state of Postgres.

        Stale sessions are closed first - an expired Redis session tells nobody,
        and without that sweep the duration column in the report means nothing.

        :returns: the number of rows sent per tab.
        """
        cap = limit or self._max_rows
        selected = tab_names or list(TABS)

        unknown = [n for n in selected if n not in TABS]
        if unknown:
            raise ValueError(f"Unknown tab: {unknown}. Choose from: {sorted(TABS)}")

        self._hr_log.close_stale_hr_sessions(self._session_ttl_seconds)

        sent: dict[str, int] = {}
        for n in selected:
            tab = TABS[n]
            rows = self.build_rows(tab, cap)
            if len(rows) >= cap:
                raise ReportError(
                    f"Tab '{n}' hit the {cap}-row cap. Raise REPORT_MAX_ROWS or move "
                    f"the report to the dashboard - a report silently cut short is "
                    f"more dangerous than an export that stops."
                )
            sent[n] = self._exporter.replace_tab(tab.name, tab.header, rows)
        logger.info("Export finished | destination=%s | %s", self._exporter.name, sent)
        return sent

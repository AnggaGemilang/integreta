"""Exporting the reports into one Excel file on this machine.

Chosen as the default because it needs no account, key, token or connection to
any service: the result is a single .xlsx that can be opened directly, sent over
WhatsApp or email, or dragged into Google Sheets if it has to be shared online.

One file holds every sheet, and each sheet is replaced whole - running the
export ten times produces a file matching Postgres, not one with its rows
multiplied.
"""

import logging
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from app.infra.config import get_settings
from app.core.port import ReportError

logger = logging.getLogger(__name__)

name = "excel"

# Columns written as NUMBERS so they can be summed and sorted in Excel,
# matched by their heading. Everything else deliberately stays text - a
# WhatsApp number turned into a number shows up as 6.28319E+12 and loses its
# leading zero, which means the number is broken.
_NUMERIC_COLUMNS = frozenset({
    "ID", "Hari", "Durasi (detik)", "Jumlah Pertanyaan", "Kemiripan",
    "Token Prompt", "Token Jawaban", "Token Berpikir",
})

_MIN_WIDTH = 10
_MAX_WIDTH = 60

#: Set by the CLI through --out. Empty means use REPORT_EXCEL_PATH from .env.
_output_override: str | None = None


def set_output(path: str | None) -> None:
    """Change the target file for this process only."""
    global _output_override
    _output_override = path


def output_path() -> Path:
    settings = get_settings()
    return Path(_output_override or settings.report_excel_path).expanduser()


def _number_or_text(judul: str, nilai: str):
    if judul not in _NUMERIC_COLUMNS or nilai == "":
        return nilai
    try:
        return int(nilai) if nilai.lstrip("-").isdigit() else float(nilai)
    except ValueError:
        # Content that does not read as a number is written as-is - better it
        # look odd than disappear.
        return nilai


def replace_tab(tab: str, header: list[str], rows: list[list[str]]) -> int:
    berkas = output_path()
    try:
        berkas.parent.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ReportError(f"tidak bisa membuat folder '{berkas.parent}': {e}") from e

    try:
        # An existing file is opened rather than overwritten: each sheet is
        # exported in its own call, and rewriting the whole file every time
        # would leave only one sheet behind.
        wb = load_workbook(berkas) if berkas.exists() else Workbook()
        if "Sheet" in wb.sheetnames and wb["Sheet"].max_row == 1 and wb["Sheet"].max_column == 1:
            del wb["Sheet"]  # lembar kosong bawaan Workbook()

        if tab in wb.sheetnames:
            del wb[tab]
        ws = wb.create_sheet(tab)

        ws.append(header)
        for baris in rows:
            ws.append([_number_or_text(j, n) for j, n in zip(header, baris)])

        _tidy(ws, header, rows)
        wb.save(berkas)
    except ReportError:
        raise
    except Exception as e:
        raise ReportError(f"gagal menulis '{berkas}' untuk tab '{tab}': {e}") from e

    logger.info("Tab ditulis ke Excel | berkas=%s | tab=%s | baris=%d", berkas, tab, len(rows))
    return len(rows)


def _tidy(ws, header: list[str], rows: list[list[str]]) -> None:
    """Bold headings, a frozen header row, filters on, sensible column widths.
    This report is read by people, not machines."""
    for sel in ws[1]:
        sel.font = Font(bold=True)
        sel.alignment = Alignment(vertical="center")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(header))}{len(rows) + 1}"

    for i, judul in enumerate(header, start=1):
        terpanjang = max(
            [len(judul)] + [len(str(b[i - 1])) for b in rows[:200] if len(b) >= i]
        )
        ws.column_dimensions[get_column_letter(i)].width = min(
            max(terpanjang + 2, _MIN_WIDTH), _MAX_WIDTH
        )

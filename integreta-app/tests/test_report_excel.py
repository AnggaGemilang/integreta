"""Tests for exporting to an Excel file.

What is guarded here: running the export repeatedly must produce the same file,
not one with its rows multiplied; and a WhatsApp number must survive intact as
text.
"""

import pytest
from openpyxl import load_workbook

from app.adapter.report import xlsx
from app.core.port import ReportError

HEADER = ["ID", "WhatsApp", "Nama", "Durasi (detik)", "Kemiripan"]
BARIS = [
    ["1", "6283195008217", "Deipan", "95", "0.3806"],
    ["2", "081234567890", "Sari", "12", ""],
]


@pytest.fixture
def report_file(tmp_path):
    destination = tmp_path / "laporan.xlsx"
    xlsx.set_output(str(destination))
    yield destination
    xlsx.set_output(None)


class TestWritingTheFile:
    def test_the_file_and_sheet_are_created(self, report_file):
        assert xlsx.replace_tab("HR_Sessions", HEADER, BARIS) == 2
        wb = load_workbook(report_file)
        assert wb.sheetnames == ["HR_Sessions"]
        assert wb["HR_Sessions"].max_row == 3  # judul + 2 row

    def test_the_folder_is_created_when_missing(self, tmp_path):
        xlsx.set_output(str(tmp_path / "belum" / "ada" / "laporan.xlsx"))
        try:
            xlsx.replace_tab("HR_Sessions", HEADER, BARIS)
            assert (tmp_path / "belum" / "ada" / "laporan.xlsx").exists()
        finally:
            xlsx.set_output(None)

    def test_the_default_empty_sheet_is_removed(self, report_file):
        # Workbook() selalu lahir dengan lembar "Sheet" - kalau dibiarkan,
        # the report would carry one confusing empty sheet.
        xlsx.replace_tab("HR_Sessions", HEADER, BARIS)
        assert "Sheet" not in load_workbook(report_file).sheetnames

    def test_several_sheets_side_by_side(self, report_file):
        # Tiap tab diekspor lewat panggilan terpisah. Kalau berkasnya ditimpa
        # every time, only the last sheet would survive.
        xlsx.replace_tab("HR_Sessions", HEADER, BARIS)
        xlsx.replace_tab("HR_Questions", HEADER, BARIS)
        assert load_workbook(report_file).sheetnames == ["HR_Sessions", "HR_Questions"]


class TestRepeatedRuns:
    def test_running_twice_does_not_duplicate_rows(self, report_file):
        xlsx.replace_tab("HR_Sessions", HEADER, BARIS)
        xlsx.replace_tab("HR_Sessions", HEADER, BARIS)
        assert load_workbook(report_file)["HR_Sessions"].max_row == 3

    def test_rows_gone_from_the_database_disappear_too(self, report_file):
        xlsx.replace_tab("HR_Sessions", HEADER, BARIS)
        xlsx.replace_tab("HR_Sessions", HEADER, BARIS[:1])
        ws = load_workbook(report_file)["HR_Sessions"]
        assert ws.max_row == 2


class TestCellTypes:
    def test_a_whatsapp_number_stays_text(self, report_file):
        # Diubah jadi angka, "081234567890" kehilangan nol di depannya dan
        # tampil sebagai 8,12346E+10. Nomornya rusak.
        xlsx.replace_tab("HR_Sessions", HEADER, BARIS)
        ws = load_workbook(report_file)["HR_Sessions"]
        assert ws.cell(row=3, column=2).value == "081234567890"

    def test_numeric_columns_can_be_summed(self, report_file):
        xlsx.replace_tab("HR_Sessions", HEADER, BARIS)
        ws = load_workbook(report_file)["HR_Sessions"]
        assert ws.cell(row=2, column=4).value == 95
        assert ws.cell(row=2, column=5).value == pytest.approx(0.3806)

    def test_an_empty_cell_does_not_become_zero(self, report_file):
        # A missing similarity does not mean the similarity was zero.
        xlsx.replace_tab("HR_Sessions", HEADER, BARIS)
        ws = load_workbook(report_file)["HR_Sessions"]
        assert ws.cell(row=3, column=5).value in (None, "")


class TestFailures:
    def test_an_unwritable_target_gives_a_clear_message(self, tmp_path):
        # A folder whose name is already taken by a file.
        penghalang = tmp_path / "penghalang"
        penghalang.write_text("bukan folder")
        xlsx.set_output(str(penghalang / "laporan.xlsx"))
        try:
            with pytest.raises(ReportError):
                xlsx.replace_tab("HR_Sessions", HEADER, BARIS)
        finally:
            xlsx.set_output(None)

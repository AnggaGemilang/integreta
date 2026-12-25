"""Tests for app/core/domain/whatsapp_format.py.

Every case here comes from a real defect seen in the Botpress system in
production, not an invented one.
"""

import pytest

from app.core.domain.whatsapp_format import (
    CLOSING_SENTENCE,
    collapse_blank_lines,
    ensure_trailing_paragraph,
    normalize_whatsapp,
    replace_dashes,
    split_paragraph_before,
    strip_markdown_headings,
    to_single_asterisk_bold,
    truncate,
)


class TestBold:
    def test_double_asterisk_becomes_single(self):
        assert to_single_asterisk_bold("**tebal**") == "*tebal*"

    def test_single_asterisk_is_left_alone(self):
        assert to_single_asterisk_bold("*tebal*") == "*tebal*"

    def test_several_occurrences(self):
        assert to_single_asterisk_bold("**a** dan **b**") == "*a* dan *b*"

    def test_nested_asterisks_are_tidied(self):
        assert to_single_asterisk_bold("****x****") == "*x*"

    def test_spanning_lines(self):
        assert to_single_asterisk_bold("**row satu\nbaris dua**") == "*row satu\nbaris dua*"

    def test_unpaired_asterisk_is_left_alone(self):
        assert to_single_asterisk_bold("2 ** 3 = 8") == "2 ** 3 = 8"


class TestDashes:
    @pytest.mark.parametrize("raw", ["a — b", "a – b"])
    def test_em_and_en_dash_become_hyphens(self, raw):
        assert replace_dashes(raw) == "a - b"

    def test_plain_hyphen_is_left_alone(self):
        assert replace_dashes("a - b") == "a - b"


class TestBlankLines:
    def test_at_most_one_blank_line(self):
        assert collapse_blank_lines("a\n\n\n\nb") == "a\n\nb"

    def test_whitespace_only_line_counts_as_blank(self):
        # WhatsApp does not read a whitespace-only line as a paragraph break.
        assert collapse_blank_lines("a\n   \nb") == "a\n\nb"

    def test_trailing_spaces_are_dropped(self):
        assert collapse_blank_lines("a   \nb") == "a\nb"

    def test_never_ends_with_a_blank_line(self):
        assert collapse_blank_lines("a\n\n\n") == "a"

    def test_crlf_is_normalised(self):
        assert collapse_blank_lines("a\r\n\r\nb") == "a\n\nb"


class TestSourceParagraph:
    def test_source_becomes_its_own_paragraph(self):
        result = split_paragraph_before("Jawabannya begini. Sumber: Pasal 3.10", "Sumber:")
        assert result == "Jawabannya begini.\n\nSumber: Pasal 3.10"

    def test_already_separated_is_left_alone(self):
        text = "Jawabannya begini.\n\nSumber: Pasal 3.10"
        assert split_paragraph_before(text, "Sumber:") == text

    def test_no_marker_means_no_change(self):
        text = "Tidak ada rujukan di sini."
        assert split_paragraph_before(text, "Sumber:") == text

    def test_marker_at_the_start_adds_no_empty_paragraph(self):
        assert split_paragraph_before("Sumber: Pasal 1", "Sumber:") == "Sumber: Pasal 1"


class TestClosing:
    def test_closing_is_added_when_missing(self):
        result = ensure_trailing_paragraph("Jawaban.", CLOSING_SENTENCE)
        assert result == f"Jawaban.\n\n{CLOSING_SENTENCE}"

    def test_closing_is_not_duplicated(self):
        text = f"Jawaban.\n\n{CLOSING_SENTENCE}"
        assert ensure_trailing_paragraph(text, CLOSING_SENTENCE) == text

    def test_closing_in_the_middle_moves_to_the_end(self):
        text = f"Jawaban. {CLOSING_SENTENCE} Tambahan."
        result = ensure_trailing_paragraph(text, CLOSING_SENTENCE)
        assert result.endswith(CLOSING_SENTENCE)
        assert result.count(CLOSING_SENTENCE) == 1

    def test_empty_text_leaves_only_the_closing(self):
        assert ensure_trailing_paragraph("   ", CLOSING_SENTENCE) == CLOSING_SENTENCE


class TestPipeline:
    def test_combined_case(self):
        mentah = "Plafonnya **Rp900.000** — per tahun.\n\n\n   \nSumber: Pasal 3.10"
        assert normalize_whatsapp(mentah, closing=CLOSING_SENTENCE) == (
            "Plafonnya *Rp900.000* - per tahun.\n"
            "\n"
            "Sumber: Pasal 3.10\n"
            "\n"
            f"{CLOSING_SENTENCE}"
        )

    def test_system_message_has_no_closing(self):
        # The greeting and "number not registered" must not get a closing.
        result = normalize_whatsapp("Nomor kamu belum terdaftar.", closing=None)
        assert result == "Nomor kamu belum terdaftar."

    def test_result_never_has_a_double_blank_line(self):
        mentah = "a\n\n\nb\n\n\n\nSumber: x"
        result = normalize_whatsapp(mentah, closing=CLOSING_SENTENCE)
        assert "\n\n\n" not in result

    def test_result_never_uses_double_asterisks(self):
        result = normalize_whatsapp("**a** **b**", closing=CLOSING_SENTENCE)
        assert "**" not in result

    def test_idempotent(self):
        mentah = "Jawab **ini** — ya.\n\nSumber: Pasal 1"
        sekali = normalize_whatsapp(mentah, closing=CLOSING_SENTENCE)
        assert normalize_whatsapp(sekali, closing=CLOSING_SENTENCE) == sekali


class TestHeadings:
    def test_hashes_are_dropped(self):
        assert strip_markdown_headings("## Judul") == "Judul"

    def test_every_heading_level(self):
        assert strip_markdown_headings("###### Enam") == "Enam"

    def test_hash_mid_line_is_left_alone(self):
        assert strip_markdown_headings("lihat #1 di daftar") == "lihat #1 di daftar"

    def test_can_be_turned_off_in_the_pipeline(self):
        assert normalize_whatsapp("## Judul", strip_headings=False) == "## Judul"


class TestTruncate:
    def test_zero_means_no_limit(self):
        text = "a" * 500
        assert truncate(text, 0) == text

    def test_shorter_than_the_cap_is_untouched(self):
        assert truncate("abc", 10) == "abc"

    def test_cut_with_an_ellipsis(self):
        result = truncate("abcdefghij", 5)
        assert result.endswith("…")
        assert len(result) <= 5

    def test_pipeline_cuts_after_tidying(self):
        # The character cap must count the final text, not the raw text that
        # still holds ** and surplus blank lines.
        result = normalize_whatsapp("**a**\n\n\n\nbbbb", max_chars=8)
        assert len(result) <= 8


class TestConfigurableBoldChar:
    def test_uses_a_different_character(self):
        assert to_single_asterisk_bold("**x**", bold_char="_") == "_x_"

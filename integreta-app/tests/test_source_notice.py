"""Tests for the sample-document notice.

The marker in the document title does reach the model as part of the context,
but in real testing the model dropped it and wrote citations as if quoting an
official rule. Since an employee could act on an invented figure, the notice is
added in code - and pinned down by these tests.
"""

import pytest

from app.core.domain.chat import RetrievedChunk
from app.core.domain.source_notice import (
    DEMO_NOTICE,
    append_demo_notice,
    has_demo_source,
)


def chunk(title: str) -> RetrievedChunk:
    return RetrievedChunk(document_title=title, content="isi", similarity=0.9)


ASLI = chunk("SE-006 Penetapan Jam Kerja pada Bulan Ramadhan 1447H")
CONTOH = chunk("[CONTOH FIKTIF] Peraturan Kepegawaian PT Integreta Nusantara v1.0")


class TestDetection:
    def test_all_documents_are_real(self):
        assert has_demo_source([ASLI, ASLI]) is False

    def test_one_sample_document_is_enough(self):
        assert has_demo_source([ASLI, CONTOH]) is True

    def test_no_chunks_at_all(self):
        assert has_demo_source([]) is False


class TestNotice:
    def test_added_when_the_source_is_a_sample(self):
        result = append_demo_notice("Plafonnya Rp900.000.", [CONTOH])
        assert result.endswith(DEMO_NOTICE)
        assert result.startswith("Plafonnya Rp900.000.")

    def test_not_added_for_real_documents(self):
        assert append_demo_notice("Jam kerja 08.00-16.00.", [ASLI]) == "Jam kerja 08.00-16.00."

    def test_added_even_if_only_one_source_is_a_sample(self):
        # A mixture is the most dangerous case - the reader cannot tell which
        # part came from the invented document.
        assert DEMO_NOTICE in append_demo_notice("Jawaban.", [ASLI, CONTOH])

    def test_becomes_its_own_paragraph(self):
        result = append_demo_notice("Jawaban.", [CONTOH])
        assert f"Jawaban.\n\n{DEMO_NOTICE}" == result

    def test_not_duplicated_when_the_model_wrote_it(self):
        awal = f"Jawaban.\n\n{DEMO_NOTICE}"
        assert append_demo_notice(awal, [CONTOH]) == awal

    def test_trailing_whitespace_is_tidied(self):
        result = append_demo_notice("Jawaban.   \n\n", [CONTOH])
        assert result == f"Jawaban.\n\n{DEMO_NOTICE}"

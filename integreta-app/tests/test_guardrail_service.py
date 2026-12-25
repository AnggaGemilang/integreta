"""Tests for the relevance guardrail.

Its role has changed: from the judge of answered versus escalated, to a plain
cost guard. These tests use similarity scores MEASURED on the real corpus
rather than invented numbers - so if someone raises the threshold again, what
fails is the real case.
"""

import pytest

from app.core.domain.chat import RetrievedChunk
from app.core.domain.guardrail import should_escalate

# Nilai produksi saat ini. Ditulis sebagai konstanta test, bukan dibaca dari
# .env - test ini menguji aturannya, bukan isi report_file konfigurasi.
AMBANG = 0.15


def chunk(similarity: float) -> RetrievedChunk:
    return RetrievedChunk(document_title="d", content="isi", similarity=similarity)


class TestMeasuredCases:
    """The scores below were measured on the real 50-chunk corpus, 25 Dec 2026."""

    @pytest.mark.parametrize(
        "score,question",
        [
            (0.190, "plafon mcu"),
            (0.263, "mcu berapa"),
            (0.381, "berapa plafon MCU per tahun"),
            (0.434, "Berapa plafon MCU per tahun?"),
            (0.508, "lembur dibayar berapa"),
            (0.652, "Berapa hari cuti tahunan yang saya dapat?"),
        ],
    )
    def test_valid_question_is_not_stopped(self, score, question):
        # Includes "plafon mcu" at 0.190 - the one that failed at a 0.4 threshold.
        assert should_escalate([chunk(score)], 0.15) is False

    def test_the_old_threshold_killed_short_questions(self):
        # Documents why 0.4 was abandoned.
        assert should_escalate([chunk(0.190)], 0.4) is True


class TestCostGuard:
    def test_no_chunks_is_stopped(self):
        assert should_escalate([], AMBANG) is True

    def test_genuinely_empty_is_stopped(self):
        assert should_escalate([chunk(0.05)], 0.15) is True

    def test_exactly_at_the_threshold_passes(self):
        assert should_escalate([chunk(0.15)], 0.15) is False

    def test_only_the_top_chunk_is_considered(self):
        assert should_escalate([chunk(0.9), chunk(0.01)], 0.15) is False

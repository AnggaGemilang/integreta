"""Tests for judging the outcome of one question.

What is guarded here: an answer saying "the rule is not in the documents" must
NOT be recorded as an answered question. Recorded that way, the dashboard
reports a success rate higher than reality and nobody learns which topics are
still missing their documents.
"""

import pytest

from app.adapter.llm.openrouter_client import FALLBACK_ANSWER
from app.core.domain.answer_outcome import Outcome, classify


class TestCertainStates:
    def test_guardrail_stopped_first(self):
        assert classify("apa pun", escalated=True) is Outcome.ESCALATED

    def test_answer_could_not_be_composed(self):
        assert classify(FALLBACK_ANSWER, escalated=False) is Outcome.FAILED

    @pytest.mark.parametrize("empty", [None, "", "   \n  "])
    def test_empty_answer(self, empty):
        assert classify(empty, escalated=False) is Outcome.FAILED


class TestNoBasis:
    @pytest.mark.parametrize("answer", [
        "Ketentuan mengenai hal itu tidak ditemukan di dokumen yang saya punya.",
        "Maaf, aturannya belum ditemukan. Silakan hubungi tim HR ya.",
        "Hal tersebut tidak diatur dalam dokumen perusahaan.",
        "Besaran itu tidak tercantum di dokumen manapun.",
    ])
    def test_recognised(self, answer):
        assert classify(answer, escalated=False) is Outcome.NO_BASIS


class TestAnswered:
    def test_answer_with_a_citation(self):
        answer = "Cuti tahunan 12 hari.\n\nSumber: \"...\" (SE-001 Pasal 3)"
        assert classify(answer, escalated=False) is Outcome.ANSWERED

    def test_citation_beats_a_phrase_inside_it(self):
        # An answer that cites the main rule but mentions one small missing
        # detail is still an ANSWERED question.
        answer = (
            "Lembur dihitung Rp 25.000 per clock.\n\n"
            "Aturan pembulatannya belum ditemukan, jadi saya hitung eksak.\n\n"
            "Sumber: \"...\" (Memorandum 001-M-IOT)"
        )
        assert classify(answer, escalated=False) is Outcome.ANSWERED

    def test_plain_answer_without_a_citation(self):
        assert classify("Jam kerja mulai 08.00.", escalated=False) is Outcome.ANSWERED

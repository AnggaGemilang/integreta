"""Tests for app/core/domain/keyword_router.py."""

import pytest

from app.core.domain.keyword_router import (
    Command,
    Intent,
    SessionMode,
    classify,
    normalize,
    route,
)


class TestNormalize:
    def test_outer_whitespace_is_dropped(self):
        assert normalize("  lanjut  ") == "LANJUT"

    def test_inner_whitespace_is_collapsed(self):
        assert normalize("tanya   hr") == "TANYA HR"

    def test_newline_counts_as_whitespace(self):
        assert normalize("tanya\nhr") == "TANYA HR"


class TestClassify:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("MULAI", Command.MULAI),
            ("mulai", Command.MULAI),
            (" Lanjut ", Command.LANJUT),
            ("a", Command.A),
            ("SIMPAN", Command.SIMPAN),
            ("sudah", Command.SUDAH),
            ("adaptif", Command.ADAPTIF),
            ("tanya hr", Command.TANYA_HR),
            ("1", Command.SATU),
        ],
    )
    def test_keyword_is_recognised(self, raw, expected):
        assert classify(raw) is expected

    @pytest.mark.parametrize(
        "raw",
        [
            "",
            "   ",
            "Aku mau tanya soal cuti",   # starts with A, but is not the answer A
            "lanjutkan",                  # not exactly LANJUT
            "tanya hr dong",              # has an extra word
            "11",
            "berapa plafon MCU?",
        ],
    )
    def test_not_a_keyword(self, raw):
        assert classify(raw) is None

    def test_halo_is_no_longer_a_keyword(self):
        # HALO was removed on 13 Dec 2026; MULAI replaced it.
        assert classify("HALO") is None


class TestRouteWithoutSession:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("MULAI", Intent.START_LESSON),
            ("ADAPTIF", Intent.START_ADAPTIVE),
            ("TANYA HR", Intent.START_HR),
        ],
    )
    def test_opening_keywords(self, raw, expected):
        assert route(raw, SessionMode.NONE) is expected

    @pytest.mark.parametrize("raw", ["halo", "berapa plafon MCU?", "LANJUT", "SUDAH"])
    def test_everything_else_gets_a_hint(self, raw):
        # Must not be ignored - the user has to learn how to start.
        assert route(raw, SessionMode.NONE) is Intent.NO_SESSION_HINT

    def test_opening_message_is_not_a_rag_question(self):
        assert route("TANYA HR", SessionMode.NONE) is not Intent.HR_QUESTION


class TestRouteInHrSession:
    def test_sudah_ends_the_session(self):
        assert route("SUDAH", SessionMode.HR) is Intent.END_HR

    def test_an_ordinary_question(self):
        assert route("Berapa plafon MCU?", SessionMode.HR) is Intent.HR_QUESTION

    def test_lesson_keywords_stay_questions(self):
        # Inside an HR session, LANJUT is not a lesson command.
        assert route("LANJUT", SessionMode.HR) is Intent.HR_QUESTION

    def test_mulai_switches_to_the_lesson(self):
        # A participant who forgot to type SUDAH must not get a RAG answer
        # about the word "MULAI" - the lesson would never start.
        assert route("MULAI", SessionMode.HR) is Intent.START_LESSON


class TestRouteInLesson:
    @pytest.mark.parametrize("raw", ["LANJUT", "A", "B", "C", "SIMPAN", "1"])
    def test_lesson_steps(self, raw):
        assert route(raw, SessionMode.LESSON) is Intent.LESSON_STEP

    def test_simpan_is_never_ignored(self):
        # Regression: SIMPAN was once dropped by the Worker and never answered.
        assert route("SIMPAN", SessionMode.LESSON) is not Intent.IGNORE

    def test_mulai_starts_over(self):
        assert route("MULAI", SessionMode.LESSON) is Intent.START_LESSON

    def test_free_text_goes_to_the_lesson_engine(self):
        # Not ignored: only the lesson engine knows what this step waits for.
        # The free-text answers of Lesson 2 take the same route, and a wrong
        # answer must trigger a retry message rather than silence.
        assert route("kenapa begitu?", SessionMode.LESSON) is Intent.LESSON_STEP

    def test_tanya_hr_interrupts_the_lesson(self):
        assert route("TANYA HR", SessionMode.LESSON) is Intent.START_HR

    def test_adaptif_is_not_a_lesson_answer(self):
        assert route("ADAPTIF", SessionMode.LESSON) is Intent.START_ADAPTIVE


class TestRouteInAdaptive:
    def test_free_text_becomes_an_answer(self):
        assert route("Pak, panennya gimana?", SessionMode.ADAPTIVE) is Intent.ADAPTIVE_ANSWER

    def test_lanjut_becomes_a_step(self):
        assert route("LANJUT", SessionMode.ADAPTIVE) is Intent.LESSON_STEP

    def test_adaptif_starts_over(self):
        assert route("ADAPTIF", SessionMode.ADAPTIVE) is Intent.START_ADAPTIVE


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError):
        route("apa saja", "bukan-mode")


class TestVoiceNoteSubmit:
    """Alur voice note: transkrip ditahan, pengguna konfirmasi dengan KIRIM.

    Ditemukan dari riwayat chat Green API 15 Des 2026:
    "Jawaban dari voice note masih menunggu. Ketik KIRIM atau tuli..."
    """

    def test_kirim_is_recognised_as_a_keyword(self):
        assert classify("kirim") is Command.KIRIM

    @pytest.mark.parametrize(
        "mode",
        [SessionMode.HR, SessionMode.LESSON, SessionMode.ADAPTIVE],
    )
    def test_kirim_submits_the_held_transcript(self, mode):
        assert (
            route("KIRIM", mode, has_pending_transcript=True)
            is Intent.SUBMIT_TRANSCRIPT
        )

    def test_without_a_held_transcript_kirim_gets_a_hint(self):
        assert route("KIRIM", SessionMode.HR) is Intent.NOTHING_TO_SUBMIT
        assert route("KIRIM", SessionMode.LESSON) is Intent.NOTHING_TO_SUBMIT

    def test_outside_a_session_kirim_still_gets_a_hint(self):
        assert (
            route("KIRIM", SessionMode.NONE, has_pending_transcript=True)
            is Intent.NO_SESSION_HINT
        )

    def test_other_keywords_are_unaffected_by_a_held_transcript(self):
        assert (
            route("SUDAH", SessionMode.HR, has_pending_transcript=True)
            is Intent.END_HR
        )

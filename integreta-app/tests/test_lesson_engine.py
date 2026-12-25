"""Tests for the lesson engine.

The engine is pure - no Redis, no Postgres, no WhatsApp - so every branch can
be exercised quickly. Wiring it to the outside world is tested separately.
"""

from pathlib import Path

import pytest

from app.core.domain.lesson import Lesson
from app.core.domain.lesson_content import load_lesson
from app.core.domain.lesson_engine import LessonEngineError, answer, start

LESSON_NYATA = Path(__file__).resolve().parent.parent / "content" / "lessons" / "lesson_01.json"


def build(steps, start_id="a") -> Lesson:
    return Lesson.model_validate(
        {"lesson_id": "L", "title": "T", "trigger": "MULAI", "start": start_id, "steps": steps}
    )


TEKS = {"type": "text", "text": "isi"}


class TestStart:
    def test_sends_the_first_step_messages(self):
        l = build([{"id": "a", "send": [TEKS], "expect": {"kind": "keyword", "keyword": "OK"}, "next": "b"},
                  {"id": "b", "send": [TEKS]}])
        h = start(l)
        assert len(h.messages) == 1
        assert h.next_step == "a"
        assert h.finished is False

    def test_steps_without_a_capture_are_chained(self):
        # Beberapa step berurutan terkirim sekaligus dalam satu giliran.
        l = build([{"id": "a", "send": [TEKS], "next": "b"},
                  {"id": "b", "send": [TEKS], "next": "c"},
                  {"id": "c", "send": [TEKS], "expect": {"kind": "keyword", "keyword": "OK"}, "next": "c"}])
        h = start(l)
        assert len(h.messages) == 3
        assert h.next_step == "c"

    def test_a_lesson_with_no_capture_finishes_at_once(self):
        l = build([{"id": "a", "send": [TEKS]}])
        h = start(l)
        assert h.finished is True
        assert h.next_step is None


class TestAnswers:
    def _choice_lesson(self):
        return build([
            {"id": "a", "send": [TEKS],
             "expect": {"kind": "choice", "options": ["A", "B"], "store_as": "q1",
                        "retry_message": "Ketik *A* atau *B* ya."},
             "branch": {"A": "fa", "B": "fb", "*": "fx"}},
            {"id": "fa", "send": [TEKS]},
            {"id": "fb", "send": [TEKS]},
            {"id": "fx", "send": [TEKS]},
        ])

    @pytest.mark.parametrize("masukan,destination", [("A", "fa"), ("a", "fa"), ("  b  ", "fb")])
    def test_choices_ignore_case_and_spacing(self, masukan, destination):
        l = self._choice_lesson()
        h = answer(l, "a", masukan, {})
        assert h.finished is True
        assert h.answers["q1"] == destination[-1].upper()

    def test_an_answer_outside_the_options_is_retried_first(self):
        l = self._choice_lesson()
        h = answer(l, "a", "C", {})
        assert h.retry is True
        assert h.retry_count == 1
        assert "A" in h.messages[0].text

    def test_after_the_retry_limit_it_takes_the_fallback(self):
        # Without this a participant who keeps mistyping is stuck forever,
        # and the fallback branch is never reached.
        l = self._choice_lesson()
        h = answer(l, "a", "C", {}, retry_count=2)
        assert h.retry is False
        assert h.answers["q1"] == "C"

    def test_without_a_fallback_it_keeps_asking(self):
        # Meneruskan answer tak terbaca tanpa tempat destination merusak alur.
        l = build([{"id": "a", "send": [TEKS],
                   "expect": {"kind": "keyword", "keyword": "OK"}, "next": "b"},
                  {"id": "b", "send": [TEKS]}])
        assert answer(l, "a", "x", {}, retry_count=99).retry is True

    def test_the_answer_is_stored_under_store_as(self):
        assert answer(self._choice_lesson(), "a", "B", {}).answers == {"q1": "B"}

    def test_earlier_answers_are_kept(self):
        l = self._choice_lesson()
        h = answer(l, "a", "B", {"q0": "X"})
        assert h.answers == {"q0": "X", "q1": "B"}


class TestKeywords:
    def _keyword_lesson(self):
        return build([
            {"id": "a", "send": [TEKS],
             "expect": {"kind": "keyword", "keyword": "LANJUT",
                        "retry_message": "Ketik *LANJUT* ya."}, "next": "b"},
            {"id": "b", "send": [TEKS]},
        ])

    @pytest.mark.parametrize("masukan", ["LANJUT", "lanjut", "  Lanjut  "])
    def test_the_keyword_matches(self, masukan):
        assert answer(self._keyword_lesson(), "a", masukan, {}).retry is False

    @pytest.mark.parametrize("masukan", ["lanjutkan", "ya lanjut", "", "   "])
    def test_a_wrong_keyword_asks_again(self, masukan):
        # Pencocokan seluruh message, bukan substring.
        h = answer(self._keyword_lesson(), "a", masukan, {})
        assert h.retry is True
        assert h.next_step == "a"
        assert "LANJUT" in h.messages[0].text

    def test_a_retry_moves_neither_position_nor_answers(self):
        h = answer(self._keyword_lesson(), "a", "ngawur", {"q0": "X"})
        assert h.retry_count == 1
        assert h.next_step == "a"
        assert h.answers == {"q0": "X"}

    def test_default_retry_message_when_none_is_set(self):
        l = build([{"id": "a", "send": [TEKS],
                   "expect": {"kind": "keyword", "keyword": "OK"}, "next": "a"}])
        assert "belum terbaca" in answer(l, "a", "x", {}).messages[0].text


class TestBrokenDefinitions:
    def test_step_does_not_exist(self):
        l = build([{"id": "a", "send": [TEKS]}])
        with pytest.raises(LessonEngineError, match="is not in lesson"):
            answer(l, "hantu", "x", {})

    def test_answering_a_step_that_waits_for_nothing(self):
        l = build([{"id": "a", "send": [TEKS]}])
        with pytest.raises(LessonEngineError, match="not waiting for an answer"):
            answer(l, "a", "x", {})

    def test_a_loop_without_a_capture_is_stopped(self):
        # Without a cap the process hangs and the participant gets no reply.
        l = Lesson.model_validate({
            "lesson_id": "L", "title": "T", "trigger": "M", "start": "a",
            "steps": [{"id": "a", "send": [TEKS], "next": "b"},
                      {"id": "b", "send": [TEKS], "next": "a"}],
        })
        with pytest.raises(LessonEngineError, match="loop with no capture"):
            start(l)


class TestRealLesson:
    def test_a_full_run_to_the_end(self):
        l = load_lesson(LESSON_NYATA)
        h = start(l)
        for masukan in ["LANJUT", "B", "LANJUT", "B", "LANJUT", "A", "LANJUT", "B", "SIMPAN"]:
            h = answer(l, h.next_step, masukan, h.answers)
        assert h.finished is True
        assert h.answers == {
            "jawabanQuiz01": "B", "jawabanQuiz02": "B",
            "workflowjawabanSim03": "A", "workflowjawabanSim04": "B",
        }

    def test_a_wrong_answer_midway_does_not_break_progress(self):
        l = load_lesson(LESSON_NYATA)
        h = start(l)
        h = answer(l, h.next_step, "LANJUT", h.answers)
        sebelum = h.next_step
        h = answer(l, h.next_step, "ngawur", h.answers)
        assert h.retry is True and h.next_step == sebelum

    def test_media_is_sent_too(self):
        l = load_lesson(LESSON_NYATA)
        h = answer(l, "INTRO_LESSON_01", "LANJUT", {})
        assert [m.type for m in h.messages] == ["image", "text"]
        assert h.messages[0].url.startswith("https://")

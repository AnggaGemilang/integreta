"""Tests for the lesson definition schema and validator.

This validator replaces the Publish button in Botpress: bad content has to be
rejected while naming the offending step, rather than quietly accepted and
leaving a participant stuck mid-lesson.
"""

import json
from pathlib import Path

import pytest

from app.core.domain.lesson_content import LessonContentError, load_lesson, parse_lesson

LESSON_NYATA = Path(__file__).resolve().parent.parent / "content" / "lessons" / "lesson_01.json"


def lesson(**ubah):
    dasar = {
        "lesson_id": "L", "title": "T", "trigger": "MULAI", "start": "a",
        "steps": [
            {"id": "a", "send": [{"type": "text", "text": "halo"}],
             "expect": {"kind": "keyword", "keyword": "LANJUT"}, "next": "b"},
            {"id": "b", "send": [{"type": "text", "text": "selesai"}]},
        ],
    }
    dasar.update(ubah)
    return dasar


class TestShippedContent:
    def test_lesson_01_extraction_is_valid(self):
        l = load_lesson(LESSON_NYATA)
        assert l.lesson_id == "LESSON_01"
        assert l.trigger == "MULAI"
        assert len(l.steps) == 14

    def test_every_step_is_reachable(self):
        # If the extractor mis-maps a destination, this is what catches it.
        load_lesson(LESSON_NYATA)


class TestFlow:
    def test_a_missing_target_is_rejected(self):
        with pytest.raises(LessonContentError, match="points at 'hantu'"):
            parse_lesson(lesson(steps=[
                {"id": "a", "send": [{"type": "text", "text": "x"}], "next": "hantu"},
            ]))

    def test_a_missing_start_is_rejected(self):
        with pytest.raises(LessonContentError, match="start 'zzz'"):
            parse_lesson(lesson(start="zzz"))

    def test_duplicate_ids_are_rejected(self):
        with pytest.raises(LessonContentError, match="duplicate step ids"):
            parse_lesson(lesson(steps=[
                {"id": "a", "send": [{"type": "text", "text": "x"}], "next": "a"},
                {"id": "a", "send": [{"type": "text", "text": "y"}]},
            ]))

    def test_an_unreachable_step_is_rejected(self):
        # An orphan step is usually editing residue - nobody would ever see it.
        with pytest.raises(LessonContentError, match="never reachable"):
            parse_lesson(lesson(steps=[
                {"id": "a", "send": [{"type": "text", "text": "x"}]},
                {"id": "yatim", "send": [{"type": "text", "text": "y"}]},
            ]))

    def test_waiting_for_an_answer_with_nowhere_to_go_is_rejected(self):
        # Pesertanya akan menjawab lalu menggantung selamanya.
        with pytest.raises(LessonContentError, match="nowhere to go next"):
            parse_lesson(lesson(steps=[
                {"id": "a", "send": [{"type": "text", "text": "x"}],
                 "expect": {"kind": "keyword", "keyword": "LANJUT"}},
            ]))

    def test_a_final_step_may_have_nowhere_to_go(self):
        parse_lesson(lesson())


class TestBranching:
    def test_an_option_without_a_branch_is_rejected(self):
        with pytest.raises(LessonContentError, match="have no branch"):
            parse_lesson(lesson(steps=[
                {"id": "a", "send": [{"type": "text", "text": "x"}],
                 "expect": {"kind": "choice", "options": ["A", "B"]},
                 "branch": {"A": "b", "*": "b"}},
                {"id": "b", "send": [{"type": "text", "text": "y"}]},
            ]))

    def test_a_branch_without_a_fallback_is_rejected(self):
        # Jawaban di luar pilihan akan membuat peserta tersangkut.
        with pytest.raises(LessonContentError, match="without '\\*'"):
            parse_lesson(lesson(steps=[
                {"id": "a", "send": [{"type": "text", "text": "x"}],
                 "expect": {"kind": "choice", "options": ["A", "B"]},
                 "branch": {"A": "b", "B": "b"}},
                {"id": "b", "send": [{"type": "text", "text": "y"}]},
            ]))

    def test_branch_and_next_together_are_rejected(self):
        with pytest.raises(ValueError, match="branch OR next"):
            parse_lesson(lesson(steps=[
                {"id": "a", "send": [{"type": "text", "text": "x"}],
                 "expect": {"kind": "choice", "options": ["A", "B"]},
                 "branch": {"A": "a", "*": "a"}, "next": "a"},
            ]))


class TestSystemKeywordClashes:
    @pytest.mark.parametrize("kata", ["SUDAH", "KIRIM"])
    def test_a_clashing_option_is_rejected(self, kata):
        # The router intercepts that message; it never reaches the lesson.
        with pytest.raises(LessonContentError, match="clash with system"):
            parse_lesson(lesson(steps=[
                {"id": "a", "send": [{"type": "text", "text": "x"}],
                 "expect": {"kind": "choice", "options": ["A", kata]},
                 "branch": {"A": "b", kata: "b", "*": "b"}},
                {"id": "b", "send": [{"type": "text", "text": "y"}]},
            ]))

    @pytest.mark.parametrize("kata", ["SUDAH", "KIRIM"])
    def test_a_clashing_keyword_is_rejected(self, kata):
        # A step waiting on an intercepted word can never be answered, and the
        # lesson becomes unfinishable. For a long time only choice options were
        # checked, so this went unnoticed.
        with pytest.raises(LessonContentError, match="clash with system"):
            parse_lesson(lesson(steps=[
                {"id": "a", "send": [{"type": "text", "text": "x"}],
                 "expect": {"kind": "keyword", "keyword": kata}, "next": "b"},
                {"id": "b", "send": [{"type": "text", "text": "y"}]},
            ]))

    def test_extra_whitespace_does_not_smuggle_a_keyword_through(self):
        # The router normalises before matching, so "tanya  hr" arrives as
        # "TANYA HR" and is intercepted just the same.
        with pytest.raises(LessonContentError, match="clash with system"):
            parse_lesson(
                lesson(steps=[
                    {"id": "a", "send": [{"type": "text", "text": "x"}],
                     "expect": {"kind": "keyword", "keyword": "tanya  hr"}, "next": "b"},
                    {"id": "b", "send": [{"type": "text", "text": "y"}]},
                ]),
                reserved=["TANYA HR"],
            )

    @pytest.mark.parametrize("kata", ["MULAI", "ADAPTIF", "TANYA HR"])
    def test_another_agents_trigger_is_rejected(self, kata):
        """Trigger adalah data sekarang, jadi daftar kata yang disela bukan lagi
        tetapan - ia datang dari agent lain yang aktif di tenant yang sama.

        Tanpa aturan ini, menerbitkan agent B bisa diam-diam membuat satu langkah
        di agent A tidak bisa dijawab selamanya."""
        with pytest.raises(LessonContentError, match="clash with system"):
            parse_lesson(
                lesson(steps=[
                    {"id": "a", "send": [{"type": "text", "text": "x"}],
                     "expect": {"kind": "keyword", "keyword": kata}, "next": "b"},
                    {"id": "b", "send": [{"type": "text", "text": "y"}]},
                ]),
                reserved=[kata],
            )

    def test_a_word_no_agent_claims_is_fine(self):
        # LANJUT dipakai lesson 1 sebagai jawaban langkah. Selama tidak ada
        # agent yang memakainya sebagai trigger, itu sah.
        parse_lesson(
            lesson(steps=[
                {"id": "a", "send": [{"type": "text", "text": "x"}],
                 "expect": {"kind": "keyword", "keyword": "LANJUT"}, "next": "b"},
                {"id": "b", "send": [{"type": "text", "text": "y"}]},
            ]),
            reserved=["MULAI", "ADAPTIF"],
        )


class TestWhatsAppFormatRules:
    def test_double_asterisk_bold_is_rejected(self):
        with pytest.raises(LessonContentError, match="double-asterisk bold"):
            parse_lesson(lesson(steps=[
                {"id": "a", "send": [{"type": "text", "text": "**tebal**"}]},
            ]))

    def test_an_em_dash_is_rejected(self):
        with pytest.raises(LessonContentError, match="dash"):
            parse_lesson(lesson(steps=[
                {"id": "a", "send": [{"type": "text", "text": "a — b"}]},
            ]))

    def test_media_captions_are_checked_too(self):
        with pytest.raises(LessonContentError, match="double-asterisk bold"):
            parse_lesson(lesson(steps=[
                {"id": "a", "send": [{"type": "image", "url": "https://x/y.png", "caption": "**judul**"}]},
            ]))


class TestSchema:
    def test_choice_needs_at_least_two_options(self):
        with pytest.raises(ValueError, match="at least 2 options"):
            parse_lesson(lesson(steps=[
                {"id": "a", "send": [{"type": "text", "text": "x"}],
                 "expect": {"kind": "choice", "options": ["A"]}, "next": "a"},
            ]))

    def test_keyword_needs_a_keyword_field(self):
        with pytest.raises(ValueError, match="needs a keyword field"):
            parse_lesson(lesson(steps=[
                {"id": "a", "send": [{"type": "text", "text": "x"}],
                 "expect": {"kind": "keyword"}, "next": "a"},
            ]))

    def test_an_empty_step_is_rejected(self):
        with pytest.raises(ValueError, match="sends nothing"):
            parse_lesson(lesson(steps=[{"id": "a"}]))


class TestProblemReport:
    def test_every_problem_is_reported_at_once(self):
        # Editor konten biasanya non-teknis - memperbaiki satu per satu menyiksa.
        with pytest.raises(LessonContentError) as exc:
            parse_lesson(lesson(start="hantu", steps=[
                {"id": "a", "send": [{"type": "text", "text": "**x** — y"}]},
            ]))
        message = str(exc.value)
        assert "start 'hantu'" in message
        assert "double-asterisk bold" in message
        assert "dash" in message


class TestRealContentLoads:
    """The shipped content must actually load through the normal path.

    Both of these broke silently during the hexagonal move: the content folder
    was resolved by counting "..", so when this module changed depth the path
    pointed at a folder that does not exist, and load_all() simply reported an
    empty folder. Every lesson disappeared and no test noticed, because the
    other tests pass an explicit directory."""

    def test_content_folder_is_found(self):
        from app.core.domain.lesson_content import CONTENT_DIR

        assert CONTENT_DIR.is_dir(), f"content folder not found at {CONTENT_DIR}"

    def test_every_shipped_lesson_parses(self):
        from app.core.domain.lesson_content import load_all

        lessons = load_all()
        assert set(lessons) >= {"LESSON_01", "LESSON_02"}

    def test_the_shipped_triggers_are_what_the_seed_will_register(self):
        """Berkas JSON ini sekarang data benih, bukan sumber kebenaran runtime.

        scripts/seed_agents.py membacanya lewat load_all() lalu menuliskannya
        sebagai baris agent. Yang dijaga di sini adalah trigger-nya tidak
        berubah diam-diam: mengubahnya berarti mengubah kata yang diketik
        peserta."""
        from app.core.domain.lesson_content import load_all

        by_trigger = {l.trigger: l.lesson_id for l in load_all().values()}
        assert by_trigger["MULAI"] == "LESSON_01"
        assert by_trigger["ADAPTIF"] == "LESSON_02"

"""Test penilai answer bebas.

One rule shapes this whole module: a model failure must never stop the
participant. Failed grading falls back to the default class, failed feedback
falls back to the text in the content file.

A second rule: the prompt is never sent along. It carries the full rubric and
a model answer - leak it once and the exercise is worthless.
"""

import pytest

from app.core.domain.lesson import Classify, GeneratedMessage
from app.core.domain.outgoing_text import FormatRules
from app.core.usecase.lesson_grading import LessonGrader

ATURAN = Classify(
    context="Kasus: presentasi pindah jadwal.",
    classes={
        "relevan": "peserta berusaha menyampaikan situasinya",
        "di_luar_kasus": "peserta membahas hal lain",
    },
    default="relevan",
)

RUBRIK = GeneratedMessage(
    prompt="Nilai jawaban ini dengan rubrik rahasia. Contoh sempurna: ... Jawaban: {{jawaban}}",
    fallback="Terima kasih, jawabanmu sudah tercatat.",
)


class FakeLanguageModel:
    """Model bahasa palsu. Disuntikkan lewat port, bukan ditambal ke modul -
    itu yang membuat test ini tidak perlu tahu penyedia mana yang nyata."""

    def __init__(self):
        self.reply = "relevan"
        self.error = None
        self.prompt = None

    def complete(self, messages, max_tokens=None):
        self.prompt = messages
        if self.error:
            raise self.error
        return self.reply

    def generate_answer(self, question, context_chunks, history):  # unused here
        raise NotImplementedError


@pytest.fixture
def model():
    return FakeLanguageModel()


@pytest.fixture
def grader(model):
    # Tidying is off so what is tested is the reply content, not its format.
    return LessonGrader(llm=model, rules=FormatRules(normalization_enabled=False))


class TestClassification:
    def test_the_class_is_recognised(self, model, grader):
        model.reply = "di_luar_kasus"
        assert grader.classify_answer("apa pun", ATURAN) == "di_luar_kasus"

    @pytest.mark.parametrize("reply", [
        " relevan ", "Relevan", '"relevan"', "relevan.", "Kelasnya adalah relevan",
    ])
    def test_an_inexact_reply_is_still_accepted(self, model, grader, reply):
        # Model kecil sering menambah tanda baca atau menulis key di tengah
        # a sentence. Rejecting all of it would fall back to the default when
        # sudah benar.
        model.reply = reply
        assert grader.classify_answer("apa pun", ATURAN) == "relevan"

    def test_a_model_failure_falls_back_to_the_default(self, model, grader):
        model.error = RuntimeError("penyedia sedang bermasalah")
        assert grader.classify_answer("apa pun", ATURAN) == "relevan"

    @pytest.mark.parametrize("reply", ["entah apa", "", None])
    def test_an_unrecognised_reply_falls_back_to_the_default(self, model, grader, reply):
        model.reply = reply
        assert grader.classify_answer("apa pun", ATURAN) == "relevan"

    def test_the_participant_answer_is_sent_along(self, model, grader):
        grader.classify_answer("Nadia, presentasinya pindah", ATURAN)
        isi = " ".join(m["content"] for m in model.prompt)
        assert "Nadia, presentasinya pindah" in isi
        assert ATURAN.context in isi


class TestFeedback:
    def test_the_answer_is_spliced_into_the_rubric(self, model, grader):
        model.reply = "*Bagus! Skor kamu 2/3*"
        grader.feedback(RUBRIK, "jawaban peserta di sini")
        assert "jawaban peserta di sini" in model.prompt[0]["content"]
        assert "{{jawaban}}" not in model.prompt[0]["content"]

    def test_what_is_sent_is_the_model_output_not_the_prompt(self, model, grader):
        # If the prompt were sent, the participant would read the rubric and
        # answer sempurnanya sekaligus.
        model.reply = "*Bagus! Skor kamu 2/3*"
        message = grader.feedback(RUBRIK, "answer")
        assert message.text == "*Bagus! Skor kamu 2/3*"
        assert "rubrik rahasia" not in message.text

    def test_model_gagal_memakai_teks_cadangan(self, model, grader):
        model.error = RuntimeError("gagal")
        assert grader.feedback(RUBRIK, "answer").text == RUBRIK.fallback

    @pytest.mark.parametrize("reply", ["", "   ", None])
    def test_balasan_kosong_memakai_teks_cadangan(self, model, grader, reply):
        model.reply = reply
        assert grader.feedback(RUBRIK, "answer").text == RUBRIK.fallback

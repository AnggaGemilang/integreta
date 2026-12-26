"""Test penyambungan mesin lesson dengan penyimpanannya.

Mesinnya sendiri sudah diuji terpisah dan murni. Yang diuji di sini adalah
the wiring: what gets written to the attempt table on each turn, and what
happens when lesson content changes while a participant is working through it.

Every repository is replaced by a simple recorder - these tests never touch
Postgres sama sekali.
"""

import pytest

from app.core.domain.lesson_content import parse_lesson
from app.core.domain.outgoing_text import FormatRules
from app.core.usecase.lesson import LessonUseCase

DEFINISI = {
    "lesson_id": "UJI_01",
    "title": "Pelajaran Uji",
    "trigger": "MULAI",
    "day": 1,
    "start": "SAPA",
    "steps": [
        {
            "id": "SAPA",
            "send": [{"type": "text", "text": "Halo. Ketik LANJUT ya."}],
            "expect": {"kind": "keyword", "keyword": "LANJUT"},
            "next": "QUIZ",
        },
        {
            "id": "QUIZ",
            "send": [
                {"type": "image", "url": "https://x.test/quiz.png", "caption": "Soal 1"},
                {"type": "text", "text": "Pilih A atau B."},
            ],
            "expect": {
                "kind": "choice",
                "options": ["A", "B"],
                "store_as": "answer",
                "retry_message": "Jawab A atau B ya.",
            },
            "branch": {"A": "TUTUP", "B": "TUTUP", "*": "TUTUP"},
        },
        {"id": "TUTUP", "send": [{"type": "text", "text": "Selesai. Terima kasih."}]},
    ],
}


@pytest.fixture
def lesson():
    return parse_lesson(DEFINISI)


class FakeAttemptStore:
    """Tabel attempt dalam satu dict di memori."""

    def __init__(self):
        self.started, self.saved, self.completed_rows = [], [], []

    def get_open_attempt(self, whatsapp, lesson_id=None):
        return None

    def start_attempt(self, whatsapp, lesson_id, first_step, employee_id=None,
                      day=None, is_test=False, agent_id=None, agent_version=None):
        self.started.append(
            {"whatsapp": whatsapp, "lesson_id": lesson_id, "first_step": first_step,
             "employee_id": employee_id, "day": day, "is_test": is_test,
             "agent_id": agent_id, "agent_version": agent_version}
        )
        return {"attempt_id": "UJI_01-a", "lesson_id": lesson_id,
                "current_step": first_step, "answers": {}, "retry_count": 0,
                "agent_id": agent_id, "agent_version": agent_version}

    def save_progress(self, attempt_id, current_step, answers, retry_count=0):
        self.saved.append((attempt_id, current_step, answers, retry_count))

    def complete_attempt(self, attempt_id, answers):
        self.completed_rows.append((attempt_id, answers))
        return None


class FakeEmployeeDirectory:
    def __init__(self, employee_id="LEN-007"):
        self.employee_id = employee_id

    def employee_id_for(self, phone_number):
        return self.employee_id

    def is_registered(self, phone_number):
        return True


class FakeAgentCatalog:
    """Hanya setengah "muat config" yang dipakai use case ini.

    Pencarian trigger tidak ada lagi di sini: router yang mencocokkannya, lalu
    mengoper agent-nya ke bawah. Mencarinya dua kali adalah dua peluang untuk
    berselisih."""

    def __init__(self, lesson):
        self._lesson = lesson

    def lesson_at(self, agent_id, version):
        return self._lesson


class FakeGrader:
    """Mesin lesson tidak memanggil LLM; penilai hanya used step
    free-text answers, which this test definition does not contain."""

    def classify_answer(self, answer, rules):
        return rules.default

    def feedback(self, message, answer):
        raise AssertionError("tidak seharusnya dipanggil")


@pytest.fixture
def store(lesson):
    attempts, employees = FakeAttemptStore(), FakeEmployeeDirectory()
    katalog = FakeAgentCatalog(lesson)

    class Assembled:
        def __init__(self):
            self.attempts = attempts
            self.employees = employees
            self.katalog = katalog
            self.lesson = lesson
            self.test_numbers = set()

        @property
        def started(self):
            return attempts.started

        @property
        def saved(self):
            return attempts.saved

        @property
        def completed_rows(self):
            return attempts.completed_rows

        @property
        def usecase(self):
            return LessonUseCase(
                attempts=attempts,
                employees=employees,
                catalog=katalog,
                grader=FakeGrader(),
                # Tidying is off so what is tested is the reply content.
                rules=FormatRules(normalization_enabled=False),
                test_numbers=self.test_numbers,
            )

    return Assembled()


def _attempt(step: str, answers: dict | None = None, retry: int = 0) -> dict:
    # agent_id/agent_version memaku percobaan ini ke versi alur tempat ia
    # dimulai, jadi penunjuk current_step tidak bisa basi karena admin menyimpan.
    return {"attempt_id": "UJI_01-a", "lesson_id": "UJI_01", "current_step": step,
            "answers": answers or {}, "retry_count": retry,
            "agent_id": 7, "agent_version": 1}


class TestStart:
    def test_the_attempt_records_the_step_being_waited_on(self, store):
        result = store.usecase.start("628111", store.lesson)
        assert result.status == "lesson_started"
        # What is recorded is the step that WAITS for an answer, not the first
        # one, which merely sends messages.
        assert store.started[0]["first_step"] == "SAPA"

    def test_the_employee_id_is_recorded_too(self, store):
        # StepResult pelajaran harus tetap menempel pada orangnya walaupun nanti
        # nomornya ganti atau dinonaktifkan.
        store.usecase.start("628111", store.lesson)
        assert store.started[0]["employee_id"] == "LEN-007"

    def test_internal_numbers_are_marked_as_test_data(self, store):
        # Our own trials must not count as participants in the report. Marked
        # when the attempt is created, not filtered at report time.
        store.test_numbers = {"628111"}
        store.usecase.start("628111", store.lesson)
        store.usecase.start("628999", store.lesson)
        assert [d["is_test"] for d in store.started] == [True, False]

    def test_an_unknown_trigger_creates_no_attempt(self, store):
        result = store.usecase.start("628111", None)
        assert result.status == "answered"
        assert store.started == []
        assert "belum tersedia" in result.reply


class TestAnswer:
    def test_position_and_answers_are_stored(self, store):
        result = store.usecase.answer("628111", _attempt("SAPA"), "LANJUT")
        assert result.status == "lesson_step"
        aid, step, answers, retry = store.saved[0]
        assert (step, retry) == ("QUIZ", 0)

    def test_a_choice_is_recorded_upper_cased(self, store):
        # Peserta mengetik "b", yang tercatat "B" - laporan tidak boleh
        # two spellings of the same answer.
        store.usecase.answer("628111", _attempt("QUIZ"), "b")
        assert store.completed_rows[0][1] == {"answer": "B"}

    def test_the_last_step_completes_the_attempt(self, store):
        result = store.usecase.answer("628111", _attempt("QUIZ"), "A")
        assert result.status == "lesson_completed"
        assert store.completed_rows[0][0] == "UJI_01-a"
        # It must not be written twice in two different ways.
        assert store.saved == []

    def test_an_unreadable_answer_raises_the_retry_count(self, store):
        result = store.usecase.answer("628111", _attempt("QUIZ"), "mmm")
        assert result.status == "lesson_step"
        aid, step, answers, retry = store.saved[0]
        # The position holds and the count rises - this is what eventually
        # takes the "other answer" branch instead of sticking forever.
        assert (step, retry, answers) == ("QUIZ", 1, {})

    def test_the_retry_count_continues_from_what_was_stored(self, store):
        store.usecase.answer("628111", _attempt("QUIZ", retry=1), "mmm")
        assert store.saved[0][3] == 2

    def test_missing_content_is_answered_not_raised(self, store):
        # Content changed while a participant was working. They must not be
        # left in silence, and the process must not fail.
        store.katalog.lesson_at = lambda agent_id, version: None
        result = store.usecase.answer("628111", _attempt("QUIZ"), "A")
        assert result.status == "answered"
        assert "MULAI" in result.reply

    def test_a_missing_step_is_answered_not_raised(self, store):
        result = store.usecase.answer("628111", _attempt("LANGKAH_LAMA"), "A")
        assert result.status == "answered"
        assert "MULAI" in result.reply


class TestReplyShape:
    def test_the_image_survives_being_joined_into_text(self, store):
        result = store.usecase.answer("628111", _attempt("SAPA"), "LANJUT")
        assert [p.type for p in result.messages] == ["image", "text"]
        # reply tetap terisi untuk pembaca lama, isinya caption + text.
        assert "Soal 1" in result.reply and "Pilih A atau B." in result.reply

    def test_a_system_message_carries_no_message_list(self, store):
        store.katalog.lesson_at = lambda agent_id, version: None
        result = store.usecase.answer("628111", _attempt("QUIZ"), "A")
        assert result.messages == []
        assert result.outgoing()[0].text == result.reply

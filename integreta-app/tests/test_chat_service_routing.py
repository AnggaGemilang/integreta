"""Test routing message masuk di usecase chat.

What is tested here are the DECISIONS: which message closes a session, which
one is greeted, which becomes a RAG question, and which reply earns the closing
sentence. The text tidying itself is tested separately.

Every outside dependency arrives through a port, so these tests patch no module
at all - they simply hand fakes to the constructor. That is the difference
between a port with teeth and a port for decoration.
"""

import pytest

from app.core.domain.agent import AgentRef, RagConfig
from app.core.domain.chat import ChatAskResponse, LlmUsage, RagAnswer, SessionData
from app.core.domain.keyword_router import Registry
from app.core.domain.lesson import MediaMessage, TextMessage
from app.core.domain.messages import NOT_REGISTERED_MESSAGE, WELCOME_MESSAGE
from app.core.domain.whatsapp_format import CLOSING_SENTENCE
from app.core.usecase import lesson as lesson_service
from app.core.usecase.chat import ChatUseCase


#: Berdiri menggantikan tiga mode yang dulu di-hardcode.
HR = AgentRef(agent_id=1, slug="TANYA_HR", name="Tanya HR", kind="rag",
              trigger="TANYA HR", version=1)
LESSON_1 = AgentRef(agent_id=2, slug="LESSON_01", name="Pelajaran 1",
                    kind="script", trigger="MULAI", version=1, day=1)
LESSON_2 = AgentRef(agent_id=3, slug="LESSON_02", name="Pelajaran 2",
                    kind="script", trigger="ADAPTIF", version=1, day=2)


class FakeAgentCatalog:
    def __init__(self, state):
        self.s = state

    def registry(self):
        return Registry.of([HR, LESSON_1, LESSON_2])

    def by_slug(self, slug):
        return {"TANYA_HR": HR, "LESSON_01": LESSON_1, "LESSON_02": LESSON_2}.get(slug)

    def default_agent(self):
        return self.s["agent_default"]

    def lesson_for(self, ref):
        return self.s["lesson"]

    def lesson_at(self, agent_id, version):
        return self.s["lesson"]

    def rag_config_for(self, ref):
        return self.s["rag_config"]

    def document_ids_for(self, ref):
        return self.s["dokumen_agent"]


class FakeSessionStore:
    def __init__(self, state):
        self.s = state

    def session_exists(self, sender_id):
        return self.s["session_ada"]

    def active_agent(self, sender_id):
        # Sesi Redis-lah yang menentukan agent aktif, bukan baris Postgres.
        return "TANYA_HR" if self.s["session_ada"] else None

    def start_session(self, sender_id, agent_slug=None):
        self.s["sesi_dimulai"].append(sender_id)
        self.s["session_ada"] = True

    def get_session(self, sender_id):
        return SessionData(sender_id=sender_id, history=[])

    def append_turn(self, sender_id, user_text, bot_text):
        self.s["turn"].append((sender_id, user_text, bot_text))

    def delete_session(self, sender_id):
        self.s["sesi_dihapus"].append(sender_id)

    def list_sessions(self):
        return []

    def save_pending_transcript(self, sender_id, transcript):
        self.s["pending"] = transcript

    def get_pending_transcript(self, sender_id):
        return self.s["pending"]

    def pop_pending_transcript(self, sender_id):
        text, self.s["pending"] = self.s["pending"], None
        return text

    def clear_pending_transcript(self, sender_id):
        self.s["pending"] = None


class FakeEmployeeDirectory:
    def __init__(self, state):
        self.s = state

    def is_registered(self, phone_number):
        return self.s["terdaftar"]

    def employee_id_for(self, phone_number):
        return "LEN-007"


class FakeHrSessionLog:
    def __init__(self, state):
        self.s = state

    def start_hr_session(self, whatsapp, employee_id=None, is_test=False):
        self.s["sesi_dicatat_mulai"].append((whatsapp, employee_id, is_test))
        return {"session_id": "HR-uji"}

    def end_hr_session(self, whatsapp, ended_by):
        self.s["sesi_dicatat_tutup"].append((whatsapp, ended_by))
        return None

    def record_question(self, whatsapp):
        self.s["pertanyaan_dicatat"].append(whatsapp)
        return "HR-uji"

    def get_open_hr_session(self, whatsapp):
        return None

    def close_stale_hr_sessions(self, ttl_seconds):
        return 0

    def list_hr_sessions(self, limit=1000):
        return []


class FakeConversationLog:
    def __init__(self, state):
        self.s = state

    def insert_conversation_log(self, **kwargs):
        self.s["log"].append(kwargs)

    def list_conversation_logs(self, sender_id, limit, offset):
        return []

    def count_conversation_logs(self, sender_id):
        return 0

    def get_conversation_log(self, log_id):
        return None


class FakeLessonUseCase:
    def __init__(self, state):
        self.s = state

    def open_attempt(self, whatsapp):
        return self.s["attempt"]

    def start(self, whatsapp, lesson, agent_id=None, agent_version=None):
        self.s["lesson_dimulai"].append((whatsapp, agent_id, agent_version))
        self.s["attempt"] = {
            "attempt_id": "LESSON_01-x", "lesson_id": "LESSON_01",
            "current_step": "QUIZ_01", "answers": {}, "retry_count": 0,
        }
        return ChatAskResponse(
            reply="GAMBAR\n\nPERTANYAAN",
            messages=[
                MediaMessage(type="image", url="https://x.test/quiz.png", caption="GAMBAR"),
                TextMessage(text="PERTANYAAN"),
            ],
            status="lesson_started",
        )

    def answer(self, whatsapp, attempt, masukan):
        self.s["lesson_dijawab"].append((whatsapp, attempt["attempt_id"], masukan))
        return ChatAskResponse(reply="UMPAN BALIK", status="lesson_step")


class FakeRag:
    def __init__(self, state):
        self.s = state

    def answer_question(self, question, history, settings=None, prompt=None):
        self.s["pertanyaan"].append(question)
        self.s["rag_settings"].append(settings)
        self.s["rag_prompt"].append(prompt)
        return RagAnswer(
            answer="JAWABAN",
            escalated=False,
            top_similarity=0.9,
            matched_chunks=[],
            usage=LlmUsage(model="m", prompt_tokens=1, completion_tokens=1, reasoning_tokens=0),
        )


class FakeVoice:
    def __init__(self, state):
        self.s = state

    def transcribe_url(self, media_url):
        self.s["transcribe_calls"].append(media_url)
        if self.s["transcript_error"]:
            raise self.s["transcript_error"]
        return self.s["transcript_result"]


@pytest.fixture
def harness():
    """Satu rakitan ChatUseCase lengkap dengan port palsu.

    Returned as a dict so a test can change the state midway (switching the
    session off, say) - the fakes read this dict when called, not when the
    container was assembled."""
    state = {
        "session_ada": True,
        "terdaftar": True,
        "sesi_dihapus": [],
        "sesi_dimulai": [],
        "turn": [],
        "log": [],
        "pertanyaan": [],
        # The lesson attempt currently open in Postgres - None means the
        # participant is not working on a lesson at all.
        "attempt": None,
        "lesson_dimulai": [],
        "lesson_dijawab": [],
        # Catatan sesi di Postgres - (nomor, sebab ditutup).
        "sesi_dicatat_tutup": [],
        "sesi_dicatat_mulai": [],
        "pertanyaan_dicatat": [],
        "pending": None,
        "transcribe_calls": [],
        "transcript_result": "berapa plafon MCU",
        "transcript_error": None,
        # Agent yang menyambut pesan tak dikenali. None = tampilkan menu.
        "agent_default": HR,
        "lesson": None,
        # Dokumen yang boleh dibaca agent tanya jawab. Kosong = semuanya.
        "dokumen_agent": [],
        "rag_config": RagConfig(
            greeting=WELCOME_MESSAGE,
            end_message="Terima kasih.",
            persona="Kamu Tanya HR.",
        ),
        "rag_settings": [],
        "rag_prompt": [],
    }
    state["pelajaran"] = FakeLessonUseCase(state)
    state["chat"] = ChatUseCase(
        sessions=FakeSessionStore(state),
        employees=FakeEmployeeDirectory(state),
        hr_log=FakeHrSessionLog(state),
        conversations=FakeConversationLog(state),
        lesson=state["pelajaran"],
        agents=FakeAgentCatalog(state),
        rag=FakeRag(state),
        voice=FakeVoice(state),
    )
    return state


class TestActiveSession:
    def test_an_ordinary_question_goes_to_rag(self, harness):
        result = harness["chat"].handle_incoming_message("628111", "Berapa plafon MCU?")
        assert result.status == "answered"
        assert harness["pertanyaan"] == ["Berapa plafon MCU?"]

    def test_an_answer_gets_the_closing_sentence(self, harness):
        result = harness["chat"].handle_incoming_message("628111", "Berapa plafon MCU?")
        assert CLOSING_SENTENCE in result.reply

    @pytest.mark.parametrize("ketikan", ["SUDAH", "sudah", "  Sudah  "])
    def test_sudah_closes_the_session(self, harness, ketikan):
        result = harness["chat"].handle_incoming_message("628111", ketikan)
        assert result.status == "session_ended"
        assert harness["sesi_dihapus"] == ["628111"]
        assert harness["pertanyaan"] == []

    def test_the_sign_off_gets_no_closing_sentence(self, harness):
        # Kalau tidak, message perpisahan justru mengajak bertanya lagi.
        result = harness["chat"].handle_incoming_message("628111", "SUDAH")
        assert CLOSING_SENTENCE not in result.reply

    def test_a_word_containing_sudah_is_still_a_question(self, harness):
        result = harness["chat"].handle_incoming_message("628111", "Apakah cuti saya sudah disetujui?")
        assert result.status == "answered"
        assert harness["sesi_dihapus"] == []


class TestNoSessionYet:
    def test_the_first_message_is_greeted_not_answered(self, harness):
        harness["session_ada"] = False
        result = harness["chat"].handle_incoming_message("628111", "Berapa plafon MCU?")
        assert result.status == "greeted"
        assert result.reply == WELCOME_MESSAGE
        # Pesan pemicu TIDAK boleh ikut diproses sebagai pertanyaan RAG.
        assert harness["pertanyaan"] == []

    def test_an_unregistered_number(self, harness):
        harness["session_ada"] = False
        harness["terdaftar"] = False
        result = harness["chat"].handle_incoming_message("628999", "halo")
        assert result.status == "not_registered"
        assert harness["pertanyaan"] == []

    def test_the_greeting_gets_no_closing_sentence(self, harness):
        harness["session_ada"] = False
        result = harness["chat"].handle_incoming_message("628111", "halo")
        assert CLOSING_SENTENCE not in result.reply

    def test_sudah_without_a_session_deletes_nothing(self, harness):
        # Tidak ada sesi untuk ditutup - perlakukan seperti kontak pertama.
        harness["session_ada"] = False
        result = harness["chat"].handle_incoming_message("628111", "SUDAH")
        assert result.status == "greeted"
        assert harness["sesi_dihapus"] == []


@pytest.fixture
def voice_harness(harness):
    """Jalur voice note sudah tercakup port di harness utama - transkrip
    tertahan ada di FakeSessionStore, transkripsinya di FakeVoice. Fixture ini
    name is kept only so the older tests still read naturally."""
    return harness


class TestVoiceNote:
    URL = "https://sw-media.storage.greenapi.net/download/a.ogg"

    def test_a_voice_note_asks_for_confirmation_first(self, voice_harness):
        result = voice_harness["chat"].handle_incoming_message("628111", "", voice_media_url=self.URL)
        assert "KIRIM" in result.reply
        assert "berapa plafon MCU" in result.reply
        # Belum diproses sebagai pertanyaan sampai dikonfirmasi.
        assert voice_harness["pertanyaan"] == []
        assert voice_harness["pending"] == "berapa plafon MCU"

    def test_kirim_processes_the_transcript(self, voice_harness):
        voice_harness["chat"].handle_incoming_message("628111", "", voice_media_url=self.URL)
        result = voice_harness["chat"].handle_incoming_message("628111", "KIRIM")
        assert result.status == "answered"
        assert voice_harness["pertanyaan"] == ["berapa plafon MCU"]

    def test_a_transcript_can_only_be_submitted_once(self, voice_harness):
        voice_harness["chat"].handle_incoming_message("628111", "", voice_media_url=self.URL)
        voice_harness["chat"].handle_incoming_message("628111", "KIRIM")
        voice_harness["chat"].handle_incoming_message("628111", "KIRIM")
        # A second KIRIM must not reprocess the same question.
        assert voice_harness["pertanyaan"] == ["berapa plafon MCU"]

    def test_typing_again_cancels_the_transcript(self, voice_harness):
        voice_harness["chat"].handle_incoming_message("628111", "", voice_media_url=self.URL)
        voice_harness["chat"].handle_incoming_message("628111", "berapa plafon kacamata?")
        assert voice_harness["pending"] is None
        assert voice_harness["pertanyaan"] == ["berapa plafon kacamata?"]

    def test_a_voice_note_without_a_session_is_only_greeted(self, voice_harness):
        # Transcribing here would only burn quota on a discarded result.
        voice_harness["session_ada"] = False
        result = voice_harness["chat"].handle_incoming_message("628111", "", voice_media_url=self.URL)
        assert result.status == "greeted"
        assert voice_harness["transcribe_calls"] == []

    def test_a_failed_transcription_still_gets_a_reply(self, voice_harness):
        # Going silent on a user is a defect that already happened with SIMPAN.
        from app.core.usecase.voice_note import VoiceNoteError

        voice_harness["transcript_error"] = VoiceNoteError("sumber tidak dikenal")
        result = voice_harness["chat"].handle_incoming_message(
            "628111", "", voice_media_url=self.URL
        )
        assert result.status == "answered"
        assert "belum bisa saya proses" in result.reply
        assert voice_harness["pending"] is None

    def test_kirim_with_nothing_held_gets_a_hint(self, voice_harness):
        # Not passed to RAG - answering "not found in the documents" to
        # sebuah kata perintah membingungkan sekaligus memboroskan embedding.
        result = voice_harness["chat"].handle_incoming_message("628111", "KIRIM")
        assert result.status == "answered"
        assert "Tidak ada pesan suara" in result.reply
        assert voice_harness["pertanyaan"] == []


class TestLesson:
    """Penyambungan mesin lesson: siapa yang menangani message, dan kapan.

    Yang diuji di sini BUKAN isi pelajarannya - itu urusan test mesin lesson -
    but the routing decisions: which message falls to the lesson, which stays
    with RAG, and which session has to be closed first."""

    def test_mulai_without_a_session_starts_the_lesson_directly(self, harness):
        # Keputusan rancangan: MULAI sebagai message pertama TIDAK disapa dulu.
        harness["session_ada"] = False
        result = harness["chat"].handle_incoming_message("628111", "MULAI")
        assert result.status == "lesson_started"
        # Agent dan versinya dioper ke bawah, bukan kata pemicunya: router
        # sudah mencocokkan trigger, dan mencarinya lagi di bawah berarti dua
        # pencarian yang bisa berselisih.
        assert harness["lesson_dimulai"] == [("628111", LESSON_1.agent_id, 1)]
        assert harness["pertanyaan"] == []

    def test_mulai_from_an_unregistered_number_is_refused(self, harness):
        # The same gate as Tanya HR. Training material is not public.
        harness["session_ada"] = False
        harness["terdaftar"] = False
        result = harness["chat"].handle_incoming_message("628999", "MULAI")
        assert result.status == "not_registered"
        assert harness["lesson_dimulai"] == []

    def test_mulai_during_an_hr_session_closes_it_first(self, harness):
        # Kalau sesi HR dibiarkan hidup, modenya tetap HR pada message berikutnya
        # dan answer A/B peserta akan sent ke RAG sebagai pertanyaan.
        result = harness["chat"].handle_incoming_message("628111", "MULAI")
        assert result.status == "lesson_started"
        assert harness["sesi_dihapus"] == ["628111"]
        assert harness["pertanyaan"] == []

    def test_the_lesson_image_comes_along(self, harness):
        harness["session_ada"] = False
        result = harness["chat"].handle_incoming_message("628111", "MULAI")
        keluar = result.outgoing()
        assert [p.type for p in keluar] == ["image", "text"]

    def test_a_lesson_answer_is_not_a_rag_question(self, harness):
        harness["session_ada"] = False
        harness["attempt"] = {
            "attempt_id": "LESSON_01-x", "lesson_id": "LESSON_01",
            "current_step": "QUIZ_01", "answers": {}, "retry_count": 0,
        }
        result = harness["chat"].handle_incoming_message("628111", "B")
        assert result.status == "lesson_step"
        assert harness["lesson_dijawab"] == [("628111", "LESSON_01-x", "B")]
        assert harness["pertanyaan"] == []

    def test_free_text_during_a_lesson_goes_to_the_engine(self, harness):
        # Neither ignored nor sent to RAG - the lesson engine is what knows
        # step ini sedang menunggu apa.
        harness["session_ada"] = False
        harness["attempt"] = {
            "attempt_id": "LESSON_01-x", "lesson_id": "LESSON_01",
            "current_step": "QUIZ_01", "answers": {}, "retry_count": 0,
        }
        harness["chat"].handle_incoming_message("628111", "hah maksudnya gimana")
        assert harness["lesson_dijawab"][0][2] == "hah maksudnya gimana"
        assert harness["pertanyaan"] == []

    def test_tanya_hr_pauses_the_lesson_without_deleting_it(self, harness):
        harness["session_ada"] = False
        harness["attempt"] = {
            "attempt_id": "LESSON_01-x", "lesson_id": "LESSON_01",
            "current_step": "QUIZ_01", "answers": {}, "retry_count": 0,
        }
        result = harness["chat"].handle_incoming_message("628111", "TANYA HR")
        assert result.status == "greeted"
        assert lesson_service.LESSON_PAUSED_HINT in result.reply
        assert harness["lesson_dijawab"] == []

    def test_sudah_reminds_about_the_paused_lesson(self, harness):
        # Without this reminder the participant never learns the lesson waits.
        harness["attempt"] = {
            "attempt_id": "LESSON_01-x", "lesson_id": "LESSON_01",
            "current_step": "QUIZ_01", "answers": {}, "retry_count": 0,
        }
        result = harness["chat"].handle_incoming_message("628111", "SUDAH")
        assert result.status == "session_ended"
        assert lesson_service.RESUME_LESSON_HINT in result.reply

    def test_sudah_without_a_lesson_invents_no_reminder(self, harness):
        result = harness["chat"].handle_incoming_message("628111", "SUDAH")
        assert lesson_service.RESUME_LESSON_HINT not in result.reply

    def test_adaptif_starts_a_lesson_through_the_same_path(self, harness):
        # Kata pemicu tertulis di report_file konten, bukan di router. Menambah
        # pelajaran baru berarti menambah satu report_file, bukan menyentuh kode.
        harness["session_ada"] = False
        result = harness["chat"].handle_incoming_message("628111", "ADAPTIF")
        assert result.status == "lesson_started"
        assert harness["lesson_dimulai"] == [("628111", LESSON_2.agent_id, 1)]

    def test_an_unknown_trigger_is_answered_plainly(self, harness):
        # Going silent on a user is a defect that has happened before.
        harness["pelajaran"].start = lambda w, lesson, **kw: ChatAskResponse(
            reply=lesson_service.LESSON_NOT_AVAILABLE_MESSAGE, status="answered"
        )
        harness["session_ada"] = False
        result = harness["chat"].handle_incoming_message("628111", "ADAPTIF")
        assert result.status == "answered"
        assert "belum tersedia" in result.reply


class TestVoiceDuringLesson:
    URL = "https://sw-media.storage.greenapi.net/download/a.ogg"

    def test_a_voice_note_during_a_lesson_is_not_transcribed(self, voice_harness):
        # Jawaban pelajaran berupa pilihan A/B - transcribe_url hanya membakar
        # quota on a result almost certain not to match.
        voice_harness["session_ada"] = False
        voice_harness["attempt"] = {
            "attempt_id": "LESSON_01-x", "lesson_id": "LESSON_01",
            "current_step": "QUIZ_01", "answers": {}, "retry_count": 0,
        }
        result = voice_harness["chat"].handle_incoming_message("628111", "", voice_media_url=self.URL)
        assert result.status == "answered"
        assert voice_harness["transcribe_calls"] == []
        assert "diketik" in result.reply


class TestSessionRecords:
    """Jejak sesi di Postgres. Redis menjalankan percakapan, Postgres
    remembers it - and both have to close at the same moment."""

    def test_sudah_closes_the_session_in_both_places(self, harness):
        harness["chat"].handle_incoming_message("628111", "SUDAH")
        assert harness["sesi_dihapus"] == ["628111"]
        assert harness["sesi_dicatat_tutup"] == [("628111", "user")]

    def test_switching_to_a_lesson_records_its_reason(self, harness):
        # Distinguished from 'user' so the report can tell a finished session
        # from one abandoned because the participant moved to a lesson.
        harness["chat"].handle_incoming_message("628111", "MULAI")
        # 'agent', bukan 'lesson': satu sebab untuk semua perpindahan alur,
        # karena sekarang alurnya tidak cuma pelajaran. Baris lama tetap
        # memakai 'lesson' dan CHECK-nya masih menerimanya.
        assert harness["sesi_dicatat_tutup"] == [("628111", "agent")]

    def test_an_ordinary_question_does_not_close_the_session(self, harness):
        harness["chat"].handle_incoming_message("628111", "Berapa plafon MCU?")
        assert harness["sesi_dicatat_tutup"] == []

    def test_a_question_is_linked_to_its_session(self, harness):
        """Tautannya dibuat di ask(), satu tempat dengan pencatatan log -
        so no question row can be left unlinked."""
        harness["chat"].ask("628111", "Berapa plafon MCU?")
        assert harness["log"][0]["hr_session_id"] == "HR-uji"

    def test_the_question_outcome_is_judged_too(self, harness):
        # The outcome column is computed in the same place it is recorded, so
        # no log row slips through unjudged.
        harness["chat"].ask("628111", "Berapa plafon MCU?")
        assert harness["log"][0]["outcome"] == "answered"


class TestTheAnsweringAgentShapesTheSearch:
    """Config milik agent harus benar-benar sampai ke pencarian.

    Sebelum ini, top_k, ambang, persona, dan instruksi tambahan tersimpan di
    baris agent tapi tidak pernah dipakai menjawab - tersetel, terlihat benar
    di dashboard, dan tidak berpengaruh apa pun."""

    def test_the_agents_documents_scope_the_search(self, harness):
        harness["dokumen_agent"] = [3, 7]
        harness["chat"].handle_incoming_message("628111", "Berapa plafon MCU?")
        assert harness["rag_settings"][0].document_ids == (3, 7)

    def test_no_assigned_documents_means_every_document(self, harness):
        # Bukan "tidak boleh membaca apa pun": agent yang baru dibuat harus
        # tetap bisa menjawab sebelum ada yang sempat memilihkan dokumennya.
        harness["dokumen_agent"] = []
        harness["chat"].handle_incoming_message("628111", "Berapa plafon MCU?")
        assert harness["rag_settings"][0].document_ids == ()

    def test_the_agents_numbers_are_the_ones_used(self, harness):
        harness["rag_config"] = RagConfig(
            greeting="halo", end_message="dah", persona="Kamu asisten SOP.",
            top_k=11, relevance_threshold=0.42,
        )
        harness["chat"].handle_incoming_message("628111", "Berapa plafon MCU?")
        settings = harness["rag_settings"][0]
        assert (settings.top_k, settings.relevance_threshold) == (11, 0.42)

    def test_the_agents_persona_reaches_the_prompt(self, harness):
        harness["rag_config"] = RagConfig(
            greeting="halo", end_message="dah",
            persona="Kamu asisten SOP teknis {perusahaan}.",
            extra_instructions="Sebut nomor ekstensi IT kalau ditanya.",
        )
        harness["chat"].handle_incoming_message("628111", "Berapa plafon MCU?")
        prompt = harness["rag_prompt"][0]
        assert "SOP teknis" in prompt.persona
        assert "ekstensi IT" in prompt.extra_instructions

    def test_a_session_with_no_resolvable_agent_still_gets_answered(self, harness):
        """Sesi yang ditulis sebelum ada agent tidak punya slug yang bisa
        dicari. Orangnya tetap harus dijawab dengan setelan tenant, bukan
        didiamkan."""
        harness["pelajaran"].s["attempt"] = None
        harness["chat"]._agents.by_slug = lambda slug: None
        result = harness["chat"].handle_incoming_message("628111", "Berapa plafon MCU?")
        assert result.status == "greeted"

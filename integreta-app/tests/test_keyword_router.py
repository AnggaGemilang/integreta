"""Tests for app/core/domain/keyword_router.py.

The trigger words are data now, so these tests build a registry of three agents
that stand in for what used to be hardcoded: TANYA_HR (rag, "TANYA HR"),
LESSON_01 (script, "MULAI") and LESSON_02 (script, "ADAPTIF"). Every assertion
below is the same behaviour the enum-based router was checked for - the shape
of the call changed, the rules did not.
"""

import pytest

from app.core.domain.agent import AgentRef
from app.core.domain.keyword_router import Intent, Registry, normalize, route

HR = AgentRef(agent_id=1, slug="TANYA_HR", name="Tanya HR", kind="rag",
              trigger="TANYA HR", version=1)
LESSON_1 = AgentRef(agent_id=2, slug="LESSON_01", name="Clear Communication",
                    kind="script", trigger="MULAI", version=1, day=1)
LESSON_2 = AgentRef(agent_id=3, slug="LESSON_02", name="Clear Communication 2",
                    kind="script", trigger="ADAPTIF", version=1, day=2)

REGISTRY = Registry.of([HR, LESSON_1, LESSON_2])


def go(text, active=None, **kwargs):
    return route(text, active=active, registry=REGISTRY, **kwargs)


class TestNormalize:
    def test_outer_whitespace_is_dropped(self):
        assert normalize("  lanjut  ") == "LANJUT"

    def test_inner_whitespace_is_collapsed(self):
        assert normalize("tanya   hr") == "TANYA HR"

    def test_newline_counts_as_whitespace(self):
        assert normalize("tanya\nhr") == "TANYA HR"


class TestTriggerMatching:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("MULAI", LESSON_1),
            ("mulai", LESSON_1),
            (" Mulai ", LESSON_1),
            ("adaptif", LESSON_2),
            ("tanya hr", HR),
            ("tanya   hr", HR),
        ],
    )
    def test_a_trigger_is_recognised(self, raw, expected):
        assert REGISTRY.match(raw) is expected

    @pytest.mark.parametrize(
        "raw",
        [
            "",
            "   ",
            "Aku mau tanya soal cuti",   # starts with A, but is not the answer A
            "mulailah",                   # not exactly MULAI
            "tanya hr dong",              # has an extra word
            "berapa plafon MCU?",
        ],
    )
    def test_not_a_trigger(self, raw):
        assert REGISTRY.match(raw) is None

    def test_halo_is_not_a_trigger(self):
        # HALO was removed on 13 Dec 2026; MULAI replaced it.
        assert REGISTRY.match("HALO") is None


class TestWithNoAgentActive:
    @pytest.mark.parametrize("raw,expected", [
        ("MULAI", LESSON_1), ("ADAPTIF", LESSON_2), ("TANYA HR", HR),
    ])
    def test_a_trigger_starts_its_agent(self, raw, expected):
        result = go(raw)
        assert result.intent is Intent.START_AGENT
        assert result.agent is expected

    @pytest.mark.parametrize("raw", ["halo", "berapa plafon MCU?", "LANJUT", "SUDAH"])
    def test_everything_else_gets_a_hint(self, raw):
        # Must not be ignored - the user has to learn how to start.
        assert go(raw).intent is Intent.NO_SESSION_HINT

    def test_the_opening_message_is_not_a_question(self):
        assert go("TANYA HR").intent is not Intent.AGENT_INPUT


class TestInsideARagAgent:
    def test_sudah_ends_the_session(self):
        assert go("SUDAH", active=HR).intent is Intent.END_SESSION

    def test_an_ordinary_question(self):
        result = go("Berapa plafon MCU?", active=HR)
        assert (result.intent, result.agent) == (Intent.AGENT_INPUT, HR)

    def test_a_word_that_is_nobodys_trigger_stays_a_question(self):
        # Inside a rag session, LANJUT is not a command: it belongs to the step
        # content of some flow, not to the session.
        assert go("LANJUT", active=HR).intent is Intent.AGENT_INPUT

    @pytest.mark.parametrize("raw,expected", [("MULAI", LESSON_1), ("ADAPTIF", LESSON_2)])
    def test_any_trigger_switches_flow(self, raw, expected):
        """The headstone of a real bug.

        MULAI used to be whitelisted inside an HR session and ADAPTIF was not,
        so a participant who typed ADAPTIF had it swallowed and answered as a
        policy question. The asymmetry is gone because the rule no longer has
        a per-word list to be incomplete."""
        result = go(raw, active=HR)
        assert (result.intent, result.agent) == (Intent.START_AGENT, expected)


class TestInsideAScriptAgent:
    @pytest.mark.parametrize("raw", ["LANJUT", "A", "B", "C", "SIMPAN", "1", "SUDAH"])
    def test_answers_go_to_the_engine(self, raw):
        # Only the engine knows what this step waits for - A/B, a keyword, or
        # free text. Filtering here would discard lesson 2's free-text answers.
        # SUDAH is among them: inside a flow it is step content, not a command.
        result = go(raw, active=LESSON_1)
        assert (result.intent, result.agent) == (Intent.AGENT_INPUT, LESSON_1)

    def test_simpan_is_never_ignored(self):
        # Regression: SIMPAN was once dropped by the Worker and never answered.
        assert go("SIMPAN", active=LESSON_1).intent is Intent.AGENT_INPUT

    def test_its_own_trigger_starts_over(self):
        result = go("MULAI", active=LESSON_1)
        assert (result.intent, result.agent) == (Intent.START_AGENT, LESSON_1)

    def test_free_text_goes_to_the_engine(self):
        # A wrong answer must trigger a retry message rather than silence.
        assert go("kenapa begitu?", active=LESSON_2).intent is Intent.AGENT_INPUT

    def test_tanya_hr_interrupts_the_flow(self):
        result = go("TANYA HR", active=LESSON_1)
        assert (result.intent, result.agent) == (Intent.START_AGENT, HR)

    def test_another_flows_trigger_switches(self):
        result = go("ADAPTIF", active=LESSON_1)
        assert (result.intent, result.agent) == (Intent.START_AGENT, LESSON_2)


class TestANewlyCreatedAgent:
    def test_an_agent_added_today_routes_without_a_code_change(self):
        """The whole point of the exercise. Before this, a new trigger word was
        classified as nothing at all and produced a greeting."""
        onboarding = AgentRef(agent_id=9, slug="ONBOARDING", name="Onboarding",
                              kind="script", trigger="ONBOARDING", version=1)
        registry = Registry.of([HR, onboarding])
        result = route("onboarding", active=HR, registry=registry)
        assert (result.intent, result.agent) == (Intent.START_AGENT, onboarding)

    def test_a_disabled_agent_is_simply_absent(self):
        # Disabling is done by leaving it out of the registry, so its trigger
        # falls through to whatever the participant is already doing.
        registry = Registry.of([HR])
        assert route("MULAI", active=HR, registry=registry).intent is Intent.AGENT_INPUT


class TestVoiceNoteSubmit:
    """Alur voice note: transkrip ditahan, pengguna konfirmasi dengan KIRIM.

    Ditemukan dari riwayat chat Green API 15 Des 2026:
    "Jawaban dari voice note masih menunggu. Ketik KIRIM atau tuli..."
    """

    @pytest.mark.parametrize("active", [HR, LESSON_1, LESSON_2])
    def test_kirim_submits_the_held_transcript(self, active):
        assert (
            go("KIRIM", active=active, has_pending_transcript=True).intent
            is Intent.SUBMIT_TRANSCRIPT
        )

    def test_without_a_held_transcript_kirim_gets_a_hint(self):
        assert go("KIRIM", active=HR).intent is Intent.NOTHING_TO_SUBMIT
        assert go("KIRIM", active=LESSON_1).intent is Intent.NOTHING_TO_SUBMIT

    def test_outside_a_session_kirim_still_gets_a_hint(self):
        assert (
            go("KIRIM", has_pending_transcript=True).intent is Intent.NO_SESSION_HINT
        )

    def test_other_keywords_are_unaffected_by_a_held_transcript(self):
        assert (
            go("SUDAH", active=HR, has_pending_transcript=True).intent
            is Intent.END_SESSION
        )

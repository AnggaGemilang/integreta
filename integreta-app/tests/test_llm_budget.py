"""Test batas waktu menyusun answer.

At the other end is a person waiting for a WhatsApp reply. A per-call timeout
is not enough: multiplied by the attempt count and the SDK's own retries, a
user once waited more than three minutes with no word.
"""

import pytest

from app.infra.config import get_settings
from app.adapter.llm import openrouter_client as llm_client
from app.core.domain.chat import LlmUsage

USAGE = LlmUsage(model="uji", prompt_tokens=1, completion_tokens=1, reasoning_tokens=1)


@pytest.fixture
def clock(monkeypatch):
    """Jam palsu: tiap panggilan LLM memakan waktu yang bisa diatur."""
    state = {"sekarang": 0.0, "detik_per_panggilan": 1.0, "panggilan": 0}

    monkeypatch.setattr(llm_client.time, "monotonic", lambda: state["sekarang"])
    monkeypatch.setattr(llm_client, "get_llm_client", lambda: object())
    monkeypatch.setattr(llm_client, "build_system_prompt", lambda options: "PROMPT")


    def fake_call(client, model, messages):
        state["panggilan"] += 1
        state["sekarang"] += state["detik_per_panggilan"]
        # Empty content triggers a retry - the path under test.
        return state.get("reply"), USAGE

    monkeypatch.setattr(llm_client, "_call_llm", fake_call)
    return state


def _jawab():
    return llm_client.generate_answer("pertanyaan", ["context"], [])


class TestTimeBudget:
    def test_attempts_stop_when_the_budget_runs_out(self, clock):
        clock["detik_per_panggilan"] = get_settings().llm_total_budget_seconds + 1
        answer, _ = _jawab()
        # The second attempt never starts: the budget ran out on the first.
        assert clock["panggilan"] == 1
        assert answer == llm_client.FALLBACK_ANSWER

    def test_all_attempts_run_while_it_is_still_fast(self, clock):
        clock["detik_per_panggilan"] = 0.1
        _jawab()
        assert clock["panggilan"] == llm_client.MAX_ATTEMPTS

    def test_the_first_good_answer_is_used_at_once(self, clock):
        clock["reply"] = "JAWABAN"
        answer, _ = _jawab()
        assert (answer, clock["panggilan"]) == ("JAWABAN", 1)

    def test_the_budget_never_cuts_the_first_attempt(self, clock):
        # A single slow call must still be waited out - cutting it short
        # would throw away an answer that was nearly finished.
        clock["detik_per_panggilan"] = get_settings().llm_total_budget_seconds * 2
        clock["reply"] = "JAWABAN LAMBAT"
        answer, _ = _jawab()
        assert answer == "JAWABAN LAMBAT"

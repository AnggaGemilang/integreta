"""Test batas waktu menyusun answer.

At the other end is a person waiting for a WhatsApp reply. A per-call timeout
is not enough: multiplied by the attempt count and the SDK's own retries, a
user once waited more than three minutes with no word.

The budget now arrives in LlmConfig rather than being read from .env at call
time, so these tests state the number they are testing instead of importing it
from the environment they happen to run in.
"""

import pytest

from app.adapter.llm import openrouter_client as llm_client
from app.adapter.llm.openrouter_client import LlmConfig, OpenRouterClient
from app.core.domain.chat import LlmUsage
from app.core.domain.hr_prompt import PromptOptions

USAGE = LlmUsage(model="uji", prompt_tokens=1, completion_tokens=1, reasoning_tokens=1)

BUDGET_SECONDS = 90.0


@pytest.fixture
def clock(monkeypatch):
    """Jam palsu: tiap panggilan LLM memakan waktu yang bisa diatur."""
    state = {"sekarang": 0.0, "detik_per_panggilan": 1.0, "panggilan": 0}

    monkeypatch.setattr(llm_client.time, "monotonic", lambda: state["sekarang"])
    monkeypatch.setattr(llm_client, "build_system_prompt", lambda options: "PROMPT")

    client = OpenRouterClient(
        config=LlmConfig(total_budget_seconds=BUDGET_SECONDS),
        prompt_options=PromptOptions(perusahaan="Uji"),
    )

    def fake_call(messages):
        state["panggilan"] += 1
        state["sekarang"] += state["detik_per_panggilan"]
        # Empty content triggers a retry - the path under test.
        return state.get("reply"), USAGE

    monkeypatch.setattr(client, "_call_llm", fake_call)
    state["client"] = client
    return state


def _jawab(state):
    return state["client"].generate_answer("pertanyaan", ["context"], [])


class TestTimeBudget:
    def test_attempts_stop_when_the_budget_runs_out(self, clock):
        clock["detik_per_panggilan"] = BUDGET_SECONDS + 1
        answer, _ = _jawab(clock)
        # The second attempt never starts: the budget ran out on the first.
        assert clock["panggilan"] == 1
        assert answer == llm_client.FALLBACK_ANSWER

    def test_all_attempts_run_while_it_is_still_fast(self, clock):
        clock["detik_per_panggilan"] = 0.1
        _jawab(clock)
        assert clock["panggilan"] == llm_client.MAX_ATTEMPTS

    def test_the_first_good_answer_is_used_at_once(self, clock):
        clock["reply"] = "JAWABAN"
        answer, _ = _jawab(clock)
        assert (answer, clock["panggilan"]) == ("JAWABAN", 1)

    def test_the_budget_never_cuts_the_first_attempt(self, clock):
        # A single slow call must still be waited out - cutting it short
        # would throw away an answer that was nearly finished.
        clock["detik_per_panggilan"] = BUDGET_SECONDS * 2
        clock["reply"] = "JAWABAN LAMBAT"
        answer, _ = _jawab(clock)
        assert answer == "JAWABAN LAMBAT"

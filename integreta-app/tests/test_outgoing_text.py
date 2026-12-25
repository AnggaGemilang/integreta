"""Tests for app/core/domain/outgoing_text.py - penerjemah flag RESPONSE_* jadi
pemanggilan rules format.

The formatting rules themselves are tested in test_whatsapp_format.py. What is
tested here is only the behaviour of the flags and the closing sentence, since
that is where merging several implementations most easily changes the old
behaviour without anyone noticing.
"""

import pytest

from app.core.domain.outgoing_text import FormatRules, finalize
from app.core.domain.whatsapp_format import CLOSING_SENTENCE


@pytest.fixture
def rules():
    """Bentuk FormatRules apa pun di tempat, tanpa menambal .env.

    This is the payoff of taking the rules as a value: no more patching
    get_settings in a test."""
    def build(**ubah):
        bawaan = {
            "normalization_enabled": True,
            "closing_enabled": True,
            "bold_char": "*",
            "max_chars": 0,
        }
        bawaan.update(ubah)
        return FormatRules(**bawaan)

    return build


class TestNormalisationFlag:
    def test_enabled_tidies_bold(self, rules):
        r = rules()
        assert finalize("**x**", r) == "*x*"

    def test_disabled_leaves_text_as_is(self, rules):
        r = rules(normalization_enabled=False)
        mentah = "## Judul\n\n\n**x** — y"
        assert finalize(mentah, r) == mentah

    def test_disabled_still_applies_the_length_cap(self, rules):
        # Batas panjang urusan biaya kirim, bukan format - harus tetap jalan.
        r = rules(normalization_enabled=False, max_chars=5)
        assert len(finalize("a" * 100, r)) <= 5

    def test_disabled_adds_no_closing(self, rules):
        r = rules(normalization_enabled=False)
        assert "SUDAH" not in finalize("Jawaban.", r, with_closing=True)

    def test_the_configured_bold_char_is_used(self, rules):
        r = rules(bold_char="_")
        assert finalize("**x**", r) == "_x_"


class TestClosingSentence:
    def test_not_added_by_default(self, rules):
        # System messages (greeting, number not registered, sign-off) must not
        # berakhiran ajakan bertanya lagi.
        r = rules()
        assert finalize("Selamat datang.", r) == "Selamat datang."

    def test_added_when_asked_for(self, rules):
        r = rules()
        result = finalize("Jawaban.", r, with_closing=True)
        assert result == f"Jawaban.\n\n{CLOSING_SENTENCE}"

    def test_can_be_turned_off_by_its_own_flag(self, rules):
        r = rules(closing_enabled=False)
        assert finalize("Jawaban.", r, with_closing=True) == "Jawaban."

    def test_not_duplicated_when_the_model_wrote_it(self, rules):
        r = rules()
        result = finalize(f"Jawaban.\n\n{CLOSING_SENTENCE}", r, with_closing=True)
        assert result.count("SUDAH") == 1


class TestOnlyOnePlace:
    """The LLM adapter used to tidy model output as a safety net, so the
    formatting rules lived in two places. Now only the use case tidies, and the
    adapter returns the model's text untouched - if anyone adds a second
    tidying pass in the adapter, these tests fail."""

    def test_the_llm_adapter_does_not_also_tidy(self):
        from app.adapter.llm import openrouter_client as llm_client

        assert not hasattr(llm_client, "_normalize_whatsapp_formatting")

    def test_the_llm_adapter_does_not_import_the_tidier(self):
        from app.adapter.llm import openrouter_client as llm_client

        assert not hasattr(llm_client, "finalize")

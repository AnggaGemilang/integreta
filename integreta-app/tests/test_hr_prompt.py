"""Tests for assembling the HR system prompt.

The prompt is not tested word for word - that would break every time a
sentence is tidied. What is pinned down here are the rules whose disappearance
causes real damage, and the behaviour of the options.
"""

from types import SimpleNamespace

import pytest

from app.core.domain import hr_prompt
from app.core.domain.hr_prompt import PromptOptions


@pytest.fixture
def options():
    """Build PromptOptions on the spot. The domain no longer reads .env, so
    these tests patch nothing."""
    def build(**ubah):
        bawaan = {
            "perusahaan": "PT Contoh",
            "structure_enabled": True,
            "bold_char": "*",
            "italic_char": "_",
            "max_chars": 0,
        }
        bawaan.update(ubah)
        return PromptOptions(**bawaan)

    return build


class TestRulesThatMustNotDisappear:
    """Tiap rules di sini menutup satu kasus halusinasi nyata di sistem lama."""

    def test_forbids_merging_two_caps(self, options):
        # Dulu nilai vaksin dipindahkan ke pos MCU keluarga.
        o = options()
        assert "menggabungkan dua plafon" in hr_prompt.build_system_prompt(o)

    def test_forbids_inferring_from_a_similar_benefit(self, options):
        o = options()
        assert "benefit yang mirip" in hr_prompt.build_system_prompt(o)

    def test_requires_the_article_to_match_the_topic(self, options):
        # A general article used to be cited in place of the one asked about.
        o = options()
        p = hr_prompt.build_system_prompt(o)
        assert "membahas topik yang ditanyakan" in p
        assert "pasal umum sebagai kutipan pengganti" in p

    def test_forbids_invented_rounding(self, options):
        o = options()
        assert "aturan pembulatan belum ditemukan" in hr_prompt.build_system_prompt(o)

    def test_limits_clarification_to_one_question(self, options):
        o = options()
        assert "SATU pertanyaan klarifikasi" in hr_prompt.build_system_prompt(o)

    def test_requires_naming_the_missing_component(self, options):
        o = options()
        assert "jangan diam-diam" in hr_prompt.build_system_prompt(o).lower()

    def test_copies_the_document_name_verbatim(self, options):
        # Penanda [CONTOH FIKTIF] pernah dibuang model dari sitasi.
        o = options()
        assert "PERSIS" in hr_prompt.build_system_prompt(o)


class TestOptions:
    def test_company_name_comes_from_the_options(self, options):
        o = options(perusahaan="PT Len Inovasi Teknologi")
        assert "PT Len Inovasi Teknologi" in hr_prompt.build_system_prompt(o)

    def test_structure_can_be_turned_off(self, options):
        o = options(structure_enabled=False)
        assert "BENTUK JAWABAN" not in hr_prompt.build_system_prompt(o)

    def test_accuracy_and_privacy_survive_structure_being_off(self, options):
        # The accuracy protocol is not a matter of style - turning it off
        # through a presentation flag would have the bot invent figures with
        # nobody intending it.
        o = options(structure_enabled=False)
        p = hr_prompt.build_system_prompt(o)
        assert "PROTOKOL AKURASI" in p
        assert "PRIVASI" in p

    def test_the_bold_char_is_used(self, options):
        o = options(bold_char="_")
        assert "SATU _ di tiap sisi" in hr_prompt.build_system_prompt(o)

    def test_the_character_cap_is_stated_when_set(self, options):
        o = options(max_chars=900)
        assert "maksimal 900 karakter" in hr_prompt.build_system_prompt(o)

    def test_the_character_cap_is_omitted_when_zero(self, options):
        o = options(max_chars=0)
        assert "maksimal 0 karakter" not in hr_prompt.build_system_prompt(o)


class TestWhatsAppFormatRules:
    def test_forbids_double_asterisks(self, options):
        o = options()
        assert "JANGAN dua" in hr_prompt.build_system_prompt(o)

    def test_forbids_em_dashes(self, options):
        o = options()
        assert "em dash" in hr_prompt.build_system_prompt(o)

    def test_formatting_survives_structure_being_off(self, options):
        o = options(structure_enabled=False)
        assert "FORMAT TEKS" in hr_prompt.build_system_prompt(o)


class TestLlmTokenBudget:
    """Prompt yang lebih ketat membuat model reasoning gratis kehabisan jatah
    berpikir sebelum sempat menulis answer - terukur 3000/3000 pada enam
    percobaan berturut-turut, semuanya mengembalikan content empty.
    Batas reasoning menyisakan jatah untuk answer."""

    @staticmethod
    def _captured_call(monkeypatch, max_tokens, reasoning_max_tokens):
        """Call the API through a client stubbed to record its arguments.

        The budgets arrive in LlmConfig now rather than being read from .env
        mid-call, so the numbers under test are stated here instead of patched
        into a settings object."""
        from app.adapter.llm.openrouter_client import LlmConfig, OpenRouterClient
        from app.core.domain.hr_prompt import PromptOptions

        captured = {}

        class FakeCompletions:
            def create(self, **kwargs):
                captured.update(kwargs)
                raise RuntimeError("stop di sini - cukup periksa parameternya")

        class FakeClient:
            chat = SimpleNamespace(completions=FakeCompletions())

        client = OpenRouterClient(
            config=LlmConfig(
                model="model-uji",
                max_tokens=max_tokens,
                reasoning_max_tokens=reasoning_max_tokens,
            ),
            prompt_options=PromptOptions(perusahaan="Uji"),
        )
        monkeypatch.setattr(
            type(client), "_client", property(lambda self: FakeClient())
        )
        with pytest.raises(RuntimeError):
            client._call_llm([])
        return captured

    def test_the_reasoning_cap_is_sent_to_the_api(self, monkeypatch):
        captured = self._captured_call(monkeypatch, 6000, 1500)
        assert captured["max_tokens"] == 6000
        assert captured["extra_body"] == {"reasoning": {"max_tokens": 1500}}

    def test_a_zero_reasoning_cap_is_not_sent(self, monkeypatch):
        captured = self._captured_call(monkeypatch, 3000, 0)
        assert captured["extra_body"] == {}

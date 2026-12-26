"""The OpenRouter chat client, carrying one tenant's prompt options.

This module used to read get_settings() at call time, including
``company_name`` - which goes into the HR system prompt. Under one tenant that
was merely implicit; under several it meant every tenant's bot introducing
itself as the first tenant's company.

Everything it needs now arrives through the constructor, so the file reads no
configuration at all and tests/test_architecture.py enforces that. The model
name and token budgets come along for the same ride: they are global today, but
phase 2 makes them per-agent, and by then only the source changes.
"""

import logging
import time
from dataclasses import dataclass, field
from functools import lru_cache

from openai import OpenAI

from app.core.domain.chat import LlmUsage
from app.core.domain.hr_prompt import PromptOptions, build_system_prompt
from app.core.domain.messages import FALLBACK_ANSWER

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3


@dataclass(frozen=True)
class LlmConfig:
    """How to reach the model, and how much of it to spend."""

    api_key: str = field(repr=False, default="")
    base_url: str = "https://openrouter.ai/api/v1"
    model: str = "openrouter/free"
    max_tokens: int = 6000
    reasoning_max_tokens: int = 1500
    timeout_seconds: float = 30.0
    total_budget_seconds: float = 90.0


@lru_cache
def build_openai_client(api_key: str, base_url: str, timeout_seconds: float) -> OpenAI:
    """One HTTP client per distinct set of credentials, shared across tenants
    that use the same ones (today: all of them).

    Cached on the arguments rather than read from settings, so this file holds
    no configuration of its own - but connections are still pooled rather than
    rebuilt per message."""
    # Timeout per attempt - without it, one stuck call (slow network or
    # provider) could hang with no clear bound, let alone times MAX_ATTEMPTS.
    return OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=timeout_seconds,
        # The SDK has retries of its OWN, and they multiply with MAX_ATTEMPTS
        # below: 30 seconds x 3 attempts x 3 retries = 4.5 minutes of a user
        # waiting with no word. Our own retry loop already covers the case that
        # matters, so this is capped at one.
        max_retries=1,
    )


class OpenRouterClient:
    def __init__(self, config: LlmConfig, prompt_options: PromptOptions) -> None:
        self._config = config
        self._prompt_options = prompt_options

    @property
    def _client(self) -> OpenAI:
        return build_openai_client(
            self._config.api_key, self._config.base_url, self._config.timeout_seconds
        )

    def _extra_body(self) -> dict:
        # Capping reasoning tokens leaves budget for the answer. Without it, a
        # free reasoning model can spend the WHOLE of max_tokens thinking and
        # return empty content - measured at 3000/3000 on six consecutive
        # attempts after the system prompt was tightened.
        if self._config.reasoning_max_tokens > 0:
            return {"reasoning": {"max_tokens": self._config.reasoning_max_tokens}}
        return {}

    def _call_llm(self, messages: list[dict]) -> tuple[str | None, LlmUsage]:
        response = self._client.chat.completions.create(
            model=self._config.model,
            messages=messages,
            temperature=0.2,
            extra_body=self._extra_body(),
            # Some free models behind the "openrouter/free" router are reasoning
            # models that spend MOST (sometimes ALL) of their tokens thinking
            # before they write. A real case was measured where reasoning_tokens
            # == completion_tokens == max_tokens exactly - the model spent the
            # entire budget thinking and had nothing left for the answer.
            # Raising this number does NOT guarantee enough for a given model on
            # a complex question, which is why generate_answer() retries with
            # another model as a second line of defence. The models are free, so
            # raising it costs waiting time rather than money.
            max_tokens=self._config.max_tokens,
        )
        logger.debug(
            "LLM merespons | model_terpilih=%s | finish_reason=%s | usage=%s",
            response.model, response.choices[0].finish_reason, response.usage,
        )

        usage = LlmUsage(
            model=response.model,
            prompt_tokens=response.usage.prompt_tokens if response.usage else 0,
            completion_tokens=response.usage.completion_tokens if response.usage else 0,
            reasoning_tokens=(
                response.usage.completion_tokens_details.reasoning_tokens
                if response.usage and response.usage.completion_tokens_details
                else 0
            )
            or 0,
        )
        return response.choices[0].message.content, usage

    def generate_answer(
        self,
        question: str,
        context_chunks: list[str],
        history: list[tuple[str, str]],
        prompt: PromptOptions | None = None,
    ) -> tuple[str, LlmUsage]:
        context_block = (
            "\n\n---\n\n".join(context_chunks) if context_chunks else "(tidak ada konteks relevan)"
        )

        messages = [
            {"role": "system", "content": build_system_prompt(prompt or self._prompt_options)}
        ]
        for role, text in history:
            messages.append(
                {"role": "user" if role == "user" else "assistant", "content": text}
            )
        messages.append({
            "role": "user",
            "content": f"Konteks dokumen:\n{context_block}\n\nPertanyaan: {question}",
        })
        logger.trace("Prompt lengkap ke LLM | messages=%r", messages)

        last_usage: LlmUsage | None = None
        started = time.monotonic()
        for attempt in range(1, MAX_ATTEMPTS + 1):
            spent = time.monotonic() - started
            if attempt > 1 and spent >= self._config.total_budget_seconds:
                # Stop trying - not because the next attempt would surely fail,
                # but because someone is waiting at the other end.
                logger.error(
                    "Answer time budget exhausted | spent=%.1fs | budget=%.1fs | "
                    "last_attempt=%d",
                    spent, self._config.total_budget_seconds, attempt - 1,
                )
                return FALLBACK_ANSWER, last_usage
            logger.debug(
                "Calling the LLM | model=%s | context_chunks=%d | attempt=%d/%d",
                self._config.model, len(context_chunks), attempt, MAX_ATTEMPTS,
            )
            start = time.monotonic()
            content, usage = self._call_llm(messages)
            elapsed = time.monotonic() - start
            logger.debug(
                "Attempt %d/%d finished in %.2fs | model=%s",
                attempt, MAX_ATTEMPTS, elapsed, usage.model,
            )
            last_usage = usage

            if content:
                return content, usage

            # Empty content - usually a reasoning model that spent its whole
            # token budget thinking, leaving nothing for the answer. Since
            # "openrouter/free" picks a model at random per call, a retry (free,
            # costing only time) often lands on one that behaves better for the
            # same question.
            logger.warning(
                "LLM returned empty content | model=%s | reasoning_tokens=%d/%d | attempt=%d/%d",
                usage.model, usage.reasoning_tokens, usage.completion_tokens,
                attempt, MAX_ATTEMPTS,
            )

        logger.error(
            "LLM still empty after %d attempts | last_model=%s",
            MAX_ATTEMPTS, last_usage.model if last_usage else "?",
        )
        return FALLBACK_ANSWER, last_usage

    def complete(self, messages: list[dict], max_tokens: int | None = None) -> str | None:
        """One raw call to the model, without the HR system prompt.

        Used by the lesson grader, whose prompt comes from a content file.
        Returns None when the model produces no content - a NORMAL outcome on
        free models that spend their token budget reasoning, so the caller
        decides what it means."""
        response = self._client.chat.completions.create(
            model=self._config.model,
            messages=messages,
            temperature=0.2,
            extra_body=self._extra_body(),
            max_tokens=max_tokens or self._config.max_tokens,
        )
        return response.choices[0].message.content

import logging
import time
from functools import lru_cache

from openai import OpenAI

from app.infra.config import get_settings
from app.core.domain.chat import LlmUsage
from app.core.domain.hr_prompt import PromptOptions, build_system_prompt
from app.core.domain.messages import FALLBACK_ANSWER

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3



@lru_cache
def get_llm_client() -> OpenAI:
    settings = get_settings()
    # Timeout per attempt - without it, one stuck call (slow network or
    # provider) could hang with no clear bound, let alone times MAX_ATTEMPTS.
    return OpenAI(
        api_key=settings.openrouter_api_key,
        base_url=settings.openrouter_base_url,
        timeout=settings.llm_timeout_seconds,
        # The SDK has retries of its OWN, and they multiply with MAX_ATTEMPTS
        # below: 30 seconds x 3 attempts x 3 retries = 4.5 minutes of a user
        # waiting with no word. Our own retry loop already covers the case that
        # matters, so this is capped at one.
        max_retries=1,
    )


def _call_llm(client: OpenAI, model: str, messages: list[dict]) -> tuple[str | None, LlmUsage]:
    settings = get_settings()

    # Capping reasoning tokens leaves budget for the answer. Without it, a
    # free reasoning model can spend the WHOLE of max_tokens thinking and
    # return empty content - measured at 3000/3000 on six consecutive attempts
    # after the system prompt was tightened.
    extra_body = {}
    if settings.llm_reasoning_max_tokens > 0:
        extra_body["reasoning"] = {"max_tokens": settings.llm_reasoning_max_tokens}

    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.2,
        extra_body=extra_body,
        # Some free models behind the "openrouter/free" router are reasoning
        # models that spend MOST (sometimes ALL) of their tokens thinking before
        # they write. A real case was measured where reasoning_tokens ==
        # completion_tokens == max_tokens exactly - the model spent the entire
        # budget thinking and had nothing left for the answer. Raising this
        # number does NOT guarantee enough for a given model on a complex
        # question, which is why generate_answer() retries with another model as
        # a second line of defence. The models are free, so raising it costs
        # waiting time rather than money.
        max_tokens=settings.llm_max_tokens,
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


def generate_answer(question: str, context_chunks: list[str], history: list[tuple[str, str]]) -> tuple[str, LlmUsage]:
    settings = get_settings()
    client = get_llm_client()

    context_block = "\n\n---\n\n".join(context_chunks) if context_chunks else "(tidak ada konteks relevan)"

    # Opsi prompt dirakit di sini: adapter boleh membaca config, domain tidak.
    opsi = PromptOptions(
        perusahaan=settings.company_name,
        structure_enabled=settings.response_structure_enabled,
        bold_char=settings.response_bold_char,
        italic_char=settings.response_italic_char,
        max_chars=settings.response_max_chars,
    )
    messages = [{"role": "system", "content": build_system_prompt(opsi)}]
    for role, text in history:
        messages.append({"role": "user" if role == "user" else "assistant", "content": text})
    messages.append({
        "role": "user",
        "content": f"Konteks dokumen:\n{context_block}\n\nPertanyaan: {question}",
    })
    logger.trace("Prompt lengkap ke LLM | messages=%r", messages)

    last_usage: LlmUsage | None = None
    started = time.monotonic()
    for attempt in range(1, MAX_ATTEMPTS + 1):
        spent = time.monotonic() - started
        if attempt > 1 and spent >= settings.llm_total_budget_seconds:
            # Stop trying - not because the next attempt would surely fail,
            # but because someone is waiting at the other end.
            logger.error(
                "Answer time budget exhausted | spent=%.1fs | budget=%.1fs | "
                "last_attempt=%d",
                spent, settings.llm_total_budget_seconds, attempt - 1,
            )
            return FALLBACK_ANSWER, last_usage
        logger.debug(
            "Calling the LLM | model=%s | context_chunks=%d | attempt=%d/%d",
            settings.openrouter_model, len(context_chunks), attempt, MAX_ATTEMPTS,
        )
        start = time.monotonic()
        content, usage = _call_llm(client, settings.openrouter_model, messages)
        elapsed = time.monotonic() - start
        logger.debug("Attempt %d/%d finished in %.2fs | model=%s", attempt, MAX_ATTEMPTS, elapsed, usage.model)
        last_usage = usage

        if content:
            return content, usage

        # Empty content - usually a reasoning model that spent its whole token
        # budget thinking, leaving nothing for the answer. Since
        # "openrouter/free" picks a model at random per call, a retry (free,
        # costing only time) often lands on one that behaves better for the
        # same question.
        logger.warning(
            "LLM returned empty content | model=%s | reasoning_tokens=%d/%d | attempt=%d/%d",
            usage.model, usage.reasoning_tokens, usage.completion_tokens, attempt, MAX_ATTEMPTS,
        )

    logger.error(
        "LLM still empty after %d attempts | last_model=%s", MAX_ATTEMPTS, last_usage.model if last_usage else "?",
    )
    return FALLBACK_ANSWER, last_usage


def complete(messages: list[dict], max_tokens: int | None = None) -> str | None:
    """One raw call to the model, without the HR system prompt.

    Used by the lesson grader, whose prompt comes from a content file. Returns
    None when the model produces no content - a NORMAL outcome on free models
    that spend their token budget reasoning, so the caller decides what it
    means."""
    settings = get_settings()
    extra_body = {}
    if settings.llm_reasoning_max_tokens > 0:
        extra_body["reasoning"] = {"max_tokens": settings.llm_reasoning_max_tokens}

    response = get_llm_client().chat.completions.create(
        model=settings.openrouter_model,
        messages=messages,
        temperature=0.2,
        extra_body=extra_body,
        max_tokens=max_tokens or settings.llm_max_tokens,
    )
    return response.choices[0].message.content

"""Answering an HR question from the company documents.

The three things it needs - vector search, embeddings and a language model -
all arrive through ports. This use case does not know that the embeddings come
from Voyage, the vectors live in pgvector, or the model is reached through
OpenRouter; replacing any of the three touches no line in this file.
"""

import logging
from dataclasses import dataclass

from app.core.domain.chat import RagAnswer
from app.core.domain.guardrail import ESCALATION_MESSAGE, should_escalate
from app.core.domain.hr_prompt import PromptOptions
from app.core.domain.source_notice import append_demo_notice
from app.core.port import EmbeddingModel, LanguageModel, VectorStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RagSettings:
    """What one search may use, and how much of it."""

    top_k: int = 5
    #: This threshold is NOT the relevance judge - see guardrail.should_escalate().
    #: Its job is to filter the genuinely empty cases so they do not waste an
    #: LLM call.
    relevance_threshold: float = 0.15

    #: Which documents this agent may answer from. EMPTY means all of the
    #: tenant's documents, which is what an agent nobody has assigned documents
    #: to should do - the other reading, "none", would make it answer "not
    #: found in the documents" to everything while looking perfectly healthy.
    document_ids: tuple[int, ...] = ()


class RagUseCase:
    def __init__(
        self,
        *,
        vectors: VectorStore,
        embeddings: EmbeddingModel,
        llm: LanguageModel,
        settings: RagSettings = RagSettings(),
    ) -> None:
        self._vectors = vectors
        self._embeddings = embeddings
        self._llm = llm
        self._settings = settings

    def answer_question(
        self,
        question: str,
        history: list[tuple[str, str]],
        settings: RagSettings | None = None,
        prompt: PromptOptions | None = None,
    ) -> RagAnswer:
        """Answer one question.

        settings and prompt are per-CALL because they belong to the agent being
        spoken to, not to the tenant: two question-and-answer agents in one
        company can draw on different documents and introduce themselves
        differently. None falls back to what this use case was built with."""
        active = settings or self._settings
        top_k = active.top_k
        threshold = active.relevance_threshold

        query_embedding = self._embeddings.embed_query(question)
        logger.debug("Query embedded | dimensions=%d", len(query_embedding))

        chunks = self._vectors.search_similar_chunks(
            query_embedding, top_k=top_k, document_ids=active.document_ids
        )
        logger.debug(
            "Retrieval done | top_k=%d | documents=%s | results=%d | similarity_scores=%s",
            top_k,
            list(active.document_ids) or "semua",
            len(chunks),
            [round(c.similarity, 4) for c in chunks],
        )
        for c in chunks:
            logger.trace(
                "Candidate chunk | document=%s | similarity=%.4f | content=%r",
                c.document_title, c.similarity, c.content,
            )

        if should_escalate(chunks, threshold):
            top = chunks[0].similarity if chunks else 0.0
            logger.info(
                "Guardrail: ESCALATED | top_similarity=%.4f | threshold=%.4f", top, threshold
            )
            return RagAnswer(
                answer=ESCALATION_MESSAGE,
                escalated=True,
                top_similarity=top,
                matched_chunks=chunks,
            )

        logger.debug(
            "Guardrail: PASSED | top_similarity=%.4f >= threshold=%.4f",
            chunks[0].similarity, threshold,
        )

        context_texts = [f"[{c.document_title}]\n{c.content}" for c in chunks]
        answer_text, usage = self._llm.generate_answer(question, context_texts, history, prompt)
        answer_text = append_demo_notice(answer_text, chunks)

        return RagAnswer(
            answer=answer_text,
            escalated=False,
            top_similarity=chunks[0].similarity,
            matched_chunks=chunks,
            usage=usage,
        )

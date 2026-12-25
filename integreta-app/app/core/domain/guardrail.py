from app.core.domain.chat import RetrievedChunk

ESCALATION_MESSAGE = (
    "Maaf, saya tidak menemukan referensi yang cukup relevan di dokumen SOP/peraturan "
    "untuk menjawab pertanyaan ini dengan yakin. Pertanyaan ini akan dieskalasi ke tim "
    "HR/compliance untuk dijawab langsung."
)


def should_escalate(chunks: list[RetrievedChunk], threshold: float) -> bool:
    """Decide whether to stop a question before spending an LLM call on it.

    THIS THRESHOLD'S ROLE HAS CHANGED. It used to be the judge of answered
    versus escalated. Measuring against the real corpus showed that cannot
    work: the scores of questions that deserve an answer (0.19-0.65) overlap
    completely with the ones that should be refused (0.26-0.51). "Who is the
    president of Indonesia" scored 0.511 while "plafon mcu" scored only 0.190 -
    no single number separates them.

    The cause is structural: short questions embed badly, and on a small corpus
    cosine similarity always finds something vaguely close.

    The threshold is now only a COST GUARD - it filters the genuinely empty
    cases so they do not waste an LLM call. Deciding "found or not found" is
    left to the accuracy protocol in the system prompt, which in testing made
    the right call in all three cases where the threshold made the wrong one."""
    if not chunks:
        return True
    return chunks[0].similarity < threshold

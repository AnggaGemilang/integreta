from app.core.domain.chat import RetrievedChunk

# Sample documents carry this marker in their title from the moment they are
# ingested.
DEMO_TITLE_MARKER = "[CONTOH FIKTIF]"

DEMO_NOTICE = (
    "Catatan: jawaban ini merujuk dokumen contoh yang isinya fiktif, "
    "bukan peraturan resmi perusahaan. Pastikan ke tim HR sebelum dipakai."
)


def has_demo_source(chunks: list[RetrievedChunk]) -> bool:
    return any(DEMO_TITLE_MARKER in c.document_title for c in chunks)


def append_demo_notice(answer: str, chunks: list[RetrievedChunk]) -> str:
    """Add a notice when the answer draws on a sample document.

    The marker in the document title does reach the model as part of the
    context, but the model was observed dropping it when writing citations -
    the answer then reads as if it quotes a real company rule. Since the stake
    is an employee acting on an invented figure, the notice is added in code
    rather than left to the prompt.

    Not duplicated if the model happened to write it already."""
    if not has_demo_source(chunks) or DEMO_NOTICE in answer:
        return answer
    return f"{answer.rstrip()}\n\n{DEMO_NOTICE}"

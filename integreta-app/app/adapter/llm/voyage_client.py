import logging
from functools import lru_cache

import voyageai

from app.infra.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache
def get_embedding_client() -> voyageai.Client:
    settings = get_settings()
    return voyageai.Client(api_key=settings.voyage_api_key)


def embed_query(text: str) -> list[float]:
    settings = get_settings()
    client = get_embedding_client()
    logger.trace("Embed query | text=%r", text)
    result = client.embed([text], model=settings.voyage_model, input_type="query")
    return result.embeddings[0]


def embed_documents(texts: list[str]) -> list[list[float]]:
    settings = get_settings()
    client = get_embedding_client()
    logger.debug("Embed %d chunk dokumen | model=%s", len(texts), settings.voyage_model)
    result = client.embed(texts, model=settings.voyage_model, input_type="document")
    return result.embeddings

"""Memasukkan satu dokumen peraturan ke dalam basis pencarian.

The order: read the text, split it, turn it into vectors, store it. All three
outside pieces - the file reader, the embedding model and the vector store -
arrive through ports, so replacing any of them touches no line in this file.
"""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.core.domain.chunking import chunk_text
from app.core.port import EmbeddingModel, VectorStore

logger = logging.getLogger(__name__)


class DocumentReader(Protocol):
    """Reads the text content of a document file."""

    def read(self, file_path: Path) -> str: ...


@dataclass(frozen=True)
class ChunkSettings:
    size_chars: int = 1200
    overlap_chars: int = 150


class IngestionUseCase:
    def __init__(
        self,
        *,
        reader: DocumentReader,
        embeddings: EmbeddingModel,
        vectors: VectorStore,
        chunks: ChunkSettings = ChunkSettings(),
    ) -> None:
        self._reader = reader
        self._embeddings = embeddings
        self._vectors = vectors
        self._chunks = chunks

    def ingest_file(
        self, file_path: Path, title: str | None = None, version: str | None = None
    ) -> int:
        logger.info("Mulai ingest dokumen | file=%s", file_path.name)

        raw_text = self._reader.read(file_path)
        logger.debug(
            "Teks diekstrak | file=%s | panjang_karakter=%d", file_path.name, len(raw_text)
        )

        chunks = chunk_text(raw_text, self._chunks.size_chars, self._chunks.overlap_chars)
        if not chunks:
            # Failing here usually means a scanned PDF with no text layer.
            # Better to stop openly than to store an empty document that would
            # never show up in search results.
            logger.error("No text could be extracted | file=%s", file_path.name)
            raise ValueError(f"No text could be extracted from {file_path}")
        logger.debug("Dokumen dipecah jadi %d chunk | file=%s", len(chunks), file_path.name)

        embeddings = self._embeddings.embed_documents(chunks)

        document_id = self._vectors.insert_document(
            title=title or file_path.stem,
            source_path=str(file_path),
            version=version,
        )
        self._vectors.insert_chunks(document_id, chunks, embeddings)
        logger.info(
            "Ingest selesai | document_id=%d | file=%s | jumlah_chunk=%d",
            document_id, file_path.name, len(chunks),
        )
        return document_id

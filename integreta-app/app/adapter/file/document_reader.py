"""Membaca isi teks dari berkas dokumen di disk.

It lives in an adapter because the work really is I/O plus a dependency on
format libraries: pypdf for PDF, python-docx for DOCX. The ingest use case only
needs to ask for the text.
"""

import logging
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

logger = logging.getLogger(__name__)


class LocalDocumentReader:
    def read(self, file_path: Path) -> str:
        suffix = file_path.suffix.lower()
        if suffix == ".pdf":
            reader = PdfReader(str(file_path))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        if suffix == ".docx":
            doc = DocxDocument(str(file_path))
            return "\n".join(p.text for p in doc.paragraphs)
        if suffix in (".txt", ".md"):
            return file_path.read_text(encoding="utf-8")
        raise ValueError(f"Format file belum didukung: {suffix}")

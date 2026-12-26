import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.adapter.rest.deps import tenant_container
from app.core.domain.chat import DocumentOut
from app.wiring import Container

router = APIRouter(prefix="/documents", tags=["documents"])

ALLOWED_SUFFIXES = {".pdf", ".docx", ".txt", ".md"}


@router.post("", status_code=201)
def upload_document(
    file: UploadFile = File(...),
    title: str | None = None,
    version: str | None = None,
    c: Container = Depends(tenant_container),
):
    """Upload 1 dokumen SOP/peraturan untuk di-chunk, di-embed, dan disimpan ke vector DB."""
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=400, detail=f"Format tidak didukung: {suffix}")

    # file upload disimpan di direktori temp terisolasi sebelum diproses
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir) / f"upload{suffix}"
        tmp_path.write_bytes(file.file.read())
        document_id = c.ingestion.ingest_file(
            tmp_path, title=title or file.filename, version=version
        )

    return {"document_id": document_id, "status": "ingested"}


@router.get("", response_model=list[DocumentOut])
def get_documents(c: Container = Depends(tenant_container)):
    return c.vectors.list_documents()


@router.get("/{document_id}", response_model=DocumentOut)
def get_document_detail(document_id: int, c: Container = Depends(tenant_container)):
    doc = c.vectors.get_document(document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Dokumen tidak ditemukan")
    return doc


@router.delete("/{document_id}", status_code=204)
def remove_document(document_id: int, c: Container = Depends(tenant_container)):
    if not c.vectors.delete_document(document_id):
        raise HTTPException(status_code=404, detail="Dokumen tidak ditemukan")

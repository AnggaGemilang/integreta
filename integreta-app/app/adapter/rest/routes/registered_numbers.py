import io
import re

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from openpyxl import load_workbook

from app.adapter.rest.deps import tenant_container
from app.adapter.rest.dto_employee import (
    EmployeeImportResult,
    EmployeeImportRowError,
    RegisteredNumberIn,
    RegisteredNumberOut,
    RegisteredNumberPage,
    RegisteredNumberUpdate,
)
from app.wiring import Container

router = APIRouter(prefix="/registered-numbers", tags=["registered-numbers"])

# Sama dengan validatePhone() di integreta-web/src/app/employees/page.tsx -
# dua tempat sengaja menegakkan aturan yang sama (format internasional, tanpa
# awalan 0), karena nomor pengirim WhatsApp SELALU datang dalam bentuk ini.
# Form tambah-satu-per-satu divalidasi di browser; impor Excel TIDAK lewat
# form itu sama sekali, jadi baris ini adalah satu-satunya penjaga untuk jalur
# itu.
_PHONE_RE = re.compile(r"^\d{8,15}$")


def _validate_phone(phone: str) -> str | None:
    if phone.startswith("0"):
        return "Jangan pakai awalan '0' - gunakan kode negara (mis. 62...)."
    if not _PHONE_RE.fullmatch(phone):
        return "Nomor harus 8-15 digit angka saja, tanpa spasi/+/tanda baca."
    return None


# Header kolom di berkas Excel (tidak peka besar/kecil huruf dan spasi tepi -
# lihat _normalize_header), dipetakan ke nama kolom di database. "nik" adalah
# nama yang terlihat pengguna (lihat diskusi label di employees/page.tsx);
# "employee_id" tetap nama kolomnya di database.
_HEADER_MAP = {
    "nomor whatsapp": "phone_number",
    "whatsapp": "phone_number",
    "no whatsapp": "phone_number",
    "nama": "name",
    "nik": "employee_id",
    "departemen": "department",
    "department": "department",
    "jabatan": "position",
    "posisi": "position",
    "area": "area",
}


def _normalize_header(cell: object) -> str | None:
    if cell is None:
        return None
    return str(cell).strip().lower()


@router.get("", response_model=RegisteredNumberPage)
def list_numbers(
    include_inactive: bool = Query(default=True),
    limit: int = Query(default=50, le=200),
    offset: int = 0,
    c: Container = Depends(tenant_container),
):
    employees = c.employees
    return RegisteredNumberPage(
        items=employees.list_registered_numbers(
            include_inactive=include_inactive, limit=limit, offset=offset
        ),
        total=employees.count_registered_numbers(include_inactive=include_inactive),
        limit=limit,
        offset=offset,
    )


@router.get("/{phone_number}", response_model=RegisteredNumberOut)
def read_number(phone_number: str, c: Container = Depends(tenant_container)):
    row = c.employees.get_registered_number(phone_number)
    if row is None:
        raise HTTPException(status_code=404, detail="Nomor tidak ditemukan")
    return row


@router.post("", response_model=RegisteredNumberOut, status_code=201)
def add_number(payload: RegisteredNumberIn, c: Container = Depends(tenant_container)):
    return c.employees.register_number(**payload.model_dump())


@router.patch("/{phone_number}", response_model=RegisteredNumberOut)
def edit_number(
    phone_number: str,
    payload: RegisteredNumberUpdate,
    c: Container = Depends(tenant_container),
):
    """Change part of a record.

    Used, among other things, to deactivate an employee (is_active=false)
    without deleting them - conversation history and lesson attempts still
    refer to that person."""
    row = c.employees.update_number(phone_number, payload.model_dump(exclude_unset=True))
    if row is None:
        raise HTTPException(status_code=404, detail="Nomor tidak ditemukan")
    return row


@router.delete("/{phone_number}", status_code=204)
def remove_number(phone_number: str, c: Container = Depends(tenant_container)):
    if not c.employees.unregister_number(phone_number):
        raise HTTPException(status_code=404, detail="Nomor tidak ditemukan")


@router.post("/import", response_model=EmployeeImportResult)
def import_numbers(file: UploadFile = File(...), c: Container = Depends(tenant_container)):
    """Impor massal dari Excel - dibuat untuk 500-1000 baris sekaligus, jauh
    lebih banyak dari yang masuk akal diketik satu-satu lewat form di atas.

    Baris yang gagal (nomor kosong/salah format, atau NIK bentrok dengan
    karyawan lain) TIDAK menggagalkan seluruh impor - setiap baris berdiri
    sendiri, dan baris yang valid tetap tersimpan. Orangnya membenahi baris
    yang gagal dari daftar error yang dikembalikan, bukan mengulang seluruh
    berkas dari awal."""
    suffix = (file.filename or "").lower()
    if not suffix.endswith((".xlsx", ".xlsm")):
        raise HTTPException(status_code=400, detail="Berkas harus .xlsx (Excel).")

    try:
        wb = load_workbook(io.BytesIO(file.file.read()), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl bisa melempar banyak jenis error untuk berkas rusak
        raise HTTPException(status_code=400, detail=f"Berkas Excel tidak bisa dibaca: {exc}") from None

    sheet = wb.active
    baris_iter = sheet.iter_rows(values_only=True)
    try:
        header_row = next(baris_iter)
    except StopIteration:
        raise HTTPException(status_code=400, detail="Berkas kosong, tidak ada baris header.") from None

    kolom: dict[int, str] = {}
    for idx, cell in enumerate(header_row):
        nama = _normalize_header(cell)
        if nama and nama in _HEADER_MAP:
            kolom[idx] = _HEADER_MAP[nama]

    if "phone_number" not in kolom.values():
        raise HTTPException(
            status_code=400,
            detail="Tidak ada kolom nomor WhatsApp di header (coba 'Nomor WhatsApp').",
        )

    dipakai: set[str] = set()
    valid_rows: list[dict] = []
    errors: list[EmployeeImportRowError] = []

    # row_num dimulai dari 2 (baris 1 = header) supaya cocok dengan nomor
    # baris yang dilihat orangnya saat membuka berkas Excel yang sama.
    for row_num, raw_row in enumerate(baris_iter, start=2):
        data: dict[str, str | None] = {}
        for idx, field in kolom.items():
            value = raw_row[idx] if idx < len(raw_row) else None
            data[field] = str(value).strip() if value is not None and str(value).strip() else None

        phone = data.get("phone_number")
        if not phone:
            continue  # baris betul-betul kosong, bukan error - lewati diam-diam

        masalah = _validate_phone(phone)
        if masalah:
            errors.append(EmployeeImportRowError(row=row_num, message=masalah))
            continue
        if phone in dipakai:
            errors.append(
                EmployeeImportRowError(row=row_num, message=f"Nomor {phone} dobel di berkas ini.")
            )
            continue

        dipakai.add(phone)
        valid_rows.append(data)

    c.employees.bulk_upsert(valid_rows)
    return EmployeeImportResult(imported=len(valid_rows), errors=errors)

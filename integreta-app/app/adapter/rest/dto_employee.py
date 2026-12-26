from datetime import datetime

from pydantic import BaseModel


class RegisteredNumberIn(BaseModel):
    # Wajib format internasional (62...), bukan awalan 0. Nomor pengirim dari
    # WhatsApp webhooks carry numbers in international format, so a number
    # starting with 0 would never match and that person would always be told
    # their number is not registered.
    phone_number: str
    name: str | None = None
    # NIK di label UI (lihat employees/page.tsx) - nama kolomnya tetap
    # employee_id di sini dan di database, supaya tidak ada migrasi kolom
    # untuk sekadar ganti label tampilan.
    employee_id: str | None = None
    department: str | None = None
    # Jabatan/posisi (staff, supervisor, manager, dst) - dimensi breakdown
    # untuk laporan visualisasi lesson, ditentukan bareng pemilik produk.
    position: str | None = None
    area: str | None = None
    is_active: bool = True


class RegisteredNumberUpdate(BaseModel):
    """A partial change. Fields not sent are left as they are.

    phone_number deliberately cannot be changed - it is both the primary key
    and the key incoming messages are matched on."""

    name: str | None = None
    employee_id: str | None = None
    department: str | None = None
    position: str | None = None
    area: str | None = None
    is_active: bool | None = None


class RegisteredNumberOut(BaseModel):
    phone_number: str
    name: str | None
    employee_id: str | None
    department: str | None
    position: str | None
    area: str | None
    is_active: bool
    created_at: datetime


class RegisteredNumberPage(BaseModel):
    """Satu halaman dari daftar karyawan, bukan daftar penuh.

    Tenant bisa punya 500-1000 karyawan (lihat diskusi fitur import Excel) -
    mengirim semuanya sekaligus di setiap pemuatan halaman adalah pemborosan
    yang sama sekali tidak perlu. Bentuknya sengaja disamakan dengan
    ConversationLogPage (items/total/limit/offset) di app/core/domain/chat.py -
    satu konvensi paginasi untuk seluruh API, bukan dua pola berbeda yang
    kebetulan mirip."""

    items: list[RegisteredNumberOut]
    total: int
    limit: int
    offset: int


class EmployeeImportRowError(BaseModel):
    """Satu baris gagal diimpor - row mengacu ke nomor baris di berkas Excel
    (1-based, termasuk header), supaya orangnya bisa langsung membuka berkas
    dan mencocokkan, bukan menghitung ulang indeks array."""

    row: int
    message: str


class EmployeeImportResult(BaseModel):
    imported: int
    errors: list[EmployeeImportRowError]

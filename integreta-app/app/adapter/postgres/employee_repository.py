"""Who is allowed to use the bot, per tenant.

Bound to a tenant at construction rather than taking one per call: the port in
app/core/port/repositories.py keeps the signatures it always had, so no use
case and no test double has to learn that tenants exist. app/wiring.py decides
which tenant an instance belongs to, which is the one place that is supposed to
know.

A phone number is no longer an identity on its own - it is an identity inside a
tenant. The same person can be a contractor at two clients, and the primary key
has been (tenant_id, phone_number) since migration 009.
"""

from app.infra.database import get_pool

_COLUMNS = [
    "phone_number", "name", "employee_id", "department", "position",
    "area", "is_active", "created_at",
]
_SELECT = ", ".join(_COLUMNS)

# The columns the API may change. phone_number is not among them: it is part of
# the primary key and the key incoming messages are matched on - changing it
# would move someone else's whole history onto a new number without a trace.
_UPDATABLE = ("name", "employee_id", "department", "position", "area", "is_active")


class EmployeeRepository:
    def __init__(self, tenant_id: int) -> None:
        self._tenant_id = tenant_id

    def is_registered(self, phone_number: str) -> bool:
        """The gate on using the bot. A deactivated employee does NOT pass, but
        their record stays: conversation history and lesson attempts still refer
        to it."""
        pool = get_pool()
        with pool.connection() as conn:
            row = conn.execute(
                "SELECT 1 FROM registered_numbers "
                "WHERE tenant_id = %s AND phone_number = %s AND is_active",
                (self._tenant_id, phone_number),
            ).fetchone()
            return row is not None

    def employee_id_for(self, phone_number: str) -> str | None:
        """The employee id behind this phone number, if there is one.

        Used when recording sessions and lesson attempts. The value is COPIED
        onto the record rather than joined at report time - an employee can
        change numbers, and their history has to stay attached to them."""
        pool = get_pool()
        with pool.connection() as conn:
            row = conn.execute(
                "SELECT employee_id FROM registered_numbers "
                "WHERE tenant_id = %s AND phone_number = %s",
                (self._tenant_id, phone_number),
            ).fetchone()
            return row[0] if row else None

    def get_registered_number(self, phone_number: str) -> dict | None:
        pool = get_pool()
        with pool.connection() as conn:
            row = conn.execute(
                f"SELECT {_SELECT} FROM registered_numbers "
                f"WHERE tenant_id = %s AND phone_number = %s",
                (self._tenant_id, phone_number),
            ).fetchone()
            return dict(zip(_COLUMNS, row)) if row else None

    def register_number(
        self,
        phone_number: str,
        name: str | None = None,
        employee_id: str | None = None,
        department: str | None = None,
        position: str | None = None,
        area: str | None = None,
        is_active: bool = True,
    ) -> dict:
        pool = get_pool()
        with pool.connection() as conn:
            # ON CONFLICT names the whole primary key. (phone_number) alone
            # stopped being unique in 009 and would raise here instead of
            # updating - the same number can now belong to two tenants.
            row = conn.execute(
                f"""
                INSERT INTO registered_numbers
                    (tenant_id, phone_number, name, employee_id, department, position, area, is_active)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, phone_number) DO UPDATE SET
                    name        = EXCLUDED.name,
                    employee_id = EXCLUDED.employee_id,
                    department  = EXCLUDED.department,
                    position    = EXCLUDED.position,
                    area        = EXCLUDED.area,
                    is_active   = EXCLUDED.is_active
                RETURNING {_SELECT}
                """,
                (self._tenant_id, phone_number, name, employee_id, department,
                 position, area, is_active),
            ).fetchone()
            return dict(zip(_COLUMNS, row))

    def update_number(self, phone_number: str, changes: dict) -> dict | None:
        """Change some columns. Columns not named are left alone - unlike
        register_number, which overwrites everything.

        Returns None when the number does not exist, so the route can answer
        404."""
        bersih = {k: v for k, v in changes.items() if k in _UPDATABLE}
        if not bersih:
            return self.get_registered_number(phone_number)

        set_clause = ", ".join(f"{k} = %s" for k in bersih)
        pool = get_pool()
        with pool.connection() as conn:
            row = conn.execute(
                f"UPDATE registered_numbers SET {set_clause} "
                f"WHERE tenant_id = %s AND phone_number = %s RETURNING {_SELECT}",
                (*bersih.values(), self._tenant_id, phone_number),
            ).fetchone()
            return dict(zip(_COLUMNS, row)) if row else None

    def list_registered_numbers(
        self,
        include_inactive: bool = True,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[dict]:
        """limit=None mengembalikan semuanya - dipertahankan untuk pemanggil
        lama (mis. laporan) yang sungguh butuh seluruh daftar sekaligus. Rute
        HTTP (registered_numbers.py) SELALU mengirim limit: 500-1000 baris
        sekali kirim adalah payload yang tidak perlu untuk satu halaman
        tabel."""
        pool = get_pool()
        # WHERE tenant_id stays written out in the statement, with only the
        # optional filter interpolated. Assembling the whole WHERE clause from
        # a list would hide the tenant term from anyone reading the query - and
        # from tests/test_tenant_isolation.py, which reads it the same way.
        active_only = "" if include_inactive else " AND is_active"
        limit_clause = "" if limit is None else " LIMIT %s OFFSET %s"
        params = (self._tenant_id,) if limit is None else (self._tenant_id, limit, offset)
        with pool.connection() as conn:
            rows = conn.execute(
                f"SELECT {_SELECT} FROM registered_numbers "
                f"WHERE tenant_id = %s{active_only} ORDER BY created_at DESC{limit_clause}",
                params,
            ).fetchall()
            return [dict(zip(_COLUMNS, row)) for row in rows]

    def count_registered_numbers(self, include_inactive: bool = True) -> int:
        pool = get_pool()
        active_only = "" if include_inactive else " AND is_active"
        with pool.connection() as conn:
            row = conn.execute(
                f"SELECT count(*) FROM registered_numbers WHERE tenant_id = %s{active_only}",
                (self._tenant_id,),
            ).fetchone()
            return row[0]

    def unregister_number(self, phone_number: str) -> bool:
        pool = get_pool()
        with pool.connection() as conn:
            result = conn.execute(
                "DELETE FROM registered_numbers WHERE tenant_id = %s AND phone_number = %s",
                (self._tenant_id, phone_number),
            )
            return result.rowcount > 0

    def bulk_upsert(self, rows: list[dict]) -> None:
        """Dipakai oleh impor Excel - satu transaksi untuk seluruh berkas,
        supaya berkas yang separuh jalan gagal tidak meninggalkan data
        separuh ter-upsert. Validasi per baris (format telepon, dst) adalah
        tanggung jawab pemanggil (lihat routes/registered_numbers.py) -
        method ini murni penyimpanan, sama seperti register_number di atas
        yang juga tidak memvalidasi apa pun."""
        if not rows:
            return
        pool = get_pool()
        with pool.connection() as conn, conn.transaction():
            for r in rows:
                conn.execute(
                    f"""
                    INSERT INTO registered_numbers
                        (tenant_id, phone_number, name, employee_id, department, position, area, is_active)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE)
                    ON CONFLICT (tenant_id, phone_number) DO UPDATE SET
                        name        = EXCLUDED.name,
                        employee_id = EXCLUDED.employee_id,
                        department  = EXCLUDED.department,
                        position    = EXCLUDED.position,
                        area        = EXCLUDED.area
                    -- is_active SENGAJA tidak ditimpa di sini (beda dari
                    -- register_number di atas, yang menimpanya): mengimpor
                    -- ulang berkas yang sama tidak boleh diam-diam
                    -- mengaktifkan lagi karyawan yang sudah dinonaktifkan
                    -- manual lewat tabel. Baris BARU tetap lahir aktif
                    -- (TRUE di VALUES).
                    """,
                    (
                        self._tenant_id, r["phone_number"], r.get("name"),
                        r.get("employee_id"), r.get("department"),
                        r.get("position"), r.get("area"),
                    ),
                )

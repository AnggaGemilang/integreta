from app.infra.database import get_pool

_COLUMNS = [
    "phone_number", "name", "employee_id", "department", "cohort",
    "area", "is_active", "created_at",
]
_SELECT = ", ".join(_COLUMNS)

# The columns the API may change. phone_number is not among them: it is both
# the primary key and the key incoming messages are matched on - changing it
# would move someone else's whole history onto a new number without a trace.
_UPDATABLE = ("name", "employee_id", "department", "cohort", "area", "is_active")


def is_registered(phone_number: str) -> bool:
    """The gate on using the bot. A deactivated employee does NOT pass, but
    their record stays: conversation history and lesson attempts still refer
    to it."""
    pool = get_pool()
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM registered_numbers WHERE phone_number = %s AND is_active",
            (phone_number,),
        ).fetchone()
        return row is not None


def employee_id_for(phone_number: str) -> str | None:
    """The employee id behind this phone number, if there is one.

    Used when recording sessions and lesson attempts. The value is COPIED onto
    the record rather than joined at report time - an employee can change
    numbers, and their history has to stay attached to them."""
    pool = get_pool()
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT employee_id FROM registered_numbers WHERE phone_number = %s",
            (phone_number,),
        ).fetchone()
        return row[0] if row else None


def get_registered_number(phone_number: str) -> dict | None:
    pool = get_pool()
    with pool.connection() as conn:
        row = conn.execute(
            f"SELECT {_SELECT} FROM registered_numbers WHERE phone_number = %s",
            (phone_number,),
        ).fetchone()
        return dict(zip(_COLUMNS, row)) if row else None


def register_number(
    phone_number: str,
    name: str | None = None,
    employee_id: str | None = None,
    department: str | None = None,
    cohort: str | None = None,
    area: str | None = None,
    is_active: bool = True,
) -> dict:
    pool = get_pool()
    with pool.connection() as conn:
        row = conn.execute(
            f"""
            INSERT INTO registered_numbers
                (phone_number, name, employee_id, department, cohort, area, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (phone_number) DO UPDATE SET
                name        = EXCLUDED.name,
                employee_id = EXCLUDED.employee_id,
                department  = EXCLUDED.department,
                cohort      = EXCLUDED.cohort,
                area        = EXCLUDED.area,
                is_active   = EXCLUDED.is_active
            RETURNING {_SELECT}
            """,
            (phone_number, name, employee_id, department, cohort, area, is_active),
        ).fetchone()
        return dict(zip(_COLUMNS, row))


def update_number(phone_number: str, changes: dict) -> dict | None:
    """Change some columns. Columns not named are left alone - unlike
    register_number, which overwrites everything.

    Returns None when the number does not exist, so the route can answer 404."""
    bersih = {k: v for k, v in changes.items() if k in _UPDATABLE}
    if not bersih:
        return get_registered_number(phone_number)

    set_clause = ", ".join(f"{k} = %s" for k in bersih)
    pool = get_pool()
    with pool.connection() as conn:
        row = conn.execute(
            f"UPDATE registered_numbers SET {set_clause} WHERE phone_number = %s RETURNING {_SELECT}",
            (*bersih.values(), phone_number),
        ).fetchone()
        return dict(zip(_COLUMNS, row)) if row else None


def list_registered_numbers(include_inactive: bool = True) -> list[dict]:
    pool = get_pool()
    where = "" if include_inactive else "WHERE is_active"
    with pool.connection() as conn:
        rows = conn.execute(
            f"SELECT {_SELECT} FROM registered_numbers {where} ORDER BY created_at DESC"
        ).fetchall()
        return [dict(zip(_COLUMNS, row)) for row in rows]


def unregister_number(phone_number: str) -> bool:
    pool = get_pool()
    with pool.connection() as conn:
        result = conn.execute(
            "DELETE FROM registered_numbers WHERE phone_number = %s", (phone_number,)
        )
        return result.rowcount > 0

from datetime import datetime

from pydantic import BaseModel


class RegisteredNumberIn(BaseModel):
    # Wajib format internasional (62...), bukan awalan 0. Nomor pengirim dari
    # WhatsApp webhooks carry numbers in international format, so a number
    # starting with 0 would never match and that person would always be told
    # their number is not registered.
    phone_number: str
    name: str | None = None
    employee_id: str | None = None
    department: str | None = None
    cohort: str | None = None
    area: str | None = None
    is_active: bool = True


class RegisteredNumberUpdate(BaseModel):
    """A partial change. Fields not sent are left as they are.

    phone_number deliberately cannot be changed - it is both the primary key
    and the key incoming messages are matched on."""

    name: str | None = None
    employee_id: str | None = None
    department: str | None = None
    cohort: str | None = None
    area: str | None = None
    is_active: bool | None = None


class RegisteredNumberOut(BaseModel):
    phone_number: str
    name: str | None
    employee_id: str | None
    department: str | None
    cohort: str | None
    area: str | None
    is_active: bool
    created_at: datetime

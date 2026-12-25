from fastapi import APIRouter, Depends, HTTPException, Query

from app.adapter.rest.deps import require_admin_key
from app.wiring import container
from app.adapter.rest.dto_employee import (
    RegisteredNumberIn,
    RegisteredNumberOut,
    RegisteredNumberUpdate,
)

router = APIRouter(
    prefix="/registered-numbers", tags=["registered-numbers"], dependencies=[Depends(require_admin_key)]
)


@router.get("", response_model=list[RegisteredNumberOut])
def list_numbers(include_inactive: bool = Query(default=True)):
    return container().employees.list_registered_numbers(include_inactive=include_inactive)


@router.get("/{phone_number}", response_model=RegisteredNumberOut)
def read_number(phone_number: str):
    row = container().employees.get_registered_number(phone_number)
    if row is None:
        raise HTTPException(status_code=404, detail="Nomor tidak ditemukan")
    return row


@router.post("", response_model=RegisteredNumberOut, status_code=201)
def add_number(payload: RegisteredNumberIn):
    return container().employees.register_number(**payload.model_dump())


@router.patch("/{phone_number}", response_model=RegisteredNumberOut)
def edit_number(phone_number: str, payload: RegisteredNumberUpdate):
    """Change part of a record.

    Used, among other things, to deactivate an employee (is_active=false)
    without deleting them - conversation history and lesson attempts still
    refer to that person."""
    row = container().employees.update_number(phone_number, payload.model_dump(exclude_unset=True))
    if row is None:
        raise HTTPException(status_code=404, detail="Nomor tidak ditemukan")
    return row


@router.delete("/{phone_number}", status_code=204)
def remove_number(phone_number: str):
    if not container().employees.unregister_number(phone_number):
        raise HTTPException(status_code=404, detail="Nomor tidak ditemukan")

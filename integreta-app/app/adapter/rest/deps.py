"""What an admin request is allowed to touch, and whose data that is.

require_admin_key used to compare one shared secret from .env and return None -
it authenticated, but it carried no identity, so there was nothing for a route
to scope its queries by. resolve_tenant replaces it: the key IS the identity.
Each tenant has its own, stored only as a SHA-256 digest, and the lookup is by
that digest, so a wrong key costs one index probe and reveals nothing.

Routes depend on `tenant` and ask for `container(tenant.id)`. A route that
forgets gets no container at all, because container() has no zero-argument
form.
"""

from fastapi import Depends, Header, HTTPException

from app.adapter.postgres import tenant_repository
from app.adapter.postgres.tenant_repository import TenantRecord
from app.wiring import Container, container


def resolve_tenant(x_admin_key: str | None = Header(default=None)) -> TenantRecord:
    """The tenant this admin key belongs to.

    Still one shared secret per tenant rather than per user - replace it with
    real accounts once the frontend has a login. What it does buy today is that
    one client's key cannot read another client's data."""
    tenant = tenant_repository.get_by_admin_key(x_admin_key or "")
    if tenant is None:
        raise HTTPException(status_code=401, detail="X-Admin-Key tidak valid")
    return tenant


def tenant_container(tenant: TenantRecord = Depends(resolve_tenant)) -> Container:
    """The assembled world for the authenticated tenant.

    Routes take this instead of calling container() themselves, so "which
    tenant" is settled by the dependency rather than repeated - and repeated
    correctly - in every handler."""
    return container(tenant.id)

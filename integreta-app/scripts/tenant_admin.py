#!/usr/bin/env python3
"""Manage tenant rows from the command line.

Migration 009 created the tenants table and one row ('default') carrying
nothing but defaults, deliberately: a migration must not change behaviour, and
it cannot read .env anyway. This is the other half - it moves the values that
are already in .env into that row, so the running system keeps behaving exactly
as it did while the code starts reading them from the database.

    python scripts/tenant_admin.py --show
    python scripts/tenant_admin.py --import-from-env
    python scripts/tenant_admin.py --set-admin-key 'kunci-baru'
    python scripts/tenant_admin.py --list

The admin key is never stored, only its SHA-256 digest - so --show can tell you
whether a tenant has one, and never what it is.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.adapter.postgres import tenant_repository  # noqa: E402
from app.infra.config import get_settings  # noqa: E402
from app.infra.logging_config import setup_logging  # noqa: E402

#: tenants column <- Settings attribute. Only the values that genuinely belong
#: to one client are here. What stays in .env is what belongs to the
#: deployment: Postgres and Redis, EMBEDDING_DIM (baked into the VECTOR(1024)
#: column by migration 001), VOYAGE_MODEL (a different embedding model per
#: tenant would put incomparable vectors in one shared column and index), the
#: STT credentials, and the timeouts.
FROM_ENV = {
    "company_name": "company_name",
    "whatsapp_provider": "whatsapp_provider",
    "green_api_url": "green_api_url",
    "green_api_id_instance": "green_api_id_instance",
    "green_api_token": "green_api_token",
    "green_api_webhook_token": "green_api_webhook_token",
    "whatsapp_phone_number_id": "whatsapp_phone_number_id",
    "whatsapp_access_token": "whatsapp_access_token",
    "whatsapp_verify_token": "whatsapp_verify_token",
    "whatsapp_app_secret": "whatsapp_app_secret",
    "retrieval_top_k": "retrieval_top_k",
    "relevance_threshold": "relevance_threshold",
    "session_ttl_seconds": "session_ttl_seconds",
    "max_history_turns": "max_history_turns",
    "test_whatsapp_numbers": "test_whatsapp_numbers",
    "response_structure_enabled": "response_structure_enabled",
    "response_wa_normalization_enabled": "response_wa_normalization_enabled",
    "response_closing_enabled": "response_closing_enabled",
    "response_bold_char": "response_bold_char",
    "response_italic_char": "response_italic_char",
    "response_max_chars": "response_max_chars",
    "report_timezone": "report_timezone",
}


def _show(tenant) -> None:
    print(f"  slug           : {tenant.slug}")
    print(f"  display_name   : {tenant.display_name}")
    print(f"  company_name   : {tenant.company_name}")
    print(f"  is_active      : {tenant.is_active}")
    print(f"  admin key      : {'ada' if tenant.admin_api_key_hash else 'BELUM DISETEL'}")
    print(f"  gateway        : {tenant.whatsapp_provider}")
    print(f"  green instance : {tenant.green_api_id_instance or '-'}")
    print(f"  green token    : {'ada' if tenant.green_api_token else 'kosong'}")
    print(f"  webhook token  : {'ada' if tenant.green_api_webhook_token else 'kosong'}")
    print(f"  top_k/threshold: {tenant.retrieval_top_k} / {tenant.relevance_threshold}")
    print(f"  webhook path   : /webhook/{tenant.slug}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant", default="default", help="slug tenant (default: 'default')")
    parser.add_argument(
        "--import-from-env", action="store_true",
        help="salin nilai per-tenant dari .env ke baris tenant, termasuk kunci admin",
    )
    parser.add_argument("--set-admin-key", default=None, help="setel/ganti X-Admin-Key tenant ini")
    parser.add_argument("--show", action="store_true", help="tampilkan isi baris tenant")
    parser.add_argument("--list", action="store_true", help="daftar semua tenant")
    args = parser.parse_args()

    settings = get_settings()
    setup_logging(settings.log_level)

    if args.list:
        for t in tenant_repository.list_tenants():
            flag = "" if t.is_active else "  (nonaktif)"
            key = "kunci:ada" if t.admin_api_key_hash else "kunci:BELUM"
            print(f"  {t.slug:<20} {t.display_name:<24} {key}{flag}")
        return 0

    tenant = tenant_repository.get_by_slug(args.tenant)
    if tenant is None:
        print(f"Tenant '{args.tenant}' tidak ada.", file=sys.stderr)
        return 1

    changes: dict = {}

    if args.import_from_env:
        for column, attribute in FROM_ENV.items():
            changes[column] = getattr(settings, attribute)
        # The key in .env is what the frontend and Postman already send, so
        # importing it is what keeps them working across this change.
        if settings.admin_api_key:
            changes["admin_api_key_hash"] = tenant_repository.hash_admin_key(
                settings.admin_api_key
            )

    if args.set_admin_key:
        changes["admin_api_key_hash"] = tenant_repository.hash_admin_key(args.set_admin_key)

    if changes:
        tenant = tenant_repository.update(tenant.id, changes)
        secret_free = sorted(k for k in changes if "token" not in k and "key" not in k)
        print(f"Tenant '{tenant.slug}' diperbarui: {', '.join(secret_free)}")
        if "admin_api_key_hash" in changes:
            print("Kunci admin disetel (yang disimpan hanya digest-nya).")

    if args.show or changes or not any([args.import_from_env, args.set_admin_key]):
        print(f"\nTenant '{tenant.slug}':")
        _show(tenant)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Mengelola baris tenant dari baris perintah.

Berkas ini bicara LANGSUNG ke Postgres, tidak lewat API. Itu bukan kemalasan:
sejak X-Admin-Key dicabut, satu-satunya jalan masuk ke API adalah token
Keycloak - jadi kalau Keycloak mati atau salah konfigurasi, inilah satu-satunya
cara menyentuh sistem. Karena itu ia tidak boleh pernah bergantung pada
autentikasi HTTP.

    python scripts/tenant_admin.py --list
    python scripts/tenant_admin.py --create --tenant klien-b --name 'Klien B'
    python scripts/tenant_admin.py --tenant klien-b --show
    python scripts/tenant_admin.py --tenant klien-b --deactivate
    python scripts/tenant_admin.py --import-from-env

Kredensial gerbang WhatsApp diisi lewat dashboard (halaman Tenant, khusus
superuser), bukan dari sini - di sana ada pola write-only yang mencegah nilai
lama tertimpa kosong.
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
        "--create", action="store_true",
        help="buat tenant baru dengan slug dari --tenant (butuh --name)",
    )
    parser.add_argument("--name", default=None, help="nama tampilan, dipakai bersama --create")
    parser.add_argument(
        "--import-from-env", action="store_true",
        help="salin nilai per-tenant dari .env ke baris tenant",
    )
    parser.add_argument("--show", action="store_true", help="tampilkan isi baris tenant")
    parser.add_argument("--list", action="store_true", help="daftar semua tenant")
    parser.add_argument(
        "--deactivate", action="store_true",
        help="nonaktifkan tenant: webhooknya berhenti diterima dan penggunanya tidak bisa masuk",
    )
    parser.add_argument("--activate", action="store_true", help="aktifkan kembali tenant")
    args = parser.parse_args()

    settings = get_settings()
    setup_logging(settings.log_level)

    if args.list:
        for t in tenant_repository.list_tenants():
            flag = "" if t.is_active else "  (nonaktif)"
            print(f"  {t.slug:<20} {t.display_name:<24}{flag}")
        return 0

    if args.create:
        if not args.name:
            print("--create butuh --name 'Nama Tampilan'", file=sys.stderr)
            return 1
        try:
            tenant = tenant_repository.create(args.tenant, args.name)
        except tenant_repository.SlugTaken as exc:
            print(str(exc), file=sys.stderr)
            return 1
        except Exception as exc:
            # CHECK constraint di migrasi 009 menolak slug yang tidak URL-safe.
            print(f"Gagal membuat tenant: {exc}", file=sys.stderr)
            return 1
        print(f"Tenant '{tenant.slug}' dibuat.")
        print(f"Daftarkan webhook ini di konsol gerbang WhatsApp: /webhook/{tenant.slug}")
        print("Kredensialnya diisi lewat dashboard (halaman Tenant, khusus superuser).")
        _show(tenant)
        return 0

    tenant = tenant_repository.get_by_slug(args.tenant)
    if tenant is None:
        print(f"Tenant '{args.tenant}' tidak ada.", file=sys.stderr)
        print("Buat dengan: --create --tenant <slug> --name 'Nama'", file=sys.stderr)
        return 1

    changes: dict = {}

    if args.import_from_env:
        for column, attribute in FROM_ENV.items():
            changes[column] = getattr(settings, attribute)

    if args.deactivate:
        changes["is_active"] = False
    if args.activate:
        changes["is_active"] = True

    if changes:
        tenant = tenant_repository.update(tenant.id, changes)
        secret_free = sorted(k for k in changes if "token" not in k and "secret" not in k)
        print(f"Tenant '{tenant.slug}' diperbarui: {', '.join(secret_free)}")

    if args.show or changes or not args.import_from_env:
        print(f"\nTenant '{tenant.slug}':")
        _show(tenant)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

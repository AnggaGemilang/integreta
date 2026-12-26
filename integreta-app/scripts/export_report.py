#!/usr/bin/env python3
"""Export the reports from Postgres into an Excel file.

A report is a read-only copy, not a place of storage. This command is safe to
run repeatedly: each sheet is replaced whole, so the result always matches the
database - no duplicated rows, nothing half written.

    python scripts/export_report.py                      # every sheet
    python scripts/export_report.py --dry-run            # look first, write nothing
    python scripts/export_report.py --out /tmp/try.xlsx  # somewhere else
    python scripts/export_report.py --tab HR_Sessions

The destination is set by REPORT_PROVIDER: "excel" (default, an .xlsx file on
this machine) or "none" (writes nothing, only counts).
"""

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.adapter.report import ReportError, xlsx  # noqa: E402
from app.core.usecase.report_export import TABS  # noqa: E402
from app.infra.config import get_settings  # noqa: E402
from app.infra.logging_config import setup_logging  # noqa: E402
from app.adapter.postgres import tenant_repository  # noqa: E402
from app.wiring import container  # noqa: E402

logger = logging.getLogger("export_report")

_PREVIEW_WIDTH = 28


def _default_out(settings, slug: str) -> str:
    """One file per tenant, derived from REPORT_EXCEL_PATH.

    The slug goes in the file name rather than being left out for the first
    tenant: each export replaces its sheets whole, so two tenants sharing one
    path would take turns overwriting each other's report and the file would
    always hold whoever ran last."""
    base = Path(settings.report_excel_path)
    return str(base.with_name(f"{base.stem}-{slug}{base.suffix}"))


def _preview(reports, tab_names: list[str], cap: int) -> None:
    for name in tab_names:
        tab = TABS[name]
        rows = reports.build_rows(tab, cap)
        print(f"\n[{tab.name}] {len(rows)} rows, {len(tab.header)} columns")
        print("  " + " | ".join(tab.header))
        for row in rows[:5]:
            print("  " + " | ".join(c[:_PREVIEW_WIDTH].replace("\n", " ") for c in row))
        if len(rows) > 5:
            print(f"  ... {len(rows) - 5} more rows")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tab", action="append", choices=sorted(TABS),
                        help="Only this sheet. May be repeated. Default: all of them.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show the contents only, write nothing")
    parser.add_argument("--limit", type=int, default=None,
                        help="Row cap per sheet (default REPORT_MAX_ROWS)")
    parser.add_argument("--out", default=None,
                        help="Target .xlsx file (default REPORT_EXCEL_PATH)")
    parser.add_argument("--tenant", default="default", help="slug tenant (default: 'default')")
    args = parser.parse_args(argv)

    settings = get_settings()
    setup_logging(settings.log_level)

    tenant = tenant_repository.get_by_slug(args.tenant)
    if tenant is None:
        print(f"Tenant '{args.tenant}' tidak ada.", file=sys.stderr)
        return 1
    selected = args.tab or list(TABS)
    cap = args.limit or settings.report_max_rows
    # Set before the container is built: the exporter reads the path when it is
    # assembled.
    xlsx.set_output(args.out or _default_out(settings, tenant.slug))

    reports = container(tenant.id).reports

    if args.dry_run:
        _preview(reports, selected, cap)
        print("\n(dry run: nothing was written)")
        return 0

    try:
        sent = reports.export(selected, limit=cap)
    except ReportError as e:
        print(f"Export failed: {e}", file=sys.stderr)
        print("Postgres is untouched - fix the cause and run it again.", file=sys.stderr)
        return 1

    for name, count in sent.items():
        print(f"{name}: {count} rows")

    destination = settings.report_provider
    if destination == "excel":
        print(f"\nSaved: {xlsx.output_path().resolve()}")
    elif destination == "none":
        print("\nREPORT_PROVIDER=none - nothing was actually written.")
        print("Set REPORT_PROVIDER=excel to produce an .xlsx file.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

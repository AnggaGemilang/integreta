#!/usr/bin/env python3
"""Turn today's hardcoded flows into agent rows.

The three conversational modes that were written in Python - Tanya HR, and the
two lessons in content/lessons/*.json - become rows so they can be edited from
the web like any agent created later. Their text is copied verbatim from the
constants that produced it, so the first message after this runs is identical
to the last message before it.

    python scripts/seed_agents.py                    # tenant 'default'
    python scripts/seed_agents.py --tenant klien-b
    python scripts/seed_agents.py --dry-run

Idempotent: running it twice publishes a second version only if the content
actually differs, so it is safe in a deploy script. The JSON files stay where
they are and become the seed data they always effectively were.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.adapter.postgres import tenant_repository  # noqa: E402
from app.core.domain.agent import RagConfig, ScriptConfig  # noqa: E402
from app.core.domain.hr_prompt import _PERAN  # noqa: E402
from app.core.domain.lesson_content import load_all  # noqa: E402
from app.core.domain.messages import SESSION_END_MESSAGE, WELCOME_MESSAGE  # noqa: E402
from app.infra.database import get_pool  # noqa: E402
from app.infra.logging_config import setup_logging  # noqa: E402

HR_SLUG = "TANYA_HR"


def hr_agent(tenant) -> tuple[dict, RagConfig]:
    """Tanya HR exactly as it behaves today.

    greeting and end_message are messages.py verbatim; persona is hr_prompt's
    opening line verbatim. The retrieval numbers come from the tenant row,
    which is where they moved in migration 009. Everything else in the system
    prompt - the accuracy, source, clarification, calculation and privacy
    protocols - stays a constant in hr_prompt.py and is NOT copied here: each
    of those closes a hallucination that actually happened, and an admin gets
    to add to them, never to replace them."""
    header = {
        "slug": HR_SLUG,
        "name": "Tanya HR",
        "kind": "rag",
        "trigger_text": "TANYA HR",
        "day": None,
    }
    config = RagConfig(
        greeting=WELCOME_MESSAGE,
        end_message=SESSION_END_MESSAGE,
        persona=_PERAN,
        extra_instructions="",
        top_k=tenant.retrieval_top_k,
        relevance_threshold=tenant.relevance_threshold,
        structure_enabled=tenant.response_structure_enabled,
        closing_enabled=tenant.response_closing_enabled,
        max_chars=tenant.response_max_chars,
    )
    return header, config


def script_agents() -> list[tuple[dict, ScriptConfig]]:
    out = []
    for lesson in load_all().values():
        header = {
            "slug": lesson.lesson_id,
            "name": lesson.title,
            "kind": "script",
            "trigger_text": lesson.trigger,
            "day": lesson.day,
        }
        config = ScriptConfig(start=lesson.start, steps=lesson.steps)
        out.append((header, config))
    return out


def upsert(conn, tenant_id: int, header: dict, config, dry_run: bool) -> str:
    """Create or update one agent, publishing a version only when it changed."""
    payload = json.loads(config.model_dump_json())

    row = conn.execute(
        "SELECT id, current_version FROM agents WHERE tenant_id = %s AND slug = %s",
        (tenant_id, header["slug"]),
    ).fetchone()

    if row is None:
        if dry_run:
            return "akan dibuat"
        agent_id = conn.execute(
            "INSERT INTO agents (tenant_id, slug, name, kind, trigger_text, day) "
            "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            (tenant_id, header["slug"], header["name"], header["kind"],
             header["trigger_text"], header["day"]),
        ).fetchone()[0]
        current = None
    else:
        agent_id, current = row
        if dry_run:
            return "sudah ada"
        conn.execute(
            "UPDATE agents SET name = %s, trigger_text = %s, day = %s, updated_at = now() "
            "WHERE tenant_id = %s AND id = %s",
            (header["name"], header["trigger_text"], header["day"], tenant_id, agent_id),
        )

    if current is not None:
        existing = conn.execute(
            "SELECT config FROM agent_versions WHERE agent_id = %s AND version = %s",
            (agent_id, current),
        ).fetchone()
        if existing and existing[0] == payload:
            # Publishing an identical version would pin participants to a new
            # number for no reason and make the history harder to read.
            conn.execute(
                "UPDATE agents SET enabled = TRUE WHERE tenant_id = %s AND id = %s",
                (tenant_id, agent_id),
            )
            return f"tidak berubah (v{current})"

    version = (current or 0) + 1
    conn.execute(
        "INSERT INTO agent_versions (agent_id, version, kind, config, published_by) "
        "VALUES (%s, %s, %s, %s, 'seed_agents.py')",
        (agent_id, version, header["kind"], json.dumps(payload)),
    )
    conn.execute(
        "UPDATE agents SET current_version = %s, enabled = TRUE, updated_at = now() "
        "WHERE tenant_id = %s AND id = %s",
        (version, tenant_id, agent_id),
    )
    return f"terbit v{version}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant", default="default", help="slug tenant (default: 'default')")
    parser.add_argument("--dry-run", action="store_true", help="lihat rencananya, jangan menulis")
    args = parser.parse_args()

    setup_logging("INFO")

    tenant = tenant_repository.get_by_slug(args.tenant)
    if tenant is None:
        print(f"Tenant '{args.tenant}' tidak ada.", file=sys.stderr)
        return 1

    items = [hr_agent(tenant)] + script_agents()

    pool = get_pool()
    with pool.connection() as conn, conn.transaction():
        for header, config in items:
            status = upsert(conn, tenant.id, header, config, args.dry_run)
            print(f"  {header['slug']:<14} {header['kind']:<7} {header['trigger_text']:<10} {status}")

        if not args.dry_run:
            # Pesan pertama membuka Tanya HR, persis seperti sebelum ada agent.
            conn.execute(
                "UPDATE tenants SET default_agent_id = "
                "(SELECT id FROM agents WHERE tenant_id = %s AND slug = %s) "
                "WHERE id = %s",
                (tenant.id, HR_SLUG, tenant.id),
            )
            print(f"\nAgent default tenant '{tenant.slug}' = {HR_SLUG}")

    if args.dry_run:
        print("\n(dry run: tidak ada yang ditulis)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

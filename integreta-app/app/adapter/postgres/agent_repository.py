"""Agent definitions, read from Postgres.

Read in two halves, and the split is the whole design.

`registry()` runs on EVERY incoming message and selects only what routing
needs: a handful of rows, no config column. That query is deliberately not
cached. A message already makes several Postgres round trips and then waits
seconds on a language model, so one more indexed read of ten short rows costs
nothing measurable - and caching it is where every staleness bug would come
from. An agent enabled in the web UI takes effect on the next message, in the
API container and in all N workers, with nothing to invalidate.

A config is fetched only once an agent has been chosen, and is cached forever
because its key is (agent_id, version) and published versions are never
rewritten. Publishing produces a NEW key rather than invalidating an old one,
so a cached entry cannot go stale - which is why there is no reload() anywhere
in this file or in the port it implements.
"""

import json
import logging
from functools import lru_cache

from app.core.domain.agent import AgentRef, RagConfig, ScriptConfig
from app.core.domain.keyword_router import Registry
from app.core.domain.lesson import Lesson
from app.infra.database import get_pool

logger = logging.getLogger(__name__)

_REF_COLUMNS = ["id", "slug", "name", "kind", "trigger_norm", "current_version", "day"]
_REF_SELECT = ", ".join(_REF_COLUMNS)


def _ref(row) -> AgentRef | None:
    if row is None:
        return None
    agent_id, slug, name, kind, trigger, version, day = row
    return AgentRef(
        agent_id=agent_id, slug=slug, name=name, kind=kind,
        trigger=trigger, version=version, day=day,
    )


@lru_cache(maxsize=256)
def _load_config(agent_id: int, version: int) -> dict | None:
    """One published version's config.

    Cached without an expiry on purpose: an (agent_id, version) row is written
    once and never updated, so what is cached cannot stop being true. The cache
    is module-level rather than per-instance so the containers share it across
    tenants - the key already carries the agent, and an agent already belongs
    to one tenant."""
    pool = get_pool()
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT config FROM agent_versions WHERE agent_id = %s AND version = %s",
            (agent_id, version),
        ).fetchone()
    if row is None:
        logger.error("Agent version missing | agent_id=%s | version=%s", agent_id, version)
        return None
    return row[0] if isinstance(row[0], dict) else json.loads(row[0])


class AgentRepository:
    def __init__(self, tenant_id: int) -> None:
        self._tenant_id = tenant_id

    # ----------------------------------------------------------------- routing

    def enabled_refs(self) -> list[AgentRef]:
        pool = get_pool()
        with pool.connection() as conn:
            rows = conn.execute(
                f"SELECT {_REF_SELECT} FROM agents "
                f"WHERE tenant_id = %s AND enabled AND current_version IS NOT NULL "
                f"ORDER BY day NULLS LAST, slug",
                (self._tenant_id,),
            ).fetchall()
        return [_ref(row) for row in rows]

    def registry(self) -> Registry:
        return Registry.of(self.enabled_refs())

    def by_slug(self, slug: str) -> AgentRef | None:
        pool = get_pool()
        with pool.connection() as conn:
            return _ref(
                conn.execute(
                    f"SELECT {_REF_SELECT} FROM agents "
                    f"WHERE tenant_id = %s AND slug = %s AND enabled "
                    f"AND current_version IS NOT NULL",
                    (self._tenant_id, slug),
                ).fetchone()
            )

    def by_slug_or_id(self, agent_id: int) -> AgentRef | None:
        """An enabled agent by its id.

        A broadcast stores agent_id rather than a slug, because the slug is the
        one thing an admin could in principle rename out from under a queued
        job."""
        pool = get_pool()
        with pool.connection() as conn:
            return _ref(
                conn.execute(
                    f"SELECT {_REF_SELECT} FROM agents "
                    f"WHERE tenant_id = %s AND id = %s AND enabled "
                    f"AND current_version IS NOT NULL",
                    (self._tenant_id, agent_id),
                ).fetchone()
            )

    def default_agent(self) -> AgentRef | None:
        """The agent that greets a message matching no trigger.

        Joined from the tenant row rather than guessed from an ordering: with
        several agents, "what happens to a message nobody claimed" is a product
        decision, and a decision that is written down is one that can be
        changed on purpose."""
        pool = get_pool()
        with pool.connection() as conn:
            return _ref(
                conn.execute(
                    f"SELECT {', '.join('a.' + c for c in _REF_COLUMNS)} "
                    f"FROM tenants t JOIN agents a ON a.id = t.default_agent_id "
                    f"WHERE t.id = %s AND a.tenant_id = %s AND a.enabled "
                    f"AND a.current_version IS NOT NULL",
                    (self._tenant_id, self._tenant_id),
                ).fetchone()
            )

    # ------------------------------------------------------------------ config

    def lesson_for(self, ref: AgentRef) -> Lesson | None:
        return self.lesson_at(ref.agent_id, ref.version, ref=ref)

    def lesson_at(self, agent_id: int, version: int, ref: AgentRef | None = None) -> Lesson | None:
        """The flow at one specific version, rebuilt as a Lesson.

        Rebuilt rather than stored as one: trigger, name and day are columns on
        the agent row, and keeping a second copy inside the config is how the
        two come to disagree. The lesson engine and everything around it then
        carry on unchanged, which is the point - flows became editable, the
        thing that runs them did not have to be rewritten."""
        config = _load_config(agent_id, version)
        if config is None:
            return None
        if ref is None:
            ref = self._ref_by_id(agent_id)
            if ref is None:
                return None
        try:
            script = ScriptConfig.model_validate(config)
        except ValueError:
            logger.exception(
                "Agent version is not a valid flow | agent_id=%s | version=%s",
                agent_id, version,
            )
            return None
        return Lesson(
            lesson_id=ref.slug,
            title=ref.name,
            trigger=ref.trigger,
            day=ref.day,
            start=script.start,
            steps=script.steps,
        )

    def rag_config_for(self, ref: AgentRef) -> RagConfig | None:
        config = _load_config(ref.agent_id, ref.version)
        if config is None:
            return None
        try:
            return RagConfig.model_validate(config)
        except ValueError:
            logger.exception(
                "Agent version is not a valid rag config | agent_id=%s | version=%s",
                ref.agent_id, ref.version,
            )
            return None

    def _ref_by_id(self, agent_id: int) -> AgentRef | None:
        """Used when resuming an attempt: the agent may since have been
        disabled, and the participant still has to be able to finish."""
        pool = get_pool()
        with pool.connection() as conn:
            return _ref(
                conn.execute(
                    f"SELECT {_REF_SELECT} FROM agents WHERE tenant_id = %s AND id = %s",
                    (self._tenant_id, agent_id),
                ).fetchone()
            )

    # ------------------------------------------------------------------ admin

    _ADMIN_COLUMNS = [
        "id", "slug", "name", "kind", "trigger_text", "trigger_norm", "day",
        "enabled", "current_version", "blast_template_name",
        "blast_template_language", "created_at", "updated_at",
    ]

    def _admin_row(self, row) -> dict | None:
        if row is None:
            return None
        data = dict(zip(self._ADMIN_COLUMNS, row))
        data["agent_id"] = data.pop("id")
        return data

    def list_agents(self) -> list[dict]:
        """Every agent of this tenant, with how many people are inside each.

        The in-progress count is joined here rather than fetched per row: it is
        what the publish screen needs in order to say "12 people are in the
        middle of this flow" before the button is pressed."""
        cols = ", ".join("a." + c for c in self._ADMIN_COLUMNS)
        pool = get_pool()
        with pool.connection() as conn:
            rows = conn.execute(
                f"""
                SELECT {cols}, count(t.attempt_id) AS in_progress
                FROM agents a
                LEFT JOIN lesson_attempts t
                       ON t.agent_id = a.id AND t.tenant_id = a.tenant_id
                      AND t.status = 'in_progress'
                WHERE a.tenant_id = %s
                GROUP BY a.id
                ORDER BY a.day NULLS LAST, a.slug
                """,
                (self._tenant_id,),
            ).fetchall()
        out = []
        for row in rows:
            record = self._admin_row(row[:-1])
            record["in_progress"] = row[-1]
            out.append(record)
        return out

    def get_agent(self, slug: str) -> dict | None:
        cols = ", ".join(self._ADMIN_COLUMNS)
        pool = get_pool()
        with pool.connection() as conn:
            record = self._admin_row(
                conn.execute(
                    f"SELECT {cols} FROM agents WHERE tenant_id = %s AND slug = %s",
                    (self._tenant_id, slug),
                ).fetchone()
            )
            if record is None:
                return None
            record["in_progress"] = self.in_progress_count(record["agent_id"])
            return record

    def in_progress_count(self, agent_id: int) -> int:
        pool = get_pool()
        with pool.connection() as conn:
            return conn.execute(
                "SELECT count(*) FROM lesson_attempts "
                "WHERE tenant_id = %s AND agent_id = %s AND status = 'in_progress'",
                (self._tenant_id, agent_id),
            ).fetchone()[0]

    def published_config(self, slug: str) -> dict | None:
        """The config of this agent's current published version.

        The editor needs it to open a flow for editing. Without it the editor
        can only ever start from a blank or an example, and publishing would
        overwrite whatever was really there."""
        pool = get_pool()
        with pool.connection() as conn:
            row = conn.execute(
                "SELECT v.config FROM agents a "
                "JOIN agent_versions v ON v.agent_id = a.id AND v.version = a.current_version "
                "WHERE a.tenant_id = %s AND a.slug = %s",
                (self._tenant_id, slug),
            ).fetchone()
        if row is None:
            return None
        return row[0] if isinstance(row[0], dict) else json.loads(row[0])

    def document_ids_for(self, ref: AgentRef) -> list[int]:
        """Documents this agent may answer from.

        Read on every question, so it is a single indexed lookup on the primary
        key and nothing more. An empty result means "all of them" - see
        RagSettings.document_ids for why that is the useful reading."""
        pool = get_pool()
        with pool.connection() as conn:
            rows = conn.execute(
                "SELECT document_id FROM agent_documents "
                "WHERE tenant_id = %s AND agent_id = %s ORDER BY document_id",
                (self._tenant_id, ref.agent_id),
            ).fetchall()
        return [r[0] for r in rows]

    def documents_of(self, slug: str) -> list[int]:
        pool = get_pool()
        with pool.connection() as conn:
            rows = conn.execute(
                "SELECT ad.document_id FROM agent_documents ad "
                "JOIN agents a ON a.id = ad.agent_id AND a.tenant_id = ad.tenant_id "
                "WHERE ad.tenant_id = %s AND a.slug = %s ORDER BY ad.document_id",
                (self._tenant_id, slug),
            ).fetchall()
        return [r[0] for r in rows]

    def set_documents(self, slug: str, document_ids: list[int]) -> list[int] | None:
        """Replace the whole assignment in one transaction.

        Replace rather than add/remove one at a time: the editor sends the full
        set it is showing, and anything else would let the screen and the
        database disagree about what was just unticked."""
        pool = get_pool()
        with pool.connection() as conn, conn.transaction():
            row = conn.execute(
                "SELECT id FROM agents WHERE tenant_id = %s AND slug = %s",
                (self._tenant_id, slug),
            ).fetchone()
            if row is None:
                return None
            agent_id = row[0]
            conn.execute(
                "DELETE FROM agent_documents WHERE tenant_id = %s AND agent_id = %s",
                (self._tenant_id, agent_id),
            )
            if document_ids:
                with conn.cursor() as cur:
                    # The composite foreign key refuses a document belonging to
                    # another tenant, so a wrong id fails here rather than
                    # quietly producing an agent that searches nothing.
                    cur.executemany(
                        "INSERT INTO agent_documents (tenant_id, agent_id, document_id) "
                        "VALUES (%s, %s, %s)",
                        [(self._tenant_id, agent_id, d) for d in sorted(set(document_ids))],
                    )
        logger.info("Agent documents set | slug=%s | count=%d", slug, len(set(document_ids)))
        return sorted(set(document_ids))

    def other_triggers(self, exclude_slug: str | None = None) -> list[str]:
        """Triggers already claimed by this tenant's other enabled agents.

        Feeds the content validator: a step may not wait on a word that routing
        would intercept first, and which words those are is now data."""
        pool = get_pool()
        with pool.connection() as conn:
            rows = conn.execute(
                "SELECT trigger_norm FROM agents "
                "WHERE tenant_id = %s AND enabled AND slug IS DISTINCT FROM %s",
                (self._tenant_id, exclude_slug),
            ).fetchall()
        return [r[0] for r in rows]

    def create_agent(self, payload: dict) -> dict:
        pool = get_pool()
        with pool.connection() as conn:
            conn.execute(
                "INSERT INTO agents (tenant_id, slug, name, kind, trigger_text, day, "
                "blast_template_name, blast_template_language) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (self._tenant_id, payload["slug"], payload["name"], payload["kind"],
                 payload["trigger_text"], payload.get("day"),
                 payload.get("blast_template_name"),
                 payload.get("blast_template_language", "id")),
            )
        logger.info("Agent created | tenant=%s | slug=%s", self._tenant_id, payload["slug"])
        return self.get_agent(payload["slug"])

    _UPDATABLE = (
        "name", "trigger_text", "day", "enabled",
        "blast_template_name", "blast_template_language",
    )

    def update_agent(self, slug: str, changes: dict) -> dict | None:
        clean = {k: v for k, v in changes.items() if k in self._UPDATABLE}
        if not clean:
            return self.get_agent(slug)
        set_clause = ", ".join(f"{k} = %s" for k in clean)
        pool = get_pool()
        with pool.connection() as conn:
            updated = conn.execute(
                f"UPDATE agents SET {set_clause}, updated_at = now() "
                f"WHERE tenant_id = %s AND slug = %s",
                (*clean.values(), self._tenant_id, slug),
            ).rowcount
        if not updated:
            return None
        logger.info("Agent updated | slug=%s | fields=%s", slug, sorted(clean))
        return self.get_agent(slug)

    def publish(self, slug: str, config: dict, published_by: str | None = None) -> dict | None:
        """Append a version and point the agent at it.

        One transaction, and the version number is derived inside it: two
        admins pressing publish at the same moment must not both write
        version 4 and have one silently win."""
        pool = get_pool()
        with pool.connection() as conn, conn.transaction():
            row = conn.execute(
                "SELECT id, kind FROM agents WHERE tenant_id = %s AND slug = %s FOR UPDATE",
                (self._tenant_id, slug),
            ).fetchone()
            if row is None:
                return None
            agent_id, kind = row

            version = conn.execute(
                "SELECT coalesce(max(version), 0) + 1 FROM agent_versions WHERE agent_id = %s",
                (agent_id,),
            ).fetchone()[0]

            conn.execute(
                "INSERT INTO agent_versions (agent_id, version, kind, config, published_by) "
                "VALUES (%s, %s, %s, %s, %s)",
                (agent_id, version, kind, json.dumps(config), published_by),
            )
            conn.execute(
                "UPDATE agents SET current_version = %s, updated_at = now() "
                "WHERE tenant_id = %s AND id = %s",
                (version, self._tenant_id, agent_id),
            )
        logger.info("Agent published | slug=%s | version=%s", slug, version)
        return {"agent_id": agent_id, "version": version}

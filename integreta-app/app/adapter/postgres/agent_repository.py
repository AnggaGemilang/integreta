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

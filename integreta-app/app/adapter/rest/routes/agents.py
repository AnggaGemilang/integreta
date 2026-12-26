"""Managing agents from the dashboard.

Creating and publishing are separate: an agent exists before it has a flow
worth running, and the database refuses to enable one that has no published
version - an enabled agent with nothing to run would match a trigger and then
answer with silence.

Validation errors come back as a LIST, never just the first one. The person on
the other end is usually editing content rather than debugging code, and being
shown one mistake at a time until they are all gone is miserable.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException

from app.adapter.rest.deps import tenant_container
from app.adapter.rest.dto_agent import (
    AgentIn,
    AgentOut,
    AgentUpdate,
    DocumentScopeIn,
    PublishIn,
    PublishOut,
)
from app.core.domain.agent import ScriptConfig
from app.core.domain.lesson import Lesson
from app.core.domain.lesson_content import _problems, trigger_problems
from app.wiring import Container

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/agents", tags=["agents"])


def _refuse(problems: list[str]) -> None:
    if problems:
        raise HTTPException(status_code=422, detail=problems)


@router.get("", response_model=list[AgentOut])
def list_agents(c: Container = Depends(tenant_container)):
    return c.agents.list_agents()


@router.get("/{slug}", response_model=AgentOut)
def read_agent(slug: str, c: Container = Depends(tenant_container)):
    agent = c.agents.get_agent(slug)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent tidak ditemukan")
    return agent


@router.get("/{slug}/config")
def read_config(slug: str, c: Container = Depends(tenant_container)):
    """The flow this agent currently runs.

    Separate from the agent record because it is big and only the editor wants
    it - the listing would carry every step of every flow for nothing."""
    if c.agents.get_agent(slug) is None:
        raise HTTPException(status_code=404, detail="Agent tidak ditemukan")
    config = c.agents.published_config(slug)
    if config is None:
        raise HTTPException(status_code=404, detail="Agent belum punya versi terbit")
    return config


@router.get("/{slug}/documents", response_model=list[int])
def read_documents(slug: str, c: Container = Depends(tenant_container)):
    """Which documents this agent answers from. Empty list means all of them."""
    if c.agents.get_agent(slug) is None:
        raise HTTPException(status_code=404, detail="Agent tidak ditemukan")
    return c.agents.documents_of(slug)


@router.put("/{slug}/documents", response_model=list[int])
def set_documents(
    payload: DocumentScopeIn, slug: str, c: Container = Depends(tenant_container)
):
    """Replace the whole assignment.

    An empty list is meaningful and is NOT the same as deleting the setting:
    both mean "every document", because an agent restricted to nothing would
    answer "not found in the documents" to every question while looking
    perfectly healthy."""
    agent = c.agents.get_agent(slug)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent tidak ditemukan")
    if agent["kind"] != "rag":
        raise HTTPException(
            status_code=422,
            detail=["Hanya agent tanya jawab yang membaca dokumen."],
        )

    known = {d["id"] for d in c.vectors.list_documents()}
    unknown = [d for d in payload.document_ids if d not in known]
    if unknown:
        raise HTTPException(
            status_code=422, detail=[f"Dokumen tidak ditemukan: {unknown}"]
        )

    return c.agents.set_documents(slug, payload.document_ids)


@router.post("", response_model=AgentOut, status_code=201)
def create_agent(payload: AgentIn, c: Container = Depends(tenant_container)):
    if c.agents.get_agent(payload.slug) is not None:
        raise HTTPException(status_code=409, detail=f"Slug '{payload.slug}' sudah dipakai")
    _refuse(trigger_problems(payload.trigger_text, c.agents.other_triggers()))
    return c.agents.create_agent(payload.model_dump())


@router.patch("/{slug}", response_model=AgentOut)
def update_agent(slug: str, payload: AgentUpdate, c: Container = Depends(tenant_container)):
    changes = payload.model_dump(exclude_unset=True)
    agent = c.agents.get_agent(slug)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent tidak ditemukan")

    if "trigger_text" in changes:
        _refuse(trigger_problems(changes["trigger_text"], c.agents.other_triggers(slug)))

    if changes.get("enabled") and agent["current_version"] is None:
        raise HTTPException(
            status_code=409,
            detail=[
                "Agent belum punya versi terbit. Terbitkan alurnya dulu, "
                "kalau tidak pemicunya cocok tapi tidak ada yang dijalankan."
            ],
        )

    return c.agents.update_agent(slug, changes)


@router.post("/{slug}/versions", response_model=PublishOut, status_code=201)
def publish_version(slug: str, payload: PublishIn, c: Container = Depends(tenant_container)):
    """Publish a new, immutable version of this agent's flow.

    Whoever is mid-flow stays on the version they started, so publishing is
    safe while people are inside. The response says how many that is - the
    number is the point, not a detail: it is what tells an admin their edit
    will not reach the twelve people currently in the middle of it."""
    agent = c.agents.get_agent(slug)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent tidak ditemukan")

    config = payload.config
    if config.kind != agent["kind"]:
        raise HTTPException(
            status_code=422,
            detail=[f"Agent ini berjenis '{agent['kind']}', config yang dikirim '{config.kind}'"],
        )

    if isinstance(config, ScriptConfig):
        # Validated as the Lesson it will be rebuilt into, against the words
        # this tenant's OTHER enabled agents have claimed - a step may not wait
        # on something routing intercepts first.
        candidate = Lesson(
            lesson_id=agent["slug"], title=agent["name"], trigger=agent["trigger_norm"],
            day=agent["day"], start=config.start, steps=config.steps,
        )
        _refuse(_problems(candidate, reserved=c.agents.other_triggers(slug)))

    result = c.agents.publish(
        slug, config.model_dump(mode="json"), published_by=payload.published_by
    )
    return PublishOut(
        agent_id=result["agent_id"],
        version=result["version"],
        in_progress_at_publish=agent["in_progress"],
    )

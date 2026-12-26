from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.domain.agent import AgentConfig


class AgentIn(BaseModel):
    """A new agent. No config yet - it has to be published separately.

    Creating and publishing are two acts on purpose: an agent exists before it
    has a flow worth running, and `enabled` is refused until it has one."""

    slug: str = Field(pattern=r"^[A-Z0-9_]{2,64}$")
    name: str = Field(min_length=1)
    kind: Literal["rag", "script"]
    trigger_text: str = Field(min_length=1)
    day: int | None = None
    blast_template_name: str | None = None
    blast_template_language: str = "id"


class AgentUpdate(BaseModel):
    """A partial change to the header. slug and kind are absent deliberately:
    slug is what lesson_attempts and every published report key on, and kind
    decides which shape the stored config has to be."""

    name: str | None = None
    trigger_text: str | None = None
    day: int | None = None
    enabled: bool | None = None
    blast_template_name: str | None = None
    blast_template_language: str | None = None


class AgentOut(BaseModel):
    agent_id: int
    slug: str
    name: str
    kind: Literal["rag", "script"]
    trigger_text: str
    trigger_norm: str
    day: int | None
    enabled: bool
    current_version: int | None
    blast_template_name: str | None
    blast_template_language: str
    #: How many people are standing inside this flow right now. Shown before a
    #: publish so the blast radius is visible rather than discovered later.
    in_progress: int = 0
    created_at: datetime
    updated_at: datetime


class PublishIn(BaseModel):
    """A new immutable version of the flow.

    The config shape is decided by the agent's kind, and is validated whole
    before anything is written - every problem at once, because the person on
    the other end is usually editing content, not debugging."""

    config: AgentConfig
    published_by: str | None = None


class PublishOut(BaseModel):
    agent_id: int
    version: int
    #: People who were mid-flow when this was published. They carry on at the
    #: version they started; this is how many will not see the change.
    in_progress_at_publish: int


class DocumentScopeIn(BaseModel):
    """Which documents a question-and-answer agent may draw on.

    An empty list means every document the tenant has. That is the useful
    reading of "nothing assigned": a newly created agent should be able to
    answer before anyone has got round to curating its sources."""

    document_ids: list[int] = Field(default_factory=list)

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class BroadcastIn(BaseModel):
    """A blast: either plain text, or an agent started for each recipient.

    Starting an agent is the main use. It replaces the trigger message the
    participant would otherwise type, so they receive the intro and can reply
    straight into the flow."""

    kind: Literal["text", "agent"]
    #: Required for kind='agent'.
    agent_slug: str | None = None
    #: Required for kind='text'. WhatsApp markup, not Markdown: bold is one
    #: asterisk.
    message: str | None = None
    #: International format (62...), the same rule as registered_numbers - a
    #: leading 0 never matches an incoming sender and the reply would go
    #: nowhere.
    recipients: list[str] = Field(min_length=1, max_length=5000)
    created_by: str | None = None

    @model_validator(mode="after")
    def _payload_matches_kind(self):
        if self.kind == "agent" and not self.agent_slug:
            raise ValueError("kind='agent' membutuhkan agent_slug")
        if self.kind == "text" and not (self.message or "").strip():
            raise ValueError("kind='text' membutuhkan message")
        if self.kind == "agent" and self.message:
            raise ValueError("kind='agent' memakai pesan intro agent, bukan message sendiri")
        return self

    @model_validator(mode="after")
    def _numbers_are_international(self):
        bad = [n for n in self.recipients if not n.isdigit() or n.startswith("0")]
        if bad:
            raise ValueError(
                f"nomor harus format internasional tanpa awalan 0 (contoh 6281234567890): "
                f"{bad[:5]}"
            )
        return self


class BroadcastCounts(BaseModel):
    total: int = 0
    pending: int = 0
    sent: int = 0
    failed: int = 0
    skipped: int = 0


class BroadcastOut(BaseModel):
    id: int
    kind: Literal["text", "agent"]
    agent_id: int | None
    message: str | None
    status: Literal["queued", "running", "done", "failed"]
    created_by: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    counts: BroadcastCounts


class BroadcastPreview(BaseModel):
    """What a blast would do, before it does it."""

    total: int
    will_send: int
    #: Deactivated or never registered - they get nothing.
    inactive: list[str]
    #: Halfway through another flow. Skipped by default: a blast must not cost
    #: someone the progress they were in the middle of.
    in_another_flow: list[str]


class RecipientOut(BaseModel):
    phone_number: str
    status: Literal["pending", "sent", "failed", "skipped"]
    detail: str | None
    sent_at: datetime | None

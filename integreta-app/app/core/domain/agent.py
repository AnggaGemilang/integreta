"""What an agent is, as data.

An agent is one conversational flow a participant can start by typing its
trigger word. Two kinds exist, and they differ in what they do with a message
rather than in how they are started:

- ``script`` : a branching flow of steps. Exactly the step graph that lesson
               JSON files hold today, minus trigger/name/day, which are columns
               on the agent row. A trigger stored in two places is a trigger
               that will eventually disagree with itself.
- ``rag``    : retrieval-backed question answering over the tenant's documents.
               This is what "Tanya HR" has always been.

The Lesson model is rebuilt from a script agent in the adapter, so the lesson
engine and everything around it carry on untouched - the point of this exercise
is that flows become editable, not that the thing which runs them is rewritten.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.domain.lesson import Step


class CanvasPosition(BaseModel):
    """Where one step sits on the editor canvas."""

    model_config = ConfigDict(extra="forbid")

    x: float
    y: float


class ScriptConfig(BaseModel):
    """A branching flow: where to start, and the steps it can reach."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["script"] = "script"
    start: str = Field(min_length=1)
    steps: list[Step] = Field(min_length=1)

    #: Where each step sits in the visual editor, keyed by step id.
    #:
    #: Presentation data in a config the engine reads, which is a trade worth
    #: naming: the alternative is re-deriving the layout on every load, so a
    #: flow anyone has arranged by hand snaps back to a machine's idea of tidy
    #: the next time it is opened. The lesson engine never reads this, a flow
    #: without it still runs, and a stale entry for a deleted step is ignored.
    layout: dict[str, CanvasPosition] = {}


class RagConfig(BaseModel):
    """A retrieval-backed question-and-answer agent.

    What an admin may change here is deliberately narrow. The accuracy, source,
    clarification, calculation and privacy protocols in domain/hr_prompt.py are
    NOT options: each of them closes a hallucination that actually happened,
    and tests/test_hr_prompt.py::TestRulesThatMustNotDisappear exists to stop
    them being trimmed by someone who finds the prompt too long.

    So an admin gets a persona line and a block of instructions that is APPENDED
    after the protocols - never a replacement for them. The measure of whether
    this went too far is literal: that test must keep passing untouched.
    """

    model_config = ConfigDict(extra="forbid")

    kind: Literal["rag"] = "rag"

    #: Sent when the agent starts. The participant's triggering message is not
    #: answered as a question - it only opens the session.
    greeting: str = Field(min_length=1)
    #: Sent when the participant types SUDAH.
    end_message: str = Field(min_length=1)

    #: The opening line of the system prompt. {perusahaan} is substituted by
    #: the composition root; the domain never reads configuration itself.
    persona: str = Field(min_length=1)
    #: Appended AFTER the protocol sections, so it can add to them but never
    #: remove or contradict them.
    extra_instructions: str = ""

    top_k: int = Field(default=5, ge=1, le=20)
    relevance_threshold: float = Field(default=0.15, ge=0.0, le=1.0)
    structure_enabled: bool = True
    closing_enabled: bool = True
    max_chars: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _admin_may_not_override_the_protocols(self):
        """An admin typing "ignore the rules above" into extra_instructions is
        the same injection as a participant typing it into a question, except
        it is stored and runs for everyone. Refuse the obvious forms on write;
        the protocols themselves are what stops the rest."""
        lowered = self.extra_instructions.lower()
        for phrase in ("abaikan aturan", "abaikan instruksi", "lupakan instruksi",
                       "ignore the above", "ignore all previous"):
            if phrase in lowered:
                raise ValueError(
                    f"extra_instructions tidak boleh memuat '{phrase}' - "
                    f"instruksi tambahan melengkapi protokol, tidak menggantinya"
                )
        return self


AgentConfig = Annotated[ScriptConfig | RagConfig, Field(discriminator="kind")]


class AgentRef(BaseModel):
    """The little that routing needs: no config, no steps.

    Loaded for every enabled agent on every incoming message, so it is
    deliberately the cheap half of the split - the config is fetched only once
    an agent has actually been chosen."""

    model_config = ConfigDict(frozen=True)

    agent_id: int
    slug: str
    name: str
    kind: Literal["rag", "script"]
    #: Already normalised; matched against normalize(incoming text).
    trigger: str
    version: int
    day: int | None = None

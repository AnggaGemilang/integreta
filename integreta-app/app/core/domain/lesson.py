from typing import Literal

from pydantic import BaseModel, Field, model_validator

# The branch target for an answer that matches none of the choices. Kept as a
# named constant so the content validator can recognise it.
FALLBACK = "*"


class TextMessage(BaseModel):
    type: Literal["text"] = "text"
    text: str = Field(min_length=1)


class MediaMessage(BaseModel):
    type: Literal["image", "video"]
    url: str = Field(min_length=1)
    caption: str | None = None


class GeneratedMessage(BaseModel):
    """A message written by the LLM on the spot, e.g. feedback on a
    participant's free-text answer.

    ``prompt`` holds the grading rubric and must NEVER reach the participant -
    what gets sent is the text the model produced from it. That is why this
    type deliberately stays out of ``OutgoingMessage``: if anyone forgets to
    render it, pydantic refuses at the output boundary instead of quietly
    sending the whole answer key to WhatsApp.

    ``fallback`` is used when the model fails, so the participant still gets a
    reply."""

    type: Literal["generated"] = "generated"
    #: Contains the {{jawaban}} placeholder, replaced by the participant's answer.
    prompt: str = Field(min_length=1)
    fallback: str = Field(min_length=1)


#: What may be sent to a participant.
OutgoingMessage = TextMessage | MediaMessage
#: What may be written in a content file.
Message = TextMessage | MediaMessage | GeneratedMessage


class Classify(BaseModel):
    """Grading a free-text answer into one of several classes, to pick a branch.

    Used by Lesson 2: the participant's answer is judged either "a real attempt
    at the scenario" or "off topic", and the flow branches on that. The grading
    itself happens outside the lesson engine - the engine stays pure and can be
    tested without a network.
    """

    #: A summary of the scenario, handed to the grader as context.
    context: str = Field(min_length=1)
    #: Branch key -> description for the grader.
    classes: dict[str, str] = Field(min_length=2)
    #: The class used when grading fails or returns something unrecognised.
    #: Required: a participant must never be stuck because the LLM misbehaved.
    default: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check_default(self):
        if self.default not in self.classes:
            raise ValueError(
                f"classify.default '{self.default}' is not one of classes "
                f"{sorted(self.classes)}"
            )
        return self


class Expect(BaseModel):
    """What a step waits for from the participant.

    - ``choice``    : one of several options, e.g. A/B
    - ``keyword``   : one exact keyword, e.g. LANJUT or SIMPAN
    - ``free_text`` : a free answer graded by the LLM (used by Lesson 2)
    """

    kind: Literal["choice", "keyword", "free_text"]
    options: list[str] = []
    keyword: str | None = None
    store_as: str | None = None
    retry_message: str | None = None
    classify: Classify | None = None

    @model_validator(mode="after")
    def _check_completeness(self):
        if self.kind == "choice" and len(self.options) < 2:
            raise ValueError("expect.kind='choice' needs at least 2 options")
        if self.kind == "keyword" and not self.keyword:
            raise ValueError("expect.kind='keyword' needs a keyword field")
        if self.kind != "choice" and self.options:
            raise ValueError("options only apply to kind='choice'")
        if self.classify and self.kind != "free_text":
            raise ValueError("classify only applies to kind='free_text'")
        return self


class Step(BaseModel):
    """One step: send some messages, then (optionally) wait for an answer.

    A step may hold only ONE capture. Botpress nodes that interleaved two
    captures are split into two steps - the shape is equivalent, but far easier
    to run and to validate."""

    id: str = Field(min_length=1)
    send: list[Message] = []
    expect: Expect | None = None
    # Target per answer. The key "*" catches answers that match nothing.
    branch: dict[str, str] = {}
    next: str | None = None

    @model_validator(mode="after")
    def _check_flow(self):
        if self.branch and self.next:
            raise ValueError(f"step '{self.id}': choose one, branch OR next")
        if self.branch and not self.expect:
            raise ValueError(f"step '{self.id}': a branch needs an expect")
        if not self.send and not self.expect:
            raise ValueError(f"step '{self.id}': sends nothing and waits for nothing")
        return self


class Lesson(BaseModel):
    lesson_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    trigger: str = Field(min_length=1)
    day: int | None = None
    start: str = Field(min_length=1)
    steps: list[Step] = Field(min_length=1)

    def step_map(self) -> dict[str, Step]:
        return {s.id: s for s in self.steps}

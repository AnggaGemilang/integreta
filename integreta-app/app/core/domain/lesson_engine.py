import re
from dataclasses import dataclass, field

from app.core.domain.lesson import FALLBACK, Lesson, Message, Step, TextMessage

# Replies that are plainly not an attempt to answer. Filtered here, before the
# LLM grader is called: grading "ok" or "gatau" only burns quota on a foregone
# conclusion. Copied from the Botpress Raw Input validator. The words stay in
# Indonesian because that is what participants type.
_FILLER_ANSWERS = re.compile(
    r"^(?:oke(?:y)?|ok|sip|ya|iya|yes|no|baik|lanjut|asdf|qwerty|tes|test|"
    r"entahlah|gatau|tidak tahu)$"
)
_REPEATED_CHAR = re.compile(r"^(.)\1+$")
_HAS_LETTER = re.compile(r"[^\W\d_]")
_PUNCTUATION = re.compile(r"[^\w\s]", re.UNICODE)

# How many steps may be chained in a single turn. A faulty lesson definition
# can form a loop with no capture in it; without this cap the process hangs and
# the participant is never answered.
_MAX_CHAIN = 50

# How many times an unreadable answer gets a retry message before the engine
# gives up and takes the fallback branch. Retrying forever leaves a participant
# stuck for good; Botpress used 2, and the "other answer" branch exists exactly
# for this case.
MAX_RETRIES = 2


@dataclass
class StepResult:
    """What one turn of the lesson engine produced.

    ``messages`` are sent in order. A ``next_step`` of None means the lesson is
    finished. ``retry`` marks an unreadable answer - the position does not move
    and the answer is not recorded."""

    messages: list[Message] = field(default_factory=list)
    next_step: str | None = None
    answers: dict[str, str] = field(default_factory=dict)
    finished: bool = False
    retry: bool = False
    #: How many unreadable answers in a row this step has seen. The caller must
    #: store it and pass it back.
    retry_count: int = 0


class LessonEngineError(RuntimeError):
    pass


def _match(step: Step, reply: str) -> str | None:
    """Score a reply against what this step expects.

    Returns the normalised value on a match, None otherwise. Matching is on the
    WHOLE message, never a substring - the same rule as keyword_router, so
    "Apakah sudah A?" is not read as choosing A."""
    expect = step.expect
    if expect is None:
        return None
    cleaned = reply.strip()
    if not cleaned:
        return None

    if expect.kind == "choice":
        upper = cleaned.upper()
        return upper if upper in {o.upper() for o in expect.options} else None
    if expect.kind == "keyword":
        return cleaned.upper() if cleaned.upper() == (expect.keyword or "").upper() else None
    # free_text: accepted as long as there is an attempt. Judging the content
    # happens elsewhere - this engine stays pure and never touches the network.
    return cleaned if is_meaningful(cleaned) else None


def is_meaningful(reply: str) -> bool:
    """Is this an attempt to answer, rather than filler?

    "ok", "gatau", "asdf" and "aaaaa" are not answers. Filtering them here
    means the participant gets a clear retry message, instead of the grader
    reporting their reply as off-topic."""
    plain = _PUNCTUATION.sub("", reply).strip().lower()
    if not plain or _FILLER_ANSWERS.match(plain):
        return False
    return bool(_HAS_LETTER.search(plain)) and not _REPEATED_CHAR.match(plain)


def _walk(lesson: Lesson, from_step: str, result: StepResult) -> StepResult:
    """Enter a step and keep going while the step does not wait for an answer,
    so several consecutive steps are sent in one turn."""
    steps = lesson.step_map()
    current: str | None = from_step

    for _ in range(_MAX_CHAIN):
        if current is None:
            result.finished = True
            result.next_step = None
            return result

        step = steps.get(current)
        if step is None:
            raise LessonEngineError(f"step '{current}' is not in lesson '{lesson.lesson_id}'")

        result.messages.extend(step.send)

        if step.expect is not None:
            result.next_step = step.id
            return result

        if step.branch:
            raise LessonEngineError(f"step '{step.id}' has a branch but no expect")

        current = step.next

    raise LessonEngineError(
        f"lesson '{lesson.lesson_id}' chained more than {_MAX_CHAIN} steps - "
        f"there is probably a loop with no capture in it"
    )


def start(lesson: Lesson) -> StepResult:
    """Begin the lesson at its first step."""
    return _walk(lesson, lesson.start, StepResult())


def answer(
    lesson: Lesson,
    current_step: str,
    reply: str,
    answers: dict[str, str],
    retry_count: int = 0,
    answer_class: str | None = None,
) -> StepResult:
    """Process one participant reply at the step currently being waited on.

    ``retry_count`` is how many times this step has already failed in a row.
    After MAX_RETRIES the engine stops asking again and takes the fallback
    branch - otherwise a participant who keeps mistyping is stuck forever.

    ``answer_class`` is the grading result for a free-text reply. The caller
    supplies it because grading needs an LLM and this engine deliberately never
    touches the network. What gets RECORDED is still the participant's own
    words; the class only decides the branch."""
    steps = lesson.step_map()
    step = steps.get(current_step)
    if step is None:
        raise LessonEngineError(f"step '{current_step}' is not in lesson '{lesson.lesson_id}'")
    if step.expect is None:
        raise LessonEngineError(f"step '{current_step}' is not waiting for an answer")

    value = _match(step, reply)

    if value is None:
        attempts = retry_count + 1
        # Give up only when there is somewhere to continue. With no fallback,
        # passing an unreadable answer through would break the flow instead.
        give_up = attempts > MAX_RETRIES and step.branch.get(FALLBACK) is not None
        if not give_up:
            # Position unchanged and nothing recorded - the participant retries.
            message = step.expect.retry_message or "Maaf, jawabanmu belum terbaca. Coba lagi ya."
            return StepResult(
                messages=[TextMessage(text=message)],
                next_step=current_step,
                answers=dict(answers),
                retry=True,
                retry_count=attempts,
            )
        # Giving up: pass it through on the fallback branch as written. Free
        # text is recorded exactly as the participant typed it - upper-casing
        # would fill the report with shouting.
        cleaned = reply.strip()
        value = cleaned if step.expect.kind == "free_text" else cleaned.upper()

    recorded = dict(answers)
    if step.expect.store_as:
        recorded[step.expect.store_as] = value

    # For graded free text, the branch is decided by the class rather than by
    # the answer text. A failed grading falls back to the default class so the
    # participant still moves forward.
    decider = value
    if step.expect.classify:
        decider = (
            answer_class
            if answer_class in step.expect.classify.classes
            else step.expect.classify.default
        )

    if step.branch:
        target = step.branch.get(decider) or step.branch.get(FALLBACK)
        if target is None:
            raise LessonEngineError(
                f"step '{step.id}' has no branch for '{decider}' and no fallback"
            )
    else:
        target = step.next

    return _walk(lesson, target, StepResult(answers=recorded))

import json
import logging
from pathlib import Path

from app.core.domain.keyword_router import normalize
from app.core.domain.lesson import FALLBACK, Lesson

logger = logging.getLogger(__name__)

# Resolved from the package root rather than by counting ".." upwards: this
# file has already moved once, and the relative count broke silently when it
# did - load_all() just reported an empty folder and every lesson vanished.
_PACKAGE_ROOT = Path(__file__).resolve().parents[2]   # .../app
CONTENT_DIR = _PACKAGE_ROOT.parent / "content" / "lessons"

# Keywords the router handles at session level. Content must not use them as
# choice answers, because those messages are intercepted first and never reach
# the lesson engine.
SYSTEM_KEYWORDS = {"MULAI", "ADAPTIF", "TANYA HR", "SUDAH", "KIRIM"}

#: Where the participant's answer is spliced into the grader prompt.
ANSWER_PLACEHOLDER = "{{jawaban}}"


class LessonContentError(ValueError):
    """The lesson definition is invalid. The message names the offending step."""


def _problems(lesson: Lesson) -> list[str]:
    """Collect EVERY problem rather than stopping at the first one.

    Content is usually edited by non-technical people. Fixing one mistake only
    to be shown the next one, over and over, is miserable."""
    problems: list[str] = []
    steps = lesson.step_map()

    if len(steps) != len(lesson.steps):
        seen, duplicates = set(), set()
        for s in lesson.steps:
            (duplicates if s.id in seen else seen).add(s.id)
        problems.append(f"duplicate step ids: {sorted(duplicates)}")

    if lesson.start not in steps:
        problems.append(f"start '{lesson.start}' is not in the list of steps")

    for s in lesson.steps:
        for target in list(s.branch.values()) + ([s.next] if s.next else []):
            if target not in steps:
                problems.append(f"step '{s.id}' points at '{target}', which does not exist")

        if s.expect:
            # Every answer the step waits for, whichever way it waits. Checking
            # only choice options left a hole wide enough to make a lesson
            # unfinishable: lesson 1 waits on the keyword LANJUT and lesson 2 on
            # "1", and neither was ever compared against the keywords the router
            # intercepts first.
            #
            # normalize() rather than .upper(): it is what the router matches
            # with, and "TANYA  HR" with two spaces reaches it as "TANYA HR".
            awaited = {normalize(o) for o in s.expect.options}
            if s.expect.keyword:
                awaited.add(normalize(s.expect.keyword))
            clashes = awaited & SYSTEM_KEYWORDS
            if clashes:
                problems.append(
                    f"step '{s.id}': answers {sorted(clashes)} clash with system "
                    f"keywords and would never reach the lesson"
                )

        if s.expect and s.expect.kind == "choice":
            options = {o.upper() for o in s.expect.options}
            if s.branch:
                unhandled = options - {k.upper() for k in s.branch}
                if unhandled:
                    problems.append(
                        f"step '{s.id}': options {sorted(unhandled)} have no branch"
                    )
                if FALLBACK not in s.branch:
                    problems.append(
                        f"step '{s.id}': branch without '{FALLBACK}' - an answer outside "
                        f"the options would leave the participant stuck"
                    )

        if s.expect and s.expect.classify:
            classes = set(s.expect.classify.classes)
            unhandled = classes - set(s.branch)
            if unhandled:
                problems.append(
                    f"step '{s.id}': classes {sorted(unhandled)} have no branch"
                )
            if FALLBACK not in s.branch:
                problems.append(
                    f"step '{s.id}': branch without '{FALLBACK}' - a failed grading "
                    f"would leave the participant stuck"
                )

        if s.expect and not s.branch and not s.next:
            # A final step may be a dead end, but only if it waits for nothing -
            # if it waits, the participant is left hanging.
            problems.append(f"step '{s.id}': waits for an answer but has nowhere to go next")

        for message in s.send:
            if getattr(message, "type", "") == "generated":
                if ANSWER_PLACEHOLDER not in message.prompt:
                    # Without the placeholder the participant's answer never
                    # reaches the grader, and the feedback becomes an invention
                    # unrelated to anything they wrote.
                    problems.append(
                        f"step '{s.id}': generated prompt does not contain "
                        f"{ANSWER_PLACEHOLDER} - the answer would not be graded"
                    )
            text = (
                getattr(message, "text", "")
                or getattr(message, "caption", "")
                or getattr(message, "fallback", "")
                or ""
            )
            if "**" in text:
                problems.append(f"step '{s.id}': double-asterisk bold, WhatsApp needs one")
            if "—" in text or "–" in text:
                problems.append(f"step '{s.id}': uses an em/en dash, use a plain hyphen")

    reachable = _reachable(lesson)
    orphans = sorted(set(steps) - reachable)
    if orphans:
        problems.append(f"steps never reachable from start: {orphans}")

    return problems


def _reachable(lesson: Lesson) -> set[str]:
    steps = lesson.step_map()
    reached: set[str] = set()
    queue = [lesson.start]
    while queue:
        current = queue.pop()
        if current in reached or current not in steps:
            continue
        reached.add(current)
        s = steps[current]
        queue.extend(list(s.branch.values()) + ([s.next] if s.next else []))
    return reached


def parse_lesson(data: dict) -> Lesson:
    """Validate one lesson definition.

    Raises LessonContentError listing EVERY problem found."""
    lesson = Lesson.model_validate(data)
    problems = _problems(lesson)
    if problems:
        raise LessonContentError(
            f"Lesson definition '{lesson.lesson_id}' is invalid:\n"
            + "\n".join(f"  - {p}" for p in problems)
        )
    return lesson


def load_lesson(path: Path) -> Lesson:
    return parse_lesson(json.loads(path.read_text(encoding="utf-8")))


def load_all(directory: Path = CONTENT_DIR) -> dict[str, Lesson]:
    """Load every lesson definition in the content folder, keyed by lesson_id."""
    if not directory.is_dir():
        logger.warning("Lesson content folder is missing | path=%s", directory)
        return {}
    lessons = {}
    for file in sorted(directory.glob("*.json")):
        lesson = load_lesson(file)
        lessons[lesson.lesson_id] = lesson
        logger.info("Lesson loaded | id=%s | steps=%d", lesson.lesson_id, len(lesson.steps))
    return lessons

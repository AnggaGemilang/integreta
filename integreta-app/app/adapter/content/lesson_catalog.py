"""Central access to validated lesson definitions.

Lesson content is data, not code: JSON files under ``content/lessons/``. This
module loads them and keeps them in memory, so an incoming message never
re-reads the disk - and so a broken definition is caught once, at load time,
rather than quietly in the middle of a participant's conversation.
"""

import logging
from functools import lru_cache
from pathlib import Path

from app.core.domain.keyword_router import normalize
from app.core.domain.lesson import Lesson
from app.core.domain.lesson_content import CONTENT_DIR, load_all

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def all_lessons(directory: Path = CONTENT_DIR) -> dict[str, Lesson]:
    """Every lesson, keyed by ``lesson_id``. Loaded once, then kept."""
    return load_all(directory)


def reload() -> None:
    """Drop the cache so content changes are picked up without a restart.

    Used by the content sync command. A broken definition raises on the next
    call rather than corrupting what is already running."""
    all_lessons.cache_clear()
    logger.info("Lesson content cache cleared")


def get(lesson_id: str) -> Lesson | None:
    return all_lessons().get(lesson_id)


def find_by_trigger(text: str) -> Lesson | None:
    """Which lesson this keyword starts.

    If several lessons share a trigger, the earliest day wins - that is the
    order the author intended. Lessons with no ``day`` go last, so a sequenced
    course is never beaten by a standalone piece."""
    key = normalize(text)
    matches = [lesson for lesson in all_lessons().values() if normalize(lesson.trigger) == key]
    if not matches:
        return None
    matches.sort(key=lambda lesson: (lesson.day is None, lesson.day or 0, lesson.lesson_id))
    return matches[0]

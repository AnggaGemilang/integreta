"""Sending one blast, paced.

Runs on its own queue. A blast to 500 numbers sharing the live reply queue
would put every one of those sends in front of somebody waiting for an answer
to the question they just asked.

Pacing is not politeness. Green API is an unofficial bridge to a personal
WhatsApp account, and a burst of identical messages to many numbers is the
fastest known way to get that account banned - which takes the whole bot down
for every tenant on it, not just the blast. There is no rate limiting anywhere
else in this codebase (the README has it listed as owed), so the delay here is
the only thing standing between an admin ticking "select all" and a dead
number.
"""

import logging
import time

from app.adapter.whatsapp.sender import reply_messages
from app.wiring import container

logger = logging.getLogger(__name__)

#: Seconds between two sends. Green API also spaces messages server-side
#: (delaySendMessagesMilliseconds, 500ms on this instance); this is on top of
#: that, because the server-side delay protects their queue, not the account.
PACE_SECONDS = 1.5


def send_broadcast(tenant_id: int, broadcast_id: int) -> None:
    """Work through one blast's pending recipients.

    Reads who is still pending from the database rather than from an argument,
    so a retry after a crash resumes where it stopped instead of messaging
    everyone a second time.

    One failure never stops the rest: a dead number must not silently cancel
    the other 299 sends. The reason is recorded per recipient, so "7 failed"
    can always answer "which seven, and why"."""
    c = container(tenant_id)
    broadcasts = c.broadcasts

    blast = broadcasts.get(broadcast_id)
    if blast is None:
        logger.error("Broadcast not found | tenant=%s | id=%s", tenant_id, broadcast_id)
        return

    broadcasts.mark_running(broadcast_id)
    numbers = broadcasts.pending_numbers(broadcast_id)
    logger.info(
        "Broadcast starting | id=%s | kind=%s | pending=%d",
        broadcast_id, blast["kind"], len(numbers),
    )

    agent = None
    if blast["kind"] == "agent":
        agent = c.agents.by_slug_or_id(blast["agent_id"])
        if agent is None:
            logger.error("Broadcast agent is gone or disabled | id=%s", broadcast_id)
            broadcasts.mark_finished(broadcast_id, "failed")
            return

    for index, number in enumerate(numbers):
        if index:
            time.sleep(PACE_SECONDS)
        try:
            status, detail = _deliver(c, broadcasts, blast, agent, number)
        except Exception as e:
            logger.exception("Broadcast send failed | id=%s | to=%s", broadcast_id, number)
            status, detail = "failed", f"{type(e).__name__}: {e}"[:500]
        broadcasts.mark_recipient(broadcast_id, number, status, detail)

    broadcasts.mark_finished(broadcast_id)
    logger.info("Broadcast finished | id=%s", broadcast_id)


def _deliver(c, broadcasts, blast, agent, number: str) -> tuple[str, str | None]:
    """One recipient. Returns the status to record and why."""
    if not c.employees.is_registered(number):
        # Numbers come from the registered list, but one can be deactivated
        # between composing the blast and sending it.
        return "skipped", "nomor tidak terdaftar atau sudah nonaktif"

    if blast["kind"] == "text":
        c.whatsapp.send_text(to=number, body=blast["message"])
        return "sent", None

    # An agent blast is the same act as the participant typing the trigger, so
    # it goes through the same door - the registered-number gate, closing
    # whatever was open, pinning the version. A second implementation here
    # would be free to drift from what the keyword does.
    if c.attempts.get_open_attempt(number):
        # Deliberately not interrupted: someone halfway through a flow would
        # lose their progress to a blast they did not ask for. The admin sees
        # the count before sending and can decide.
        return "skipped", "sedang di tengah alur lain"

    result = c.chat.start_agent(number, agent)
    if result.status == "not_registered":
        return "skipped", "nomor tidak terdaftar"
    reply_messages(c.whatsapp, number, result.outgoing())
    return "sent", None

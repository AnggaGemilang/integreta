"""Keyword recognition and routing for incoming messages.

In the Botpress system this logic lived in two places: the Cloudflare Worker
(``COMMANDS``, the session gate) and the Raw Input validator inside the bot.
The two drifted apart - ``SIMPAN`` was dropped by the Worker at one point, so
the user got no reply at all.

Here they are one pure function, so there is a single source of truth, it can
be tested without WhatsApp, and the webhook path and the ``/chat/ask`` path
cannot behave differently.

What changed when agents became data: the trigger words are no longer an enum.
They arrive as a Registry built from the agents table, and route() still does
no I/O and reads no configuration - it is handed the registry as a value. The
only words still fixed in code are the two that belong to the session itself
rather than to any one flow: SUDAH and KIRIM.
"""

import re
from dataclasses import dataclass
from collections.abc import Mapping
from enum import Enum

from app.core.domain.agent import AgentRef

_WHITESPACE = re.compile(r"\s+")


class SystemKeyword(str, Enum):
    """Words that belong to the session, not to a flow.

    Everything else a participant types is either an agent's trigger (data) or
    input for the agent they are in. These two are the exceptions because they
    act ON the session: one closes it, the other confirms something held
    pending inside it.

    agents.trigger_norm is checked against these on write, so no admin can
    create a flow whose trigger could never reach them."""

    SUDAH = "SUDAH"
    KIRIM = "KIRIM"


class Intent(str, Enum):
    """The routing result: what should be done with this message."""

    START_AGENT = "start_agent"
    AGENT_INPUT = "agent_input"
    END_SESSION = "end_session"
    SUBMIT_TRANSCRIPT = "submit_transcript"
    NOTHING_TO_SUBMIT = "nothing_to_submit"
    NO_SESSION_HINT = "no_session_hint"


def normalize(text: str) -> str:
    """The canonical form used for keyword matching.

    Outer whitespace is dropped, inner runs are collapsed to one space, then the
    text is upper-cased. That makes ``" tanya   hr "`` equal to ``"TANYA HR"``.

    The agents.trigger_norm column is GENERATED with the same expression, so a
    stored trigger cannot normalise differently from what is matched here.
    """
    return _WHITESPACE.sub(" ", text.strip()).upper()


@dataclass(frozen=True)
class Registry:
    """The enabled agents of one tenant, keyed by normalised trigger.

    A value, built by the adapter from the agents table and handed in. The
    domain performs no I/O, so this is what lets trigger words be data without
    the routing rules moving out of the domain."""

    by_trigger: Mapping[str, AgentRef]

    def match(self, text: str) -> AgentRef | None:
        """Which agent this whole message starts, if any.

        Matching is on the WHOLE message, never a substring: "A" is an answer,
        but "Aku mau tanya" is not a command. This follows the Botpress
        validator ``input.trim().toUpperCase() === 'LANJUT'``."""
        return self.by_trigger.get(normalize(text))

    @classmethod
    def of(cls, agents) -> "Registry":
        return cls(by_trigger={agent.trigger: agent for agent in agents})


@dataclass(frozen=True)
class Routing:
    """What to do, and with which agent.

    The agent travels with the decision rather than being looked up again by
    the caller. Resolving the trigger twice - once to decide it was a trigger,
    once to find what it starts - is two chances to disagree."""

    intent: Intent
    agent: AgentRef | None = None


def route(
    text: str,
    *,
    active: AgentRef | None,
    registry: Registry,
    has_pending_transcript: bool = False,
) -> Routing:
    """Decide what to do with one incoming message.

    The decision table, in order:

    1. KIRIM inside a session   -> submit the held transcript, or say there is none
    2. the text is some agent's trigger -> start that agent, WHATEVER is active
    3. no agent active          -> greet (and check the number is registered)
    4. SUDAH inside a rag agent -> end the session
    5. anything else            -> input for the active agent

    Rule 2 is the one worth reading twice. Previously the in-session escape
    words were hardcoded per mode, and MULAI was listed while ADAPTIF was not -
    so a participant inside an HR session who typed ADAPTIF had it swallowed and
    answered as if it were a question about company policy. That asymmetry is
    not fixed here by adding the missing word; it is fixed by making the rule
    uniform, so the asymmetry can no longer be expressed.

    Rule 4 applies only to rag agents. Inside a script agent SUDAH goes to the
    engine like any other answer, exactly as it did before - the step content
    decides what the words mean there.

    :param active: the agent this participant is currently inside, if any.
    :param has_pending_transcript: a voice-note transcript is being held back
        awaiting confirmation. Only then does KIRIM carry special meaning.
    """
    word = normalize(text)

    if word == SystemKeyword.KIRIM and active is not None:
        # KIRIM with nothing held back is not a question. Passing it to RAG
        # makes the bot answer "not found in the documents" to a command word,
        # and burns an embedding call for nothing.
        return Routing(
            Intent.SUBMIT_TRANSCRIPT if has_pending_transcript else Intent.NOTHING_TO_SUBMIT,
            active,
        )

    started = registry.match(text)
    if started is not None:
        return Routing(Intent.START_AGENT, started)

    if active is None:
        # Outside a session an unrecognised message gets a greeting rather than
        # silence. Going quiet on the user is a real defect that once happened
        # with SIMPAN.
        return Routing(Intent.NO_SESSION_HINT)

    if word == SystemKeyword.SUDAH and active.kind == "rag":
        return Routing(Intent.END_SESSION, active)

    return Routing(Intent.AGENT_INPUT, active)

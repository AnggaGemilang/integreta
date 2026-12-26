"""Central logging setup, used by the API server (main.py) and the worker
alike, so the format and level stay consistent across both processes.

Registering the TRACE level itself lives in app/core/__init__.py rather than
here - that runs as soon as anything in app.core is imported, so logger.trace()
is always available without depending on this module being called first.

The five levels used in this codebase, most important first:
  ERROR   - a real failure that needs attention (an external API failed, an
            unexpected exception)
  WARNING - something odd, but the system carries on (the LLM returned an empty
            answer, the webhook signature went unverified because the secret is
            empty)
  INFO    - meaningful business flow (message received, answer sent, document
            ingested)
  DEBUG   - technical detail for debugging (similarity scores, chunk counts,
            which model answered)
  TRACE   - very fine detail, usually raw payloads or prompts; rarely needed,
            only when tracing exactly what was sent and received

Set the active level with LOG_LEVEL in .env (default INFO; use "DEBUG" or
"TRACE" for the deepest detail while debugging)."""

import logging

import app.core  # noqa: F401  registers the TRACE level name, needed before basicConfig()

# Third-party libraries that are noisy at DEBUG (HTTP wire-protocol detail and
# the like) are turned down to WARNING, so LOG_LEVEL=DEBUG stays focused on our
# own application logs. At TRACE, everything is left as it is.
_NOISY_THIRD_PARTY_LOGGERS = [
    "httpx", "httpx2", "httpcore", "httpcore2", "openai", "openai._base_client",
    "voyage", "urllib3", "urllib3.connectionpool", "urllib3.util.retry",
    "redis.connection",
]


def setup_logging(level: str) -> None:
    level = level.upper()
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    if level != "TRACE":
        for name in _NOISY_THIRD_PARTY_LOGGERS:
            logging.getLogger(name).setLevel(logging.WARNING)

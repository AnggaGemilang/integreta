"""The hexagon: domain rules, use cases and the contracts they own.

Nothing under this package imports ``app.adapter`` or ``app.infra`` - see
``tests/test_architecture.py``, which fails the build if that ever changes.

The TRACE log level is registered here rather than in logging_config so that
it is available as soon as anything in the core is imported, without depending
on import order or on setup_logging having run first.
"""

import logging

TRACE_LEVEL = 5
logging.addLevelName(TRACE_LEVEL, "TRACE")


def _trace(self: logging.Logger, message: str, *args, **kwargs) -> None:
    if self.isEnabledFor(TRACE_LEVEL):
        self._log(TRACE_LEVEL, message, args, **kwargs)


logging.Logger.trace = _trace  # type: ignore[attr-defined]

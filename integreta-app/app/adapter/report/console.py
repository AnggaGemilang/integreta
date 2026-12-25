"""An export destination that writes nowhere and only logs a summary.

Useful for checking the shape of the rows without producing a file at all.
"""

import logging

logger = logging.getLogger(__name__)

name = "none"


def replace_tab(tab: str, header: list[str], rows: list[list[str]]) -> int:
    logger.info(
        "Ekspor dilewati (REPORT_PROVIDER=none) | tab=%s | kolom=%d | baris=%d",
        tab, len(header), len(rows),
    )
    return len(rows)

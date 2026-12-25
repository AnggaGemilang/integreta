from functools import lru_cache

from app.infra.config import get_settings
from app.adapter.report import console, xlsx
from app.core.port import ReportError, ReportExporter

_PROVIDERS = {
    xlsx.name: xlsx,
    console.name: console,
}

__all__ = ["ReportError", "ReportExporter", "get_exporter"]


@lru_cache
def get_exporter() -> ReportExporter:
    """Pick the export destination named by REPORT_PROVIDER in .env.

    A typo has to fail loudly here rather than quietly fall back to a default -
    otherwise someone believes a report was produced when it was not, or
    employee data leaves the building by accident."""
    name = get_settings().report_provider
    try:
        return _PROVIDERS[name]
    except KeyError:
        raise ValueError(
            f"Unknown REPORT_PROVIDER={name!r}. Choose from: {sorted(_PROVIDERS)}"
        ) from None

"""Enforce the dependency rule instead of only documenting it.

The Go service this layout follows verifies the same thing with
``go list -deps``. A rule that lives only in a README is a rule that gets
broken quietly: one import added in a hurry, nothing fails, and a year later
the core cannot be tested without a database any more.

What is checked:

- ``app/core/`` never imports ``app/adapter/`` or ``app/infra/``.
- ``app/core/domain/`` never imports ``app/core/usecase/`` either, and reads
  no configuration at all.
- Only the composition root (``app/wiring.py``) and ``app/infra/`` read
  ``Settings``.
"""

import ast
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app"


def modules(*relative: str) -> list[Path]:
    files: list[Path] = []
    for part in relative:
        files.extend(sorted((APP / part).rglob("*.py")))
    return [f for f in files if "__pycache__" not in f.parts]


def imports_of(path: Path) -> set[str]:
    """Every ``app.*`` module name this file imports."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
        elif isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
    return {name for name in found if name.startswith("app.")}


def reads_settings(path: Path) -> bool:
    """Look for a real use of get_settings, not the words in a docstring.

    The first version of this check matched plain text and failed on a comment
    explaining why the module no longer reads configuration - a checker that
    cries wolf gets switched off, so it parses the code instead."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "get_settings":
            return True
        if isinstance(node, ast.Attribute) and node.attr == "get_settings":
            return True
    return False


def label(path: Path) -> str:
    return str(path.relative_to(APP.parent))


class TestCoreStaysInside:
    @pytest.mark.parametrize("path", modules("core"), ids=label)
    def test_core_never_imports_an_adapter(self, path):
        """The whole point of the hexagon. At runtime the use case calls
        Postgres through a port; in the source, it is the adapter that imports
        the port, never the other way round."""
        offenders = {name for name in imports_of(path) if name.startswith("app.adapter")}
        assert not offenders, f"{label(path)} imports {sorted(offenders)}"

    @pytest.mark.parametrize("path", modules("core"), ids=label)
    def test_core_never_imports_infrastructure(self, path):
        """Configuration, the database pool and the Redis client are
        plumbing. A core that reads them cannot be exercised without them."""
        offenders = {name for name in imports_of(path) if name.startswith("app.infra")}
        assert not offenders, f"{label(path)} imports {sorted(offenders)}"


class TestDomainIsPure:
    @pytest.mark.parametrize("path", modules("core/domain"), ids=label)
    def test_domain_never_imports_a_use_case(self, path):
        """Rules do not orchestrate. If a domain module needs a use case, the
        rule belongs in the use case instead."""
        offenders = {name for name in imports_of(path) if name.startswith("app.core.usecase")}
        assert not offenders, f"{label(path)} imports {sorted(offenders)}"

    @pytest.mark.parametrize("path", modules("core/domain"), ids=label)
    def test_domain_reads_no_settings(self, path):
        """Settings arrive as values (FormatRules, PromptOptions, ...), which
        is what lets every rule be tested without an .env file."""
        assert not reads_settings(path), f"{label(path)} reads configuration directly"


class TestCompositionRoot:
    """Only one file decides which adapter is in play. Spread that decision
    around and swapping a provider stops being a one-line change."""

    #: Files that may read Settings, each for a stated reason. Everything under
    #: /adapter/ used to be exempt wholesale, which is exactly how a per-tenant
    #: value ends up being read from a process-wide global: the storage was
    #: already partitioned per tenant while every outgoing message still went
    #: through the first tenant's WhatsApp instance, and every system prompt
    #: still named the first tenant's company. Nothing failed - it just
    #: delivered one client's answer to another client's number.
    #:
    #: The test for whether a new entry belongs here: is the value the same for
    #: EVERY tenant? If a client could ever want it different, it belongs in
    #: the tenants table and must be passed in.
    ALLOWED = {
        # The composition root - this is its job.
        "app/wiring.py",
        # The embedding model and its key have to stay global: every tenant's
        # vectors share one VECTOR(1024) column and one index, so two models
        # would put incomparable numbers side by side.
        "app/adapter/llm/voyage_client.py",
        # Speech-to-text runs on one account for the whole deployment.
        "app/adapter/stt/__init__.py",
        "app/adapter/stt/cloudflare.py",
        "app/adapter/stt/openrouter.py",
        # Export destination and row cap are deployment-level; the per-tenant
        # part (which file) arrives through set_output().
        "app/adapter/report/__init__.py",
        "app/adapter/report/xlsx.py",
        # The worker reads only the log level and the Redis URL at startup.
        "app/adapter/worker/worker.py",
    }

    @pytest.mark.parametrize("path", modules("core", "adapter"), ids=label)
    def test_only_named_files_read_settings(self, path):
        if label(path) in self.ALLOWED:
            return
        assert not reads_settings(path), (
            f"{label(path)} reads configuration directly. If the value is the "
            f"same for every tenant, add the file to ALLOWED with the reason; "
            f"if a client could ever want it different, it belongs in the "
            f"tenants table and the composition root should pass it in."
        )

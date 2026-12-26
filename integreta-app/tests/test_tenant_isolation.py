"""Every query against a tenant-scoped table must name tenant_id.

Binding repositories to a tenant in the composition root decides WHICH tenant
a call belongs to. It does not make any individual query use it. A single
`WHERE id = %s` with the tenant term left off reads another client's row and
reports nothing - it is the same silent failure the hexagon rules exist to
prevent, one layer down, so it is checked the same way: by reading the source.

This cannot prove a query is correct. A statement could name tenant_id in a
comment and still be wrong. What it catches is the realistic mistake - someone
adds a query next month and does not think about tenants at all.

Only strings passed as call arguments are read, so a docstring explaining the
rule can never trip it. Both plain strings and f-strings are read, because the
repositories build most of their SQL with f-strings and an ast.Constant-only
walk would quietly see almost nothing.
"""

import ast
from pathlib import Path

import pytest

POSTGRES = Path(__file__).resolve().parent.parent / "app" / "adapter" / "postgres"

#: Tables whose rows belong to one tenant. Two tables are deliberately absent:
#: `tenants`, which is what resolves a tenant and so is the one table read
#: without one; and `agent_versions`, which carries no tenant_id at all - it is
#: reached only through an agent_id that a tenant-filtered query already
#: returned, and the foreign key makes any other route impossible.
SCOPED_TABLES = (
    "agents",
    "documents",
    "document_chunks",
    "conversation_logs",
    "registered_numbers",
    "lesson_attempts",
    "hr_sessions",
)

_VERBS = ("SELECT", "INSERT", "UPDATE", "DELETE")


def sql_files() -> list[Path]:
    return [
        p for p in sorted(POSTGRES.rglob("*.py"))
        if "__pycache__" not in p.parts and p.name != "__init__.py"
    ]


def _text_of(node: ast.AST) -> str | None:
    """The literal text of a string argument, f-string included.

    For an f-string only the literal parts are returned - what is interpolated
    is a column list or a WHERE clause built elsewhere, and either way it is
    not where a tenant term goes missing."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            part.value for part in node.values
            if isinstance(part, ast.Constant) and isinstance(part.value, str)
        )
    return None


def statements_in(path: Path) -> list[str]:
    """Every SQL-looking string handed to a call in this file."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for argument in node.args:
            text = _text_of(argument)
            if text and any(verb in text.upper() for verb in _VERBS):
                found.append(text)
    return found


def tables_named(statement: str) -> set[str]:
    """Which scoped tables this statement touches.

    Matched on word boundaries so `documents` in `document_chunks` is not
    counted twice, and so a column called `documents_total` would not look
    like a table."""
    import re

    return {
        table for table in SCOPED_TABLES
        if re.search(rf"\b{table}\b", statement)
    }


def label(path: Path) -> str:
    return path.name


class TestEveryQueryIsScoped:
    @pytest.mark.parametrize("path", sql_files(), ids=label)
    def test_statements_touching_a_scoped_table_name_tenant_id(self, path):
        offenders = [
            statement for statement in statements_in(path)
            if tables_named(statement) and "tenant_id" not in statement
        ]
        assert not offenders, (
            f"{path.name}: {len(offenders)} statement(s) touch a tenant-scoped "
            f"table without naming tenant_id:\n\n"
            + "\n\n".join("  " + " ".join(s.split())[:200] for s in offenders)
        )

    def test_the_check_actually_reads_something(self):
        """A walker that silently matches nothing would pass every file.

        This is the part that goes wrong unnoticed: change how the SQL is
        built, the walker stops seeing it, and the suite stays green while
        guarding nothing."""
        total = sum(len(statements_in(p)) for p in sql_files())
        assert total >= 25, f"only {total} statements found - the walker is missing SQL"


class TestTheCheckCatchesAMissingTerm:
    """Proof the rule bites, so a future refactor of the walker cannot quietly
    turn it into a no-op."""

    def test_an_unscoped_select_is_rejected(self, tmp_path):
        bad = tmp_path / "contoh_repository.py"
        bad.write_text(
            'def get(conn, log_id):\n'
            '    return conn.execute("SELECT id FROM conversation_logs WHERE id = %s", (log_id,))\n',
            encoding="utf-8",
        )
        statements = statements_in(bad)
        assert statements and all("tenant_id" not in s for s in statements)
        assert tables_named(statements[0]) == {"conversation_logs"}

    def test_the_same_query_with_the_term_passes(self, tmp_path):
        good = tmp_path / "contoh_repository.py"
        good.write_text(
            'def get(conn, tenant_id, log_id):\n'
            '    return conn.execute(\n'
            '        "SELECT id FROM conversation_logs WHERE tenant_id = %s AND id = %s",\n'
            '        (tenant_id, log_id),\n'
            '    )\n',
            encoding="utf-8",
        )
        statements = statements_in(good)
        assert statements and all("tenant_id" in s for s in statements)

    def test_an_f_string_query_is_read_too(self, tmp_path):
        # The repositories build most of their SQL this way. A walker that only
        # understood plain strings would see nothing here and pass.
        f_string = tmp_path / "contoh_repository.py"
        f_string.write_text(
            '_SELECT = "id, name"\n'
            'def get(conn, phone):\n'
            '    return conn.execute(\n'
            '        f"SELECT {_SELECT} FROM registered_numbers WHERE phone_number = %s",\n'
            '        (phone,),\n'
            '    )\n',
            encoding="utf-8",
        )
        statements = statements_in(f_string)
        assert statements, "an f-string query was not seen at all"
        assert tables_named(statements[0]) == {"registered_numbers"}
        assert "tenant_id" not in statements[0]


class TestRedisKeysAreNamespaced:
    """Redis has no WHERE clause - its tenant term is the key prefix.

    Before this, the key was the bare phone number, so two clients who both
    employ the same contractor shared one conversation history and each would
    have seen the other's questions quoted back as context."""

    def test_two_tenants_do_not_share_a_key(self):
        from app.adapter.redis.session_repository import SessionRepository

        a = SessionRepository(1)
        b = SessionRepository(2)
        assert a._key("628111") != b._key("628111")
        assert a._pending_key("628111") != b._pending_key("628111")

    def test_the_scan_pattern_matches_the_keys_it_writes(self):
        # list_sessions() scans by prefix and then slices that same prefix off
        # the result. If the two ever disagree, the listing silently returns
        # mangled sender ids - or another tenant's.
        from app.adapter.redis.session_repository import SessionRepository

        repo = SessionRepository(9)
        key = repo._key("628111")
        assert key.startswith(repo._prefix)
        assert key[len(repo._prefix):] == "628111"

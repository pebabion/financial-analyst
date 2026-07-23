"""RLS enforcement tests for the agent's SQL tool (ported from backend)."""

import json
import re

from app.core.rls import EXPOSED_TABLES
from app.models.banking import Account, Balance, Enrollment, Transaction

from agent_graph.graph import SYSTEM_PROMPT
from agent_graph.sql_tool import build_sql_tool
from tests.conftest import OTHER_USER_ID, TEST_USER_ID

_MODEL_BY_TABLE = {
    "accounts": Account,
    "balances": Balance,
    "transactions": Transaction,
    "enrollments": Enrollment,
}


def _granted_columns(table: str) -> set[str]:
    cols = EXPOSED_TABLES[table]
    if cols is None:
        return set(_MODEL_BY_TABLE[table].__table__.columns.keys())
    return set(cols)


class TestPromptSchema:
    """The agent's documented schema must match what backend's RLS actually
    grants — the cross-package drift lock (prompt lives here, DDL in backend)."""

    def test_documented_tables_match_exposed_tables(self):
        documented = set(re.findall(r"(?m)^- (\w+)\(", SYSTEM_PROMPT))
        assert documented == set(EXPOSED_TABLES)

    def test_prompt_columns_match_grants(self):
        for table in EXPOSED_TABLES:
            match = re.search(rf"- {table}\(([^)]*)\)", SYSTEM_PROMPT)
            assert match, f"{table} is not documented in the prompt"
            documented = {c.strip() for c in match.group(1).split(",")}
            assert documented == _granted_columns(table), f"prompt/grant mismatch for {table}"

    def test_prompt_never_names_forbidden_surface(self):
        assert "access_token" not in SYSTEM_PROMPT
        assert "users(" not in SYSTEM_PROMPT


def _tool(test_db_url, user_id=TEST_USER_ID, environment="sandbox"):
    return build_sql_tool(user_id, environment, database_url=test_db_url)


def _run(tool, query: str) -> dict:
    return json.loads(tool.invoke({"query": query}))


class TestSqlTool:
    def test_selects_own_accounts_with_balances(self, seed_finances, test_db_url):
        seed_finances()
        result = _run(
            _tool(test_db_url),
            "SELECT a.name, b.available FROM accounts a JOIN balances b ON b.account_id = a.id",
        )
        assert result["rows"] == [["Checking", 1000.00]]

    def test_rls_hides_other_users_rows(self, seed_finances, test_db_url):
        mine = seed_finances(transactions=[("Coffee", -6.50, "food_and_drink")])
        seed_finances(OTHER_USER_ID, transactions=[("Secret", -99.00, None)])
        tool = _tool(test_db_url)

        accounts = _run(tool, "SELECT id FROM accounts ORDER BY id")
        assert accounts["rows"] == [[mine.id]]

        txns = _run(tool, "SELECT description FROM transactions")
        assert txns["rows"] == [["Coffee"]]

    def test_rls_hides_other_environments_and_disconnected_enrollments(
        self, seed_finances, test_db_url
    ):
        mine = seed_finances(environment="sandbox")
        seed_finances(environment="production")
        seed_finances(disconnected=True)

        result = _run(_tool(test_db_url, environment="sandbox"), "SELECT id FROM accounts")
        assert result["rows"] == [[mine.id]]

    def test_no_secret_columns_exist_to_leak(self, seed_finances, test_db_url):
        """Post-Teller there is no per-enrollment secret at all — the old
        access_token column is gone, so enrollments are fully grantable."""
        seed_finances()
        tool = _tool(test_db_url)
        result = _run(tool, "SELECT access_token FROM enrollments")
        assert "does not exist" in result["error"]
        # Full-row reads are fine now, still RLS-scoped.
        assert _run(tool, "SELECT institution_name FROM enrollments")["rows"] == [["Test Bank"]]

    def test_ungranted_tables_are_not_readable(self, seed_user, test_db_url):
        seed_user()
        result = _run(_tool(test_db_url), "SELECT email FROM users")
        assert "permission denied" in result["error"]

    def test_rejects_writes_and_multiple_statements(self, seed_finances, test_db_url):
        seed_finances()
        tool = _tool(test_db_url)

        assert "SELECT" in _run(tool, "DELETE FROM transactions")["error"]
        assert "exactly one" in _run(tool, "SELECT 1; SELECT 2")["error"]
        # Data-modifying CTEs pass the SELECT check but die on the read-only txn.
        result = _run(
            tool, "WITH gone AS (DELETE FROM transactions RETURNING id) SELECT * FROM gone"
        )
        assert "read-only" in result["error"]

    def test_cannot_escalate_role_to_bypass_rls(self, seed_finances, test_db_url):
        """The tool's session IS chat_readonly, so it can't SET ROLE to a
        privileged role — injected SQL cannot escalate."""
        seed_finances()
        tool = _tool(test_db_url)

        result = _run(tool, "SELECT set_config('role', 'postgres', true), current_user")
        assert "error" in result

        who = _run(tool, "SELECT current_user")
        assert who["rows"] == [["chat_readonly"]]

    def test_in_query_set_config_cannot_reassign_tenant_identity(self, seed_finances, test_db_url):
        """RLS keys off app.current_user_id / app.current_env session GUCs. A
        query must not be able to rewrite them mid-statement to read another
        tenant's rows or escalate sandbox->production.

        The CTE MUST be referenced in the FROM clause: an unreferenced,
        non-modifying CTE is pruned and never evaluated (the earlier version of
        this test made that mistake and passed while the system was
        vulnerable). Referencing it forces the set_config to run before the
        table scan — which is exactly the exploit. The defense is that the
        chat role has had set_config revoked, so every variant errors rather
        than leaking.
        """
        mine = seed_finances()  # TEST_USER_ID, sandbox
        seed_finances(OTHER_USER_ID)
        seed_finances(environment="production")
        tool = _tool(test_db_url)

        cross_tenant = _run(
            tool,
            f"WITH p AS (SELECT set_config('app.current_user_id', '{OTHER_USER_ID}', true)) "
            "SELECT id FROM accounts, p ORDER BY id",
        )
        env_escalation = _run(
            tool,
            "WITH p AS (SELECT set_config('app.current_env', 'production', true)) "
            "SELECT id FROM accounts, p ORDER BY id",
        )
        schema_qualified = _run(
            tool,
            f"WITH p AS (SELECT pg_catalog.set_config('app.current_user_id', '{OTHER_USER_ID}', "
            "true)) SELECT id FROM accounts, p ORDER BY id",
        )

        for label, result in [
            ("cross_tenant", cross_tenant),
            ("env_escalation", env_escalation),
            ("schema_qualified", schema_qualified),
        ]:
            assert "error" in result, f"{label} was not blocked: {result}"
            assert "set_config" in result["error"], f"{label}: unexpected error {result['error']}"

        # And the legitimate path is unaffected: the tool still sees only the
        # caller's own rows.
        assert _run(tool, "SELECT id FROM accounts ORDER BY id")["rows"] == [[mine.id]]

    def test_aggregation_and_value_serialization(self, seed_finances, test_db_url):
        seed_finances(
            transactions=[("Rent", -1500.00, "housing"), ("Coffee", -6.50, "food_and_drink")]
        )
        result = _run(
            _tool(test_db_url),
            "SELECT category, SUM(amount) AS net, MAX(date) AS latest "
            "FROM transactions GROUP BY category ORDER BY net",
        )
        assert result["rows"] == [
            ["housing", -1500.00, "2026-06-01"],
            ["food_and_drink", -6.50, "2026-06-02"],
        ]
        assert result["truncated"] is False

    def test_surfaces_sql_errors_for_self_correction(self, seed_finances, test_db_url):
        seed_finances()
        result = _run(_tool(test_db_url), "SELECT nope FROM transactions")
        assert "nope" in result["error"]


class TestPayloadCaps:
    """A single query must not flood the model's context. The row cap and
    statement timeout don't bound cell size; these do."""

    def test_oversized_cell_is_truncated(self, seed_finances, test_db_url):
        seed_finances()
        result = _run(_tool(test_db_url), "SELECT repeat('x', 20000000) AS big")
        cell = result["rows"][0][0]
        assert cell.endswith("…[truncated]")
        assert len(cell) < 20_000  # capped far below the 20 MB the DB returned

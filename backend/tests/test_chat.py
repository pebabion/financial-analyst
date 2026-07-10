"""Tests for the chat agent's SQL tool (RLS enforcement), graph streaming, and /api/chat."""

import datetime
import json
import re

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rls import EXPOSED_TABLES
from app.models.teller import Account, Balance, Enrollment, Transaction
from app.services.finance_agent import _SYSTEM_PROMPT, build_tools, stream_chat
from tests.conftest import TEST_USER_ID

OTHER_USER_ID = "user_other456"


class ScriptedChatModel(BaseChatModel):
    """Fake chat model that replays a fixed list of AIMessages, in order."""

    responses: list[AIMessage]
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        message = self.responses[min(self.calls, len(self.responses) - 1)]
        self.calls += 1
        return ChatResult(generations=[ChatGeneration(message=message)])

    def bind_tools(self, tools, **kwargs) -> "ScriptedChatModel":
        return self


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


def _add_txn(
    db: Session,
    account_id: str,
    *,
    id: str,
    date: datetime.date,
    description: str,
    amount: float,
    category: str | None = None,
    status: str = "posted",
) -> None:
    db.add(
        Transaction(
            id=id,
            account_id=account_id,
            date=date,
            description=description,
            amount=amount,
            status=status,
            type="card_payment",
            category=category,
            details=None,
            synced_at=_now(),
        )
    )
    db.commit()


@pytest.fixture
def seeded_account(enrollment_factory, account_factory, db: Session):
    """One sandbox account for the authenticated test user, with transactions."""
    enrollment = enrollment_factory(user_id=TEST_USER_ID)
    account = account_factory(enrollment, with_balance=True)
    _add_txn(
        db,
        account.id,
        id="txn_coffee",
        date=datetime.date(2026, 6, 2),
        description="Blue Bottle Coffee",
        amount=-6.50,
        category="food_and_drink",
    )
    _add_txn(
        db,
        account.id,
        id="txn_rent",
        date=datetime.date(2026, 6, 1),
        description="June Rent",
        amount=-1500.00,
        category="housing",
    )
    return account


@pytest.fixture
def other_users_account(user_factory, enrollment_factory, account_factory, db: Session):
    """An account belonging to a different user — must never be visible."""
    user_factory(OTHER_USER_ID)
    enrollment = enrollment_factory(user_id=OTHER_USER_ID, id="enr_other")
    account = account_factory(enrollment, id="acc_other", with_balance=True)
    _add_txn(
        db,
        account.id,
        id="txn_other_secret",
        date=datetime.date(2026, 6, 5),
        description="Other Users Purchase",
        amount=-99.00,
    )
    return account


_MODEL_BY_TABLE = {
    "accounts": Account,
    "balances": Balance,
    "transactions": Transaction,
    "enrollments": Enrollment,
}


def _granted_columns(table: str) -> set[str]:
    """The columns the chat role may read: the model's full set, or the restricted set."""
    cols = EXPOSED_TABLES[table]
    if cols is None:
        return set(_MODEL_BY_TABLE[table].__table__.columns.keys())
    return set(cols)


class TestPromptSchema:
    """The agent's documented schema must match what RLS actually grants — so the
    prompt can't drift from the security allowlist in either direction."""

    def test_documented_tables_match_exposed_tables(self):
        documented = set(re.findall(r"(?m)^- (\w+)\(", _SYSTEM_PROMPT))
        assert documented == set(EXPOSED_TABLES)

    def test_prompt_columns_match_grants(self):
        for table in EXPOSED_TABLES:
            match = re.search(rf"- {table}\(([^)]*)\)", _SYSTEM_PROMPT)
            assert match, f"{table} is not documented in the prompt"
            documented = {c.strip() for c in match.group(1).split(",")}
            assert documented == _granted_columns(table), f"prompt/grant mismatch for {table}"

    def test_prompt_never_names_forbidden_surface(self):
        # The forbidden column and ungranted table must not appear in the prompt.
        assert "access_token" not in _SYSTEM_PROMPT
        assert "users(" not in _SYSTEM_PROMPT


def _sql_tool(db: Session, user_id: str = TEST_USER_ID, environment: str = "sandbox"):
    (tool,) = build_tools(db, user_id, environment)
    assert tool.name == "execute_postgres_sql_query"
    return tool


def _run(tool, query: str) -> dict:
    return json.loads(tool.invoke({"query": query}))


class TestSqlTool:
    def test_selects_own_accounts_with_balances(self, db, seeded_account):
        tool = _sql_tool(db)
        result = _run(
            tool,
            """
            SELECT a.name, b.available, b.ledger
            FROM accounts a JOIN balances b ON b.account_id = a.id
            """,
        )
        assert result["columns"] == ["name", "available", "ledger"]
        assert result["rows"] == [["Checking", 1000.00, 1050.00]]

    def test_rls_hides_other_users_rows(self, db, seeded_account, other_users_account):
        tool = _sql_tool(db)

        accounts = _run(tool, "SELECT id FROM accounts ORDER BY id")
        assert accounts["rows"] == [[seeded_account.id]]

        txns = _run(tool, "SELECT id FROM transactions ORDER BY id")
        ids = [row[0] for row in txns["rows"]]
        assert "txn_other_secret" not in ids
        assert set(ids) == {"txn_coffee", "txn_rent"}

        # Even an explicit hunt for the other user's rows returns nothing.
        stolen = _run(tool, "SELECT * FROM transactions WHERE id = 'txn_other_secret'")
        assert stolen["rows"] == []

    def test_rls_hides_other_environments_and_disconnected_enrollments(
        self, db, seeded_account, enrollment_factory, account_factory
    ):
        live = enrollment_factory(user_id=TEST_USER_ID, environment="development", id="enr_live")
        account_factory(live, id="acc_live")
        gone = enrollment_factory(
            user_id=TEST_USER_ID, disconnected_at=_now(), id="enr_disconnected"
        )
        account_factory(gone, id="acc_disconnected")

        tool = _sql_tool(db, environment="sandbox")
        result = _run(tool, "SELECT id FROM accounts ORDER BY id")
        assert result["rows"] == [[seeded_account.id]]

    def test_access_token_column_is_never_readable(self, db, seeded_account):
        tool = _sql_tool(db)

        result = _run(tool, "SELECT access_token FROM enrollments")
        assert "permission denied" in result["error"]

        # SELECT * implies the forbidden column, so it must fail too.
        result = _run(tool, "SELECT * FROM enrollments")
        assert "permission denied" in result["error"]

        # Granted enrollment columns still work, scoped by RLS.
        result = _run(tool, "SELECT id, institution_name FROM enrollments")
        assert result["rows"] == [[seeded_account.enrollment_id, "Test Bank"]]

    def test_ungranted_tables_are_not_readable(self, db, seeded_account):
        tool = _sql_tool(db)
        result = _run(tool, "SELECT email FROM users")
        assert "permission denied" in result["error"]

    def test_rejects_writes_and_multiple_statements(self, db, seeded_account):
        tool = _sql_tool(db)

        result = _run(tool, "DELETE FROM transactions")
        assert "SELECT" in result["error"]

        result = _run(tool, "UPDATE accounts SET name = 'pwned'")
        assert "SELECT" in result["error"]

        result = _run(tool, "SELECT 1; RESET ROLE; SELECT * FROM enrollments")
        assert "exactly one" in result["error"]

        # Data-modifying CTEs pass the SELECT check but die on the read-only txn.
        result = _run(
            tool, "WITH gone AS (DELETE FROM transactions RETURNING id) SELECT * FROM gone"
        )
        assert "read-only" in result["error"]

    def test_aggregation_and_value_serialization(self, db, seeded_account):
        tool = _sql_tool(db)
        result = _run(
            tool,
            """
            SELECT category, SUM(amount) AS net, MAX(date) AS latest
            FROM transactions WHERE status = 'posted'
            GROUP BY category ORDER BY net
            """,
        )
        assert result["rows"] == [
            ["housing", -1500.00, "2026-06-01"],
            ["food_and_drink", -6.50, "2026-06-02"],
        ]
        assert result["truncated"] is False

    def test_surfaces_sql_errors_for_self_correction(self, db, seeded_account):
        tool = _sql_tool(db)
        result = _run(tool, "SELECT nope FROM transactions")
        assert "nope" in result["error"]

    def test_cannot_escalate_role_to_bypass_rls(self, db, seeded_account, other_users_account):
        """The tool's session IS chat_readonly, so it can't SET ROLE to a
        privileged role. This is the fix for the set_config('role',...) vector."""
        tool = _sql_tool(db)

        # Directly assuming the owner/superuser role must be denied.
        result = _run(tool, "SELECT set_config('role', 'postgres', true), current_user")
        assert "error" in result
        assert "postgres" in result["error"] or "permission" in result["error"].lower()

        # And the session user is genuinely the restricted role, not the owner.
        who = _run(tool, "SELECT current_user")
        assert who["rows"] == [["chat_readonly"]]

    def test_resetting_identity_variable_cannot_widen_results(
        self, db, seeded_account, other_users_account
    ):
        """Re-setting app.current_user_id mid-query does not leak another user's
        rows — RLS binds the value when the scan starts."""
        tool = _sql_tool(db)
        result = _run(
            tool,
            "WITH x AS (SELECT set_config('app.current_user_id', 'user_other456', true)) "
            "SELECT id FROM accounts ORDER BY id",
        )
        assert result["rows"] == [[seeded_account.id]]


class TestStreamChat:
    def test_streams_text_answer(self, db, seeded_account):
        model = ScriptedChatModel(responses=[AIMessage(content="You have one account.")])
        events = list(
            stream_chat(
                [{"role": "user", "content": "What accounts do I have?"}],
                db,
                TEST_USER_ID,
                "sandbox",
                model=model,
            )
        )
        text = "".join(e["text"] for e in events if e["type"] == "text")
        assert text == "You have one account."

    def test_runs_sql_tool_then_answers(self, db, seeded_account, other_users_account):
        model = ScriptedChatModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "execute_postgres_sql_query",
                            "args": {"query": "SELECT id FROM accounts"},
                            "id": "call_1",
                        }
                    ],
                ),
                AIMessage(content="You have one checking account."),
            ]
        )
        events = list(
            stream_chat(
                [
                    {"role": "user", "content": "Hi"},
                    {"role": "assistant", "content": "Hello! Ask me about your finances."},
                    {"role": "user", "content": "How many accounts do I have?"},
                ],
                db,
                TEST_USER_ID,
                "sandbox",
                model=model,
            )
        )
        assert {"type": "tool_use", "name": "execute_postgres_sql_query"} in events
        text = "".join(e["text"] for e in events if e["type"] == "text")
        assert "one checking account" in text
        assert model.calls == 2

    def test_deep_agent_harness_tools_run(self, db, seeded_account):
        """The deepagents built-ins (e.g. write_todos planning) execute in the loop."""
        model = ScriptedChatModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "write_todos",
                            "args": {"todos": [{"content": "check balances", "status": "pending"}]},
                            "id": "call_1",
                        }
                    ],
                ),
                AIMessage(content="Planned. Your balance is $1,000.00."),
            ]
        )
        events = list(
            stream_chat(
                [{"role": "user", "content": "Analyze my finances"}],
                db,
                TEST_USER_ID,
                "sandbox",
                model=model,
            )
        )
        assert {"type": "tool_use", "name": "write_todos"} in events
        text = "".join(e["text"] for e in events if e["type"] == "text")
        assert "Planned." in text


class TestChatRoute:
    @pytest.fixture(autouse=True)
    def api_key(self, monkeypatch):
        monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-ant-test")

    def test_returns_503_without_api_key(self, client, monkeypatch):
        monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "")
        resp = client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
        assert resp.status_code == 503

    def test_rejects_conversation_not_ending_with_user(self, client):
        resp = client.post("/api/chat", json={"messages": [{"role": "assistant", "content": "hi"}]})
        assert resp.status_code == 400

    def test_rejects_empty_messages(self, client):
        resp = client.post("/api/chat", json={"messages": []})
        assert resp.status_code == 422

    def test_streams_sse_events(self, client, monkeypatch):
        def fake_stream(messages, db, user_id, environment, model=None):
            assert messages[-1] == {"role": "user", "content": "How much did I spend?"}
            assert user_id == TEST_USER_ID
            assert environment == "sandbox"
            yield {"type": "tool_use", "name": "execute_postgres_sql_query"}
            yield {"type": "text", "text": "You spent "}
            yield {"type": "text", "text": "$1,506.50."}

        monkeypatch.setattr("app.api.chat.stream_chat", fake_stream)
        resp = client.post(
            "/api/chat",
            json={"messages": [{"role": "user", "content": "How much did I spend?"}]},
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        events = [
            json.loads(line[len("data: ") :])
            for line in resp.text.splitlines()
            if line.startswith("data: ")
        ]
        assert events[0] == {"type": "tool_use", "name": "execute_postgres_sql_query"}
        assert events[-1] == {"type": "done"}
        text = "".join(e["text"] for e in events if e["type"] == "text")
        assert text == "You spent $1,506.50."

    def test_emits_error_event_when_agent_fails(self, client, monkeypatch):
        def broken_stream(messages, db, user_id, environment, model=None):
            raise RuntimeError("boom")
            yield  # pragma: no cover

        monkeypatch.setattr("app.api.chat.stream_chat", broken_stream)
        resp = client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
        assert resp.status_code == 200
        events = [
            json.loads(line[len("data: ") :])
            for line in resp.text.splitlines()
            if line.startswith("data: ")
        ]
        assert events[0]["type"] == "error"
        assert events[-1] == {"type": "done"}

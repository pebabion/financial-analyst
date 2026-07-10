"""Tests for the chat agent's SQL tool (RLS enforcement), graph streaming, and /api/chat."""

import datetime
import json
import re
import uuid

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rls import EXPOSED_TABLES
from app.models.chat import Conversation
from app.models.teller import Account, Balance, Enrollment, Transaction
from app.services.finance_agent import (
    _SYSTEM_PROMPT,
    _checkpointer,
    build_tools,
    stream_chat,
    thread_messages,
)
from app.services.finance_agent import (
    delete_thread as delete_agent_thread,
)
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

    def test_chat_history_tables_are_not_readable(self, db, seeded_account):
        """Conversations and LangGraph checkpoints hold every user's chat state,
        so the agent's SQL role must be denied on them entirely."""
        _checkpointer(db.get_bind().engine)  # ensure the checkpoint tables exist
        tool = _sql_tool(db)
        for table in ("conversations", "checkpoints", "checkpoint_blobs", "checkpoint_writes"):
            result = _run(tool, f"SELECT * FROM {table}")
            assert "permission denied" in result["error"], f"{table} is readable!"


def _stream(message: str, thread_id: str, db, model, **kwargs) -> list[dict]:
    return list(stream_chat(message, thread_id, db, TEST_USER_ID, "sandbox", model=model, **kwargs))


def _transcript(thread_id: str, db) -> list[dict]:
    return thread_messages(thread_id, db, TEST_USER_ID, "sandbox")


class TestStreamChat:
    def test_streams_text_answer(self, db, seeded_account):
        model = ScriptedChatModel(responses=[AIMessage(content="You have one account.")])
        events = _stream("What accounts do I have?", str(uuid.uuid4()), db, model)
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
        events = _stream("How many accounts do I have?", str(uuid.uuid4()), db, model)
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
        events = _stream("Analyze my finances", str(uuid.uuid4()), db, model)
        assert {"type": "tool_use", "name": "write_todos"} in events
        text = "".join(e["text"] for e in events if e["type"] == "text")
        assert "Planned." in text


class TestCheckpointing:
    def test_thread_resumes_from_checkpoint(self, db, seeded_account):
        """Turn two sends only the new message; prior turns come from Postgres."""
        thread_id = str(uuid.uuid4())
        _stream(
            "Hi", thread_id, db, ScriptedChatModel(responses=[AIMessage(content="Hello there!")])
        )

        # New agent instance, same thread: the model must see the full history.
        seen: list[int] = []

        class RecordingModel(ScriptedChatModel):
            def _generate(self, messages, stop=None, run_manager=None, **kwargs):
                seen.append(len(messages))
                return super()._generate(messages, stop, run_manager, **kwargs)

        _stream(
            "And my balance?",
            thread_id,
            db,
            RecordingModel(responses=[AIMessage(content="Your balance is $1,000.00.")]),
        )
        # Hi + Hello there! + And my balance? (at minimum; system prompt may add one)
        assert seen and seen[0] >= 3

        transcript = _transcript(thread_id, db)
        assert transcript == [
            {"role": "user", "content": "Hi"},
            {"role": "assistant", "content": "Hello there!"},
            {"role": "user", "content": "And my balance?"},
            {"role": "assistant", "content": "Your balance is $1,000.00."},
        ]

    def test_transcript_skips_tool_plumbing(self, db, seeded_account):
        """Tool calls/results are internal state, not part of the visible transcript."""
        thread_id = str(uuid.uuid4())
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
                AIMessage(content="One account."),
            ]
        )
        _stream("How many accounts?", thread_id, db, model)
        assert _transcript(thread_id, db) == [
            {"role": "user", "content": "How many accounts?"},
            {"role": "assistant", "content": "One account."},
        ]

    def test_unknown_thread_has_empty_transcript(self, db):
        assert _transcript(str(uuid.uuid4()), db) == []

    def test_delete_thread_removes_checkpoints(self, db, seeded_account):
        thread_id = str(uuid.uuid4())
        _stream("Hi", thread_id, db, ScriptedChatModel(responses=[AIMessage(content="Hello!")]))
        assert _transcript(thread_id, db) != []

        delete_agent_thread(thread_id, db)
        assert _transcript(thread_id, db) == []


def _sse_events(resp) -> list[dict]:
    return [
        json.loads(line[len("data: ") :])
        for line in resp.text.splitlines()
        if line.startswith("data: ")
    ]


def _conversation(db, *, user_id=TEST_USER_ID, environment="sandbox", **kwargs) -> Conversation:
    conversation = Conversation(
        id=kwargs.pop("id", str(uuid.uuid4())),
        user_id=user_id,
        environment=environment,
        title=kwargs.pop("title", "A chat"),
        **kwargs,
    )
    db.add(conversation)
    db.commit()
    return conversation


class TestChatRoute:
    @pytest.fixture(autouse=True)
    def api_key(self, monkeypatch):
        monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-ant-test")

    @pytest.fixture
    def fake_stream(self, monkeypatch):
        """Replace the agent with a canned stream; records the calls it gets."""
        calls: list[dict] = []

        def _fake(message, thread_id, db, user_id, environment, model=None):
            calls.append(
                {
                    "message": message,
                    "thread_id": thread_id,
                    "user_id": user_id,
                    "environment": environment,
                }
            )
            yield {"type": "text", "text": "You spent "}
            yield {"type": "text", "text": "$1,506.50."}

        monkeypatch.setattr("app.api.chat.stream_chat", _fake)
        return calls

    def test_returns_503_without_api_key(self, client, monkeypatch):
        monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "")
        resp = client.post("/api/chat", json={"message": "hi"})
        assert resp.status_code == 503

    def test_rejects_empty_message(self, client):
        resp = client.post("/api/chat", json={"message": ""})
        assert resp.status_code == 422

    def test_new_message_creates_conversation_and_streams(self, client, db, fake_stream):
        resp = client.post("/api/chat", json={"message": "How much did I spend?"})
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")

        events = _sse_events(resp)
        assert events[0]["type"] == "conversation"
        assert events[-1] == {"type": "done"}
        text = "".join(e["text"] for e in events if e["type"] == "text")
        assert text == "You spent $1,506.50."

        # The conversation row exists, owned by the user, titled from the message.
        conversation = db.query(Conversation).filter_by(id=events[0]["id"]).one()
        assert conversation.user_id == TEST_USER_ID
        assert conversation.environment == "sandbox"
        assert conversation.title == "How much did I spend?"
        # The agent was invoked with the new conversation as the thread.
        assert fake_stream == [
            {
                "message": "How much did I spend?",
                "thread_id": conversation.id,
                "user_id": TEST_USER_ID,
                "environment": "sandbox",
            }
        ]

    def test_long_titles_are_truncated(self, client, db, fake_stream):
        resp = client.post("/api/chat", json={"message": "x" * 500})
        (event, *_rest) = _sse_events(resp)
        conversation = db.query(Conversation).filter_by(id=event["id"]).one()
        assert len(conversation.title) <= 60
        assert conversation.title.endswith("…")

    def test_follow_up_reuses_conversation(self, client, db, fake_stream):
        conversation = _conversation(db)
        resp = client.post(
            "/api/chat", json={"message": "And in May?", "conversation_id": conversation.id}
        )
        events = _sse_events(resp)
        assert events[0] == {"type": "conversation", "id": conversation.id}
        assert fake_stream[0]["thread_id"] == conversation.id
        # No second conversation row was created.
        assert db.query(Conversation).count() == 1

    def test_cannot_post_to_another_users_conversation(self, client, db, fake_stream):
        foreign = _conversation(db, user_id="user_other456")
        resp = client.post("/api/chat", json={"message": "hi", "conversation_id": foreign.id})
        assert resp.status_code == 404
        assert fake_stream == []

    def test_cannot_post_to_conversation_from_other_environment(self, client, db, fake_stream):
        other_env = _conversation(db, environment="development")
        resp = client.post("/api/chat", json={"message": "hi", "conversation_id": other_env.id})
        assert resp.status_code == 404

    def test_emits_error_event_when_agent_fails(self, client, monkeypatch):
        def broken_stream(message, thread_id, db, user_id, environment, model=None):
            raise RuntimeError("boom")
            yield  # pragma: no cover

        monkeypatch.setattr("app.api.chat.stream_chat", broken_stream)
        resp = client.post("/api/chat", json={"message": "hi"})
        assert resp.status_code == 200
        events = _sse_events(resp)
        assert events[0]["type"] == "conversation"
        assert events[1]["type"] == "error"
        assert events[-1] == {"type": "done"}


class TestConversationRoutes:
    def test_lists_own_conversations_newest_first(self, client, db):
        old = _conversation(db, title="Old chat")
        new = _conversation(db, title="New chat")
        db.query(Conversation).filter_by(id=old.id).update(
            {"updated_at": datetime.datetime(2026, 1, 1)}
        )
        db.commit()

        _conversation(db, user_id="user_other456", title="Not mine")
        _conversation(db, environment="development", title="Other env")

        resp = client.get("/api/chat/conversations")
        assert resp.status_code == 200
        assert [c["title"] for c in resp.json()] == ["New chat", "Old chat"]
        assert resp.json()[0]["id"] == new.id

    def test_get_conversation_returns_transcript(self, client, db, seeded_account):
        conversation = _conversation(db, title="Balances")
        _stream(
            "Hi",
            conversation.id,
            db,
            ScriptedChatModel(responses=[AIMessage(content="Hello there!")]),
        )

        resp = client.get(f"/api/chat/conversations/{conversation.id}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["title"] == "Balances"
        assert body["messages"] == [
            {"role": "user", "content": "Hi"},
            {"role": "assistant", "content": "Hello there!"},
        ]

    def test_get_denies_foreign_conversation(self, client, db):
        foreign = _conversation(db, user_id="user_other456")
        assert client.get(f"/api/chat/conversations/{foreign.id}").status_code == 404

    def test_delete_removes_conversation_and_checkpoints(self, client, db, seeded_account):
        conversation = _conversation(db)
        _stream(
            "Hi", conversation.id, db, ScriptedChatModel(responses=[AIMessage(content="Hello!")])
        )

        resp = client.delete(f"/api/chat/conversations/{conversation.id}")
        assert resp.status_code == 204
        assert db.query(Conversation).count() == 0
        assert _transcript(conversation.id, db) == []

    def test_delete_denies_foreign_conversation(self, client, db):
        foreign = _conversation(db, user_id="user_other456")
        assert client.delete(f"/api/chat/conversations/{foreign.id}").status_code == 404
        assert db.query(Conversation).count() == 1

"""Token-accounting callback tests: one llm_calls row per model call."""

from uuid import uuid4

import pytest
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult
from sqlalchemy import create_engine, text

import agent_graph.db as db_module
from agent_graph.auth import add_owner
from agent_graph.llm_usage import LLMUsageLogger
from tests.conftest import TEST_USER_ID

USAGE = {
    "input_tokens": 1200,
    "output_tokens": 340,
    "total_tokens": 1540,
    "input_token_details": {"cache_read": 900},
    "output_token_details": {"reasoning": 120},
}

META = {
    "thread_id": "thread-1",
    "graph_id": "finance",
    "owner": TEST_USER_ID,
    "run_id": "trace-9",
}


@pytest.fixture(autouse=True)
def test_app_engine(monkeypatch, test_db_url):
    engine = create_engine(test_db_url)
    monkeypatch.setattr(db_module, "_APP_ENGINE", engine)
    yield
    engine.dispose()


def _result(usage=USAGE, model="claude-opus-4-8") -> LLMResult:
    message = AIMessage(
        content="You spent $5.",
        usage_metadata=usage,
        response_metadata={"model_name": model},
    )
    return LLMResult(generations=[[ChatGeneration(message=message)]])


def _rows(db):
    return db.execute(text("SELECT * FROM llm_calls")).mappings().all()


class TestLLMUsageLogger:
    async def test_records_one_row_per_call_with_usage_and_context(self, db):
        logger = LLMUsageLogger()
        run_id = uuid4()

        await logger.on_chat_model_start({}, [], run_id=run_id, metadata=META)
        await logger.on_llm_end(_result(), run_id=run_id)

        (row,) = _rows(db)
        assert row["id"] == str(run_id)
        assert row["thread_id"] == "thread-1"
        assert row["graph_id"] == "finance"
        assert row["user_id"] == TEST_USER_ID
        assert row["trace_id"] == "trace-9"
        assert row["model"] == "claude-opus-4-8"
        assert row["status"] == "success"
        assert row["prompt_tokens"] == 1200
        assert row["completion_tokens"] == 340
        assert row["total_tokens"] == 1540
        assert row["input_token_details"] == {"cache_read": 900}
        assert row["output_token_details"] == {"reasoning": 120}
        assert row["started_at"] is not None
        assert row["ended_at"] is not None

    async def test_records_error_rows_without_usage(self, db):
        logger = LLMUsageLogger()
        run_id = uuid4()

        await logger.on_chat_model_start({}, [], run_id=run_id, metadata=META)
        await logger.on_llm_error(RuntimeError("api down"), run_id=run_id)

        (row,) = _rows(db)
        assert row["status"] == "error"
        assert row["total_tokens"] is None
        assert row["user_id"] == TEST_USER_ID

    async def test_survives_missing_start_metadata(self, db):
        """A row is still written (unattributed) if start was never observed."""
        logger = LLMUsageLogger()
        run_id = uuid4()

        await logger.on_llm_end(_result(), run_id=run_id)

        (row,) = _rows(db)
        assert row["user_id"] is None
        assert row["total_tokens"] == 1540

    async def test_insert_failure_never_raises(self, db, monkeypatch):
        import agent_graph.llm_usage as llm_usage

        def boom(_row):
            raise RuntimeError("db down")

        monkeypatch.setattr(llm_usage, "_insert_row", boom)
        logger = LLMUsageLogger()
        run_id = uuid4()
        await logger.on_chat_model_start({}, [], run_id=run_id, metadata=META)
        # Must not raise — accounting can't take down a chat turn.
        await logger.on_llm_end(_result(), run_id=run_id)

    async def test_duplicate_run_ids_do_not_double_count(self, db):
        logger = LLMUsageLogger()
        run_id = uuid4()
        await logger.on_chat_model_start({}, [], run_id=run_id, metadata=META)
        await logger.on_llm_end(_result(), run_id=run_id)
        await logger.on_llm_end(_result(), run_id=run_id)
        assert len(_rows(db)) == 1


class TestGraphIntegration:
    async def test_graph_meters_model_calls_into_llm_calls(self, db, test_db_url, monkeypatch):
        """The with_config-bound callback fires for calls made inside the graph."""
        from langchain_core.messages import HumanMessage

        import agent_graph.graph as graph_module
        from agent_graph import sql_tool
        from tests.test_graph import ScriptedChatModel, _config

        real_build = sql_tool.build_sql_tool
        monkeypatch.setattr(
            graph_module,
            "build_sql_tool",
            lambda uid, database_url=None: real_build(uid, test_db_url),
        )
        model = ScriptedChatModel(
            responses=[
                AIMessage(
                    content="Done.",
                    usage_metadata=USAGE,
                    response_metadata={"model_name": "scripted"},
                )
            ]
        )
        monkeypatch.setattr(graph_module, "build_model", lambda: model)
        title_model = ScriptedChatModel(
            responses=[AIMessage(content="A title", response_metadata={"model_name": "titler"})]
        )
        monkeypatch.setattr(graph_module, "build_title_model", lambda: title_model)

        agent = graph_module.make_graph(_config())
        await agent.ainvoke(
            {"messages": [HumanMessage(content="hi")]},
            config={"metadata": {"thread_id": "t-int", "owner": TEST_USER_ID}},
        )

        # The first turn makes two calls, and both are billed to the thread:
        # the answer and the thread title (agent_graph.title).
        rows = _rows(db)
        assert len(rows) == 2
        assert {r["thread_id"] for r in rows} == {"t-int"}
        (row,) = [r for r in rows if r["total_tokens"] == 1540]
        assert row["thread_id"] == "t-int"
        assert row["user_id"] == TEST_USER_ID
        assert row["total_tokens"] == 1540
        assert row["status"] == "success"


class TestRunMetadataStamping:
    async def test_add_owner_stamps_owner(self):
        class _User(dict):
            identity = TEST_USER_ID

        user = _User()
        ctx = type(
            "Ctx", (), {"user": user, "permissions": [], "resource": "runs", "action": "create"}
        )()
        value: dict = {}
        await add_owner(ctx, value)
        assert value["metadata"] == {"owner": TEST_USER_ID}

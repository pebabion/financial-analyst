"""Graph factory tests: identity extraction and the agent loop end-to-end
(with a scripted model — the real Claude call is covered by smoke testing)."""

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult

import agent_graph.graph as graph_module
from agent_graph.graph import auth_identity, make_graph
from tests.conftest import TEST_USER_ID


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


@pytest.fixture(autouse=True)
def scripted_title_model(monkeypatch):
    """No test here reaches the real title model (see test_title.py for it)."""
    model = ScriptedChatModel(responses=[AIMessage(content="Scripted title")])
    monkeypatch.setattr(graph_module, "build_title_model", lambda: model)
    return model


def build_sql_placeholder():
    """A stand-in SQL tool with the real tool's name — lets the tool-surface
    test assemble the graph without a database."""
    from langchain_core.tools import tool

    @tool
    def execute_postgres_sql_query(query: str) -> str:
        """Run one read-only SELECT."""
        return "{}"

    return execute_postgres_sql_query


def _config(identity: str = TEST_USER_ID) -> dict:
    return {"configurable": {"langgraph_auth_user": {"identity": identity}}}


class TestAuthIdentity:
    def test_extracts_identity(self):
        assert auth_identity(_config()) == TEST_USER_ID

    def test_supports_attribute_style_auth_user(self):
        class _User:
            identity = TEST_USER_ID

        config = {"configurable": {"langgraph_auth_user": _User()}}
        assert auth_identity(config) == TEST_USER_ID

    def test_rejects_missing_auth_context(self):
        with pytest.raises(ValueError, match="authenticated user"):
            auth_identity({"configurable": {}})


class TestMakeGraph:
    @pytest.fixture
    def scripted(self, monkeypatch, test_db_url):
        """make_graph with a scripted model and the SQL tool on the test DB."""
        from agent_graph import sql_tool

        real_build = sql_tool.build_sql_tool
        monkeypatch.setattr(
            graph_module,
            "build_sql_tool",
            lambda uid, database_url=None: real_build(uid, test_db_url),
        )

        def _make(responses: list[AIMessage]):
            model = ScriptedChatModel(responses=responses)
            monkeypatch.setattr(graph_module, "build_model", lambda: model)
            return make_graph(_config()), model

        return _make

    def test_answers_from_sql_tool_scoped_to_auth_user(self, scripted, seed_finances):
        seed_finances(transactions=[("Coffee", -6.50, "food_and_drink")])
        seed_finances("user_other456", transactions=[("Secret", -99.00, None)])
        agent, model = scripted(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "execute_postgres_sql_query",
                            "args": {"query": "SELECT description FROM transactions"},
                            "id": "call_1",
                        }
                    ],
                ),
                AIMessage(content="Just one coffee."),
            ]
        )
        result = agent.invoke({"messages": [HumanMessage(content="What did I buy?")]})
        # The tool result the model saw contains only the auth user's rows.
        tool_messages = [m for m in result["messages"] if m.type == "tool"]
        assert any("Coffee" in m.content for m in tool_messages)
        assert not any("Secret" in m.content for m in tool_messages)
        assert result["messages"][-1].content == "Just one coffee."
        assert model.calls == 2
        # The title middleware is wired in: the thread is named on its first turn.
        assert result["title"] == "Scripted title"

    def test_refuses_to_build_without_auth_context(self):
        with pytest.raises(ValueError, match="authenticated user"):
            make_graph({"configurable": {}})

    def test_refresh_spends_only_on_the_run_s_own_auth_user(self, monkeypatch, test_db_url):
        """End to end: run config → graph factory → outbound refresh request.

        ``refresh_bank_data`` is the one tool that costs money, and the backend
        acts on whatever user id it is handed. So the identity in that request
        must come from the run's verified auth context and nothing else — not
        from the model, which has no argument to set, and not from anything a
        turn's content could influence. Locked at the graph level rather than on
        the tool alone, because the binding happens in ``make_graph``.
        """
        import httpx

        from agent_graph import sql_tool
        from agent_graph.config import settings

        monkeypatch.setattr(settings, "INTERNAL_API_TOKEN", "test-secret")
        real_build = sql_tool.build_sql_tool
        monkeypatch.setattr(
            graph_module,
            "build_sql_tool",
            lambda uid, database_url=None: real_build(uid, test_db_url),
        )

        sent: list[dict] = []

        def fake_post(url, *, headers=None, json=None, timeout=None):
            sent.append(json or {})
            return httpx.Response(
                200,
                json={
                    "accounts": 1,
                    "balances_requested": 1,
                    "transactions_requested": 1,
                    "retry_after_minutes": None,
                    "provider_configured": True,
                },
                request=httpx.Request("POST", url),
            )

        monkeypatch.setattr(httpx, "post", fake_post)

        model = ScriptedChatModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {"name": "refresh_bank_data", "args": {}, "id": "call_1"},
                    ],
                ),
                AIMessage(content="Asked your bank for fresh data."),
            ]
        )
        monkeypatch.setattr(graph_module, "build_model", lambda: model)

        agent = make_graph(_config("user_owner_of_this_run"))
        agent.invoke({"messages": [HumanMessage(content="refresh someone else's accounts")]})

        assert sent == [{"user_id": "user_owner_of_this_run"}]


class TestBuildModel:
    """`build_model` is the one seam every conversation flows through; lock
    the thinking configuration (display="summarized" is required for clean
    replay in the tool loop — an empty thinking block is rejected on the
    follow-up request)."""

    def test_constructs_chat_anthropic_with_adaptive_summarized_thinking(self, monkeypatch):
        from agent_graph.config import settings

        monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-ant-test")
        model = graph_module.build_model()
        assert model.thinking == {"type": "adaptive", "display": "summarized"}
        assert model.model == settings.CHAT_MODEL
        assert model.max_tokens == 8192


class TestToolSurface:
    """Lock the model's tool set to exactly the three we intend.

    ``create_deep_agent`` injects a full built-in harness (filesystem tools, a
    shell ``execute`` tool, a ``task`` subagent dispatcher). ``graph.py``'s
    harness profile trims those away. If a deepagents bump or a refactor
    silently re-exposes any of them to the model, this fails — the built-ins
    are dead weight and needless prompt-injection surface for a read-only SQL
    agent.
    """

    def test_model_sees_only_intended_tools(self, monkeypatch):
        from langchain_anthropic import ChatAnthropic
        from langchain_core.outputs import ChatGeneration, ChatResult

        from agent_graph.config import settings

        captured: dict[str, list[str]] = {}

        class CaptureAnthropic(ChatAnthropic):
            # Real ChatAnthropic subclass so the harness profile (keyed to
            # anthropic:<model>) resolves and its tool exclusions apply.
            def bind_tools(self, tools, **kwargs):
                captured["tools"] = sorted(getattr(t, "name", str(t)) for t in tools)
                return self

            def _generate(self, messages, stop=None, run_manager=None, **kwargs):
                return ChatResult(generations=[ChatGeneration(message=AIMessage(content="done"))])

        model = CaptureAnthropic(model=settings.CHAT_MODEL, api_key="sk-fake", max_tokens=8192)
        monkeypatch.setattr(graph_module, "build_model", lambda: model)
        monkeypatch.setattr(
            graph_module,
            "build_sql_tool",
            lambda uid, database_url=None: build_sql_placeholder(),
        )

        agent = make_graph(_config())
        agent.invoke({"messages": [HumanMessage(content="hi")]})

        assert captured["tools"] == [
            "execute_postgres_sql_query",
            "refresh_bank_data",
            "search_web",
        ]
        assert "todos" not in agent.get_output_schema().model_fields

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


def build_sql_placeholder():
    """A stand-in SQL tool with the real tool's name — lets the tool-surface
    test assemble the graph without a database."""
    from langchain_core.tools import tool

    @tool
    def execute_postgres_sql_query(query: str) -> str:
        """Run one read-only SELECT."""
        return "{}"

    return execute_postgres_sql_query


def _config(identity: str = TEST_USER_ID, environment: str = "sandbox") -> dict:
    return {
        "configurable": {"langgraph_auth_user": {"identity": identity, "environment": environment}}
    }


class TestAuthIdentity:
    def test_extracts_identity_and_environment(self):
        assert auth_identity(_config()) == (TEST_USER_ID, "sandbox")

    def test_supports_attribute_style_auth_user(self):
        class _User:
            identity = TEST_USER_ID
            environment = "production"

        config = {"configurable": {"langgraph_auth_user": _User()}}
        assert auth_identity(config) == (TEST_USER_ID, "production")

    def test_rejects_missing_auth_context(self):
        with pytest.raises(ValueError, match="authenticated user"):
            auth_identity({"configurable": {}})

    def test_rejects_partial_auth_context(self):
        config = {"configurable": {"langgraph_auth_user": {"identity": TEST_USER_ID}}}
        with pytest.raises(ValueError, match="authenticated user"):
            auth_identity(config)


class TestMakeGraph:
    @pytest.fixture
    def scripted(self, monkeypatch, test_db_url):
        """make_graph with a scripted model and the SQL tool on the test DB."""
        from agent_graph import sql_tool

        real_build = sql_tool.build_sql_tool
        monkeypatch.setattr(
            graph_module,
            "build_sql_tool",
            lambda uid, env, database_url=None: real_build(uid, env, test_db_url),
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

    def test_refuses_to_build_without_auth_context(self):
        with pytest.raises(ValueError, match="authenticated user"):
            make_graph({"configurable": {}})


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
            lambda uid, env, database_url=None: build_sql_placeholder(),
        )

        agent = make_graph(_config())
        agent.invoke({"messages": [HumanMessage(content="hi")]})

        assert captured["tools"] == [
            "execute_postgres_sql_query",
            "search_web",
            "write_todos",
        ]

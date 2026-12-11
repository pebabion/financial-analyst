"""Thread titles: the middleware writes ``title`` into state beside the first
answer, never fails a turn, and keeps its own tokens out of the reply stream."""

import pytest
from langchain.agents import create_agent
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver

import agent_graph.graph as graph_module
from agent_graph.title import (
    MAX_TITLE_LENGTH,
    ThreadTitleMiddleware,
    clean_title,
    first_question,
)


class FakeModel(BaseChatModel):
    """Replies with a fixed text, or raises; records the prompts it saw."""

    reply: str = "ok"
    fail: bool = False
    seen: list = []

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        self.seen.append(messages)
        if self.fail:
            raise RuntimeError("title model down")
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self.reply))])


def _agent(title_model: BaseChatModel, checkpointer=None):
    return create_agent(
        FakeModel(reply="You spent $40."),
        middleware=[ThreadTitleMiddleware(title_model)],
        checkpointer=checkpointer,
    )


def _ask(text: str) -> dict:
    return {"messages": [HumanMessage(content=text)]}


class TestCleanTitle:
    def test_strips_quotes_full_stop_and_newlines(self):
        assert clean_title('  "Coffee spending\n in May."  ') == "Coffee spending in May"

    def test_caps_length(self):
        title = clean_title("word " * 40)
        assert len(title) <= MAX_TITLE_LENGTH
        assert title.endswith("…")

    def test_empty_stays_empty(self):
        assert clean_title(' "" ') == ""


class TestFirstQuestion:
    def test_reads_text_blocks_of_first_human_message(self):
        messages = [
            HumanMessage(content=[{"type": "text", "text": "How much on rent?"}]),
            AIMessage(content="A lot."),
            HumanMessage(content="And food?"),
        ]
        assert first_question(messages) == "How much on rent?"

    def test_no_human_message(self):
        assert first_question([AIMessage(content="hi")]) == ""


class TestThreadTitleMiddleware:
    async def test_first_turn_writes_title_to_state(self):
        title_model = FakeModel(reply='"Coffee spending in May"', seen=[])
        result = await _agent(title_model).ainvoke(_ask("how much did I spend on coffee in may"))
        assert result["title"] == "Coffee spending in May"
        assert result["messages"][-1].content == "You spent $40."
        # The title model sees the question, not the whole conversation.
        (prompt,) = title_model.seen
        assert prompt[-1].content == "how much did I spend on coffee in may"

    def test_sync_path_writes_title_too(self):
        result = _agent(FakeModel(reply="Rent check", seen=[])).invoke(_ask("rent?"))
        assert result["title"] == "Rent check"

    async def test_titled_thread_is_not_retitled(self):
        title_model = FakeModel(reply="First title", seen=[])
        agent = _agent(title_model, InMemorySaver())
        config = {"configurable": {"thread_id": "t1"}}
        await agent.ainvoke(_ask("coffee?"), config)
        title_model.reply = "Second title"
        result = await agent.ainvoke(_ask("and rent?"), config)
        assert result["title"] == "First title"
        assert len(title_model.seen) == 1

    async def test_untitled_thread_from_before_this_change_gets_one(self):
        """Legacy shape: a thread whose state has messages but no ``title``."""
        agent = _agent(FakeModel(reply="Coffee spending", seen=[]), InMemorySaver())
        config = {"configurable": {"thread_id": "legacy"}}
        await agent.aupdate_state(
            config,
            {"messages": [HumanMessage(content="coffee?"), AIMessage(content="$40.")]},
        )
        assert "title" not in (await agent.aget_state(config)).values
        result = await agent.ainvoke(_ask("and rent?"), config)
        assert result["title"] == "Coffee spending"

    @pytest.mark.parametrize("invoke_async", [True, False])
    async def test_title_failure_never_fails_the_turn(self, invoke_async):
        agent = _agent(FakeModel(fail=True, seen=[]))
        if invoke_async:
            result = await agent.ainvoke(_ask("coffee?"))
        else:
            result = agent.invoke(_ask("coffee?"))
        assert "title" not in result
        assert result["messages"][-1].content == "You spent $40."

    async def test_blank_title_is_not_stored(self):
        result = await _agent(FakeModel(reply='  "" ', seen=[])).ainvoke(_ask("coffee?"))
        assert "title" not in result

    async def test_title_tokens_stay_out_of_the_message_stream(self):
        """The client renders streamed model tokens as the assistant's reply."""
        agent = _agent(FakeModel(reply="Coffee spending", seen=[]))
        streamed = [
            chunk.content
            async for chunk, _meta in agent.astream(_ask("coffee?"), stream_mode="messages")
        ]
        assert "You spent $40." in streamed
        assert "Coffee spending" not in streamed

    async def test_title_arrives_in_the_values_stream(self):
        agent = _agent(FakeModel(reply="Coffee spending", seen=[]))
        values = [v async for v in agent.astream(_ask("coffee?"), stream_mode="values")]
        assert values[-1]["title"] == "Coffee spending"


class TestBuildTitleModel:
    def test_small_model_without_thinking(self, monkeypatch):
        monkeypatch.setattr(graph_module.settings, "ANTHROPIC_API_KEY", "test-key")
        model = graph_module.build_title_model()
        assert model.model == graph_module.settings.TITLE_MODEL
        assert model.thinking == {"type": "disabled"}
        assert model.max_tokens == 64

from agent.cli import trace
from agent.loop import Reply
from agent.prompts import SYSTEM_PROMPT
from agent.providers import ToolCall
from agent.retrieval import TfidfIndex
from agent.tools import make_search_kb


def test_system_prompt_names_the_real_tool() -> None:
    # If the tool is renamed, the prompt must follow, or the model looks for a
    # tool that doesn't exist.
    assert make_search_kb(TfidfIndex([])).name in SYSTEM_PROMPT


def test_trace_shows_tool_calls_and_tokens() -> None:
    call = ToolCall(id="call-1", name="search_kb", arguments={"query": "agua"})
    reply = Reply("Si.", (call,), input_tokens=900, output_tokens=40)

    assert trace(reply) == "  [search_kb({'query': 'agua'}); 900+40 tokens]"

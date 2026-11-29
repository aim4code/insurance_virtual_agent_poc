import httpx2

from agent.cli import build_tools, trace
from agent.loop import Reply
from agent.prompts import SYSTEM_PROMPT
from agent.providers import ToolCall


def test_system_prompt_names_every_tool() -> None:
    # If a tool is renamed or added, the prompt must follow, or the model looks
    # for a tool that doesn't exist or never learns the rules for the new one.
    for tool in build_tools(httpx2.Client()):
        assert tool.name in SYSTEM_PROMPT


def test_trace_shows_tool_calls_and_tokens() -> None:
    call = ToolCall(id="call-1", name="search_kb", arguments={"query": "agua"})
    reply = Reply("Si.", (call,), input_tokens=900, output_tokens=40)

    assert trace(reply) == "  [search_kb({'query': 'agua'}); 900+40 tokens]"


def test_trace_hides_personal_data() -> None:
    arguments = {"policy_number": "POL-H-100001", "date_of_birth": "1985-03-14"}
    call = ToolCall(id="call-1", name="get_policy_status", arguments=arguments)
    reply = Reply("Hola.", (call,), input_tokens=900, output_tokens=40)

    line = trace(reply)

    assert "get_policy_status(…)" in line
    assert "POL-H-100001" not in line
    assert "1985-03-14" not in line

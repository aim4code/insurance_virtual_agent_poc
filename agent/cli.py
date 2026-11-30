"""Chat with the agent in the terminal.

Start the mock CRM first: uv run uvicorn crm.app:app
Then: uv run python -m agent.cli
"""

import os
import readline  # noqa: F401 (arrow keys and history in input())

import httpx2

from agent.kb import load_articles
from agent.loop import Agent, Reply
from agent.prompts import SYSTEM_PROMPT
from agent.providers import GEMINI_MODEL, GeminiChat
from agent.retrieval import TfidfIndex
from agent.tools import (
    Tool,
    make_create_callback,
    make_escalate_to_human,
    make_get_policy_status,
    make_search_kb,
)

QUIT = {"salir", "exit", "quit"}
CRM_URL = os.environ.get("CRM_URL", "http://127.0.0.1:8000")
CRM_TIMEOUT_S = 5
# Tools whose arguments are safe to print. The others carry personal data.
PUBLIC_ARGUMENTS = {"search_kb"}


def build_tools(crm: httpx2.Client) -> list[Tool]:
    return [
        make_search_kb(TfidfIndex(load_articles())),
        make_get_policy_status(crm),
        make_create_callback(crm),
        make_escalate_to_human(crm),
    ]


def build_agent() -> Agent:
    tools = build_tools(httpx2.Client(base_url=CRM_URL, timeout=CRM_TIMEOUT_S))
    return Agent(GeminiChat(SYSTEM_PROMPT, tools=tools), tools)


def trace(reply: Reply) -> str:
    """One debug line: what the agent searched for and how many tokens it used."""
    calls = ", ".join(
        f"{c.name}({c.arguments if c.name in PUBLIC_ARGUMENTS else '…'})"
        for c in reply.tool_calls
    )
    tokens = f"{reply.input_tokens}+{reply.output_tokens} tokens"
    return f"  [{calls or 'no tools'}; {tokens}]"


def main() -> None:
    agent = build_agent()
    print("Aseguradora Demo. Escribe 'salir' para terminar.")
    print(f"  [model {GEMINI_MODEL}, CRM {CRM_URL}]")
    while True:
        print()  # not in the prompt: a newline there breaks libedit's redraw
        try:
            text = input("Tú: ").strip()
        except (EOFError, KeyboardInterrupt):  # Ctrl-D or Ctrl-C
            break
        if text.lower() in QUIT:
            break
        if not text:
            continue
        try:
            reply = agent.reply(text)
        except Exception as error:  # e.g. a 429 from the free tier after retries
            print(f"  [error {type(error).__name__}: {str(error)[:120]}]")
            continue
        print(f"\nAsistente: {reply.text}")
        print(trace(reply))


if __name__ == "__main__":
    main()

"""Chat with the agent in the terminal.

Usage: uv run python -m agent.cli
"""

from agent.kb import load_articles
from agent.loop import Agent, Reply
from agent.prompts import SYSTEM_PROMPT
from agent.providers import GeminiChat
from agent.retrieval import TfidfIndex
from agent.tools import make_search_kb

QUIT = {"salir", "exit", "quit"}


def build_agent() -> Agent:
    tools = [make_search_kb(TfidfIndex(load_articles()))]
    return Agent(GeminiChat(SYSTEM_PROMPT, tools=tools), tools)


def trace(reply: Reply) -> str:
    """One debug line. what the agent searched for and how many tokens it used."""
    calls = ", ".join(f"{c.name}({c.arguments})" for c in reply.tool_calls)
    tokens = f"{reply.input_tokens}+{reply.output_tokens} tokens"
    return f"  [{calls or 'no tools'}; {tokens}]"


def main() -> None:
    agent = build_agent()
    print("Aseguradora Demo. Escribe 'salir' para terminar.")
    while True:
        try:
            text = input("\nTú: ").strip()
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

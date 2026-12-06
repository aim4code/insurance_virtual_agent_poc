"""Conversation logs: one JSONL file per conversation, personal data redacted."""

import json
import secrets
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agent.loop import Reply
from agent.redact import redact
from tests.test_loop import turn

LOG_DIR = Path("logs")


def turn_record(user: str, reply: Reply, latency_s: float) -> dict[str, Any]:
    """What happened in one turn, before redaction."""
    return {
        "user": user,
        "reply": reply.text,
        "tool_calls": [
            {"name": call.name, "arguments": call.arguments}
            for call in reply.tool_calls
        ],
        "input_tokens": reply.input_tokens,
        "output_tokens": reply.output_tokens,
        "latency_s": round(latency_s, 2),
    }


class ConversationLog:
    """Appends one redacted JSON line per turn to logs/<conversation id>.jsonl."""

    def __init__(self, model: str, directory: Path = LOG_DIR) -> None:
        started = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        self.id = f"{started}-{secrets.token_hex(2)}"
        self.path = directory / f"{self.id}.jsonl"
        self._model = model
        self._turns = 0
        directory.mkdir(parents=True, exist_ok=True)

    def write(self, record: dict[str, Any]) -> None:
        self._turns += 1
        metadata = {
            "time": datetime.now(UTC).isoformat(timespec="seconds"),
            "conversation": self.id,
            "turn": self._turns,
            "model": self._model,
        }
        # Only the content is redacted: the metadata holds no personal data.
        line = json.dumps({**metadata, **redact(record)}, ensure_ascii=False)
        with self.path.open("a", encoding="utf-8") as file:
            file.write(line + "\n")

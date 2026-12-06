import json
from pathlib import Path

from agent.logs import ConversationLog, turn_record
from agent.loop import Reply
from agent.providers import ToolCall

# A fictional customer from crm/data/policies.json
POLICY = {"policy_number": "POL-H-100001", "date_of_birth": "1985-03-14"}


def read_lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_turn_record_lists_the_tool_calls() -> None:
    call = ToolCall(id="call-1", name="get_policy_status", arguments=POLICY)
    reply = Reply("Tu póliza está activa.", (call,), 900, 40)

    record = turn_record("¿Está activa?", reply, latency_s=1.234)

    assert record["tool_calls"] == [{"name": "get_policy_status", "arguments": POLICY}]
    assert record["latency_s"] == 1.23


def test_log_writes_one_numbered_line_per_turn(tmp_path: Path) -> None:
    log = ConversationLog(model="fake-model", directory=tmp_path)

    log.write({"user": "Hola", "reply": "¡Hola!"})
    log.write({"user": "Adiós", "error": "ServerError: 503"})

    lines = read_lines(log.path)
    assert [line["turn"] for line in lines] == [1, 2]
    assert {line["conversation"] for line in lines} == {log.id}
    assert lines[0]["model"] == "fake-model"
    assert lines[1]["error"] == "ServerError: 503"


def test_log_never_stores_personal_data(tmp_path: Path) -> None:
    log = ConversationLog(model="fake-model", directory=tmp_path)
    call = ToolCall(id="call-1", name="get_policy_status", arguments=POLICY)
    reply = Reply("Tu póliza POL-H-100001 está activa.", (call,), 900, 40)

    log.write(turn_record("Soy POL-H-100001, nací el 14/03/1985", reply, 1.0))

    text = log.path.read_text(encoding="utf-8")
    for secret in ["POL-H-100001", "1985-03-14", "14/03/1985"]:
        assert secret not in text
    line = read_lines(log.path)[0]
    assert line["user"] == "Soy [POLICY], nací el [DATE]"
    assert line["tool_calls"][0]["arguments"]["date_of_birth"] == "[REDACTED]"

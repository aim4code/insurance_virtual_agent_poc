import httpx2
import pytest
from fastapi.testclient import TestClient

from agent.kb import Article
from agent.retrieval import TfidfIndex
from agent.tools import (
    MAX_IDENTITY_FAILURES,
    Tool,
    is_iso_date,
    make_create_callback,
    make_escalate_to_human,
    make_get_policy_status,
    make_search_kb,
    run_tool,
)
from crm.app import CALLBACKS, HANDOFFS, app
from crm.models import HandoffReason

ARTICLES = [
    Article(id="agua", product="hogar", title="Daños por agua", body="Fugas."),
    Article(id="robo", product="hogar", title="Robo", body="Robo en la vivienda."),
]
SEARCH_KB = make_search_kb(TfidfIndex(ARTICLES))


def test_search_kb_returns_full_articles() -> None:
    output = SEARCH_KB.run({"query": "¿Cubre el robo en la vivienda?"})

    assert output["articles"][0] == {
        "id": "robo",
        "title": "Robo",
        "body": "Robo en la vivienda.",
    }


def test_search_kb_returns_no_articles_with_matches() -> None:
    assert SEARCH_KB.run({"query": "¿Aseguráis mascotas?"}) == {"articles": []}


def test_search_kb_rejects_a_missing_or_empty_query() -> None:
    for arguments in [{}, {"query": "   "}, {"query": 42}]:
        assert SEARCH_KB.run(arguments)["error"] == "invalid_arguments"


def test_run_tool_reports_unknown_tools() -> None:
    assert run_tool([SEARCH_KB], "borrar_todo", {})["error"] == "unknown_tool"


def test_run_tool_turns_crashes_into_errors() -> None:
    def crash(arguments: dict) -> dict:
        raise RuntimeError("boom")

    broken = Tool(name="broken", description="", parameters={}, run=crash)

    assert run_tool([broken], "broken", {}) == {
        "error": "tool_failed",
        "message": "RuntimeError: boom",
    }


# A fictional customer from crm/data/policies.json.
POLICY = {"policy_number": "POL-H-100001", "date_of_birth": "1985-03-14"}


@pytest.fixture
def get_policy() -> Tool:
    # A fresh tool for every test, because the tool counts failed identity checks.
    return make_get_policy_status(TestClient(app))


def test_get_policy_status_returns_the_policy_without_personal_data(
    get_policy: Tool,
) -> None:
    output = get_policy.run(POLICY)

    policy = output["policy"]
    assert policy["plan"] == "Hogar Completo"
    assert not {"holder_name", "date_of_birth", "phone", "email"} & policy.keys()


def test_get_policy_status_normalizes_the_policy_number(get_policy: Tool) -> None:
    output = get_policy.run({**POLICY, "policy_number": " pol-h-100001 "})

    assert output["policy"]["policy_number"] == "POL-H-100001"


@pytest.mark.parametrize(
    "arguments",
    [
        {**POLICY, "date_of_birth": "1990-01-01"},  # wrong date of birth
        {**POLICY, "policy_number": "POL-H-999999"},  # unknown policy
    ],
)
def test_get_policy_status_fails_the_identity_check(
    get_policy: Tool, arguments: dict
) -> None:
    assert get_policy.run(arguments)["error"] == "identity_check_failed"


@pytest.mark.parametrize(
    "arguments",
    [
        {},
        {**POLICY, "policy_number": "../callbacks"},
        {**POLICY, "date_of_birth": "14/03/1985"},
        {**POLICY, "date_of_birth": "1985-02-30"},
    ],
)
def test_get_policy_status_rejects_invalid_arguments(
    get_policy: Tool, arguments: dict
) -> None:
    assert get_policy.run(arguments)["error"] == "invalid_arguments"


def unreachable_crm() -> httpx2.Client:
    """A client whose every request fails as if the CRM were down."""

    def refuse(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused")

    return httpx2.Client(transport=httpx2.MockTransport(refuse), base_url="http://crm")


def test_get_policy_status_reports_an_unreachable_crm() -> None:
    output = make_get_policy_status(unreachable_crm()).run(POLICY)

    assert output["error"] == "crm_unavailable"


def test_get_policy_status_keeps_personal_data_out_of_the_url() -> None:
    urls: list[str] = []

    def record(request: httpx2.Request) -> httpx2.Response:
        urls.append(str(request.url))
        return httpx2.Response(404)

    crm = httpx2.Client(transport=httpx2.MockTransport(record), base_url="http://crm")
    make_get_policy_status(crm).run(POLICY)

    assert urls == ["http://crm/policies/lookup"]


def test_get_policy_status_locks_after_too_many_failures(get_policy: Tool) -> None:
    wrong = {**POLICY, "date_of_birth": "1990-01-01"}
    for _ in range(MAX_IDENTITY_FAILURES):
        assert get_policy.run(wrong)["error"] == "identity_check_failed"

    # Now even the right data is refused, so a date of birth can't be guessed.
    assert get_policy.run(POLICY)["error"] == "identity_locked"


def test_get_policy_status_does_not_count_invalid_arguments(get_policy: Tool) -> None:
    for _ in range(MAX_IDENTITY_FAILURES):
        get_policy.run({**POLICY, "date_of_birth": "14/03/1985"})

    assert "policy" in get_policy.run(POLICY)


CALLBACK = {"phone": "612 345 678", "time_window": "tarde", "reason": "Dudas"}


@pytest.fixture
def create_callback() -> Tool:
    CALLBACKS.clear()  # the CRM keeps callbacks in memory
    return make_create_callback(TestClient(app))


def test_create_callback_stores_the_callback_in_the_crm(create_callback: Tool) -> None:
    output = create_callback.run(CALLBACK)

    assert output == {"callback_id": "CB-0001", "time_window": "tarde"}
    assert CALLBACKS[0].phone == "612 345 678"


@pytest.mark.parametrize(
    ("arguments", "field"),
    [
        ({**CALLBACK, "phone": "12345"}, "phone"),
        ({**CALLBACK, "time_window": "noche"}, "time_window"),
        ({"phone": "612 345 678", "time_window": "tarde"}, "reason"),
    ],
)
def test_create_callback_names_the_invalid_field(
    create_callback: Tool, arguments: dict, field: str
) -> None:
    output = create_callback.run(arguments)

    assert output["error"] == "invalid_arguments"
    assert field in output["message"]
    assert not CALLBACKS


def test_create_callback_reports_an_unreachable_crm() -> None:
    output = make_create_callback(unreachable_crm()).run(CALLBACK)

    assert output["error"] == "crm_unavailable"


HANDOFF = {
    "reason": "parte_siniestro",
    "summary": "El cliente quiere dar parte de un golpe con su coche.",
}


@pytest.fixture
def escalate() -> Tool:
    HANDOFFS.clear()  # the CRM keeps handoffs in memory
    return make_escalate_to_human(TestClient(app))


def test_escalate_to_human_stores_the_handoff_in_the_crm(escalate: Tool) -> None:
    output = escalate.run(HANDOFF)

    assert output == {"handoff_id": "HO-0001"}
    assert HANDOFFS[0].reason == HandoffReason.CLAIM_FILING


@pytest.mark.parametrize(
    ("arguments", "field"),
    [
        ({**HANDOFF, "reason": "aburrimiento"}, "reason"),
        ({**HANDOFF, "summary": "Corto."}, "summary"),
    ],
)
def test_escalate_to_human_names_the_invalid_field(
    escalate: Tool, arguments: dict, field: str
) -> None:
    output = escalate.run(arguments)

    assert output["error"] == "invalid_arguments"
    assert field in output["message"]
    assert not HANDOFFS


def test_escalate_to_human_reports_an_unreachable_crm() -> None:
    output = make_escalate_to_human(unreachable_crm()).run(HANDOFF)

    assert output["error"] == "crm_unavailable"


def test_escalate_to_human_hands_over_once_per_conversation(escalate: Tool) -> None:
    first = escalate.run(HANDOFF)
    second = escalate.run({**HANDOFF, "reason": "cliente_molesto"})

    assert second == {"handoff_id": first["handoff_id"], "already_escalated": True}
    assert len(HANDOFFS) == 1


def test_escalate_to_human_retries_after_a_failed_handoff(escalate: Tool) -> None:
    escalate.run({**HANDOFF, "summary": "Corto."})

    assert escalate.run(HANDOFF) == {"handoff_id": "HO-0001"}


def test_is_iso_date() -> None:
    assert is_iso_date("1985-03-14")
    assert not is_iso_date("19850314")

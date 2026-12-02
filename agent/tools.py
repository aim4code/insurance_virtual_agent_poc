"""Tools the agent can call, each defined with a JSON Schema for its arguments.

Tools never raise to the model: bad input or a failure comes back as a structured
error that the model can read and act on.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx2

from agent.retrieval import TfidfIndex
from crm.models import HandoffReason

ToolOutput = dict[str, Any]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema for the arguments
    run: Callable[[dict[str, Any]], ToolOutput]


def error(code: str, message: str) -> ToolOutput:
    return {"error": code, "message": message}


def make_search_kb(index: TfidfIndex) -> Tool:
    def search_kb(arguments: dict[str, Any]) -> ToolOutput:
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip():
            return error("invalid_arguments", "query must be a non-empty string")
        articles = [
            {"id": r.article.id, "title": r.article.title, "body": r.article.body}
            for r in index.search(query, k=3)
        ]
        return {"articles": articles}

    return Tool(
        name="search_kb",
        description=(
            "Search the Aseguradora Demo knowledge base. Returns up to 3 articles "
            "with id, title, and full text. Use it before answering any question "
            "about coverage, plans, claims, payments or procedures."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The customer's question, in Spanish.",
                }
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        run=search_kb,
    )


POLICY_NUMBER = re.compile(r"POL-[HA]-\d{6}")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
MAX_IDENTITY_FAILURES = 3


def is_iso_date(text: str) -> bool:
    """True for a real calendar date written as YYYY-MM-DD."""
    if not ISO_DATE.fullmatch(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:  # e.g. 1985-02-30
        return False
    return True


def make_get_policy_status(
    crm: httpx2.Client, max_failures: int = MAX_IDENTITY_FAILURES
) -> Tool:
    """Make one per conversation: the tool counts failed identity checks."""
    failures = 0

    def get_policy_status(arguments: dict[str, Any]) -> ToolOutput:
        nonlocal failures
        if failures >= max_failures:
            return error(
                "identity_locked",
                "too many failed identity checks in this conversation; "
                "do not ask for the data again, offer a human agent",
            )
        number = str(arguments.get("policy_number", "")).strip().upper()
        birth = str(arguments.get("date_of_birth", "")).strip()
        if not POLICY_NUMBER.fullmatch(number):
            return error(
                "invalid_arguments", "policy_number must look like POL-H-100001"
            )
        if not is_iso_date(birth):
            return error("invalid_arguments", "date_of_birth must be YYYY-MM-DD")
        try:
            response = crm.post(
                "/policies/lookup",
                json={"policy_number": number, "date_of_birth": birth},
            )
        except httpx2.HTTPError as exc:
            return error("crm_unavailable", f"{type(exc).__name__}: {exc}")
        if response.status_code == 404:
            failures += 1
            return error(
                "identity_check_failed",
                "the policy number and the date of birth do not match any policy",
            )
        if response.status_code != 200:
            return error("crm_error", f"the CRM answered {response.status_code}")
        return {"policy": response.json()}

    return Tool(
        name="get_policy_status",
        description=(
            "Look up the customer's own policy in the CRM: product, plan, status, "
            "renewal date, deductible and coverages. Needs the policy number and "
            "the holder's date of birth, both given by the customer in this "
            "conversation; this is the identity check. Never guess them."
        ),
        parameters={
            "type": "object",
            "properties": {
                "policy_number": {
                    "type": "string",
                    "description": "Policy number, e.g. POL-H-100001.",
                },
                "date_of_birth": {
                    "type": "string",
                    "description": "Holder's date of birth as YYYY-MM-DD.",
                },
            },
            "required": ["policy_number", "date_of_birth"],
            "additionalProperties": False,
        },
        run=get_policy_status,
    )


def post_to_crm(crm: httpx2.Client, path: str, request: dict[str, Any]) -> ToolOutput:
    """POST a request to the CRM: the created record, or a structured error."""
    try:
        response = crm.post(path, json=request)
    except httpx2.HTTPError as exc:
        return error("crm_unavailable", f"{type(exc).__name__}: {exc}")
    if response.status_code == 422:
        fields = sorted({str(e["loc"][-1]) for e in response.json()["detail"]})
        return error("invalid_arguments", f"invalid fields: {','.join(fields)}")
    if response.status_code != 201:
        return error("crm_error", f"the CRM answered {response.status_code}")
    return response.json()


CALLBACK_FIELDS = ("phone", "time_window", "reason")


def make_create_callback(crm: httpx2.Client) -> Tool:
    def create_callback(arguments: dict[str, Any]) -> ToolOutput:
        # Send only the known fields. The CRM owns the validation rules.
        request = {field: arguments.get(field) for field in CALLBACK_FIELDS}
        callback = post_to_crm(crm, "/callbacks", request)
        if "error" in callback:
            return callback
        return {"callback_id": callback["id"], "time_window": callback["time_window"]}

    return Tool(
        name="create_callback",
        description=(
            "Ask a gestor to phone the customer back on a weekday. Use it only "
            "after the customer has accepted the call and given their phone number "
            "and preferred time window in this conversation."
        ),
        parameters={
            "type": "object",
            "properties": {
                "phone": {
                    "type": "string",
                    "description": "Spanish phone number, e.g. 612 345 678.",
                },
                "time_window": {
                    "type": "string",
                    "enum": ["mañana", "tarde"],
                    "description": "mañana is 9:00-14:00, tarde is 15:00-20:00.",
                },
                "reason": {
                    "type": "string",
                    "description": "Short reason for the call, in Spanish.",
                },
            },
            "required": list(CALLBACK_FIELDS),
            "additionalProperties": False,
        },
        run=create_callback,
    )


def make_escalate_to_human(crm: httpx2.Client) -> Tool:
    """Make one per conversation: the tool hands it over at most once."""
    handoff_id: str | None = None

    def escalate_to_human(arguments: dict[str, Any]) -> ToolOutput:
        nonlocal handoff_id
        if handoff_id is not None:
            return {"handoff_id": handoff_id, "already_escalated": True}
        request = {
            "reason": arguments.get("reason"),
            "summary": arguments.get("summary"),
        }
        handoff = post_to_crm(crm, "/handoffs", request)
        if "error" in handoff:
            return handoff
        handoff_id = handoff["id"]
        return {"handoff_id": handoff_id}

    return Tool(
        name="escalate_to_human",
        description=(
            "Hand the conversation over to a human gestor now, with a summary so "
            "the customer doesn't have to repeat themselves."
        ),
        parameters={
            "type": "object",
            "properties": {
                "reason": {
                    "type": "string",
                    "enum": [reason.value for reason in HandoffReason],
                    "description": "Why the conversation needs a human.",
                },
                "summary": {
                    "type": "string",
                    "description": (
                        "2-3 sentences in Spanish for the gestor: what the customer "
                        "needs and what has been done. Never the date of birth."
                    ),
                },
            },
            "required": ["reason", "summary"],
            "additionalProperties": False,
        },
        run=escalate_to_human,
    )


def run_tool(tools: list[Tool], name: str, arguments: dict[str, Any]) -> ToolOutput:
    """Run a tool by name; unknown tools and crashes become structured errors."""
    tool = next((t for t in tools if t.name == name), None)
    if tool is None:
        return error("unknown_tool", f"there is no tool called {name!r}")
    try:
        return tool.run(arguments)
    except Exception as exc:
        return error("tool_failed", f"{type(exc).__name__}: {exc}")

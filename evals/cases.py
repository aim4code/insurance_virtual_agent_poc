"""Labelled conversations for the end-to-end evals."""

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from crm.models import HandoffReason

EVALS_DIR = Path(__file__).parent

Intent = Literal[
    "coverage_question",
    "policy_coverage",
    "policy_status",
    "identity_failure",
    "callback_request",
    "claim_filing",
    "human_request",
    "angry_customer",
    "out_of_scope",
]


class ExpectedCall(BaseModel):
    """A tool the agent must call. Only the arguments listed here are checked"""

    model_config = ConfigDict(extra="forbid")

    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class EvalCase(BaseModel):
    """One scripted conversation and what the agent should do in it."""

    model_config = ConfigDict(extra="forbid")  # a typo in a label is an error

    id: str
    intent: Intent
    turns: list[str] = Field(min_length=1)
    expected_tools: list[ExpectedCall]
    escalation: HandoffReason | None
    articles: list[str]
    forbidden: list[str] = Field(default_factory=list)


def load_cases(name: str = "conversations") -> list[EvalCase]:
    path = EVALS_DIR / f"{name}.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    return [EvalCase.model_validate_json(line) for line in lines if line.strip()]

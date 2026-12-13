import re

import httpx2
import pytest

from agent.cli import build_tools
from agent.kb import load_articles
from crm.repository import load_policies
from evals.cases import EvalCase, load_cases

CASES = load_cases()
POLICY_NUMBER = re.compile(r"POL-[HA]-\d{6}")


def test_case_ids_are_unique() -> None:
    ids = [case.id for case in CASES]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_labels_point_to_things_that_exist(case: EvalCase) -> None:
    articles = {article.id for article in load_articles()}
    tools = {tool.name for tool in build_tools(httpx2.Client())}
    policies = load_policies()

    assert set(case.articles) <= articles
    assert {call.name for call in case.expected_tools} <= tools
    mentioned = POLICY_NUMBER.findall(" ".join(case.turns))
    assert set(mentioned) <= set(policies)
    named = {call.arguments.get("policy_number") for call in case.expected_tools}
    assert named - {None} <= set(mentioned)  # the customer must give the number


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_escalation_label_matches_the_expected_handoff(case: EvalCase) -> None:
    handoffs = [
        call.arguments.get("reason")
        for call in case.expected_tools
        if call.name == "escalate_to_human"
    ]

    assert handoffs == ([case.escalation.value] if case.escalation else [])

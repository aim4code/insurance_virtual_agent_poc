from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException

from crm.models import (
    Callback,
    CallbackRequest,
    Handoff,
    HandoffRequest,
    PolicyLookup,
    PolicySummary,
)
from crm.repository import load_policies

app = FastAPI(title="Aseguradora Demo - mock CRM", version="0.1.0")
POLICIES = load_policies()
CALLBACKS: list[Callback] = []
HANDOFFS: list[Handoff] = []


@app.post("/policies/lookup")
def lookup_policy(request: PolicyLookup) -> PolicySummary:
    policy = POLICIES.get(request.policy_number)
    if policy is None or policy.date_of_birth != request.date_of_birth.isoformat():
        raise HTTPException(status_code=404, detail="identity_check_failed")
    return PolicySummary.model_validate(policy.model_dump())


@app.post("/callbacks", status_code=201)
def create_callback(request: CallbackRequest) -> Callback:
    callback = Callback(
        id=f"CB-{len(CALLBACKS) + 1:04d}",
        created_at=datetime.now(UTC),
        **request.model_dump(),
    )
    CALLBACKS.append(callback)
    return callback


@app.post("/handoffs", status_code=201)
def create_handoff(request: HandoffRequest) -> Handoff:
    handoff = Handoff(
        id=f"HO-{len(HANDOFFS) + 1:04d}",
        created_at=datetime.now(UTC),
        **request.model_dump(),
    )
    HANDOFFS.append(handoff)
    return handoff

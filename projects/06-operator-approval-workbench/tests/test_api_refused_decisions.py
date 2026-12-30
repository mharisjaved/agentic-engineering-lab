import pytest
from fastapi.testclient import TestClient
from langgraph.types import Command

from app.api import skill_routes
from app.api.main import create_app
from app.identity.config import (
    ADMIN_API_KEY,
    DEMO_API_KEY_IDENTITIES,
    OPERATOR_API_KEY,
    VIEWER_API_KEY,
)
from app.identity.resolver import resolve_identity_from_api_key
from app.identity.schemas import IdentityContext, Role
from app.skill_graph.service import SkillGraphService
from app.state.schemas import TaskStatus


@pytest.mark.parametrize(
    ("suffix", "outcome"), [("approve", "approved"), ("reject", "rejected")]
)
def test_refused_decision_leaves_the_approval_waiting(
    monkeypatch,
    suffix: str,
    outcome: str,
) -> None:
    monkeypatch.setattr(skill_routes, "_skill_run_service", SkillGraphService())
    client = TestClient(create_app())
    operator = {"X-API-Key": OPERATOR_API_KEY}
    run_id = client.post(
        "/skill-runs",
        headers={"X-API-Key": ADMIN_API_KEY},
        json={
            "task": "Simulate sandbox workflow.",
            "requested_skill_id": "simulate_sandbox_workflow",
        },
    ).json()["run_id"]
    approval = f"/operator/approvals/{run_id}"

    refused = client.post(
        f"/skill-runs/{run_id}/{suffix}", headers={"X-API-Key": VIEWER_API_KEY}
    )

    assert refused.status_code == 403
    waiting = client.get(f"{approval}/status", headers=operator).json()
    assert waiting["status"] == "paused_for_approval"
    assert waiting["approval_status"] == "pending"
    assert waiting["decision_history"] == []

    decided = client.post(
        f"{approval}/{suffix}",
        headers=operator,
        json={"decision_reason": "Decided by the operator."},
    )

    assert decided.status_code == 200
    recorded = client.get(f"{approval}/audit", headers=operator).json()
    assert [
        (item["decision"], item["actor_id"]) for item in recorded["decision_history"]
    ] == [(outcome, "demo_operator")]


@pytest.mark.parametrize(
    ("scope", "refused", "allowed"),
    [
        ("approval:approve", "reject", "approve"),
        ("approval:reject", "approve", "reject"),
    ],
)
def test_one_scope_allows_only_its_own_decision(
    monkeypatch,
    scope: str,
    refused: str,
    allowed: str,
) -> None:
    monkeypatch.setattr(skill_routes, "_skill_run_service", SkillGraphService())
    monkeypatch.setitem(
        DEMO_API_KEY_IDENTITIES,
        "made-up-key",
        IdentityContext(
            user_id="one_scope",
            api_key_id="made-up-key-id",
            role=Role.OPERATOR,
            scopes=[scope],
        ),
    )
    client = TestClient(create_app())
    run_id = client.post(
        "/skill-runs",
        headers={"X-API-Key": ADMIN_API_KEY},
        json={
            "task": "Simulate sandbox workflow.",
            "requested_skill_id": "simulate_sandbox_workflow",
        },
    ).json()["run_id"]

    codes = [
        client.post(
            f"/skill-runs/{run_id}/{suffix}", headers={"X-API-Key": "made-up-key"}
        ).status_code
        for suffix in (refused, allowed)
    ]

    assert codes == [403, 200]


def test_graph_itself_does_not_execute_without_the_scope() -> None:
    service = SkillGraphService()
    run_id = service.start_run(
        task="Simulate sandbox workflow.",
        identity=resolve_identity_from_api_key(ADMIN_API_KEY),
        requested_skill_id="simulate_sandbox_workflow",
    )["run_id"]
    viewer = resolve_identity_from_api_key(VIEWER_API_KEY)

    service._graph.invoke(
        Command(
            resume={
                "approval_decision": {
                    "task_id": run_id,
                    "tool_name": "trigger_workflow_dry_run",
                    "status": "approved",
                    "decided_by": viewer.user_id,
                    "decider_role": viewer.role,
                },
                "approval_actor": viewer.model_dump(mode="json"),
            }
        ),
        config=service._config(run_id),
    )

    state = service.get_run(run_id)
    assert state["status"] == TaskStatus.FAILED
    assert state["tool_results"] == []

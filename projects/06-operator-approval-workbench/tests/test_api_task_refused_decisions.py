import pytest
from fastapi.testclient import TestClient

from app.api import routes_tasks
from app.api.main import create_app
from app.graph.service import HarnessGraphService
from app.identity.config import (
    DEMO_API_KEY_IDENTITIES,
    OPERATOR_API_KEY,
    VIEWER_API_KEY,
)
from app.identity.schemas import IdentityContext, Role


def _client_with_waiting_task(monkeypatch) -> tuple[TestClient, str]:
    monkeypatch.setattr(routes_tasks, "_task_service", HarnessGraphService())
    client = TestClient(create_app())
    created = client.post(
        "/tasks",
        headers={"X-API-Key": OPERATOR_API_KEY},
        json={"user_query": "trigger workflow"},
    ).json()
    assert created["status"] == "paused_for_approval"
    return client, f"/tasks/{created['task_id']}"


@pytest.mark.parametrize(
    ("suffix", "outcome", "event_type"),
    [
        ("approve", "completed", "approval_granted"),
        ("reject", "rejected", "approval_rejected"),
    ],
)
def test_refused_decision_leaves_the_task_waiting(
    monkeypatch,
    suffix: str,
    outcome: str,
    event_type: str,
) -> None:
    client, task = _client_with_waiting_task(monkeypatch)
    before = client.get(f"{task}/audit").json()

    refused = client.post(f"{task}/{suffix}", headers={"X-API-Key": VIEWER_API_KEY})

    assert refused.status_code == 403
    assert client.get(task).json()["status"] == "paused_for_approval"
    assert client.get(f"{task}/audit").json() == before

    decided = client.post(f"{task}/{suffix}", headers={"X-API-Key": OPERATOR_API_KEY})

    assert decided.status_code == 200
    assert decided.json()["status"] == outcome
    assert [
        event["actor_id"]
        for event in client.get(f"{task}/audit").json()["audit_trail"]
        if event["event_type"] == event_type
    ] == ["demo_operator"]


@pytest.mark.parametrize(
    ("scope", "refused", "allowed"),
    [
        ("approval:approve", "reject", "approve"),
        ("approval:reject", "approve", "reject"),
    ],
)
def test_one_scope_allows_only_its_own_task_decision(
    monkeypatch,
    scope: str,
    refused: str,
    allowed: str,
) -> None:
    client, task = _client_with_waiting_task(monkeypatch)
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

    codes = [
        client.post(
            f"{task}/{suffix}", headers={"X-API-Key": "made-up-key"}
        ).status_code
        for suffix in (refused, allowed)
    ]

    assert codes == [403, 200]

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.api import skill_routes
from app.api.main import create_app
from app.github.fake_client import FakeGitHubIssueCommentClient
from app.identity.config import ADMIN_API_KEY, OPERATOR_API_KEY
from app.identity.resolver import resolve_identity_from_api_key
from app.skill_graph.service import SkillGraphService
from app.skill_graph.state import SkillGraphState
from app.state.schemas import TaskStatus


class MeetingSkillGraphService(SkillGraphService):
    """Holds each read of a run until the other decider has read it as well.

    A decider that has to wait for its turn never meets the other one, so the
    meeting is given up after a moment and both go on.
    """

    meeting: threading.Barrier | None = None

    def get_run(self, run_id: str) -> SkillGraphState:
        state = super().get_run(run_id)
        if self.meeting is not None:
            try:
                self.meeting.wait(timeout=0.5)
            except threading.BrokenBarrierError:
                pass
        return state


@pytest.mark.parametrize(
    ("route", "reason_field"),
    [
        ("/operator/approvals/{run_id}", "decision_reason"),
        ("/skill-runs/{run_id}", "reason"),
    ],
)
def test_only_one_of_two_simultaneous_decisions_is_accepted(
    monkeypatch,
    route: str,
    reason_field: str,
) -> None:
    service = MeetingSkillGraphService()
    monkeypatch.setattr(skill_routes, "_skill_run_service", service)
    client = TestClient(create_app())
    run_id = client.post(
        "/skill-runs",
        headers={"X-API-Key": ADMIN_API_KEY},
        json={
            "task": "Simulate sandbox workflow.",
            "requested_skill_id": "simulate_sandbox_workflow",
        },
    ).json()["run_id"]

    def decide(suffix: str, api_key: str) -> int:
        return client.post(
            f"{route.format(run_id=run_id)}/{suffix}",
            headers={"X-API-Key": api_key},
            json={reason_field: f"Made-up {suffix} reason."},
        ).status_code

    service.meeting = threading.Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        approve = pool.submit(decide, "approve", OPERATOR_API_KEY)
        reject = pool.submit(decide, "reject", ADMIN_API_KEY)
        codes = {"approved": approve.result(), "rejected": reject.result()}
    service.meeting = None

    assert sorted(codes.values()) == [200, 409]

    recorded = client.get(
        f"/operator/approvals/{run_id}/audit",
        headers={"X-API-Key": OPERATOR_API_KEY},
    ).json()["decision_history"]
    accepted = next(name for name, code in codes.items() if code == 200)
    assert [item["decision"] for item in recorded] == [accepted]


class SlowFirstCommentClient(FakeGitHubIssueCommentClient):
    """Holds the first comment until it is released; later ones go through."""

    def __init__(self) -> None:
        super().__init__()
        self.first_started = threading.Event()
        self.release_first = threading.Event()

    def post_issue_comment(self, request):
        if not self.first_started.is_set():
            self.first_started.set()
            self.release_first.wait(timeout=20)
        return super().post_issue_comment(request)


def test_a_slow_decision_does_not_hold_up_another_run() -> None:
    client = SlowFirstCommentClient()
    service = SkillGraphService(github_issue_comment_client=client)
    admin = resolve_identity_from_api_key(ADMIN_API_KEY)
    slow, other = (
        service.start_run(
            task="Post a made-up comment.",
            identity=admin,
            requested_skill_id="post_github_issue_comment",
        )["run_id"]
        for _ in range(2)
    )

    with ThreadPoolExecutor(max_workers=2) as pool:
        try:
            slow_decision = pool.submit(service.approve_run, slow, admin)
            assert client.first_started.wait(timeout=5)
            other_decision = pool.submit(service.approve_run, other, admin)
            assert other_decision.result(timeout=5)["status"] == TaskStatus.COMPLETED
            assert not slow_decision.done()
        finally:
            client.release_first.set()

    assert slow_decision.result()["status"] == TaskStatus.COMPLETED

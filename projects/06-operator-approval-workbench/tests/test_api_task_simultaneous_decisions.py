import threading
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app.api import routes_tasks
from app.api.main import create_app
from app.graph.service import HarnessGraphService
from app.graph.state import HarnessGraphState
from app.identity.config import ADMIN_API_KEY, OPERATOR_API_KEY
from app.identity.resolver import resolve_identity_from_api_key
from app.state.schemas import TaskStatus


class MeetingHarnessGraphService(HarnessGraphService):
    """Holds each read of a task until the other decider has read it as well.

    A decider that has to wait for its turn never meets the other one, so the
    meeting is given up after a moment and both go on.
    """

    meeting: threading.Barrier | None = None

    def get_task(self, task_id: str) -> HarnessGraphState:
        state = super().get_task(task_id)
        if self.meeting is not None:
            try:
                self.meeting.wait(timeout=0.5)
            except threading.BrokenBarrierError:
                pass
        return state


def test_only_one_of_two_simultaneous_task_decisions_is_accepted(monkeypatch) -> None:
    service = MeetingHarnessGraphService()
    monkeypatch.setattr(routes_tasks, "_task_service", service)
    client = TestClient(create_app())
    task_id = client.post(
        "/tasks",
        headers={"X-API-Key": OPERATOR_API_KEY},
        json={"user_query": "trigger workflow"},
    ).json()["task_id"]

    def decide(suffix: str, api_key: str) -> int:
        return client.post(
            f"/tasks/{task_id}/{suffix}",
            headers={"X-API-Key": api_key},
            json={"reason": f"Made-up {suffix} reason."},
        ).status_code

    service.meeting = threading.Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        approve = pool.submit(decide, "approve", OPERATOR_API_KEY)
        reject = pool.submit(decide, "reject", ADMIN_API_KEY)
        codes = {
            "approval_granted": approve.result(),
            "approval_rejected": reject.result(),
        }
    service.meeting = None

    assert sorted(codes.values()) == [200, 409]

    audit_trail = client.get(f"/tasks/{task_id}/audit").json()["audit_trail"]
    recorded = [
        event["event_type"] for event in audit_trail if event["event_type"] in codes
    ]
    assert recorded == [name for name, code in codes.items() if code == 200]


class SlowTaskService(HarnessGraphService):
    """Holds the reading of one task until it is released."""

    def __init__(self) -> None:
        super().__init__()
        self.slow_task_id = ""
        self.slow_started = threading.Event()
        self.release_slow = threading.Event()

    def get_task(self, task_id: str) -> HarnessGraphState:
        if task_id == self.slow_task_id:
            self.slow_started.set()
            self.release_slow.wait(timeout=20)
        return super().get_task(task_id)


def test_a_slow_decision_does_not_hold_up_another_task() -> None:
    service = SlowTaskService()
    admin = resolve_identity_from_api_key(ADMIN_API_KEY)
    slow, other = (
        service.start_task(user_query="trigger workflow", identity=admin)["task_id"]
        for _ in range(2)
    )
    service.slow_task_id = slow

    with ThreadPoolExecutor(max_workers=2) as pool:
        try:
            slow_decision = pool.submit(service.approve_task, slow, admin)
            assert service.slow_started.wait(timeout=5)
            other_decision = pool.submit(service.approve_task, other, admin)
            assert other_decision.result(timeout=5)["status"] == TaskStatus.COMPLETED
            assert not slow_decision.done()
        finally:
            service.release_slow.set()

    assert slow_decision.result()["status"] == TaskStatus.COMPLETED

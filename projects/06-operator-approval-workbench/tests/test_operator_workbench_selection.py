import pytest

from workbench_page_helpers import run_workbench

OPEN_A_THEN_B = """
  await useKey();
  await open(0);
  broken = %s;
  await open(1);
  const shown = get("approval-detail").textContent;
  await press("%s");
  show({ shown, posts });
"""


@pytest.mark.parametrize("broken", ["/B/status", "/B/audit"])
@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_decision_goes_to_the_approval_on_screen_when_the_next_one_fails_to_load(
    decision: str,
    broken: str,
) -> None:
    seen = run_workbench(OPEN_A_THEN_B % (f'"{broken}"', f"{decision}-button"))

    assert "task A" in seen["shown"]
    assert seen["posts"] == [f"/operator/approvals/A/{decision}"]


def test_decision_goes_to_the_next_approval_once_it_is_on_screen() -> None:
    seen = run_workbench(OPEN_A_THEN_B % ('""', "approve-button"))

    assert "task B" in seen["shown"]
    assert seen["posts"] == ["/operator/approvals/B/approve"]

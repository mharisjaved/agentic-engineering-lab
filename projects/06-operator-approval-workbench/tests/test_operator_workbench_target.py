from workbench_page_helpers import run_workbench


def _shown_with(target: str) -> str:
    return run_workbench(
        f"""
        target = {target};
        await useKey();
        await open(0);
        show(get("approval-detail").textContent);
        """
    )


def test_detail_shows_the_repository_and_issue_of_the_target() -> None:
    shown = _shown_with('{ repository: "owner/demo-repo", issue_number: 7 }')

    assert "Target: owner/demo-repo #7" in shown


def test_detail_says_which_part_of_the_target_is_unknown() -> None:
    shown = _shown_with('{ repository: "owner/demo-repo", issue_number: null }')

    assert "Target: owner/demo-repo #unknown" in shown


def test_detail_without_a_target_shows_none() -> None:
    assert "Target: none" in _shown_with("null")

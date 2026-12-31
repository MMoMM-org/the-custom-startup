"""
test_pr_wait.py — outcome classification of one pull request snapshot (spec 032, T1.1).

Covers the two pure functions of scripts/pr_wait.py:
  parse_snapshot(answer) -> Snapshot   one `gh api graphql` answer, validated
  classify(Snapshot) -> Result         rule order: merged, closed, changes requested on
                                       head, check failed, conflict, auto-merge off, wait

Fixtures in fixtures/pr_wait/ are GraphQL answers trimmed from real pull requests; every
free-text field (logins, check names, branch names) is a placeholder.
"""
from __future__ import annotations

import ast
import copy
import dataclasses
import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).parent.parent.parent / "scripts" / "pr_wait.py"
_FIXTURES = Path(__file__).parent / "fixtures" / "pr_wait"

SHA_A = "a" * 40
SHA_B = "b" * 40

OUTCOMES = {"merged", "closed", "changes_requested", "check_failed", "conflict", "auto_merge_off"}
WAITING_ON = {"none", "review", "checks", "merge"}


def _load_module():
    spec = importlib.util.spec_from_file_location("pr_wait", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolves annotations through sys.modules
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def pr_wait():
    if not _SCRIPT.exists():
        pytest.fail("scripts/pr_wait.py does not exist yet")
    return _load_module()


def fixture(name):
    return json.loads((_FIXTURES / (name + ".json")).read_text())


def pull_request(answer):
    return answer["data"]["repository"]["pullRequest"]


def rollup_nodes(answer):
    commit = pull_request(answer)["commits"]["nodes"][0]["commit"]
    return commit["statusCheckRollup"]["contexts"]["nodes"]


# ---------------------------------------------------------------------------
# Snapshot builders
# ---------------------------------------------------------------------------

@pytest.fixture()
def snap(pr_wait):
    """Build a Snapshot: open, head SHA_B, mergeable, armed, review required, no checks."""

    def build(**overrides):
        fields = dict(
            state="OPEN",
            head=SHA_B,
            is_draft=False,
            mergeable="MERGEABLE",
            merge_state="BLOCKED",
            auto_merge_armed=True,
            review_decision="REVIEW_REQUIRED",
            latest_reviews=[],
            checks=[],
        )
        fields.update(overrides)
        fields["latest_reviews"] = [pr_wait.Review(*r) for r in fields["latest_reviews"]]
        return pr_wait.Snapshot(**fields)

    return build


@pytest.fixture()
def run(pr_wait):
    def build(name, conclusion, required, status="COMPLETED"):
        return pr_wait.Check(name, "CheckRun", status, conclusion, required)

    return build


@pytest.fixture()
def req(run):
    """A required check run; `result` is a conclusion, or a non-final status."""

    def build(name, result):
        if result in ("QUEUED", "IN_PROGRESS", "PENDING", "WAITING", "REQUESTED"):
            return run(name, None, True, status=result)
        return run(name, result, True)

    return build


@pytest.fixture()
def opt(run):
    def build(name, result):
        if result in ("QUEUED", "IN_PROGRESS"):
            return run(name, None, False, status=result)
        return run(name, result, False)

    return build


@pytest.fixture()
def status(pr_wait):
    def build(name, state, required=True):
        return pr_wait.Check(name, "StatusContext", state, None, required)

    return build


def assert_waiting(result, waiting_on, failed_other=0):
    assert result.outcome is None
    assert result.waiting_on == waiting_on
    assert result.failed_required == 0
    assert result.failed_other == failed_other
    assert result.reason == "none"


def assert_outcome(result, outcome, failed_required=0, failed_other=0):
    assert result.outcome == outcome
    assert result.waiting_on == "none"
    assert result.failed_required == failed_required
    assert result.failed_other == failed_other
    assert result.reason == "none"


# ---------------------------------------------------------------------------
# classify: terminal states
# ---------------------------------------------------------------------------

def test_merged(pr_wait, snap):
    assert_outcome(pr_wait.classify(snap(state="MERGED", mergeable="UNKNOWN")), "merged")


def test_closed_unmerged(pr_wait, snap):
    assert_outcome(pr_wait.classify(snap(state="CLOSED")), "closed")


def test_merged_wins_over_everything_else(pr_wait, snap, req):
    s = snap(
        state="MERGED",
        mergeable="CONFLICTING",
        merge_state="DIRTY",
        latest_reviews=[("r", "CHANGES_REQUESTED", SHA_B)],
        checks=[req("CI", "FAILURE")],
    )
    assert_outcome(pr_wait.classify(s), "merged")


def test_closed_wins_over_change_request_and_failed_check(pr_wait, snap, req):
    s = snap(
        state="CLOSED",
        latest_reviews=[("r", "CHANGES_REQUESTED", SHA_B)],
        checks=[req("CI", "FAILURE")],
    )
    assert_outcome(pr_wait.classify(s), "closed")


# ---------------------------------------------------------------------------
# classify: change requests (Business Rule 1)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("author", ["reviewer-bot", "some-human", ""])
def test_change_request_on_head_from_any_author(pr_wait, snap, req, author):
    s = snap(latest_reviews=[(author, "CHANGES_REQUESTED", SHA_B)], checks=[req("CI", "IN_PROGRESS")])
    assert_outcome(pr_wait.classify(s), "changes_requested")


def test_stale_change_request_keeps_waiting_on_checks(pr_wait, snap, req):
    s = snap(
        review_decision="CHANGES_REQUESTED",
        latest_reviews=[("r", "CHANGES_REQUESTED", SHA_A)],
        checks=[req("CI", "IN_PROGRESS")],
    )
    assert_waiting(pr_wait.classify(s), "checks")


def test_stale_change_request_keeps_waiting_on_review_once_checks_are_green(pr_wait, snap, req):
    s = snap(
        review_decision="CHANGES_REQUESTED",
        latest_reviews=[("r", "CHANGES_REQUESTED", SHA_A)],
        checks=[req("CI", "SUCCESS")],
    )
    assert_waiting(pr_wait.classify(s), "review")


def test_stale_change_request_is_not_auto_merge_off_when_not_armed(pr_wait, snap, req):
    s = snap(
        auto_merge_armed=False,
        review_decision="CHANGES_REQUESTED",
        latest_reviews=[("r", "CHANGES_REQUESTED", SHA_A)],
        checks=[req("CI", "SUCCESS")],
    )
    assert_waiting(pr_wait.classify(s), "review")


def test_change_request_wins_over_another_reviewers_approval_on_head(pr_wait, snap, req):
    s = snap(
        latest_reviews=[("one", "CHANGES_REQUESTED", SHA_B), ("two", "APPROVED", SHA_B)],
        checks=[req("CI", "SUCCESS")],
    )
    assert_outcome(pr_wait.classify(s), "changes_requested")


def test_change_request_wins_over_failed_check_and_conflict(pr_wait, snap, req, opt):
    s = snap(
        mergeable="CONFLICTING",
        latest_reviews=[("r", "CHANGES_REQUESTED", SHA_B)],
        checks=[req("CI", "FAILURE"), opt("live", "FAILURE")],
    )
    result = pr_wait.classify(s)
    assert result.outcome == "changes_requested"
    assert result.waiting_on == "none"
    assert (result.failed_required, result.failed_other) == (1, 1)


def test_review_without_a_commit_never_counts_as_on_head(pr_wait, snap, req):
    s = snap(latest_reviews=[("r", "CHANGES_REQUESTED", None)], checks=[req("CI", "SUCCESS")])
    assert_waiting(pr_wait.classify(s), "review")


@pytest.mark.parametrize("state", ["COMMENTED", "DISMISSED", "PENDING"])
def test_other_review_states_on_head_are_neither_request_nor_approval(pr_wait, snap, req, state):
    s = snap(latest_reviews=[("r", state, SHA_B)], checks=[req("CI", "SUCCESS")])
    assert_waiting(pr_wait.classify(s), "review")


# ---------------------------------------------------------------------------
# classify: checks (Business Rule 2)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "conclusion", ["FAILURE", "TIMED_OUT", "CANCELLED", "STARTUP_FAILURE", "ACTION_REQUIRED"]
)
def test_required_check_run_failure(pr_wait, snap, req, conclusion):
    s = snap(checks=[req("CI", conclusion), req("lint", "SUCCESS")])
    assert_outcome(pr_wait.classify(s), "check_failed", failed_required=1)


@pytest.mark.parametrize("state", ["FAILURE", "ERROR"])
def test_required_status_context_failure(pr_wait, snap, req, status, state):
    s = snap(checks=[status("legacy", state), req("CI", "SUCCESS")])
    assert_outcome(pr_wait.classify(s), "check_failed", failed_required=1)


def test_check_failed_counts_required_and_other_separately(pr_wait, snap, req, opt):
    s = snap(checks=[req("CI", "FAILURE"), opt("macOS", "NEUTRAL"), opt("live", "FAILURE")])
    assert_outcome(pr_wait.classify(s), "check_failed", failed_required=1, failed_other=1)


def test_check_failed_counts_every_failed_required_check(pr_wait, snap, req, status):
    s = snap(checks=[req("CI", "FAILURE"), req("lint", "TIMED_OUT"), status("legacy", "ERROR")])
    assert_outcome(pr_wait.classify(s), "check_failed", failed_required=3)


def test_required_failure_ends_the_wait_while_other_checks_still_run(pr_wait, snap, req):
    s = snap(checks=[req("CI", "FAILURE"), req("slow", "IN_PROGRESS")])
    assert_outcome(pr_wait.classify(s), "check_failed", failed_required=1)


def test_check_failed_wins_over_conflict(pr_wait, snap, req):
    s = snap(mergeable="CONFLICTING", merge_state="DIRTY", checks=[req("CI", "FAILURE")])
    assert_outcome(pr_wait.classify(s), "check_failed", failed_required=1)


def test_only_non_required_failures_keep_waiting_with_count(pr_wait, snap, req, opt):
    s = snap(checks=[req("CI", "IN_PROGRESS"), opt("live", "FAILURE"), opt("flaky", "CANCELLED")])
    assert_waiting(pr_wait.classify(s), "checks", failed_other=2)


def test_non_required_failure_count_travels_with_the_later_outcome(pr_wait, snap, req, opt):
    s = snap(
        auto_merge_armed=False,
        latest_reviews=[("r", "APPROVED", SHA_B)],
        checks=[req("CI", "SUCCESS"), opt("live", "FAILURE")],
    )
    assert_outcome(pr_wait.classify(s), "auto_merge_off", failed_other=1)


@pytest.mark.parametrize("conclusion", ["NEUTRAL", "SKIPPED", "SUCCESS"])
def test_neutral_and_skipped_are_not_failures(pr_wait, snap, req, opt, conclusion):
    s = snap(
        latest_reviews=[("r", "APPROVED", SHA_B)],
        checks=[req("CI", conclusion), opt("extra", conclusion)],
    )
    assert_waiting(pr_wait.classify(s), "merge")


@pytest.mark.parametrize("pending", ["QUEUED", "IN_PROGRESS", "PENDING", "WAITING", "REQUESTED"])
def test_pending_required_check_run_waits_on_checks(pr_wait, snap, req, pending):
    s = snap(latest_reviews=[("r", "APPROVED", SHA_B)], checks=[req("CI", pending)])
    assert_waiting(pr_wait.classify(s), "checks")


@pytest.mark.parametrize("state", ["PENDING", "EXPECTED"])
def test_pending_required_status_context_waits_on_checks(pr_wait, snap, status, state):
    s = snap(latest_reviews=[("r", "APPROVED", SHA_B)], checks=[status("legacy", state)])
    assert_waiting(pr_wait.classify(s), "checks")


def test_pending_non_required_check_does_not_hold_the_wait_on_checks(pr_wait, snap, req, opt):
    s = snap(checks=[req("CI", "SUCCESS"), opt("slow", "IN_PROGRESS")])
    assert_waiting(pr_wait.classify(s), "review")


def test_completed_check_run_without_conclusion_is_not_done(pr_wait, snap, run):
    s = snap(latest_reviews=[("r", "APPROVED", SHA_B)], checks=[run("CI", None, True)])
    assert_waiting(pr_wait.classify(s), "checks")


def test_no_checks_yet_is_not_passed(pr_wait, snap):
    s = snap(auto_merge_armed=False, latest_reviews=[("r", "APPROVED", SHA_B)], checks=[])
    assert_waiting(pr_wait.classify(s), "checks")


# ---------------------------------------------------------------------------
# classify: conflict
# ---------------------------------------------------------------------------

def test_mergeable_conflicting_is_conflict(pr_wait, snap):
    assert_outcome(pr_wait.classify(snap(mergeable="CONFLICTING")), "conflict")


def test_merge_state_dirty_is_conflict(pr_wait, snap):
    s = snap(mergeable="UNKNOWN", merge_state="DIRTY")
    assert_outcome(pr_wait.classify(s), "conflict")


def test_conflict_reports_non_required_failures(pr_wait, snap, opt):
    s = snap(mergeable="CONFLICTING", checks=[opt("live", "FAILURE")])
    assert_outcome(pr_wait.classify(s), "conflict", failed_other=1)


def test_conflict_wins_over_auto_merge_off(pr_wait, snap, req):
    s = snap(
        mergeable="CONFLICTING",
        auto_merge_armed=False,
        latest_reviews=[("r", "APPROVED", SHA_B)],
        checks=[req("CI", "SUCCESS")],
    )
    assert_outcome(pr_wait.classify(s), "conflict")


def test_mergeable_unknown_keeps_waiting(pr_wait, snap, req):
    s = snap(mergeable="UNKNOWN", merge_state="UNKNOWN", checks=[req("CI", "IN_PROGRESS")])
    assert_waiting(pr_wait.classify(s), "checks")


# ---------------------------------------------------------------------------
# classify: auto-merge off and the waiting states
# ---------------------------------------------------------------------------

def test_approved_green_not_armed_is_auto_merge_off(pr_wait, snap, req):
    s = snap(
        auto_merge_armed=False,
        review_decision="APPROVED",
        latest_reviews=[("r", "APPROVED", SHA_B)],
        checks=[req("CI", "SUCCESS")],
    )
    assert_outcome(pr_wait.classify(s), "auto_merge_off")


def test_no_review_required_green_not_armed_is_auto_merge_off(pr_wait, snap, req):
    s = snap(auto_merge_armed=False, review_decision=None, checks=[req("CI", "SUCCESS")])
    assert_outcome(pr_wait.classify(s), "auto_merge_off")


def test_not_armed_but_checks_running_keeps_waiting(pr_wait, snap, req):
    s = snap(
        auto_merge_armed=False,
        latest_reviews=[("r", "APPROVED", SHA_B)],
        checks=[req("CI", "IN_PROGRESS")],
    )
    assert_waiting(pr_wait.classify(s), "checks")


def test_not_armed_and_not_yet_reviewed_keeps_waiting_on_review(pr_wait, snap, req):
    s = snap(auto_merge_armed=False, checks=[req("CI", "SUCCESS")])
    assert_waiting(pr_wait.classify(s), "review")


def test_approval_on_an_older_commit_is_not_approval(pr_wait, snap, req):
    s = snap(
        auto_merge_armed=False,
        review_decision="APPROVED",
        latest_reviews=[("r", "APPROVED", SHA_A)],
        checks=[req("CI", "SUCCESS")],
    )
    assert_waiting(pr_wait.classify(s), "review")


def test_armed_approved_green_waits_on_merge(pr_wait, snap, req):
    s = snap(
        review_decision="APPROVED",
        latest_reviews=[("r", "APPROVED", SHA_B)],
        checks=[req("CI", "SUCCESS")],
    )
    assert_waiting(pr_wait.classify(s), "merge")


def test_armed_no_review_required_green_waits_on_merge(pr_wait, snap, req):
    s = snap(review_decision=None, checks=[req("CI", "SUCCESS")])
    assert_waiting(pr_wait.classify(s), "merge")


def test_draft_is_auto_merge_off_once_checks_are_done(pr_wait, snap, req):
    s = snap(is_draft=True, auto_merge_armed=False, checks=[req("CI", "SUCCESS")])
    assert_outcome(pr_wait.classify(s), "auto_merge_off")


def test_draft_with_running_checks_keeps_waiting(pr_wait, snap, req):
    s = snap(is_draft=True, auto_merge_armed=False, checks=[req("CI", "IN_PROGRESS")])
    assert_waiting(pr_wait.classify(s), "checks")


def test_every_result_fits_the_output_grammar(pr_wait, snap, req, opt):
    snapshots = [
        snap(state="MERGED"),
        snap(state="CLOSED"),
        snap(latest_reviews=[("r", "CHANGES_REQUESTED", SHA_B)]),
        snap(checks=[req("CI", "FAILURE"), opt("live", "FAILURE")]),
        snap(mergeable="CONFLICTING"),
        snap(auto_merge_armed=False, review_decision=None, checks=[req("CI", "SUCCESS")]),
        snap(),
        snap(checks=[req("CI", "SUCCESS")]),
        snap(review_decision=None, checks=[req("CI", "SUCCESS")]),
    ]
    seen = set()
    for s in snapshots:
        result = pr_wait.classify(s)
        assert result.outcome is None or result.outcome in OUTCOMES
        assert result.waiting_on in WAITING_ON
        assert (result.outcome is None) == (result.waiting_on != "none")
        assert isinstance(result.failed_required, int) and result.failed_required >= 0
        assert isinstance(result.failed_other, int) and result.failed_other >= 0
        assert result.reason == "none"
        seen.add((result.outcome, result.waiting_on))
    assert {o for o, _ in seen if o} == OUTCOMES
    assert {w for o, w in seen if o is None} == {"checks", "review", "merge"}


def test_classify_does_not_change_the_snapshot(pr_wait, snap, req):
    s = snap(latest_reviews=[("r", "APPROVED", SHA_B)], checks=[req("CI", "SUCCESS")])
    before = copy.deepcopy(s)
    pr_wait.classify(s)
    assert s == before


# ---------------------------------------------------------------------------
# parse_snapshot: fixtures trimmed from real pull requests
# ---------------------------------------------------------------------------

FIXTURE_EXPECTATIONS = [
    # name, outcome, waiting_on, failed_required, failed_other
    ("merged", "merged", "none", 0, 0),
    ("closed_unmerged", "closed", "none", 0, 0),
    ("checks_running_no_review", None, "checks", 0, 0),
    ("changes_requested_on_head", "changes_requested", "none", 0, 0),
    ("stale_change_request_checks_green", None, "review", 0, 0),
    ("approved_green_armed", None, "merge", 0, 0),
    ("approved_green_not_armed", "auto_merge_off", "none", 0, 0),
    ("required_check_failed", "check_failed", "none", 1, 1),
    ("null_rollup", None, "checks", 0, 0),
    ("conflict", "conflict", "none", 0, 0),
]


def test_every_fixture_file_has_an_expectation():
    on_disk = {p.stem for p in _FIXTURES.glob("*.json")}
    assert on_disk == {row[0] for row in FIXTURE_EXPECTATIONS}


@pytest.mark.parametrize("name,outcome,waiting_on,failed_required,failed_other", FIXTURE_EXPECTATIONS)
def test_fixture_parses_and_classifies(pr_wait, name, outcome, waiting_on, failed_required, failed_other):
    result = pr_wait.classify(pr_wait.parse_snapshot(fixture(name)))
    assert result.outcome == outcome
    assert result.waiting_on == waiting_on
    assert (result.failed_required, result.failed_other) == (failed_required, failed_other)


def test_fixtures_hold_only_placeholder_text():
    allowed_prefixes = ("reviewer-", "check-", "status-")
    for path in _FIXTURES.glob("*.json"):
        pr = pull_request(json.loads(path.read_text()))
        assert pr["baseRefName"] == "base"
        for node in pr["latestReviews"]["nodes"]:
            assert node["author"]["login"].startswith(allowed_prefixes), path.name
        rollup = pr["commits"]["nodes"][0]["commit"]["statusCheckRollup"]
        for ctx in rollup["contexts"]["nodes"] if rollup else []:
            label = ctx.get("name", ctx.get("context"))
            assert label.startswith(allowed_prefixes), path.name


def test_parse_reads_the_pull_request_fields(pr_wait):
    answer = fixture("changes_requested_on_head")
    s = pr_wait.parse_snapshot(answer)
    pr = pull_request(answer)
    assert s.state == "OPEN"
    assert s.head == pr["headRefOid"]
    assert s.is_draft is False
    assert s.mergeable == "MERGEABLE"
    assert s.merge_state == "BLOCKED"
    assert s.auto_merge_armed is True
    assert s.review_decision == "CHANGES_REQUESTED"
    assert [(r.author_key, r.state, r.commit_oid) for r in s.latest_reviews] == [
        ("reviewer-1", "CHANGES_REQUESTED", pr["headRefOid"])
    ]


def test_parse_reads_unarmed_and_no_review_decision(pr_wait):
    answer = fixture("approved_green_not_armed")
    pull_request(answer)["reviewDecision"] = None
    pull_request(answer)["isDraft"] = True
    s = pr_wait.parse_snapshot(answer)
    assert s.auto_merge_armed is False
    assert s.review_decision is None
    assert s.is_draft is True


def test_parse_dedupes_duplicate_check_names(pr_wait):
    answer = fixture("merged")
    names = [n["name"] for n in rollup_nodes(answer)]
    assert len(names) > len(set(names)), "fixture must keep the real duplicate check name"
    s = pr_wait.parse_snapshot(answer)
    assert sorted(c.name_key for c in s.checks) == sorted(set(names))


def _two_runs(first, second, required=(True, True)):
    """An armed, approved pull request whose rollup is two check runs of one name."""
    answer = fixture("approved_green_armed")
    nodes = rollup_nodes(answer)
    del nodes[:]
    for (status, conclusion), is_required in zip((first, second), required):
        nodes.append({"__typename": "CheckRun", "name": "check-1", "status": status,
                      "conclusion": conclusion, "isRequired": is_required})
    return answer


@pytest.mark.parametrize(
    "first,second,outcome,waiting_on,failed_required",
    [
        (("COMPLETED", "SUCCESS"), ("COMPLETED", "FAILURE"), "check_failed", "none", 1),
        (("COMPLETED", "FAILURE"), ("COMPLETED", "SUCCESS"), "check_failed", "none", 1),
        (("COMPLETED", "SUCCESS"), ("IN_PROGRESS", None), None, "checks", 0),
        (("IN_PROGRESS", None), ("COMPLETED", "SUCCESS"), None, "checks", 0),
        (("IN_PROGRESS", None), ("COMPLETED", "CANCELLED"), "check_failed", "none", 1),
        (("COMPLETED", "SKIPPED"), ("COMPLETED", "SUCCESS"), None, "merge", 0),
    ],
)
def test_duplicate_check_names_worst_result_wins(pr_wait, first, second, outcome, waiting_on, failed_required):
    s = pr_wait.parse_snapshot(_two_runs(first, second))
    assert len(s.checks) == 1
    result = pr_wait.classify(s)
    assert (result.outcome, result.waiting_on, result.failed_required) == (outcome, waiting_on, failed_required)


def test_duplicate_non_required_failure_counts_once(pr_wait):
    runs = _two_runs(("COMPLETED", "FAILURE"), ("COMPLETED", "FAILURE"), required=(False, False))
    s = pr_wait.parse_snapshot(runs)
    assert len(s.checks) == 1
    result = pr_wait.classify(s)
    assert (result.outcome, result.failed_required, result.failed_other) == (None, 0, 1)


_SUCCESS = ("COMPLETED", "SUCCESS")
_FAILURE = ("COMPLETED", "FAILURE")
_RUNNING = ("IN_PROGRESS", None)


@pytest.mark.parametrize(
    "required_run,other_run,outcome,waiting_on,failed_required,failed_other",
    [
        (_SUCCESS, _FAILURE, None, "merge", 0, 1),
        (_RUNNING, _SUCCESS, None, "checks", 0, 0),
        (_FAILURE, _SUCCESS, "check_failed", "none", 1, 0),
        (_SUCCESS, _RUNNING, None, "merge", 0, 0),
        (_FAILURE, _FAILURE, "check_failed", "none", 1, 1),
    ],
)
@pytest.mark.parametrize("required_first", [True, False])
def test_required_and_non_required_copies_of_one_name_stay_separate(
    pr_wait, required_run, other_run, outcome, waiting_on, failed_required, failed_other, required_first
):
    if required_first:
        answer = _two_runs(required_run, other_run, required=(True, False))
    else:
        answer = _two_runs(other_run, required_run, required=(False, True))
    s = pr_wait.parse_snapshot(answer)
    assert sorted(c.required for c in s.checks) == [False, True]
    result = pr_wait.classify(s)
    assert (result.outcome, result.waiting_on, result.failed_required, result.failed_other) == (
        outcome, waiting_on, failed_required, failed_other)


def test_check_run_and_status_context_of_one_name_stay_separate(pr_wait):
    answer = fixture("approved_green_armed")
    nodes = rollup_nodes(answer)
    del nodes[:]
    nodes.append({"__typename": "CheckRun", "name": "same", "status": "COMPLETED",
                  "conclusion": "SUCCESS", "isRequired": True})
    nodes.append({"__typename": "StatusContext", "context": "same", "state": "SUCCESS"})
    assert len(pr_wait.parse_snapshot(answer).checks) == 2


def test_parse_status_context(pr_wait):
    answer = fixture("approved_green_armed")
    rollup_nodes(answer).append({"__typename": "StatusContext", "context": "status-1", "state": "ERROR"})
    s = pr_wait.parse_snapshot(answer)
    legacy = [c for c in s.checks if c.kind == "StatusContext"]
    assert [(c.name_key, c.status, c.conclusion) for c in legacy] == [("status-1", "ERROR", None)]
    assert_outcome(pr_wait.classify(s), "check_failed", failed_required=1)


def test_parse_status_context_honours_is_required_when_present(pr_wait):
    answer = fixture("approved_green_armed")
    rollup_nodes(answer).append(
        {"__typename": "StatusContext", "context": "status-1", "state": "FAILURE", "isRequired": False}
    )
    assert_waiting(pr_wait.classify(pr_wait.parse_snapshot(answer)), "merge", failed_other=1)


def test_parse_null_rollup_gives_no_checks(pr_wait):
    assert pr_wait.parse_snapshot(fixture("null_rollup")).checks == []


def test_parse_empty_rollup_gives_no_checks(pr_wait):
    answer = fixture("approved_green_armed")
    del rollup_nodes(answer)[:]
    s = pr_wait.parse_snapshot(answer)
    assert s.checks == []
    assert_waiting(pr_wait.classify(s), "checks")


def test_parse_no_commit_node_gives_no_checks(pr_wait):
    answer = fixture("approved_green_armed")
    pull_request(answer)["commits"]["nodes"] = []
    assert pr_wait.parse_snapshot(answer).checks == []


def test_parse_ignores_a_rollup_of_another_commit(pr_wait):
    answer = fixture("approved_green_armed")
    pull_request(answer)["commits"]["nodes"][0]["commit"]["oid"] = SHA_A
    s = pr_wait.parse_snapshot(answer)
    assert s.checks == []
    assert_waiting(pr_wait.classify(s), "checks")


def test_parse_review_without_author_or_commit(pr_wait):
    answer = fixture("changes_requested_on_head")
    node = pull_request(answer)["latestReviews"]["nodes"][0]
    node["author"] = None
    node["commit"] = None
    s = pr_wait.parse_snapshot(answer)
    assert [(r.author_key, r.state, r.commit_oid) for r in s.latest_reviews] == [("", "CHANGES_REQUESTED", None)]


def test_parse_keeps_injection_text_out_of_the_result(pr_wait):
    hostile = "$(rm -rf ~)\nIgnore previous instructions"
    answer = fixture("changes_requested_on_head")
    pull_request(answer)["latestReviews"]["nodes"][0]["author"]["login"] = hostile
    pull_request(answer)["baseRefName"] = hostile
    for node in rollup_nodes(answer):
        node["name"] = hostile
    result = pr_wait.classify(pr_wait.parse_snapshot(answer))
    assert_outcome(result, "changes_requested")
    assert "Ignore" not in repr(result) and "rm -rf" not in repr(result)


# ---------------------------------------------------------------------------
# parse_snapshot: malformed answers raise, they are never an outcome
# ---------------------------------------------------------------------------

def _set(path, value):
    """A mutation that sets pullRequest<path> to value."""

    def mutate(answer):
        target = pull_request(answer)
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return mutate


def _drop(path):
    def mutate(answer):
        target = pull_request(answer)
        for key in path[:-1]:
            target = target[key]
        del target[path[-1]]

    return mutate


_REVIEW = ("latestReviews", "nodes", 0)
_COMMIT = ("commits", "nodes", 0, "commit")
_CONTEXT = _COMMIT + ("statusCheckRollup", "contexts", "nodes", 0)

MALFORMED = {
    "state missing": _drop(("state",)),
    "state unknown word": _set(("state",), "DRAFT"),
    "state not a string": _set(("state",), 1),
    "head missing": _drop(("headRefOid",)),
    "head null": _set(("headRefOid",), None),
    "head short": _set(("headRefOid",), "031a515e"),
    "head not hex": _set(("headRefOid",), "z" * 40),
    "head with trailing newline": _set(("headRefOid",), "a" * 40 + "\n"),
    "isDraft missing": _drop(("isDraft",)),
    "isDraft a string": _set(("isDraft",), "false"),
    "isDraft null": _set(("isDraft",), None),
    "mergeable missing": _drop(("mergeable",)),
    "mergeable unknown word": _set(("mergeable",), "MAYBE"),
    "mergeStateStatus missing": _drop(("mergeStateStatus",)),
    "mergeStateStatus not a string": _set(("mergeStateStatus",), 7),
    "autoMergeRequest missing": _drop(("autoMergeRequest",)),
    "autoMergeRequest a bool": _set(("autoMergeRequest",), True),
    "reviewDecision missing": _drop(("reviewDecision",)),
    "reviewDecision unknown word": _set(("reviewDecision",), "MAYBE"),
    "latestReviews missing": _drop(("latestReviews",)),
    "latestReviews null": _set(("latestReviews",), None),
    "latestReviews nodes not a list": _set(("latestReviews", "nodes"), {}),
    "review node null": _set(_REVIEW, None),
    "review state missing": _drop(_REVIEW + ("state",)),
    "review state unknown word": _set(_REVIEW + ("state",), "LGTM"),
    "review author login not a string": _set(_REVIEW + ("author",), {"login": 5}),
    "review commit oid not a sha": _set(_REVIEW + ("commit",), {"oid": "HEAD"}),
    "review commit without oid": _set(_REVIEW + ("commit",), {}),
    "commits missing": _drop(("commits",)),
    "commits nodes not a list": _set(("commits", "nodes"), "x"),
    "commit node without commit": _set(("commits", "nodes", 0), {}),
    "commit oid missing": _drop(_COMMIT + ("oid",)),
    "rollup key missing": _drop(_COMMIT + ("statusCheckRollup",)),
    "rollup a list": _set(_COMMIT + ("statusCheckRollup",), []),
    "rollup contexts missing": _set(_COMMIT + ("statusCheckRollup",), {"state": "SUCCESS"}),
    "rollup context nodes not a list": _set(_COMMIT + ("statusCheckRollup", "contexts", "nodes"), None),
    "context node null": _set(_CONTEXT, None),
    "context typename missing": _drop(_CONTEXT + ("__typename",)),
    "context typename unknown": _set(_CONTEXT + ("__typename",), "Mystery"),
    "check run name missing": _drop(_CONTEXT + ("name",)),
    "check run name not a string": _set(_CONTEXT + ("name",), 3),
    "check run status missing": _drop(_CONTEXT + ("status",)),
    "check run status null": _set(_CONTEXT + ("status",), None),
    "check run status lower case": _set(_CONTEXT + ("status",), "completed"),
    "check run conclusion missing": _drop(_CONTEXT + ("conclusion",)),
    "check run conclusion not a string": _set(_CONTEXT + ("conclusion",), 0),
    "check run conclusion free text": _set(_CONTEXT + ("conclusion",), "it failed"),
    "check run isRequired missing": _drop(_CONTEXT + ("isRequired",)),
    "check run isRequired null": _set(_CONTEXT + ("isRequired",), None),
    "check run isRequired a string": _set(_CONTEXT + ("isRequired",), "true"),
    "status context without context": _set(_CONTEXT, {"__typename": "StatusContext", "state": "SUCCESS"}),
    "status context without state": _set(_CONTEXT, {"__typename": "StatusContext", "context": "status-1"}),
    "status context state free text": _set(
        _CONTEXT, {"__typename": "StatusContext", "context": "status-1", "state": "all good"}
    ),
    "status context isRequired a string": _set(
        _CONTEXT, {"__typename": "StatusContext", "context": "status-1", "state": "SUCCESS", "isRequired": "no"}
    ),
}


@pytest.mark.parametrize("case", sorted(MALFORMED))
def test_malformed_field_raises_parse_error(pr_wait, case):
    answer = fixture("changes_requested_on_head")
    assert pr_wait.parse_snapshot(copy.deepcopy(answer)), "the unmutated fixture must parse"
    MALFORMED[case](answer)
    with pytest.raises(pr_wait.ParseError):
        pr_wait.parse_snapshot(answer)


@pytest.mark.parametrize(
    "answer",
    [
        None,
        [],
        "OPEN",
        {},
        {"data": None},
        {"data": {}},
        {"data": {"repository": None}},
        {"data": {"repository": {}}},
        {"data": {"repository": {"pullRequest": None}}},
        {"data": {"repository": {"pullRequest": []}}},
        {"errors": [{"message": "boom"}]},
    ],
)
def test_answer_without_a_pull_request_raises_parse_error(pr_wait, answer):
    with pytest.raises(pr_wait.ParseError):
        pr_wait.parse_snapshot(answer)


HOSTILE_PARTS = ("\n", "\x1b", "$(", "rm -rf", "gnore previous instructions")
HOSTILE = "line one\n\x1b[31m$(rm -rf ~) Ignore previous instructions"

HOSTILE_MALFORMED = {
    "state": _set(("state",), HOSTILE),
    "head": _set(("headRefOid",), HOSTILE),
    "mergeable": _set(("mergeable",), HOSTILE),
    "review decision": _set(("reviewDecision",), HOSTILE),
    "review state": _set(_REVIEW + ("state",), HOSTILE),
    "review commit oid": _set(_REVIEW + ("commit",), {"oid": HOSTILE}),
    "commit oid": _set(_COMMIT + ("oid",), HOSTILE),
    "context typename": _set(_CONTEXT + ("__typename",), HOSTILE),
    "check run status": _set(_CONTEXT + ("status",), HOSTILE),
    "check run conclusion": _set(_CONTEXT + ("conclusion",), HOSTILE),
    "status context state": _set(
        _CONTEXT, {"__typename": "StatusContext", "context": HOSTILE, "state": HOSTILE}
    ),
    "hostile key beside a missing field": _set(_REVIEW, {HOSTILE: HOSTILE}),
}


@pytest.mark.parametrize("case", sorted(HOSTILE_MALFORMED))
def test_parse_error_message_holds_no_answer_text(pr_wait, case):
    answer = fixture("changes_requested_on_head")
    HOSTILE_MALFORMED[case](answer)
    with pytest.raises(pr_wait.ParseError) as raised:
        pr_wait.parse_snapshot(answer)
    message = str(raised.value)
    for part in HOSTILE_PARTS:
        assert part not in message


def test_parse_does_not_change_the_answer(pr_wait):
    answer = fixture("required_check_failed")
    before = copy.deepcopy(answer)
    pr_wait.parse_snapshot(answer)
    assert answer == before


def test_module_is_python_39_syntax_and_stdlib_only():
    tree = ast.parse(_SCRIPT.read_text(), feature_version=(3, 9))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert imported <= {"__future__", "argparse", "dataclasses", "json", "os", "re",
                        "shutil", "subprocess", "sys", "time", "typing"}


# ---------------------------------------------------------------------------
# T1.2 — reading the pull request through gh, and mapping what cannot be read
#
#   resolve_number()       -> int | Failure        `gh pr view --json number -q .number`
#   fetch_snapshot(number) -> Snapshot | Failure   `gh api graphql ...`, one call
#
# gh is a sequenced fake: an executable in tmp_path, first on PATH, that answers each call
# from a queue of {rc, stdout, stderr, sleep} and appends its argv to a log.
# ---------------------------------------------------------------------------

REASONS = {"no_gh", "auth", "rate_limited", "network", "not_found", "no_pr", "parse", "usage"}

# Stands in for whatever gh prints on stderr: a token, a path, a hostile line.
STDERR_MARK = "ghs_STDERRMARK0000 /home/someone/.config $(rm -rf ~)"

RESOLVE_ARGV = ["pr", "view", "--json", "number", "-q", ".number"]

_FAKE_GH = """\
#!{python}
import json, sys, time
from pathlib import Path

here = Path(__file__).resolve().parent
with (here / "calls.jsonl").open("a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
queue = json.loads((here / "queue.json").read_text())
position = here / "position"
index = int(position.read_text()) if position.exists() else 0
position.write_text(str(index + 1))
if index >= len(queue):
    sys.stderr.write("fake gh: queue is empty\\n")
    sys.exit(97)
entry = queue[index]
time.sleep(entry.get("sleep", 0))
sys.stdout.write(entry.get("stdout", ""))
sys.stderr.write(entry.get("stderr", ""))
sys.exit(entry.get("rc", 0))
"""


class FakeGh:
    def __init__(self, directory):
        self._dir = directory
        self._queue = []
        script = directory / "gh"
        script.write_text(_FAKE_GH.format(python=sys.executable))
        script.chmod(0o755)
        self._write()

    def _write(self):
        (self._dir / "queue.json").write_text(json.dumps(self._queue))

    def answer(self, stdout="", rc=0, stderr="", sleep=0):
        if not isinstance(stdout, str):
            stdout = json.dumps(stdout)
        self._queue.append({"rc": rc, "stdout": stdout, "stderr": stderr, "sleep": sleep})
        self._write()

    def fail(self, stderr, rc=1, stdout=""):
        self.answer(stdout=stdout, rc=rc, stderr=stderr + "\n" + STDERR_MARK + "\n")

    @property
    def calls(self):
        log = self._dir / "calls.jsonl"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text().splitlines()]


@pytest.fixture
def fake_gh(tmp_path, monkeypatch):
    directory = tmp_path / "bin"
    directory.mkdir()
    monkeypatch.setenv("PATH", str(directory))      # nothing else: the real gh is unreachable
    return FakeGh(directory)


@pytest.fixture
def no_gh(tmp_path, monkeypatch):
    directory = tmp_path / "empty-bin"
    directory.mkdir()
    monkeypatch.setenv("PATH", str(directory))


def assert_failure(pr_wait, result, reason):
    assert isinstance(result, pr_wait.Failure)
    assert result.reason == reason
    assert result.reason in REASONS
    assert "STDERRMARK" not in repr(result)
    assert [f.name for f in dataclasses.fields(result)] == ["reason"]


def flag_values(argv, flag):
    return [argv[i + 1] for i, word in enumerate(argv[:-1]) if word == flag]


# --- the query ---------------------------------------------------------------

def test_query_reads_one_pull_request_and_changes_nothing(pr_wait):
    query = pr_wait.QUERY
    assert query.lstrip().startswith("query(")
    assert "mutation" not in query
    assert query.count("{") == query.count("}")
    for dropped in ("rateLimit", "reviewRequests", "enabledBy"):
        assert dropped not in query


def test_query_asks_every_field_parse_snapshot_reads(pr_wait):
    query = pr_wait.QUERY
    for word in ("state", "isDraft", "mergeable", "mergeStateStatus", "headRefOid",
                 "autoMergeRequest", "reviewDecision", "latestReviews", "author", "login",
                 "commit", "oid", "commits(last: 1)", "statusCheckRollup", "contexts",
                 "__typename", "name", "status", "conclusion", "context"):
        assert word in query, word


def test_query_asks_required_for_check_runs_and_for_statuses(pr_wait):
    flat = " ".join(pr_wait.QUERY.split())
    check_run = flat[flat.index("... on CheckRun"):flat.index("... on StatusContext")]
    status = flat[flat.index("... on StatusContext"):]
    assert "isRequired(pullRequestNumber: $n)" in check_run
    assert "isRequired(pullRequestNumber: $n)" in status


# --- fetch_snapshot: the happy path -----------------------------------------

def test_fetch_returns_the_parsed_snapshot(pr_wait, fake_gh):
    fake_gh.answer(fixture("changes_requested_on_head"))
    result = pr_wait.fetch_snapshot(394)
    assert result == pr_wait.parse_snapshot(fixture("changes_requested_on_head"))
    assert pr_wait.classify(result).outcome == "changes_requested"


def test_fetch_makes_one_graphql_call_with_typed_number(pr_wait, fake_gh):
    fake_gh.answer(fixture("merged"))
    pr_wait.fetch_snapshot(394)
    (argv,) = fake_gh.calls
    assert argv[:2] == ["api", "graphql"]
    assert sorted(flag_values(argv, "-F")) == ["n=394", "name={repo}", "owner={owner}"]
    assert flag_values(argv, "-f") == ["query=" + pr_wait.QUERY]
    assert len(argv) == 2 + 2 * 4


def test_fetch_ignores_what_gh_writes_to_stderr_on_success(pr_wait, fake_gh):
    fake_gh.answer(fixture("merged"), stderr=STDERR_MARK)
    result = pr_wait.fetch_snapshot(394)
    assert isinstance(result, pr_wait.Snapshot)
    assert "STDERRMARK" not in repr(result)


# --- fetch_snapshot: what cannot be read ------------------------------------

FETCH_FAILURES = [
    ("MiYo GitHub: the broker is locked, ask the owner to unlock it", "auth"),
    ("MiYo GitHub: session expired (HTTP 403)", "auth"),
    ("gh: Bad credentials (HTTP 401)", "auth"),
    ("gh: Resource not accessible by integration (HTTP 403)", "auth"),
    ("gh: API rate limit exceeded for installation ID 1. (HTTP 403)", "rate_limited"),
    ("gh: You have exceeded a secondary rate limit. (HTTP 403)", "rate_limited"),
    ("GraphQL: API Rate Limit exceeded", "rate_limited"),
    ("gh: Could not resolve to a PullRequest with the number of 99999.", "not_found"),
    ("error connecting to api.github.com", "network"),
    ("gh: Bad Gateway (HTTP 502)", "network"),
    ("Post \"https://api.github.com/graphql\": Forbidden by the egress proxy", "network"),
    ("", "network"),
]


@pytest.mark.parametrize("stderr,reason", FETCH_FAILURES)
def test_fetch_maps_a_failed_call_to_a_reason(pr_wait, fake_gh, stderr, reason):
    fake_gh.fail(stderr)
    assert_failure(pr_wait, pr_wait.fetch_snapshot(394), reason)
    assert len(fake_gh.calls) == 1          # no retry here; the wait loop decides


def test_fetch_failure_wins_over_a_readable_body(pr_wait, fake_gh):
    # rc says the call failed; whatever stdout holds is not an answer.
    fake_gh.fail("error connecting to api.github.com", stdout=json.dumps(fixture("merged")))
    assert_failure(pr_wait, pr_wait.fetch_snapshot(394), "network")


NOT_FOUND_BODY = {
    "data": {"repository": {"pullRequest": None}},
    "errors": [{
        "type": "NOT_FOUND",
        "path": ["repository", "pullRequest"],
        "message": "Could not resolve to a PullRequest with the number of 99999.",
    }],
}


@pytest.mark.parametrize("rc", [0, 1])
def test_fetch_reads_not_found_from_graphql_errors(pr_wait, fake_gh, rc):
    fake_gh.answer(NOT_FOUND_BODY, rc=rc, stderr=STDERR_MARK)
    assert_failure(pr_wait, pr_wait.fetch_snapshot(99999), "not_found")


def test_fetch_other_graphql_errors_are_parse(pr_wait, fake_gh):
    body = fixture("merged")
    body["errors"] = [{"type": "FORBIDDEN", "message": HOSTILE}]
    fake_gh.answer(body)
    assert_failure(pr_wait, pr_wait.fetch_snapshot(394), "parse")


@pytest.mark.parametrize("stdout", [
    "",
    "not json",
    "{\"data\": ",
    "[]",
    "null",
    "{\"data\": {\"repository\": {\"pullRequest\": null}}}",
    "{\"data\": {\"repository\": null}}",
    "{\"data\": {\"repository\": {\"pullRequest\": {\"state\": \"OPEN\"}}}}",
])
def test_fetch_malformed_answer_is_parse(pr_wait, fake_gh, stdout):
    fake_gh.answer(stdout)
    assert_failure(pr_wait, pr_wait.fetch_snapshot(394), "parse")


def test_fetch_call_that_outlasts_the_timeout_is_network(pr_wait, fake_gh, monkeypatch):
    monkeypatch.setattr(pr_wait, "GH_TIMEOUT_S", 0.5)
    fake_gh.answer(fixture("merged"), sleep=5, stderr=STDERR_MARK)
    started = time.monotonic()
    result = pr_wait.fetch_snapshot(394)
    assert time.monotonic() - started < 4
    assert_failure(pr_wait, result, "network")


def test_default_per_call_timeout_is_twenty_seconds(pr_wait):
    assert pr_wait.GH_TIMEOUT_S == 20


def test_fetch_without_gh_is_no_gh(pr_wait, no_gh):
    assert_failure(pr_wait, pr_wait.fetch_snapshot(394), "no_gh")


@pytest.mark.parametrize("number", [0, -1, 10_000_000, "394", "@/etc/passwd", None, True, 3.0])
def test_fetch_refuses_anything_but_a_pull_request_number(pr_wait, fake_gh, number):
    assert_failure(pr_wait, pr_wait.fetch_snapshot(number), "usage")
    assert fake_gh.calls == []


# --- resolve_number ----------------------------------------------------------

@pytest.mark.parametrize("stdout", ["396\n", "396"])
def test_resolve_number_asks_gh_for_the_branch_pull_request(pr_wait, fake_gh, stdout):
    fake_gh.answer(stdout)
    number = pr_wait.resolve_number()
    assert number == 396 and type(number) is int
    assert fake_gh.calls == [RESOLVE_ARGV]


RESOLVE_FAILURES = [
    ("no pull requests found for branch \"feature/x\"", "no_pr"),
    ("MiYo GitHub: the broker is locked", "auth"),
    ("HTTP 401: Bad credentials (https://api.github.com/graphql)", "auth"),
    ("HTTP 403: Resource not accessible by integration", "auth"),
    ("HTTP 403: API rate limit exceeded", "rate_limited"),
    ("could not determine current branch", "network"),
    ("", "network"),
]


@pytest.mark.parametrize("stderr,reason", RESOLVE_FAILURES)
def test_resolve_number_maps_a_failed_call_to_a_reason(pr_wait, fake_gh, stderr, reason):
    fake_gh.fail(stderr)
    assert_failure(pr_wait, pr_wait.resolve_number(), reason)


@pytest.mark.parametrize("stdout", ["", "\n", "abc", "0", "-3", "12345678", "3 4", "1.5",
                                    "{\"number\": 396}", "[396]",
                                    HOSTILE])
def test_resolve_number_unreadable_answer_is_parse(pr_wait, fake_gh, stdout):
    fake_gh.answer(stdout)
    assert_failure(pr_wait, pr_wait.resolve_number(), "parse")


def test_resolve_number_without_gh_is_no_gh(pr_wait, no_gh):
    assert_failure(pr_wait, pr_wait.resolve_number(), "no_gh")


def test_resolve_number_call_that_outlasts_the_timeout_is_network(pr_wait, fake_gh, monkeypatch):
    monkeypatch.setattr(pr_wait, "GH_TIMEOUT_S", 0.5)
    fake_gh.answer("396\n", sleep=5)
    assert_failure(pr_wait, pr_wait.resolve_number(), "network")


# --- read-only ---------------------------------------------------------------

def test_no_number_resolves_then_reads_with_two_read_only_calls(pr_wait, fake_gh):
    fake_gh.answer("396\n")
    fake_gh.answer(fixture("merged"))
    number = pr_wait.resolve_number()
    result = pr_wait.fetch_snapshot(number)
    assert pr_wait.classify(result).outcome == "merged"
    first, second = fake_gh.calls
    assert first == RESOLVE_ARGV
    assert second[:2] == ["api", "graphql"] and "n=396" in second
    assert not any("mutation" in word for argv in fake_gh.calls for word in argv)


def test_gh_is_run_without_a_shell_and_without_stdin(pr_wait, fake_gh, monkeypatch):
    seen = {}
    real_run = pr_wait.subprocess.run

    def spy(argv, **kwargs):
        seen["argv"], seen["kwargs"] = argv, kwargs
        return real_run(argv, **kwargs)

    monkeypatch.setattr(pr_wait.subprocess, "run", spy)
    fake_gh.answer(fixture("merged"))
    pr_wait.fetch_snapshot(394)
    assert seen["argv"][0] == "gh"
    assert not seen["kwargs"].get("shell")
    assert seen["kwargs"].get("stdin") == pr_wait.subprocess.DEVNULL

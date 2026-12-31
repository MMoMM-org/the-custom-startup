"""pr_wait.py — wait on a pull request until something needs the session (spec 032, #395).

This module holds the pure core: one GraphQL answer becomes a Snapshot, and one Snapshot
becomes a Result. No I/O happens here.

  parse_snapshot(answer) -> Snapshot   raises ParseError on a missing or wrongly typed field
  classify(snapshot)     -> Result     first match wins: merged, closed, changes requested
                                       on the head, required check failed, conflict,
                                       auto-merge off, otherwise keep waiting

Text from the pull request (logins, check names) is kept only as a comparison key. It never
reaches a Result or a ParseError message.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, List, Optional

_PR_STATES = frozenset({"OPEN", "CLOSED", "MERGED"})
_MERGEABLE_STATES = frozenset({"MERGEABLE", "CONFLICTING", "UNKNOWN"})
_REVIEW_DECISIONS = frozenset({"APPROVED", "CHANGES_REQUESTED", "REVIEW_REQUIRED"})
_REVIEW_STATES = frozenset({"APPROVED", "CHANGES_REQUESTED", "COMMENTED", "DISMISSED", "PENDING"})
_CHECK_RUN_STATUSES = frozenset({"QUEUED", "IN_PROGRESS", "COMPLETED", "WAITING", "PENDING", "REQUESTED"})
_CHECK_RUN_CONCLUSIONS = frozenset({
    "ACTION_REQUIRED", "CANCELLED", "FAILURE", "NEUTRAL", "SKIPPED", "STALE",
    "STARTUP_FAILURE", "SUCCESS", "TIMED_OUT",
})
_STATUS_CONTEXT_STATES = frozenset({"ERROR", "EXPECTED", "FAILURE", "PENDING", "SUCCESS"})
_STATUS_CONTEXT_PENDING = frozenset({"EXPECTED", "PENDING"})

_FAILING = frozenset({"FAILURE", "TIMED_OUT", "CANCELLED", "STARTUP_FAILURE", "ACTION_REQUIRED", "ERROR"})

_SHA40 = re.compile(r"[0-9a-f]{40}")

# Ranks for "worst result wins" among copies of one check.
_RANK_PASSED, _RANK_PENDING, _RANK_FAILED = 0, 1, 2


class ParseError(ValueError):
    """The answer is not the shape the query asks for. Never an outcome."""


@dataclass(frozen=True)
class Review:
    author_key: str               # compared, never printed
    state: str
    commit_oid: Optional[str]     # None when GitHub no longer has the reviewed commit


@dataclass(frozen=True)
class Check:
    name_key: str                 # compared, never printed
    kind: str                     # CheckRun | StatusContext
    status: str                   # CheckRun: its status; StatusContext: its state
    conclusion: Optional[str]     # CheckRun only
    required: bool

    @property
    def done(self) -> bool:
        if self.kind == "CheckRun":
            return self.status == "COMPLETED" and self.conclusion is not None
        return self.status not in _STATUS_CONTEXT_PENDING

    @property
    def result(self) -> Optional[str]:
        """The final word of a finished check, None while it is pending."""
        if not self.done:
            return None
        return self.conclusion if self.kind == "CheckRun" else self.status

    @property
    def failed(self) -> bool:
        return self.result in _FAILING


@dataclass(frozen=True)
class Snapshot:
    state: str
    head: str
    is_draft: bool
    mergeable: str
    merge_state: str              # mergeStateStatus, used only for DIRTY
    auto_merge_armed: bool
    review_decision: Optional[str]
    latest_reviews: List[Review]
    checks: List[Check]           # head commit only; one per (kind, name, required), worst kept


@dataclass(frozen=True)
class Result:
    outcome: Optional[str]        # None: keep polling
    waiting_on: str               # none | review | checks | merge
    failed_required: int = 0
    failed_other: int = 0
    reason: str = "none"


# ---------------------------------------------------------------------------
# classify
# ---------------------------------------------------------------------------

def classify(s: Snapshot) -> Result:
    if s.state == "MERGED":
        return Result("merged", "none")
    if s.state == "CLOSED":
        return Result("closed", "none")

    failed_required = sum(1 for c in s.checks if c.required and c.failed)
    failed_other = sum(1 for c in s.checks if not c.required and c.failed)

    on_head = [r for r in s.latest_reviews if r.commit_oid == s.head]
    if any(r.state == "CHANGES_REQUESTED" for r in on_head):
        return Result("changes_requested", "none", failed_required, failed_other)
    if failed_required:
        return Result("check_failed", "none", failed_required, failed_other)
    if s.mergeable == "CONFLICTING" or s.merge_state == "DIRTY":
        return Result("conflict", "none", 0, failed_other)

    # No checks at all is a head whose workflows have not started, not a pass.
    checks_done = bool(s.checks) and all(c.done for c in s.checks if c.required)
    approved = s.review_decision is None or any(r.state == "APPROVED" for r in on_head)
    if checks_done and (s.is_draft or (approved and not s.auto_merge_armed)):
        return Result("auto_merge_off", "none", 0, failed_other)

    if not checks_done:
        waiting_on = "checks"
    elif not approved:
        waiting_on = "review"
    else:
        waiting_on = "merge"
    return Result(None, waiting_on, 0, failed_other)


# ---------------------------------------------------------------------------
# parse_snapshot
# ---------------------------------------------------------------------------

def parse_snapshot(answer: Any) -> Snapshot:
    pr = _field(_field(_field(answer, "data", dict), "repository", dict), "pullRequest", dict)
    head = _sha(_field(pr, "headRefOid", str), "headRefOid")
    return Snapshot(
        state=_word(pr, "state", _PR_STATES),
        head=head,
        is_draft=_field(pr, "isDraft", bool),
        mergeable=_word(pr, "mergeable", _MERGEABLE_STATES),
        merge_state=_field(pr, "mergeStateStatus", str),
        auto_merge_armed=_field(pr, "autoMergeRequest", dict, nullable=True) is not None,
        review_decision=_word(pr, "reviewDecision", _REVIEW_DECISIONS, nullable=True),
        latest_reviews=[_review(node) for node in _nodes(pr, "latestReviews")],
        checks=_head_checks(pr, head),
    )


def _field(obj: Any, key: str, kind: type, nullable: bool = False) -> Any:
    """obj[key] if it is present and of `kind`; the message names the key only."""
    if not isinstance(obj, dict) or key not in obj:
        raise ParseError("missing field: " + key)
    value = obj[key]
    if value is None and nullable:
        return None
    if not isinstance(value, kind):
        raise ParseError("wrong type: " + key)
    return value


def _word(obj: Any, key: str, allowed: frozenset, nullable: bool = False) -> Optional[str]:
    value = _field(obj, key, str, nullable)
    if value is not None and value not in allowed:
        raise ParseError("unexpected value: " + key)
    return value


def _sha(value: str, key: str) -> str:
    if not _SHA40.fullmatch(value):
        raise ParseError("not a commit id: " + key)
    return value


def _nodes(obj: Any, key: str) -> list:
    return _field(_field(obj, key, dict), "nodes", list)


def _review(node: Any) -> Review:
    author = _field(node, "author", dict, nullable=True)   # null: a deleted account
    commit = _field(node, "commit", dict, nullable=True)
    return Review(
        author_key=_field(author, "login", str) if author is not None else "",
        state=_word(node, "state", _REVIEW_STATES),
        commit_oid=_sha(_field(commit, "oid", str), "review commit") if commit is not None else None,
    )


def _head_checks(pr: dict, head: str) -> List[Check]:
    commit_nodes = _nodes(pr, "commits")
    if not commit_nodes:
        return []
    commit = _field(commit_nodes[0], "commit", dict)
    oid = _sha(_field(commit, "oid", str), "commit oid")
    rollup = _field(commit, "statusCheckRollup", dict, nullable=True)
    if rollup is None:
        return []
    checks = [_check(node) for node in _nodes(rollup, "contexts")]
    # A rollup of another commit says nothing about the head.
    return _dedupe(checks) if oid == head else []


def _check(node: Any) -> Check:
    kind = _field(node, "__typename", str)
    if kind == "CheckRun":
        return Check(
            name_key=_field(node, "name", str),
            kind=kind,
            status=_word(node, "status", _CHECK_RUN_STATUSES),
            conclusion=_word(node, "conclusion", _CHECK_RUN_CONCLUSIONS, nullable=True),
            required=_field(node, "isRequired", bool),
        )
    if kind == "StatusContext":
        return Check(
            name_key=_field(node, "context", str),
            kind=kind,
            status=_word(node, "state", _STATUS_CONTEXT_STATES),
            conclusion=None,
            # The query does not ask a status for isRequired; without it the status counts
            # as required, so its failure ends the wait instead of running into the timeout.
            required=_field(node, "isRequired", bool) if "isRequired" in node else True,
        )
    raise ParseError("unexpected value: __typename")


def _rank(check: Check) -> int:
    if not check.done:
        return _RANK_PENDING
    return _RANK_FAILED if check.failed else _RANK_PASSED


def _dedupe(checks: List[Check]) -> List[Check]:
    """One check per (kind, name, required): the worst result wins.

    A required and a non-required copy of one name stay apart, so a failure of the
    non-required copy never counts as a required failure.
    """
    kept = {}
    for check in checks:
        key = (check.kind, check.name_key, check.required)
        other = kept.get(key)
        if other is None or _rank(check) > _rank(other):
            kept[key] = check
    return list(kept.values())

#!/usr/bin/env python3
"""pr_wait.py — wait on a pull request until something needs the session (spec 032, #395).

  pr_wait.py [<number>] [--timeout S] [--interval S]

  number      1..9999999; without it, the pull request of the current branch
  --timeout   60..14400 seconds, default 2700
  --interval  10..300 seconds, default 30

Prints exactly one line on stdout:

  OUTCOME=<outcome> pr=<n> head=<sha40|none> waiting_on=<w> failed_required=<n>
  failed_other=<n> polls=<n> reason=<r>                       (one line, single spaces)

  exit 0   merged | closed | changes_requested | check_failed | conflict | auto_merge_off
  exit 2   timeout: nothing happened before the deadline; waiting_on says what was pending
  exit 3   unknown: the pull request could not be read; reason says why
  exit 64  unknown reason=usage: bad arguments, gh was not called

pr is 0 until the number is known (usage errors, an unresolved branch). polls counts the
reads attempted, failed ones included. On timeout and unknown, head and waiting_on are
those of the last read that worked, or none. stderr carries nothing but
"pr_wait: still waiting (<w>), poll <n>" on every fifth poll.

A read that fails is never an outcome. no_gh, auth, not_found and no_pr end the wait at
once; network, rate_limited and parse are tried again after 5 s and 10 s, and the third
failure in a row ends it. A deadline reached while reads fail is unknown, not timeout.
The last read starts no later than the deadline, so a run lasts at most the timeout plus
one gh call.

The pure core: one GraphQL answer becomes a Snapshot, and one Snapshot becomes a Result.

  parse_snapshot(answer) -> Snapshot   raises ParseError on a missing or wrongly typed field
  classify(snapshot)     -> Result     first match wins: merged, closed, changes requested
                                       on the head, required check failed, conflict,
                                       auto-merge off, otherwise keep waiting

Reading, through gh and read-only (`gh pr view --json number` and `gh api graphql`, nothing
else). Neither function raises or retries; what cannot be read is a Failure with a reason.

  resolve_number()       -> int | Failure        the pull request of the current branch
  fetch_snapshot(number) -> Snapshot | Failure   one query, one Snapshot

Text from the pull request (logins, check names) is kept only as a comparison key. It never
reaches a Result or a ParseError message. What gh writes to stderr chooses a Failure's
reason and is then dropped.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Any, Callable, List, NamedTuple, Optional, Sequence, Tuple, Union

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
_PR_NUMBER = re.compile(r"[1-9][0-9]{0,6}")
_NOT_FOUND_MARKS = ("Could not resolve to a PullRequest", "Could not resolve to a Repository")
_NO_PR_MARKS = ("no pull requests found", "could not determine current branch")

GH_TIMEOUT_S = 20                 # per gh call; read at call time

DEFAULT_TIMEOUT_S = 2700
DEFAULT_INTERVAL_S = 30
_LIMITS = {"--timeout": (60, 14400), "--interval": (10, 300)}
_SECONDS = re.compile(r"[0-9]{1,5}")

RETRY = frozenset({"network", "rate_limited", "parse"})    # every other reason stops at once
MAX_FAILURES_IN_A_ROW = 3
BACKOFF_S = (5, 10)               # after the first and the second failure in a row
PROGRESS_EVERY = 5                # polls

EXIT_OUTCOME, EXIT_TIMEOUT, EXIT_UNKNOWN, EXIT_USAGE = 0, 2, 3, 64

_REAL_OUTCOMES = frozenset({
    "merged", "closed", "changes_requested", "check_failed", "conflict", "auto_merge_off",
})
_WAITING_ON = frozenset({"none", "review", "checks", "merge"})
_FAILURE_REASONS = frozenset({
    "no_gh", "auth", "rate_limited", "network", "not_found", "no_pr", "parse", "usage",
})
_NO_HEAD = "none"
_UNPRINTABLE_LINE = (
    "OUTCOME=unknown pr=0 head=none waiting_on=none failed_required=0 failed_other=0"
    " polls=0 reason=parse"
)

QUERY = """\
query($owner: String!, $name: String!, $n: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $n) {
      state isDraft
      reviewDecision mergeable mergeStateStatus
      headRefOid
      autoMergeRequest { enabledAt }
      latestReviews(first: 20) { nodes { author { login } state commit { oid } } }
      commits(last: 1) { nodes { commit { oid
        statusCheckRollup {
          contexts(first: 100) { nodes {
            __typename
            ... on CheckRun { name status conclusion isRequired(pullRequestNumber: $n) }
            ... on StatusContext { context state isRequired(pullRequestNumber: $n) }
          } } } } } }
    }
  }
}
"""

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
class Failure:
    """The pull request could not be read. Never an outcome."""
    # no_gh | auth | rate_limited | network | not_found | no_pr | parse | usage
    reason: str


@dataclass(frozen=True)
class Result:
    outcome: Optional[str]        # None: keep polling
    waiting_on: str               # none | review | checks | merge
    failed_required: int = 0
    failed_other: int = 0
    reason: str = "none"

    def line(self, pr: int, head: str, polls: int) -> str:
        """The one output line; the fixed unknown/parse line unless every field fits its grammar."""
        if not self._printable(pr, head, polls):
            return _UNPRINTABLE_LINE
        return (
            "OUTCOME={} pr={} head={} waiting_on={} failed_required={} failed_other={}"
            " polls={} reason={}"
        ).format(self.outcome, pr, head, self.waiting_on, self.failed_required,
                 self.failed_other, polls, self.reason)

    def _printable(self, pr: int, head: str, polls: int) -> bool:
        # isinstance first: a set lookup on an unhashable value would raise.
        if not all(isinstance(word, str) for word in (self.outcome, self.waiting_on, self.reason, head)):
            return False
        if self.outcome == "unknown":
            reason_fits = self.reason in _FAILURE_REASONS
        else:
            reason_fits = self.reason == "none" and (self.outcome in _REAL_OUTCOMES or self.outcome == "timeout")
        return (
            reason_fits
            and self.waiting_on in _WAITING_ON
            and (head == _NO_HEAD or _SHA40.fullmatch(head) is not None)
            and _is_count(pr) and pr <= 9999999
            and _is_count(self.failed_required)
            and _is_count(self.failed_other)
            and _is_count(polls)
        )


def _is_count(value: Any) -> bool:
    return type(value) is int and value >= 0      # type(): True is an int, and not a count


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


# ---------------------------------------------------------------------------
# reading through gh
# ---------------------------------------------------------------------------

class _GhRun(NamedTuple):
    rc: int                       # non-zero also when gh timed out or is missing
    stdout: str
    stderr: str                   # inspected by _failure_reason only; never stored or returned
    timed_out: bool = False
    missing: bool = False


def _run_gh(args: List[str]) -> _GhRun:
    """Run gh with args. Never raises."""
    try:
        done = subprocess.run(
            ["gh"] + args,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=GH_TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return _GhRun(1, "", "", timed_out=True)
    except (OSError, ValueError):
        # Not installed, not executable, or an argument the OS refuses: no usable gh.
        return _GhRun(1, "", "", missing=True)
    return _GhRun(done.returncode, done.stdout, done.stderr)


def _failure_reason(run: _GhRun) -> str:
    """Why a gh call failed. Order matters: a rate limit is also an HTTP 403."""
    if run.missing:
        return "no_gh"
    if run.timed_out:
        return "network"
    stderr = run.stderr
    if "MiYo GitHub:" in stderr:
        return "auth"
    if "HTTP 401" in stderr:
        return "auth"
    if "rate limit" in stderr.lower():
        return "rate_limited"
    if "HTTP 403" in stderr:
        return "auth"
    if any(mark in stderr for mark in _NOT_FOUND_MARKS):
        return "not_found"
    if any(mark in stderr for mark in _NO_PR_MARKS):      # the second: a detached HEAD
        return "no_pr"
    return "network"


def resolve_number() -> Union[int, Failure]:
    """The number of the current branch's pull request."""
    run = _run_gh(["pr", "view", "--json", "number", "-q", ".number"])
    if run.rc != 0:
        return Failure(_failure_reason(run))
    text = run.stdout.strip()
    if not _PR_NUMBER.fullmatch(text):
        return Failure("parse")
    return int(text)


def fetch_snapshot(number: int) -> Union[Snapshot, Failure]:
    """One read of pull request `number` in the current repository."""
    if type(number) is not int or not _PR_NUMBER.fullmatch(str(number)):
        return Failure("usage")       # also keeps gh's `-F n=@file` form out of reach
    run = _run_gh([
        "api", "graphql",
        "-F", "owner={owner}",        # gh fills {owner} and {repo} from the current repository
        "-F", "name={repo}",
        "-F", "n=" + str(number),
        "-f", "query=" + QUERY,
    ])
    answer = _json(run.stdout)
    if _names_missing_pull_request(answer):
        return Failure("not_found")
    if run.rc != 0:
        return Failure(_failure_reason(run))
    if isinstance(answer, dict) and answer.get("errors"):
        return Failure("parse")
    try:
        return parse_snapshot(answer)
    except ParseError:
        return Failure("parse")


def _json(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        return None


def _names_missing_pull_request(answer: Any) -> bool:
    """gh prints the GraphQL answer on stdout even when its `errors` make it exit non-zero."""
    errors = answer.get("errors") if isinstance(answer, dict) else None
    if not isinstance(errors, list):
        return False
    for error in errors:
        message = error.get("message") if isinstance(error, dict) else None
        if isinstance(message, str) and any(mark in message for mark in _NOT_FOUND_MARKS):
            return True
    return False


# ---------------------------------------------------------------------------
# the command
# ---------------------------------------------------------------------------

class _Args(NamedTuple):
    number: Optional[int]         # None: the pull request of the current branch
    timeout: int
    interval: int


def _parse_args(argv: Sequence[str]) -> Optional[_Args]:
    """The arguments, or None when they are not `[<number>] [--timeout S] [--interval S]`."""
    number = None
    seconds = {}
    words = list(argv)
    while words:
        word = words.pop(0)
        flag, equals, value = word.partition("=")
        if flag in _LIMITS:
            if not equals:
                if not words:
                    return None
                value = words.pop(0)
            low, high = _LIMITS[flag]
            if flag in seconds or not _SECONDS.fullmatch(value) or not low <= int(value) <= high:
                return None
            seconds[flag] = int(value)
        elif number is None and _PR_NUMBER.fullmatch(word):
            number = int(word)
        else:
            return None
    return _Args(number, seconds.get("--timeout", DEFAULT_TIMEOUT_S),
                 seconds.get("--interval", DEFAULT_INTERVAL_S))


def _report(result: Result, pr: int, head: str, polls: int) -> int:
    """Print the line and give the exit code that belongs to what was printed."""
    line = result.line(pr, head, polls)
    print(line, flush=True)
    if line == _UNPRINTABLE_LINE:
        return EXIT_UNKNOWN
    if result.reason == "usage":
        return EXIT_USAGE
    if result.outcome == "unknown":
        return EXIT_UNKNOWN
    return EXIT_TIMEOUT if result.outcome == "timeout" else EXIT_OUTCOME


def _wait(args: _Args, sleep: Callable[[float], None], clock: Callable[[], float]) -> int:
    deadline = clock() + args.timeout
    number = args.number
    head, waiting_on, failed_other = _NO_HEAD, "none", 0     # of the last read that worked
    polls = failures = 0

    while True:
        if number is None:
            read = resolve_number()
        else:
            polls += 1
            read = fetch_snapshot(number)

        if isinstance(read, Failure):
            failures += 1
            if read.reason not in RETRY or failures >= MAX_FAILURES_IN_A_ROW:
                break
            pause = BACKOFF_S[failures - 1]
        else:
            failures = 0
            if number is None:
                number = read
                pause = 0             # read it now, unless resolving used up the time
            else:
                result = classify(read)
                head, waiting_on, failed_other = read.head, result.waiting_on, result.failed_other
                if result.outcome is not None:
                    return _report(result, number, head, polls)
                if polls % PROGRESS_EVERY == 0 and waiting_on in _WAITING_ON:
                    print("pr_wait: still waiting ({}), poll {}".format(waiting_on, polls),
                          file=sys.stderr, flush=True)
                pause = args.interval

        left = deadline - clock()
        if left <= 0:
            if failures:
                break
            return _report(Result("timeout", waiting_on, 0, failed_other), number or 0, head, polls)
        if pause:
            sleep(min(pause, left))

    return _report(Result("unknown", waiting_on, 0, failed_other, read.reason),
                   number or 0, head, polls)


def main(argv: Sequence[str],
         sleep: Callable[[float], None] = time.sleep,
         clock: Callable[[], float] = time.monotonic) -> int:
    try:
        args = _parse_args(argv)
        if args is None:
            return _report(Result("unknown", "none", reason="usage"), 0, _NO_HEAD, 0)
        return _wait(args, sleep, clock)
    except Exception:             # whatever it is, its text may come from the pull request
        print(_UNPRINTABLE_LINE, flush=True)
        return EXIT_UNKNOWN


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

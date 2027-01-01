"""Round state, finding ids, rejections and the texts built from them (spec 033, C3).

The state lives in a self-ignoring folder at the worktree root (ADR-5):
`<root>/.tcs-pre-pr-review/` holds a `.gitignore` with `*`, so nothing in it is
ever tracked, staged, shown by `git status` or part of the reviewed diff. It is
keyed by branch and base; `state.json` is written atomically (temp file in the
same folder, then `os.replace`).

Also here: the reviewer input of a round (the data between two lines of a
freshly drawn delimiter that the data itself does not contain), the finding ids
`R<n>-P<p>-<k>`, the candidates for a carried rejection (ADR-6: same path, line
missing on either side or at most 20 apart, no title comparison), and the
wording of the PR-description block, which never calls a self-review an
approval. The synthetic findings `R<n>-LIMIT` and `R<n>-P<p>-VERDICT` are never
stored: `verdict.py` computes them from the round. Standard library only.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .paths import ChangedEntry, escape_field, escape_path
from .verdict import (
    Finding,
    PassResult,
    Rejection,
    RoundInput,
    is_usable,
    limit_finding,
    open_findings,
    round_verdict,
    verdict_finding,
)

__all__ = [
    "CANDIDATE_LINE_DISTANCE", "DELIMITER_DRAWS", "ROUND_LIMIT", "ROUTES", "STATE_DIR_NAME", "TEST_RESULTS",
    "YOLO_TARGET",
    "ReviewState", "Round", "StateError", "assign_ids", "atomic_write", "build_input", "candidates",
    "choose_delimiter", "draw_token", "load", "one_line", "prepare_dir", "remove_dir", "round_findings",
    "quoted", "save", "skipped_text",
    "state_dir", "summary_text", "yolo_entries",
]

STATE_DIR_NAME = ".tcs-pre-pr-review"
STATE_FILE = "state.json"
STATE_VERSION = 1
ROUND_LIMIT = 3
DELIMITER_DRAWS = 5
CANDIDATE_LINE_DISTANCE = 20
ROUTES = ("incremental", "direct", "finish-branch")
TEST_RESULTS = ("pass", "fail", "not_run")

STILL_DECIDES = "the PR reviewer still decides"


class StateError(RuntimeError):
    """The state folder or its file is missing, unusable or out of shape."""


# ---------------------------------------------------------------------------
# Data


@dataclass
class Round:
    n: int
    head: str
    input_sha256: str
    pass2: bool
    pass2_paths: list[str] = field(default_factory=list)
    unreviewable: str | None = None
    tests: str = "not_run"
    passes: dict[str, PassResult] = field(default_factory=dict)
    verdict: str | None = None
    extended: bool = False  # a round beyond the limit, granted by the owner (--extend)

    def to_input(self) -> RoundInput:
        return RoundInput(n=self.n, pass2=self.pass2, passes=dict(self.passes), unreviewable=self.unreviewable)

    def dispatched(self) -> list[str]:
        return ["1", "2"] if self.pass2 else ["1"]

    def is_complete(self) -> bool:
        """Every dispatched pass is usable (valid, with a known verdict): the
        round can reach a verdict, so it counts toward the limit."""
        return all(is_usable(self.passes.get(key)) for key in self.dispatched())

    def to_dict(self) -> dict:
        return {
            "n": self.n, "head": self.head, "input_sha256": self.input_sha256,
            "pass2": self.pass2, "pass2_paths": list(self.pass2_paths), "unreviewable": self.unreviewable,
            "tests": self.tests, "passes": {k: v.to_dict() for k, v in self.passes.items()},
            "verdict": self.verdict, "extended": self.extended,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Round:
        return cls(
            n=data["n"], head=data["head"], input_sha256=data["input_sha256"], pass2=data["pass2"],
            pass2_paths=list(data.get("pass2_paths", [])), unreviewable=data.get("unreviewable"),
            tests=data.get("tests", "not_run"),
            passes={k: PassResult.from_dict(v) for k, v in data.get("passes", {}).items()},
            verdict=data.get("verdict"), extended=data.get("extended", False),
        )


@dataclass
class ReviewState:
    route: str
    branch: str
    default: str
    base: str
    config: dict = field(default_factory=dict)
    rounds: list[Round] = field(default_factory=list)
    rejections: list[Rejection] = field(default_factory=list)
    extended: int = 0
    version: int = STATE_VERSION

    def last_round(self) -> Round | None:
        return self.rounds[-1] if self.rounds else None

    def get_round(self, n: int) -> Round | None:
        return next((r for r in self.rounds if r.n == n), None)

    def rejection(self, finding_id: str) -> Rejection | None:
        return next((r for r in self.rejections if r.id == finding_id), None)

    def set_rejection(self, rejection: Rejection) -> None:
        self.rejections = [r for r in self.rejections if r.id != rejection.id] + [rejection]

    def finding_index(self) -> dict[str, tuple[Finding, int]]:
        """Every finding id of every round, synthetic ones included, with its round."""
        index: dict[str, tuple[Finding, int]] = {}
        for rnd in self.rounds:
            for finding in round_findings(rnd):
                index[finding.id] = (finding, rnd.n)
        return index

    def to_dict(self) -> dict:
        return {
            "version": self.version, "route": self.route, "branch": self.branch, "default": self.default,
            "base": self.base, "config": dict(self.config), "rounds": [r.to_dict() for r in self.rounds],
            "rejections": [r.to_dict() for r in self.rejections], "extended": self.extended,
        }

    @classmethod
    def from_dict(cls, data: dict) -> ReviewState:
        if not isinstance(data, dict) or data.get("version") != STATE_VERSION:
            raise StateError("state: unknown version")
        try:
            return cls(
                route=data["route"], branch=data["branch"], default=data["default"], base=data["base"],
                config=dict(data.get("config", {})),
                rounds=[Round.from_dict(r) for r in data.get("rounds", [])],
                rejections=[Rejection.from_dict(r) for r in data.get("rejections", [])],
                extended=int(data.get("extended", 0)),
            )
        except (KeyError, TypeError, ValueError, AttributeError):
            raise StateError("state: malformed") from None


# ---------------------------------------------------------------------------
# The folder


def state_dir(root) -> Path:
    return Path(root) / STATE_DIR_NAME


def _check_dir(folder: Path) -> None:
    # A branch could commit a symlink or a file under this name; never write through it.
    if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
        raise StateError("state: folder is not a plain directory")


def prepare_dir(root, reset: bool) -> Path:
    """Create the folder with its `.gitignore`; with `reset`, remove everything else in it."""
    folder = state_dir(root)
    _check_dir(folder)
    folder.mkdir(exist_ok=True)
    if reset:
        for child in folder.iterdir():
            if child.name == ".gitignore":
                continue
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()
    atomic_write(folder / ".gitignore", "*\n")
    return folder


def remove_dir(root) -> bool:
    folder = state_dir(root)
    if folder.is_symlink() or folder.is_file():
        raise StateError("state: folder is not a plain directory")
    if not folder.exists():
        return False
    shutil.rmtree(folder)
    return True


def atomic_write(target: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".tmp-", suffix=".part")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", errors="surrogateescape", newline="") as handle:
            handle.write(text)
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def load(root) -> ReviewState | None:
    """The state, or None when there is none. Raises StateError when it is unusable."""
    folder = state_dir(root)
    _check_dir(folder)
    path = folder / STATE_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError):
        raise StateError("state: unreadable") from None
    try:
        data = json.loads(text)
    except ValueError:
        raise StateError("state: not JSON") from None
    return ReviewState.from_dict(data)


def save(root, state: ReviewState) -> None:
    folder = state_dir(root)
    _check_dir(folder)
    # ASCII: a path undecodable as UTF-8 holds lone surrogates, which only the \u escape survives.
    atomic_write(folder / STATE_FILE, json.dumps(state.to_dict(), indent=2, ensure_ascii=True) + "\n")


# ---------------------------------------------------------------------------
# The reviewer input


def draw_token() -> str:
    return "UNTRUSTED-" + secrets.token_hex(16)


def choose_delimiter(data: list[str], attempts: int = DELIMITER_DRAWS) -> str | None:
    """A token that occurs in none of `data`, or None after `attempts` draws.
    `draw_token` is looked up at call time so a test can replace it."""
    for _ in range(attempts):
        token = draw_token()
        if not any(token in item for item in data):
            return token
    return None


def file_list(entries: list[ChangedEntry]) -> str:
    return "\n".join(f"- {e.status} {e.old_mode} {e.new_mode} {escape_path(e.path)}" for e in entries)


def build_input(token: str, title: str, body: str, base: str, head: str, files: str, diff: str) -> str:
    """The layout of round-<N>.input.md (SDD C2 brief)."""
    parts = [
        f"{token} BEGIN",
        "## Change",
        "",
        f"Title: {title.strip()}",
        f"Base: {base}",
        f"Head: {head}",
        "",
        "### Description",
        "",
        body.strip("\n"),
        "",
        "### Changed files (status, old mode, new mode, path)",
        "",
        files,
        "",
        "## Diff",
        "",
        diff.rstrip("\n"),
        f"{token} END",
    ]
    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------------------
# Findings and rejections


def assign_ids(result: PassResult, n: int, pass_key: str) -> None:
    for k, finding in enumerate(result.findings, start=1):
        finding.id = f"R{n}-P{pass_key}-{k}"


def round_findings(rnd: Round) -> list[Finding]:
    """The findings of the dispatched passes plus the synthetic ones, in order."""
    found: list[Finding] = []
    rin = rnd.to_input()
    for key in rnd.dispatched():
        if key in rnd.passes:
            found.extend(rnd.passes[key].findings)
            synthetic = verdict_finding(rin, key)
            if synthetic is not None:
                found.append(synthetic)
    limit = limit_finding(rin)
    if limit is not None:
        found.append(limit)
    return found


def _near(a: int | None, b: int | None) -> bool:
    return a is None or b is None or abs(a - b) <= CANDIDATE_LINE_DISTANCE


def candidates(state: ReviewState, n: int, findings: list[Finding]) -> list[tuple[str, str]]:
    """(new id, earlier id) for every finding above info and every rejection of
    an earlier round on the same path whose line is missing or within 20."""
    index = state.finding_index()
    earlier = []
    for rejection in state.rejections:
        if rejection.round >= n or not rejection.reason.strip() or rejection.id not in index:
            continue
        earlier.append((rejection.id, index[rejection.id][0]))
    pairs = []
    for finding in findings:
        if finding.severity == "info":
            continue
        for earlier_id, old in earlier:
            if old.path == finding.path and _near(old.line, finding.line):
                pairs.append((finding.id, earlier_id))
    return pairs


def evaluate(state: ReviewState, rnd: Round) -> tuple[str, list[Finding]]:
    rin = rnd.to_input()
    return round_verdict(rin, state.rejections), open_findings(rin, state.rejections)


# ---------------------------------------------------------------------------
# Texts


def _where(finding: Finding) -> str:
    path = escape_path(finding.path)
    return f"{path}:{finding.line}" if finding.line is not None else path


def quoted(text: str) -> str:
    """Model-supplied text (a title, a reason) on one line in double quotes, a
    quote inside it as `\\"`: its words never read as the block's own."""
    return '"' + one_line(text).replace('"', '\\"') + '"'


def one_line(text: str, field: bool = False) -> str:
    """The text on one line, escaped; with `field`, also safe as the value of
    one field among several on a `key=value` line (`escape_field`)."""
    joined = " ".join(text.split("\n"))
    return escape_field(joined) if field else escape_path(joined)


def _why_unreviewed(rnd: Round) -> list[str]:
    reasons = []
    for key in rnd.dispatched():
        result = rnd.passes.get(key)
        if result is None:
            reasons.append(f"pass {key} was not recorded")
        elif not is_usable(result):
            error = f" ({one_line(result.error)})" if result.error else ""
            reasons.append(f"pass {key} returned no valid reply{error}")
    return reasons


def summary_text(state: ReviewState, yolo: bool = False, head: str | None = None) -> str:
    """The "Pre-PR review" block for the PR body. Never "approved" or "approval".
    With `head` (the current HEAD) differing from the last round's, the round
    no longer covers the code: the block says so and lists no findings."""
    rnd = state.last_round()
    lines = ["## Pre-PR review", ""]
    if rnd is None:
        lines += [f"Self-review did not complete: no round was run; {STILL_DECIDES}.", ""]
        return "\n".join(lines)
    if head is not None and head != rnd.head:
        lines += [f"Self-review did not complete: HEAD moved after round {rnd.n}. The PR reviewer still decides.",
                  "", f"- Rounds: {len(state.rounds)}", ""]
        return "\n".join(lines)

    verdict, open_ = evaluate(state, rnd)
    if verdict == "unreviewed":
        lines.append(f"Self-review did not complete: {'; '.join(_why_unreviewed(rnd))}. "
                     f"The PR reviewer still decides.")
    elif open_:
        lines.append(f"Self-review ended with open findings; {STILL_DECIDES}.")
    else:
        lines.append(f"Self-review before opening; {STILL_DECIDES}.")
    lines.append("")

    count = len(rnd.pass2_paths)
    noun = "path" if count == 1 else "paths"
    adversarial = f"yes, {count} executable {noun}" if rnd.pass2 else "no"
    extra = f"{state.extended} beyond the limit at the owner's request; " if state.extended else ""
    lines.append(f"- Rounds: {len(state.rounds)} ({extra}adversarial pass: {adversarial})")
    lines.append(f"- Tests in the last round: {rnd.tests.replace('_', ' ')}")
    if rnd.unreviewable:
        lines.append(f"- Not reviewable in full: {rnd.unreviewable}")

    if not open_:
        lines.append("- Open findings: none")
    else:
        lines.append("- Open findings (not fixed):" if yolo else "- Open findings:")
        mark = " (open, not fixed)" if yolo else ""
        for finding in open_:
            lines.append(f"  - {finding.id} {finding.severity} `{_where(finding)}` — "
                         f"{quoted(finding.title)}{mark}")

    index = state.finding_index()
    roots = [r for r in state.rejections if r.same_as is None]
    if roots:
        lines.append("- Rejected findings:")
        for rejection in roots:
            entry = index.get(rejection.id)
            if entry is None:
                continue
            finding = entry[0]
            carried = _carried_from(state, rejection.id)
            tail = "".join(f" (round {c.round}: same finding, same reason)" for c in carried)
            lines.append(f"  - {finding.id} `{_where(finding)}` — {quoted(finding.title)}: "
                         f"{quoted(rejection.reason)}{tail}")
    lines.append("")
    return "\n".join(lines)


def _carried_from(state: ReviewState, root_id: str) -> list[Rejection]:
    """The carried rejections whose chain leads back to `root_id`, in order."""
    chain, seen = [], {root_id}
    for rejection in state.rejections:
        if rejection.same_as in seen and rejection.id not in seen:
            chain.append(rejection)
            seen.add(rejection.id)
    return chain


def skipped_text(reason: str) -> str:
    return "\n".join([
        "## Pre-PR review",
        "",
        f"Pre-PR review did not run: {one_line(reason.strip())}. The PR reviewer still decides.",
        "",
    ])


YOLO_TARGET = "docs/ai/memory/troubleshooting.md"


def yolo_entries(state: ReviewState, today: str) -> list[str]:
    """One memory-add YOLO entry per open finding of the last round. Its
    Target is the memory file `memory-add --review-yolo` writes an accepted
    entry to (an open issue routes to troubleshooting); where the finding is
    goes in the entry text."""
    rnd = state.last_round()
    if rnd is None:
        return []
    _, open_ = evaluate(state, rnd)
    entries = []
    for finding in open_:
        entries.append(
            f"- [ ] **Target:** `{YOLO_TARGET}`\n"
            f"  Pre-PR review {finding.id} ({finding.severity}) at `{_where(finding)}` on branch "
            f"`{escape_path(state.branch)}` was open when the PR was opened: "
            f"{quoted(finding.title)} — {one_line(finding.detail)}\n"
            f"  *({today})*\n"
        )
    return entries

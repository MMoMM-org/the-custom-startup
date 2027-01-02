"""End-to-end check of the pre-PR review flow (spec 033, T3.3).

Why this exists: the CLI tests pin each command on its own; this file runs the
command sequence the skill prescribes (SKILL.md steps 2-7, reference/loop.md)
from `init` to `clear` in a temp repo with an `origin` remote, the way a
session runs it: replies written to `round-<N>-pass-<P>.json` in the state
folder before `record`, a fix commit between rounds, `reject` and `carry` on
the way, `verdict` again after a reject-only pass, `summary` appended to the
body, a push, `clear`. It checks what the owner and the PR reviewer later see:
the state, the reviewer input files, the verdicts, the summary block (never
calling the self-review an approval), the YOLO log entry, and that no state
file leaves the self-ignoring state folder or shows up in `git status`. The
three routes share this path (SDD Runtime View, Primary Flow); the fourth
scenario runs it in a linked worktree, whose root holds its own state.
"""

import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from test_pre_pr_review_cli import SCRIPT, STATE, Repo, _isolated_git, _make_repo, _values  # noqa: F401

TITLE = "feat(tool): add the retry helper\n"
BODY = "## Summary\n\nAdds a retry helper to the tool.\n"
TOOL = "\n".join(f"line{i} = {i}" for i in range(1, 61)) + "\n"


# --------------------------------------------------------------------------
# The session's moves


class Session:
    """One skill run: every script call from the worktree root, as SKILL.md writes it."""

    def __init__(self, repo: Repo, cwd: Path | None = None):
        self.repo = repo
        self.cwd = cwd or repo.root
        self.state_dir = repo.root / STATE

    def call(self, *args: str, expect: int = 0) -> subprocess.CompletedProcess:
        res = subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=self.cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
            text=True, timeout=120,
        )
        assert res.returncode == expect, f"{args}: exit {res.returncode}\n{res.stdout}{res.stderr}"
        return res

    def values(self, *args: str, expect: int = 0) -> dict:
        return _values(self.call(*args, expect=expect).stdout)

    def draft(self, title=TITLE, body=BODY):
        """Step 3: title and body with the Write tool into the state folder."""
        (self.state_dir / "title.txt").write_text(title, encoding="utf-8")
        (self.state_dir / "body.md").write_text(body, encoding="utf-8")

    def reply(self, n: int, pass_no: int, verdict: str, findings=()) -> dict:
        """Step 4.4: the reply verbatim to round-<N>-pass-<P>.json, then `record`."""
        path = self.state_dir / f"round-{n}-pass-{pass_no}.json"
        path.write_text(_reply_json(verdict, findings), encoding="utf-8")
        res = self.call("record", "--pass", str(pass_no), "--file", str(path))
        return {"values": _values(res.stdout), "findings": _finding_lines(res.stdout),
                "candidates": _candidate_lines(res.stdout)}

    def append_summary(self, *flags: str) -> str:
        """Step 7.1: `summary` appended to body.md."""
        text = self.call("summary", *flags).stdout
        body = self.state_dir / "body.md"
        body.write_text(body.read_text(encoding="utf-8").rstrip("\n") + "\n\n" + text, encoding="utf-8")
        return text

    def push(self):
        """Step 7.3: `git push -u origin <b>` (the fixture's origin is a bare repo; no gh)."""
        branch = self.repo.git("branch", "--show-current")
        self.repo.git("push", "-q", "-u", "origin", branch)
        assert self.repo.git("rev-parse", f"origin/{branch}") == self.repo.git("rev-parse", "HEAD")


def _reply_json(verdict, findings):
    return json.dumps({"verdict": verdict, "summary": "Reviewed the change.", "findings": list(findings)})


def _finding(severity, path, line, title, detail="Breaks the caller. Fix the guard."):
    item = {"severity": severity, "path": path, "title": title, "detail": detail}
    if line is not None:
        item["line"] = line
    return item


def _finding_lines(out: str) -> list[dict]:
    """`finding=` lines; the title is the last field and may hold spaces (an `=` in it is escaped)."""
    pattern = r"^finding=(\S+) severity=(\S+) path=(\S+) line=(\S+) title=(.*)$"
    keys = ("finding", "severity", "path", "line", "title")
    return [dict(zip(keys, m)) for m in re.findall(pattern, out, re.M)]


def _candidate_lines(out: str) -> list[tuple[str, str]]:
    found = re.findall(r"^candidate=(\S+) same_as_maybe=(\S+)$", out, re.M)
    return [(a, b) for a, b in found]


def _fix(repo: Repo, rel: str, old: str, new: str, message: str) -> str:
    """loop.md: the fix is committed (message via a file, as the skill writes it)."""
    target = repo.root / rel
    target.write_text(target.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
    msg = repo.root / STATE / "commit-msg.txt"
    msg.write_text(message + "\n", encoding="utf-8")
    repo.git("add", "--", rel)
    repo.git("commit", "-q", "-F", str(msg))
    return repo.git("rev-parse", "HEAD")


def _state(session: Session) -> dict:
    return json.loads((session.state_dir / "state.json").read_text(encoding="utf-8"))


def _assert_no_approval_wording(text: str):
    """The script's own words never call the self-review an approval (ADR-10)."""
    assert "approved" not in text.lower()
    assert "approval" not in text.lower()


def _assert_state_only_in_its_folder(session: Session):
    """Every state file lies in the state folder, is ignored by git, and the tree is clean."""
    repo = session.repo
    assert repo.git("status", "--porcelain") == ""
    listed = repo.git("status", "--porcelain", "--ignored=matching", "--untracked-files=all").splitlines()
    on_disk = sorted(p.relative_to(repo.root).as_posix() for p in session.state_dir.rglob("*") if p.is_file())
    assert on_disk, "the state folder holds no files"
    assert sorted(line[3:] for line in listed) == on_disk
    assert all(line.startswith(f"!! {STATE}/") for line in listed), listed


def _assert_input(session: Session, rnd: dict, *, head: str, base: str, contains=(), lacks=()):
    """The reviewer input of a round: inside the state folder, delimited, the whole diff from the base."""
    path = Path(rnd["input"])
    assert path == (session.state_dir / f"round-{rnd['round']}.input.md").resolve()
    text = path.read_text(encoding="utf-8")
    token = rnd["delimiter"]
    lines = text.splitlines()
    assert lines[0] == f"{token} BEGIN" and lines[-1] == f"{token} END"
    assert text.count(token) == 2, "the delimiter occurs inside the data"
    assert f"Title: {TITLE.strip()}" in text
    assert f"Base: {base}" in text and f"Head: {head}" in text
    assert "Adds a retry helper to the tool." in text
    for needle in contains:
        assert needle in text, needle
    for needle in lacks:
        assert needle not in text, needle


@pytest.fixture
def feature(tmp_path):
    """A feature branch adding executable code (pass 2) and a doc line."""
    r = _make_repo(tmp_path, base_files={"src/tool.py": TOOL})
    r.write("src/tool.py", TOOL.replace("line3 = 3", "line3 = retry(3)"))
    r.write("README.md", "hello\n\nThe tool retries.\n")
    r.head = r.commit("feat(tool): add the retry helper")
    return r


# --------------------------------------------------------------------------
# Scenario 1: two rounds to a clean end


def test_two_rounds_fix_reject_carry_to_a_clean_end(feature):
    s = Session(feature)
    base = feature.base

    # Step 2: init
    init = s.values("init", "--route", "incremental")
    assert init == {"base": base, "default": "main", "branch": "feature", "config": "absent", "state": "new"}
    assert (s.state_dir / ".gitignore").read_text(encoding="utf-8") == "*\n"
    s.draft()

    # Step 4, round 1: both passes
    r1 = s.values("round", "--tests", "pass")
    head1 = feature.head
    assert (r1["round"], r1["head"], r1["pass2"], r1["pass2_paths"], r1["passes"], r1["unreviewable"]) == \
        ("1", head1, "yes", "1", "1,2", "no")
    _assert_input(s, r1, head=head1, base=base, contains=["+line3 = retry(3)", "src/tool.py", "README.md"])

    p1 = s.reply(1, 1, "changes", [_finding("medium", "src/tool.py", 3, "retry is never imported")])
    assert [f["finding"] for f in p1["findings"]] == ["R1-P1-1"]
    p2 = s.reply(1, 2, "changes", [
        _finding("high", "src/tool.py", 3, "retry swallows the last error"),
        _finding("low", "src/tool.py", 40, "line40 could be a constant"),
    ])
    assert [(f["finding"], f["severity"], f["line"]) for f in p2["findings"]] == \
        [("R1-P2-1", "high", "3"), ("R1-P2-2", "low", "40")]
    assert p2["candidates"] == []

    # A finished round keeps its replies: a second record is refused
    again = s.values("record", "--pass", "1", "--file", str(s.state_dir / "round-1-pass-1.json"), expect=2)
    assert again["reason"] == "recorded"

    # Step 5: verdict, then loop.md: reject one, fix two in one commit
    v1 = s.values("verdict")
    assert (v1["verdict"], v1["round"], v1["open"], v1["rejected"], v1["pass2"]) == ("changes", "1", "3", "0", "yes")
    assert s.values("reject", "--id", "R1-P2-2", "--reason", "the constants are generated by design")["rejected"] == \
        "R1-P2-2"
    head2 = _fix(feature, "src/tool.py", "line3 = retry(3)", "line3 = retry(3, reraise=True)",
                 "fix(tool): re-raise the last retry error")
    # A commit landed after the round: verdict refuses, the next round starts
    assert s.values("verdict", expect=2)["reason"] == "head_moved"

    # Round 2: the whole diff from the base at the new HEAD
    r2 = s.values("round", "--tests", "pass")
    assert (r2["round"], r2["head"], r2["pass2"], r2["passes"]) == ("2", head2, "yes", "1,2")
    _assert_input(s, r2, head=head2, base=base, contains=["+line3 = retry(3, reraise=True)"],
                  lacks=["+line3 = retry(3)\n", "by design", "R1-P2-2"])
    assert (s.state_dir / "round-1.input.md").is_file()

    assert s.reply(2, 1, "approve")["findings"] == []
    p2 = s.reply(2, 2, "changes", [
        _finding("low", "src/tool.py", 42, "line40 should still be a constant"),
        _finding("medium", "README.md", 3, "the README does not say how often it retries"),
    ])
    assert [f["finding"] for f in p2["findings"]] == ["R2-P2-1", "R2-P2-2"]
    assert p2["candidates"] == [("R2-P2-1", "R1-P2-2")]

    v2 = s.values("verdict")
    assert (v2["verdict"], v2["round"], v2["open"], v2["rejected"]) == ("changes", "2", "2", "0")
    assert s.values("carry", "--id", "R2-P2-1", "--same-as", "R1-P2-2") == \
        {"carried": "R2-P2-1", "same_as": "R1-P2-2"}
    s.call("reject", "--id", "R2-P2-2", "--reason", "the retry count is a caller argument, not a fixed value")

    # Nothing committed since the round: verdict again for the same HEAD
    v3 = s.values("verdict")
    assert (v3["verdict"], v3["round"], v3["head"], v3["open"], v3["rejected"]) == ("approve", "2", head2, "0", "2")

    st = _state(s)
    assert [(r["n"], r["head"], r["tests"], r["verdict"]) for r in st["rounds"]] == \
        [(1, head1, "pass", None), (2, head2, "pass", "approve")]  # reject reset round 1's cached verdict
    assert st["rejections"] == [
        {"id": "R1-P2-2", "reason": "the constants are generated by design", "round": 1},
        {"id": "R2-P2-1", "reason": "the constants are generated by design", "round": 2, "same_as": "R1-P2-2"},
        {"id": "R2-P2-2", "reason": "the retry count is a caller argument, not a fixed value", "round": 2},
    ]

    # Step 7: summary appended to the body
    summary = s.append_summary()
    assert summary == "\n".join([
        "## Pre-PR review",
        "",
        "Self-review before opening; the PR reviewer still decides.",
        "",
        "- Rounds: 2 (adversarial pass: yes, 1 executable path)",
        "- Tests in the last round: pass",
        "- Open findings: none",
        "- Rejected findings:",
        '  - R1-P2-2 `src/tool.py:40` — "line40 could be a constant": "the constants are generated by design"'
        " (round 2: same finding, same reason)",
        '  - R2-P2-2 `README.md:3` — "the README does not say how often it retries": '
        '"the retry count is a caller argument, not a fixed value"',
        "",
    ])
    _assert_no_approval_wording(summary)
    body = (s.state_dir / "body.md").read_text(encoding="utf-8")
    assert body.startswith(BODY) and body.endswith(summary)

    _assert_state_only_in_its_folder(s)
    s.push()
    assert s.values("clear") == {"cleared": "yes"}
    assert not s.state_dir.exists()
    assert feature.git("status", "--porcelain", "--ignored") == ""


# --------------------------------------------------------------------------
# Scenario 2: the round limit under YOLO


@pytest.fixture
def yolo_feature(tmp_path):
    """Like `feature`, with the memory bank the repo ships (docs/ai/memory/ without a YOLO log)."""
    r = _make_repo(tmp_path, base_files={
        "src/tool.py": TOOL,
        "docs/ai/memory/memory.md": "# Memory Index\n",
        "docs/ai/memory/troubleshooting.md": "# Troubleshooting\n",
    })
    r.write("src/tool.py", TOOL.replace("line3 = 3", "line3 = retry(3)"))
    r.head = r.commit("feat(tool): add the retry helper")
    return r


def test_the_limit_under_yolo_opens_with_the_findings_listed_and_logs_them(yolo_feature):
    repo = yolo_feature
    s = Session(repo)
    s.call("init", "--route", "direct")
    s.draft()

    heads = []
    for n in (1, 2, 3):
        rnd = s.values("round", "--tests", "pass")
        assert rnd["round"] == str(n) and rnd["passes"] == "1,2"
        heads.append(rnd["head"])
        s.reply(n, 1, "approve")
        s.reply(n, 2, "changes", [_finding("high", "src/tool.py", 3, f"retry loops forever (round {n})",
                                           detail=f"No attempt cap in round {n}. Cap the attempts.")])
        v = s.values("verdict")
        assert (v["verdict"], v["open"]) == ("changes", "1")
        if n < 3:
            _fix(repo, "src/tool.py", f"line{n + 10} = {n + 10}", f"line{n + 10} = cap({n + 10})",
                 f"fix(tool): cap attempt {n}")

    # Round 3 ended with changes: step 6. Without the owner's extension no fourth round runs
    limit = s.values("round", "--tests", "not_run", expect=2)
    assert limit == {"reason": "limit", "round": "4"}
    assert len(_state(s)["rounds"]) == 3

    # YOLO asks nobody: open with the findings listed
    summary = s.append_summary("--yolo")
    assert summary.splitlines()[:3] == ["## Pre-PR review", "", "Self-review ended with open findings; "
                                        "the PR reviewer still decides."]
    assert "- Rounds: 3 (adversarial pass: yes, 1 executable path)" in summary
    assert "- Open findings (not fixed):" in summary
    assert '  - R3-P2-1 high `src/tool.py:3` — "retry loops forever (round 3)" (open, not fixed)' in summary
    assert "R1-P2-1" not in summary and "R2-P2-1" not in summary  # fixed in earlier rounds
    assert "did not complete" not in summary
    _assert_no_approval_wording(summary)
    _assert_state_only_in_its_folder(s)

    # Step 7.5: yolo-log after the PR exists, so it never enters the reviewed tree
    s.push()
    logged = s.values("yolo-log")
    assert logged == {"logged": "1", "file": "docs/ai/memory/yolo-review.md"}
    log = (repo.root / "docs/ai/memory/yolo-review.md").read_text(encoding="utf-8")
    today = re.escape(datetime.date.today().isoformat())
    assert re.fullmatch(
        r"- \[ \] \*\*Target:\*\* `docs/ai/memory/troubleshooting\.md`\n"
        r"  Pre-PR review R3-P2-1 \(high\) at `src/tool\.py:3` on branch `feature` was open when the PR was "
        r"opened: \"retry loops forever \(round 3\)\" — \"No attempt cap in round 3\. Cap the attempts\.\"\n"
        rf"  \*\({today}\)\*\n", log), log
    _assert_no_approval_wording(log)
    # The log is the only file outside the state folder, and it is not in the pushed branch
    assert repo.git("status", "--porcelain") == "?? docs/ai/memory/yolo-review.md"
    assert repo.git("ls-tree", "-r", "--name-only", "origin/feature", "docs/ai/memory") == \
        "docs/ai/memory/memory.md\ndocs/ai/memory/troubleshooting.md"
    assert (repo.root / "docs/ai/memory/troubleshooting.md").read_text(encoding="utf-8") == "# Troubleshooting\n"

    assert s.values("clear") == {"cleared": "yes"}
    assert repo.git("status", "--porcelain", "--ignored") == "?? docs/ai/memory/yolo-review.md"


# --------------------------------------------------------------------------
# Scenario 3: a docs-only change runs one pass


def test_a_docs_only_change_runs_one_pass(tmp_path):
    repo = _make_repo(tmp_path)
    repo.write("docs/guide.md", "# Guide\n\nHow to use it.\n")
    head = repo.commit("docs: add the guide")
    s = Session(repo)
    s.call("init", "--route", "finish-branch")
    s.draft()

    rnd = s.values("round", "--tests", "not_run")
    assert (rnd["round"], rnd["pass2"], rnd["pass2_paths"], rnd["passes"]) == ("1", "no", "0", "1")
    _assert_input(s, rnd, head=head, base=repo.base, contains=["+How to use it.", "docs/guide.md"])

    s.reply(1, 1, "approve", [_finding("info", "docs/guide.md", 3, "consider an example")])
    # Pass 2 is not dispatched, so there is nothing to record for it
    reply2 = s.state_dir / "round-1-pass-2.json"
    reply2.write_text(_reply_json("changes", [_finding("high", "docs/guide.md", 1, "x")]), encoding="utf-8")
    s.call("record", "--pass", "2", "--file", str(reply2), expect=64)
    reply2.unlink()

    v = s.values("verdict")
    assert (v["verdict"], v["open"], v["rejected"], v["pass2"]) == ("approve", "0", "0", "no")
    summary = s.append_summary()
    assert "- Rounds: 1 (adversarial pass: no)" in summary
    assert "- Tests in the last round: not run" in summary
    assert "- Open findings: none" in summary
    assert "consider an example" not in summary  # info needs no action
    _assert_no_approval_wording(summary)
    assert sorted(p.name for p in s.state_dir.iterdir()) == \
        [".gitignore", "body.md", "round-1-pass-1.json", "round-1.input.md", "state.json", "title.txt"]
    _assert_state_only_in_its_folder(s)
    assert s.values("clear") == {"cleared": "yes"}
    assert repo.git("status", "--porcelain", "--ignored") == ""


# --------------------------------------------------------------------------
# Scenario 4: a linked worktree keeps its state in its own root


def test_a_linked_worktree_keeps_its_state_in_its_own_root(tmp_path):
    main = _make_repo(tmp_path, base_files={"src/tool.py": TOOL})
    main.git("switch", "-q", "main")
    wt_root = tmp_path / "wt"
    main.git("worktree", "add", "-q", "-b", "feature-wt", str(wt_root), "main")
    wt = Repo(wt_root)
    assert Path(wt.git("rev-parse", "--show-toplevel")).resolve() == wt_root.resolve()
    wt.write("src/tool.py", TOOL.replace("line5 = 5", "line5 = guard(5)"))
    head = wt.commit("feat(tool): guard line5")
    # Calls from a subfolder of the worktree find the same root
    s = Session(wt, cwd=wt_root / "src")

    init = s.values("init", "--route", "finish-branch")
    assert (init["branch"], init["base"], init["default"]) == ("feature-wt", main.base, "main")
    assert s.state_dir.is_dir() and not (main.root / STATE).exists()
    s.draft()

    rnd = s.values("round", "--tests", "pass")
    assert rnd["head"] == head and rnd["pass2"] == "yes"
    assert Path(rnd["input"]).parent == s.state_dir.resolve()
    _assert_input(s, rnd, head=head, base=main.base, contains=["+line5 = guard(5)"])
    s.reply(1, 1, "approve")
    s.reply(1, 2, "approve")
    assert s.values("verdict")["verdict"] == "approve"
    assert "Self-review before opening; the PR reviewer still decides." in s.append_summary()

    _assert_state_only_in_its_folder(s)
    assert main.git("status", "--porcelain", "--ignored") == ""
    assert not (main.root / STATE).exists()
    s.push()
    assert s.values("clear") == {"cleared": "yes"}
    assert not s.state_dir.exists()
    assert wt.git("status", "--porcelain", "--ignored") == ""

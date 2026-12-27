"""
test_git_status_audit.py — pytest suite for scripts/git_status_audit.py

TDD cycle: these tests are written RED first; they import from
scripts/git_status_audit.py which does not exist yet, so they will
fail with ImportError until the implementation is in place.

Test numbering matches the spec T3.1 requirement list:
  1. test_brief_mode_outputs_one_line_format
  2. test_brief_mode_warning_marker_on_protected_branch
  3. test_cleanup_mode_lists_stale_branches_with_pr_numbers
  4. test_cleanup_excludes_worktree_branches
  5. test_json_mode_outputs_valid_json_matching_schema
  6. test_overrides_mode_reads_jsonl_prints_last_n
  7. test_overrides_missing_file_exits_zero_with_message
  8. test_cache_write_produces_tsv_and_json_atomically
  9. test_batched_gh_pr_list_single_call_not_per_branch
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# ---------------------------------------------------------------------------
# Dynamic import of git_status_audit (not installed; loaded by path)
# ---------------------------------------------------------------------------

_SCRIPTS_DIR = Path(__file__).parent.parent.parent / "scripts"
_MODULE_PATH = _SCRIPTS_DIR / "git_status_audit.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("git_status_audit", _MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def gsa():
    """Loaded git_status_audit module."""
    return _load_module()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _repo_hash(repo_path: str) -> str:
    return hashlib.sha1(repo_path.encode()).hexdigest()[:12]


def _write_stale_cache(
    cache_dir: Path,
    repo_path: str,
    default_branch: str,
    entries: list[dict],
    updated_iso: str = "2026-05-09T14:23:11Z",
) -> None:
    """Write TSV + JSON stale cache for the given repo_path into cache_dir."""
    rh = _repo_hash(repo_path)
    tsv = cache_dir / f"{rh}-stale-cache.tsv"
    jsn = cache_dir / f"{rh}-stale-cache.json"

    lines = [
        "# tcs-git-helpers stale cache v1",
        f"# updated_iso={updated_iso}",
        f"# repo_path={repo_path}",
        f"# default_branch={default_branch}",
    ]
    for e in entries:
        lines.append(f"{e['name']}\t{e['pr_number']}\t{e['merged_at']}")
    tsv.write_text("\n".join(lines) + "\n")

    data = {
        "version": 1,
        "updated_iso": updated_iso,
        "repo_path": repo_path,
        "default_branch": default_branch,
        "stale_branches": list(entries),
    }
    jsn.write_text(json.dumps(data, indent=2))


STALE_ENTRIES = [
    {"name": "feat/old-thing", "pr_number": 38, "merged_at": "2026-04-12T10:00:00Z"},
    {"name": "fix/another-thing", "pr_number": 40, "merged_at": "2026-04-15T09:00:00Z"},
]


# ---------------------------------------------------------------------------
# Drift-check stub for tests that call cmd_cleanup but don't test drift logic
# ---------------------------------------------------------------------------

class _OKStatus:
    """Minimal status stub whose .value compares equal to "OK"."""
    value = "OK"


class _OKDriftResult:
    """Stub DriftResult that passes the drift gate in cmd_cleanup."""
    status = _OKStatus()
    installed_version = "h1"


def _ok_drift(*_args, **_kwargs) -> _OKDriftResult:
    """Drop-in replacement for check_hook_bundle that always returns OK."""
    return _OKDriftResult()

# ---------------------------------------------------------------------------
# Subprocess result factory
# ---------------------------------------------------------------------------

def _git_result(stdout: str = "", returncode: int = 0) -> MagicMock:
    m = MagicMock()
    m.returncode = returncode
    m.stdout = stdout
    m.stderr = ""
    return m


def _gh_result(entries: list[dict] | None = None, returncode: int = 0) -> MagicMock:
    m = MagicMock()
    m.returncode = returncode
    m.stdout = json.dumps(entries or [])
    m.stderr = ""
    return m


# ===========================================================================
# Test 1: --brief outputs one-line format matching SDD wireframe
# ===========================================================================

class TestBriefMode:
    def test_brief_mode_outputs_one_line_format(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        --brief must emit exactly one line matching:
          [tcs-git-helpers] <branch> • <state> • <ahead/behind> • <stale-count>
        """
        repo_path = "/fake/repo/path"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", STALE_ENTRIES)

        monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))

        call_log: list[tuple] = []

        def fake_run(cmd, **kwargs):
            call_log.append(cmd)
            if cmd[0] == "git":
                if "rev-parse" in cmd and "--show-toplevel" in cmd:
                    return _git_result(repo_path)
                if "symbolic-ref" in cmd:
                    return _git_result("feat/my-feature")
                if "status" in cmd and "--porcelain" in cmd:
                    return _git_result("")
                if "rev-list" in cmd:
                    return _git_result("2\n0")
                # for-each-ref local branches
                if "for-each-ref" in cmd:
                    return _git_result("feat/old-thing\nfix/another-thing\nmain")
                if "worktree" in cmd:
                    return _git_result("")
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)
        monkeypatch.setattr(gsa, "check_hook_bundle", _ok_drift)

        lines: list[str] = []

        def fake_print(s: str = "", **_kw):
            lines.append(s)

        monkeypatch.setattr("builtins.print", fake_print)

        gsa.cmd_brief(cache_dir=cache_dir, repo_path=repo_path)

        assert len(lines) == 1, f"Expected exactly 1 line, got: {lines}"
        brief_line = lines[0]
        assert brief_line.startswith("[tcs-git-helpers] "), (
            f"expected SDD prefix, got: {brief_line!r}"
        )
        assert brief_line.count(" • ") >= 3, (
            f"expected ≥4 segments (3 separators), got: {brief_line!r}"
        )
        parts = brief_line.split(" • ")
        assert re.search(r"\d+ stale-merged", parts[3]), (
            f"4th segment must contain stale-merged count, got: {parts[3]!r}"
        )

    @pytest.mark.parametrize(
        "local_branches, expected_count",
        [
            ("feat/my-feature\nfix/another-thing\nmain", 1),
            ("feat/my-feature\nmain", 0),
        ],
    )
    def test_brief_mode_ignores_cached_branches_deleted_since(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        local_branches: str, expected_count: int,
    ):
        """
        #203: `gh pr merge --delete-branch` pulls (post-merge writes the cache)
        before it deletes the branch. A cached branch that no longer exists
        locally must not be counted, nor trigger the cleanup suggestion.
        """
        repo_path = "/fake/repo/path"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", STALE_ENTRIES)

        def fake_run(cmd, **kwargs):
            if cmd[0] == "git":
                if "symbolic-ref" in cmd:
                    return _git_result("feat/my-feature")
                if "status" in cmd and "--porcelain" in cmd:
                    return _git_result("")
                if "rev-list" in cmd:
                    return _git_result("0\n0")
                if "for-each-ref" in cmd:
                    return _git_result(local_branches)
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)
        monkeypatch.setattr(gsa, "check_hook_bundle", _ok_drift)

        lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_kw: lines.append(s))

        gsa.cmd_brief(cache_dir=cache_dir, repo_path=repo_path)

        parts = lines[0].split(" • ")
        assert parts[3] == f"{expected_count} stale-merged", parts
        assert ("run /tcs-git-helpers:git-audit --cleanup" in parts) == (expected_count > 0), parts

    def test_brief_mode_warning_marker_on_protected_branch(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        When on main/master, the brief line must be prefixed with '⚠ '.
        """
        repo_path = "/fake/repo/path"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", [])

        monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))

        def fake_run(cmd, **kwargs):
            if cmd[0] == "git":
                if "rev-parse" in cmd and "--show-toplevel" in cmd:
                    return _git_result(repo_path)
                if "symbolic-ref" in cmd:
                    return _git_result("main")
                if "status" in cmd and "--porcelain" in cmd:
                    return _git_result("")
                if "rev-list" in cmd:
                    return _git_result("0\n0")
                if "for-each-ref" in cmd:
                    return _git_result("main")
                if "worktree" in cmd:
                    return _git_result("")
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)
        monkeypatch.setattr(gsa, "check_hook_bundle", _ok_drift)

        lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: lines.append(s))

        gsa.cmd_brief(cache_dir=cache_dir, repo_path=repo_path)

        assert len(lines) == 1
        assert lines[0].startswith("⚠ "), (
            f"Expected '⚠ ' prefix for protected branch, got: {lines[0]!r}"
        )


# ===========================================================================
# Test 3: --cleanup lists stale branches with PR numbers
# ===========================================================================

class TestCleanupMode:
    def test_cleanup_mode_lists_stale_branches_with_pr_numbers(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        --cleanup must list stale branch names and PR numbers.
        """
        repo_path = "/fake/repo/path"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", STALE_ENTRIES)

        monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
        monkeypatch.setattr(gsa, "check_hook_bundle", _ok_drift)

        def fake_run(cmd, **kwargs):
            if cmd[0] == "git":
                if "rev-parse" in cmd and "--show-toplevel" in cmd:
                    return _git_result(repo_path)
                if "symbolic-ref" in cmd:
                    return _git_result("feat/current")
                # worktree list --porcelain
                if "worktree" in cmd and "list" in cmd:
                    return _git_result("worktree /fake/repo/path\nHEAD abc123\nbranch refs/heads/feat/current\n")
                # for-each-ref: local branches include stale ones
                if "for-each-ref" in cmd:
                    return _git_result(
                        "feat/old-thing\nfix/another-thing\nfeat/current\nmain"
                    )
            if cmd[0] == "gh":
                return _gh_result(
                    [
                        {"headRefName": "feat/old-thing", "number": 38, "mergedAt": "2026-04-12T10:00:00Z"},
                        {"headRefName": "fix/another-thing", "number": 40, "mergedAt": "2026-04-15T09:00:00Z"},
                    ]
                )
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: output_lines.append(s))

        gsa.cmd_cleanup(cache_dir=cache_dir, repo_path=repo_path, interactive=False)

        combined = "\n".join(output_lines)
        assert "feat/old-thing" in combined, f"Expected feat/old-thing in output:\n{combined}"
        assert "PR #38" in combined, f"Expected 'PR #38' in output:\n{combined}"
        assert "fix/another-thing" in combined
        assert "PR #40" in combined

    def test_cleanup_excludes_worktree_branches(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        A branch currently checked out in a worktree must NOT appear in cleanup candidates.
        PRD M6 AC3.
        """
        repo_path = "/fake/repo/path"
        worktree_path = "/fake/worktree/feat-old-thing"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", STALE_ENTRIES)

        monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))

        worktree_porcelain = (
            f"worktree {repo_path}\n"
            "HEAD abc123\n"
            "branch refs/heads/feat/current\n"
            "\n"
            f"worktree {worktree_path}\n"
            "HEAD def456\n"
            "branch refs/heads/feat/old-thing\n"
        )

        monkeypatch.setattr(gsa, "check_hook_bundle", _ok_drift)

        def fake_run(cmd, **kwargs):
            if cmd[0] == "git":
                if "rev-parse" in cmd and "--show-toplevel" in cmd:
                    return _git_result(repo_path)
                if "symbolic-ref" in cmd:
                    return _git_result("feat/current")
                if "worktree" in cmd and "list" in cmd:
                    return _git_result(worktree_porcelain)
                if "for-each-ref" in cmd:
                    return _git_result(
                        "feat/old-thing\nfix/another-thing\nfeat/current\nmain"
                    )
            if cmd[0] == "gh":
                return _gh_result(
                    [
                        {"headRefName": "feat/old-thing", "number": 38, "mergedAt": "2026-04-12T10:00:00Z"},
                        {"headRefName": "fix/another-thing", "number": 40, "mergedAt": "2026-04-15T09:00:00Z"},
                    ]
                )
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: output_lines.append(s))

        gsa.cmd_cleanup(cache_dir=cache_dir, repo_path=repo_path, interactive=False)

        combined = "\n".join(output_lines)
        # feat/old-thing is in a worktree → must NOT appear
        assert "feat/old-thing" not in combined, (
            f"feat/old-thing is checked out in worktree and must be excluded.\nOutput:\n{combined}"
        )
        # fix/another-thing is NOT in a worktree → must appear
        assert "fix/another-thing" in combined, (
            f"fix/another-thing should be listed.\nOutput:\n{combined}"
        )


# ===========================================================================
# Test 5: --json outputs valid JSON matching schema
# ===========================================================================

class TestJsonMode:
    def test_json_mode_outputs_valid_json_matching_schema(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        --json must output a valid JSON object with the required schema fields.
        Drift gate is patched to OK so this test stays focused on the schema.
        """
        repo_path = "/fake/repo/path"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", STALE_ENTRIES)

        monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
        # Patch drift check to OK so this test focuses on JSON schema, not drift
        monkeypatch.setattr(gsa, "check_hook_bundle", _ok_drift)

        def fake_run(cmd, **kwargs):
            if cmd[0] == "git":
                if "rev-parse" in cmd and "--show-toplevel" in cmd:
                    return _git_result(repo_path)
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: output_lines.append(s))

        gsa.cmd_json(cache_dir=cache_dir, repo_path=repo_path)

        combined = "\n".join(output_lines)
        data = json.loads(combined)

        # Top-level keys
        assert data["version"] == 1
        assert "updated_iso" in data
        assert "repo_path" in data
        assert "default_branch" in data
        assert "stale_branches" in data
        assert isinstance(data["stale_branches"], list)

        # Per-entry schema
        for entry in data["stale_branches"]:
            assert "name" in entry
            assert "pr_number" in entry
            assert "merged_at" in entry

        # Verify data round-trips correctly
        assert len(data["stale_branches"]) == len(STALE_ENTRIES)
        assert data["stale_branches"][0]["name"] == "feat/old-thing"
        assert data["stale_branches"][0]["pr_number"] == 38


# ===========================================================================
# Test 6 & 7: --overrides mode
# ===========================================================================

class TestOverridesMode:
    def _make_overrides_jsonl(self, audit_dir: Path, repo_path: str, extra_repo: str) -> None:
        """
        Write 5 events for repo_path and 2 for extra_repo.
        """
        events = []
        for i in range(5):
            events.append({
                "ts": f"2026-05-0{i+1}T10:00:00Z",
                "repo": repo_path,
                "branch": f"feat/branch-{i}",
                "hook": "block-bad-git-ops",
                "env_var": "CLAUDE_ALLOW_RESET_HARD",
                "master": False,
                "command": f"git reset --hard HEAD~{i}",
                "pattern": "git reset --hard",
                "tool_input_truncated": False,
            })
        for j in range(2):
            events.append({
                "ts": f"2026-05-0{j+6}T10:00:00Z",
                "repo": extra_repo,
                "branch": "main",
                "hook": "block-bad-git-ops",
                "env_var": "CLAUDE_ALLOW_FORCE_PUSH",
                "master": False,
                "command": "git push --force",
                "pattern": "git push --force",
                "tool_input_truncated": False,
            })
        jsonl_path = audit_dir / "overrides.jsonl"
        jsonl_path.write_text("\n".join(json.dumps(e) for e in events) + "\n")

    def test_overrides_mode_reads_jsonl_prints_last_n(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        --overrides --limit 3 must print exactly 3 (the last 3 for the current repo),
        in chronological order.
        """
        repo_path = "/fake/repo/my-repo"
        extra_repo = "/fake/repo/other-repo"
        plugin_data = tmp_path / "plugin_data"
        audit_dir = plugin_data / "audit"
        audit_dir.mkdir(parents=True)

        self._make_overrides_jsonl(audit_dir, repo_path, extra_repo)

        monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(plugin_data))

        def fake_run(cmd, **kwargs):
            if cmd[0] == "git" and "rev-parse" in cmd and "--show-toplevel" in cmd:
                return _git_result(repo_path)
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: output_lines.append(s))

        gsa.cmd_overrides(repo_path=repo_path, limit=3, plugin_data_dir=plugin_data)

        # Filter to non-empty output lines
        non_empty = [line for line in output_lines if line.strip()]

        # Must include a header/summary line + at most 3 event lines
        # Count event lines: lines referencing the branch names of the last 3
        event_count = sum(
            1 for line in non_empty
            if any(f"feat/branch-{i}" in line for i in range(2, 5))
        )
        assert event_count == 3, (
            f"Expected 3 event lines for last-3 events, got {event_count}.\n"
            f"Output: {output_lines}"
        )

        # Must NOT include events from extra_repo
        combined = "\n".join(non_empty)
        assert extra_repo not in combined, (
            f"Events from other repo leaked into output:\n{combined}"
        )

    def test_overrides_missing_file_exits_zero_with_message(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        When overrides.jsonl is missing, output 'no overrides recorded yet' and exit 0.
        """
        repo_path = "/fake/repo/my-repo"
        plugin_data = tmp_path / "plugin_data_missing"
        plugin_data.mkdir()
        (plugin_data / "audit").mkdir()
        # No overrides.jsonl created

        monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(plugin_data))

        def fake_run(cmd, **kwargs):
            if cmd[0] == "git" and "rev-parse" in cmd and "--show-toplevel" in cmd:
                return _git_result(repo_path)
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: output_lines.append(s))

        # Must not raise SystemExit with non-zero code
        try:
            gsa.cmd_overrides(repo_path=repo_path, limit=20, plugin_data_dir=plugin_data)
        except SystemExit as e:
            pytest.fail(f"cmd_overrides raised SystemExit({e.code}) on missing file")

        combined = "\n".join(output_lines)
        assert "no overrides recorded yet" in combined.lower(), (
            f"Expected 'no overrides recorded yet' in output, got:\n{combined}"
        )


# ===========================================================================
# Test 8: cache write produces TSV and JSON atomically
# ===========================================================================

class TestCacheWrite:
    def test_cache_write_produces_tsv_and_json_atomically(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        write_stale_cache() must produce both .tsv and .json files.
        Both must contain the same logical data, and the TSV must be
        parseable by bash's head/grep pattern.
        """
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        repo_path = "/fake/atomic/repo"
        default_branch = "main"
        updated_iso = "2026-05-09T14:23:11Z"
        entries = [
            {"name": "feat/test-branch", "pr_number": 99, "merged_at": "2026-05-01T00:00:00Z"},
        ]

        gsa.write_stale_cache(
            cache_dir=cache_dir,
            repo_path=repo_path,
            default_branch=default_branch,
            updated_iso=updated_iso,
            entries=entries,
        )

        rh = hashlib.sha1(repo_path.encode()).hexdigest()[:12]
        tsv_path = cache_dir / f"{rh}-stale-cache.tsv"
        json_path = cache_dir / f"{rh}-stale-cache.json"

        assert tsv_path.exists(), "TSV cache file must exist"
        assert json_path.exists(), "JSON cache file must exist"

        # TSV structure
        tsv_content = tsv_path.read_text()
        assert "# tcs-git-helpers stale cache v1" in tsv_content
        assert f"# updated_iso={updated_iso}" in tsv_content
        assert f"# repo_path={repo_path}" in tsv_content
        assert f"# default_branch={default_branch}" in tsv_content
        assert "feat/test-branch\t99\t2026-05-01T00:00:00Z" in tsv_content

        # JSON structure
        data = json.loads(json_path.read_text())
        assert data["version"] == 1
        assert data["updated_iso"] == updated_iso
        assert data["repo_path"] == repo_path
        assert data["default_branch"] == default_branch
        assert len(data["stale_branches"]) == 1
        assert data["stale_branches"][0]["name"] == "feat/test-branch"
        assert data["stale_branches"][0]["pr_number"] == 99
        assert data["stale_branches"][0]["merged_at"] == "2026-05-01T00:00:00Z"

        # No .tmp files remain (atomic mv cleaned up)
        assert not (cache_dir / f"{rh}-stale-cache.tsv.tmp").exists()
        assert not (cache_dir / f"{rh}-stale-cache.json.tmp").exists()


# ===========================================================================
# #216: an unwritable cache is a warning, not a crash
# ===========================================================================

def _deny_mkdir_of(monkeypatch: pytest.MonkeyPatch, denied: Path) -> None:
    """Make Path.mkdir raise PermissionError for one directory, as the sandbox does."""
    original = Path.mkdir

    def fake_mkdir(self, *args, **kwargs):
        if self == denied:
            raise PermissionError(1, "Operation not permitted", str(self))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", fake_mkdir)


class TestCacheWriteFailure:
    ENTRIES = [{"name": "feat/x", "pr_number": 7, "merged_at": "2026-05-01T00:00:00Z"}]

    def _write(self, gsa, cache_dir: Path) -> None:
        gsa.write_stale_cache(
            cache_dir=cache_dir,
            repo_path="/fake/denied/repo",
            default_branch="main",
            updated_iso="2026-05-09T14:23:11Z",
            entries=self.ENTRIES,
        )

    def test_denied_cache_dir_warns_instead_of_raising(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        monkeypatch.delenv("SANDBOX_RUNTIME", raising=False)
        cache_dir = tmp_path / "cache"
        _deny_mkdir_of(monkeypatch, cache_dir)

        self._write(gsa, cache_dir)

        err = capsys.readouterr().err
        assert "cache-write skipped" in err, err
        assert f"Check write permissions on {cache_dir}" in err, err
        assert "sandbox" not in err, err

    def test_denied_cache_dir_inside_sandbox_names_the_sandbox(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        monkeypatch.setenv("SANDBOX_RUNTIME", "1")
        cache_dir = tmp_path / "cache"
        _deny_mkdir_of(monkeypatch, cache_dir)

        self._write(gsa, cache_dir)

        err = capsys.readouterr().err
        assert f"Claude Code's Bash sandbox denies {cache_dir}" in err, err
        assert "Check write permissions" not in err, err

    def test_failed_replace_leaves_no_tmp_files(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()

        def fake_replace(src, dst):
            raise PermissionError(1, "Operation not permitted", str(dst))

        monkeypatch.setattr(gsa.os, "replace", fake_replace)

        self._write(gsa, cache_dir)

        assert sorted(p.name for p in cache_dir.iterdir()) == [], (
            f"expected no leftovers, got {sorted(p.name for p in cache_dir.iterdir())}"
        )
        assert "cache-write skipped" in capsys.readouterr().err

    def test_cleanup_lists_live_result_when_cache_is_denied(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        """No cache on disk and none writable: the live gh result is still listed."""
        repo_path = "/fake/denied/repo"
        cache_dir = tmp_path / "cache"
        _deny_mkdir_of(monkeypatch, cache_dir)
        monkeypatch.setattr(gsa, "check_hook_bundle", _ok_drift)

        def fake_run(cmd, **kwargs):
            if cmd[0] == "git":
                if "worktree" in cmd and "list" in cmd:
                    return _git_result("")
                if "for-each-ref" in cmd:
                    return _git_result("feat/old-thing\nfix/another-thing\nmain")
                return _git_result("")
            return _gh_result(
                [
                    {"headRefName": "feat/old-thing", "number": 38, "mergedAt": "2026-04-12T10:00:00Z"},
                    {"headRefName": "fix/another-thing", "number": 40, "mergedAt": "2026-04-15T09:00:00Z"},
                ]
            )

        monkeypatch.setattr("subprocess.run", fake_run)

        gsa.cmd_cleanup(cache_dir=cache_dir, repo_path=repo_path, interactive=False)

        captured = capsys.readouterr()
        assert "feat/old-thing" in captured.out and "PR #38" in captured.out, captured.out
        assert "fix/another-thing" in captured.out and "PR #40" in captured.out, captured.out
        assert "No stale-merged branches" not in captured.out, captured.out
        assert "cache-write skipped" in captured.err, captured.err


# ===========================================================================
# Test 9: batched gh pr list — single call, not per-branch
# ===========================================================================

class TestBatchedGhCall:
    def test_batched_gh_pr_list_single_call_not_per_branch(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        refresh_stale_cache() (or the internal gh-call function) must make
        exactly ONE gh invocation matching 'pr list --state merged --limit 100',
        regardless of how many local branches exist.
        """
        repo_path = "/fake/repo/batched"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        default_branch = "main"

        # 10 local branches to verify no per-branch loop
        local_branches = [f"feat/branch-{i:02d}" for i in range(10)]

        gh_calls: list[list[str]] = []
        git_calls: list[list[str]] = []

        def fake_run(cmd, **kwargs):
            if cmd[0] == "gh":
                gh_calls.append(list(cmd))
                return _gh_result(
                    [
                        {
                            "headRefName": "feat/branch-03",
                            "number": 53,
                            "mergedAt": "2026-04-10T00:00:00Z",
                        }
                    ]
                )
            if cmd[0] == "git":
                git_calls.append(list(cmd))
                if "rev-parse" in cmd and "--show-toplevel" in cmd:
                    return _git_result(repo_path)
                if "symbolic-ref" in cmd and "refs/remotes/origin/HEAD" in cmd:
                    return _git_result(f"refs/remotes/origin/{default_branch}")
                if "for-each-ref" in cmd:
                    return _git_result("\n".join(local_branches))
                if "worktree" in cmd:
                    return _git_result("")
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)
        monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))

        gsa.refresh_stale_cache(
            cache_dir=cache_dir,
            repo_path=repo_path,
            default_branch=default_branch,
        )

        # Exactly one gh call
        assert len(gh_calls) == 1, (
            f"Expected exactly 1 gh call, got {len(gh_calls)}:\n{gh_calls}"
        )

        # That call must be the batched form
        gh_cmd_str = " ".join(gh_calls[0])
        assert "pr" in gh_cmd_str and "list" in gh_cmd_str, (
            f"gh call must be 'pr list', got: {gh_cmd_str}"
        )
        assert "--state" in gh_cmd_str and "merged" in gh_cmd_str, (
            f"gh call must use --state merged, got: {gh_cmd_str}"
        )
        assert "--limit" in gh_cmd_str, f"gh call must use --limit, got: {gh_cmd_str}"


# ===========================================================================
# Tests for _fetch_merged_prs failure branches (fail-open contract)
# ===========================================================================

class TestFetchMergedPRsFailures:
    """Verify _fetch_merged_prs is fail-open under timeout, auth missing, and no GitHub remote."""

    def _make_gh_error_result(self, returncode: int, stderr: str) -> MagicMock:
        m = MagicMock()
        m.returncode = returncode
        m.stdout = ""
        m.stderr = stderr
        return m

    def test_fetch_returns_empty_on_timeout(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        When subprocess.run raises TimeoutExpired, _fetch_merged_prs must return []
        and cmd_cleanup must exit 0 (fail-open).
        """
        repo_path = "/fake/repo/timeout"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()

        def fake_run(cmd, **kwargs):
            if cmd[0] == "gh":
                raise subprocess.TimeoutExpired(cmd=[], timeout=5)
            # git calls: succeed normally
            if "symbolic-ref" in cmd:
                return _git_result("feat/some-branch")
            if "for-each-ref" in cmd:
                return _git_result("feat/some-branch\nmain")
            if "worktree" in cmd:
                return _git_result("")
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)

        result = gsa._fetch_merged_prs(repo_path)
        assert result == [], f"Expected [] on timeout, got {result!r}"

        # Also verify cmd_cleanup is fail-open (no SystemExit)
        _write_stale_cache(cache_dir, repo_path, "main", [])
        monkeypatch.setattr(gsa, "check_hook_bundle", _ok_drift)
        output_lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: output_lines.append(s))
        try:
            gsa.cmd_cleanup(cache_dir=cache_dir, repo_path=repo_path, interactive=False)
        except SystemExit as exc:
            pytest.fail(f"cmd_cleanup raised SystemExit({exc.code}) on timeout — must be fail-open")

    def test_fetch_returns_empty_on_auth_missing(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        When gh exits with returncode=4 (auth missing), _fetch_merged_prs must return []
        and cmd_cleanup must exit 0 (fail-open).
        """
        repo_path = "/fake/repo/auth-missing"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()

        def fake_run(cmd, **kwargs):
            if cmd[0] == "gh":
                return self._make_gh_error_result(returncode=4, stderr="gh auth login")
            if "for-each-ref" in cmd:
                return _git_result("feat/some-branch\nmain")
            if "worktree" in cmd:
                return _git_result("")
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)

        result = gsa._fetch_merged_prs(repo_path)
        assert result == [], f"Expected [] on auth missing (rc=4), got {result!r}"

        _write_stale_cache(cache_dir, repo_path, "main", [])
        monkeypatch.setattr(gsa, "check_hook_bundle", _ok_drift)
        output_lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: output_lines.append(s))
        try:
            gsa.cmd_cleanup(cache_dir=cache_dir, repo_path=repo_path, interactive=False)
        except SystemExit as exc:
            pytest.fail(f"cmd_cleanup raised SystemExit({exc.code}) on auth missing — must be fail-open")

    def test_fetch_returns_empty_on_no_github_remote(
        self, gsa, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        When gh reports 'no GitHub remote', _fetch_merged_prs must silently return []
        and cmd_cleanup must exit 0 (fail-open).
        """
        repo_path = "/fake/repo/no-remote"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()

        def fake_run(cmd, **kwargs):
            if cmd[0] == "gh":
                return self._make_gh_error_result(returncode=1, stderr="no GitHub remote")
            if "for-each-ref" in cmd:
                return _git_result("feat/some-branch\nmain")
            if "worktree" in cmd:
                return _git_result("")
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)

        result = gsa._fetch_merged_prs(repo_path)
        assert result == [], f"Expected [] on no GitHub remote, got {result!r}"

        _write_stale_cache(cache_dir, repo_path, "main", [])
        monkeypatch.setattr(gsa, "check_hook_bundle", _ok_drift)
        output_lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: output_lines.append(s))
        try:
            gsa.cmd_cleanup(cache_dir=cache_dir, repo_path=repo_path, interactive=False)
        except SystemExit as exc:
            pytest.fail(f"cmd_cleanup raised SystemExit({exc.code}) on no GitHub remote — must be fail-open")


# ===========================================================================
# Tests for T2.3: cmd_cleanup drift gate + live refresh
# ===========================================================================

class TestCleanupDriftGate:
    """
    Verify that cmd_cleanup performs drift check first, then refresh_stale_cache
    on OK, with correct error paths and fallback behavior.

    T2.3 spec: PRD/AC-F2.1 — --cleanup must reflect live git/gh reality.
    """

    def _setup_cache(self, cache_dir: Path, repo_path: str) -> None:
        """Seed a non-empty cache so fallback tests can verify it is used."""
        _write_stale_cache(cache_dir, repo_path, "main", STALE_ENTRIES)

    def _make_drift_result(self, dc_mod, status_name: str, installed: str | None):
        """Build a DriftResult using the drift_check module's types."""
        status = dc_mod.DriftStatus[status_name]
        return dc_mod.DriftResult(status=status, installed_version=installed)

    def _capture_print(self, monkeypatch, output_lines, stderr_lines):
        """
        Patch builtins.print to route file=sys.stderr calls to stderr_lines
        and all other calls to output_lines. Avoids the silent-capture issue
        where file=sys.stderr is swallowed into output_lines by a naive lambda.
        """
        import sys as _sys

        def _fake_print(*args, sep=" ", end="\n", file=None, flush=False):
            s = sep.join(str(a) for a in args)
            if file is _sys.stderr:
                stderr_lines.append(s)
            else:
                output_lines.append(s)

        monkeypatch.setattr("builtins.print", _fake_print)

    # ------------------------------------------------------------------
    # Helper: load drift_check module for building fixture objects
    # ------------------------------------------------------------------
    @pytest.fixture(scope="class")
    def dc(self):
        import sys
        _LIB_PATH = Path(__file__).parent.parent.parent / "scripts" / "lib" / "drift_check.py"
        spec = importlib.util.spec_from_file_location("drift_check_t23", _LIB_PATH)
        mod = importlib.util.module_from_spec(spec)
        # Register before exec so @dataclass can resolve forward-reference annotations
        # (Python 3.14 + from __future__ import annotations requires module in sys.modules)
        sys.modules["drift_check_t23"] = mod
        try:
            spec.loader.exec_module(mod)
        except Exception:
            del sys.modules["drift_check_t23"]
            raise
        return mod

    # ------------------------------------------------------------------
    # 1. MISSING — version file absent → exit 1, no gh call
    # ------------------------------------------------------------------
    def test_drift_missing_exits_1_no_gh_call(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        When hook bundle version file is absent, cmd_cleanup must exit 1
        with a stderr message containing 'hooks not installed', and must NOT
        invoke any gh command.
        """
        repo_path = "/fake/repo/drift-missing"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        self._setup_cache(cache_dir, repo_path)

        missing_result = self._make_drift_result(dc, "MISSING", None)
        gh_calls: list = []

        def fake_check_hook_bundle(rp, ver):
            return missing_result

        def fake_run(cmd, **kwargs):
            if cmd[0] == "gh":
                gh_calls.append(cmd)
            return _git_result("")

        monkeypatch.setattr(gsa, "check_hook_bundle", fake_check_hook_bundle)
        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        stderr_lines: list[str] = []
        self._capture_print(monkeypatch, output_lines, stderr_lines)

        with pytest.raises(SystemExit) as exc_info:
            gsa.cmd_cleanup(cache_dir=cache_dir, repo_path=repo_path, interactive=False)

        assert exc_info.value.code == 1, (
            f"Expected exit 1 for MISSING drift, got {exc_info.value.code}"
        )
        combined_stderr = "\n".join(stderr_lines)
        assert "hooks not installed" in combined_stderr, (
            f"Expected 'hooks not installed' in stderr, got:\n{combined_stderr}"
        )
        assert gh_calls == [], (
            f"Expected no gh calls on MISSING drift, got: {gh_calls}"
        )

    # ------------------------------------------------------------------
    # 2. DRIFT — installed != expected → exit 1, both versions in stderr
    # ------------------------------------------------------------------
    def test_drift_version_mismatch_exits_1_no_gh_call(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        When installed version != expected, cmd_cleanup must exit 1.
        stderr must contain both the installed and expected version strings,
        and a /tcs-git-helpers:git-setup suggestion.
        No gh call must be attempted.
        """
        repo_path = "/fake/repo/drift-version"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        self._setup_cache(cache_dir, repo_path)

        drift_result = self._make_drift_result(dc, "DRIFT", "h0")
        gh_calls: list = []

        def fake_check_hook_bundle(rp, ver):
            return drift_result

        def fake_run(cmd, **kwargs):
            if cmd[0] == "gh":
                gh_calls.append(cmd)
            return _git_result("")

        monkeypatch.setattr(gsa, "check_hook_bundle", fake_check_hook_bundle)
        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        stderr_lines: list[str] = []
        self._capture_print(monkeypatch, output_lines, stderr_lines)

        with pytest.raises(SystemExit) as exc_info:
            gsa.cmd_cleanup(cache_dir=cache_dir, repo_path=repo_path, interactive=False)

        assert exc_info.value.code == 1, (
            f"Expected exit 1 for DRIFT, got {exc_info.value.code}"
        )
        combined_stderr = "\n".join(stderr_lines)
        assert "h0" in combined_stderr, (
            f"Expected installed version 'h0' in stderr:\n{combined_stderr}"
        )
        # The required version in the message is the module's
        # EXPECTED_HOOK_BUNDLE_VERSION constant, not the DriftResult's installed
        # value — assert against the constant so this doesn't rot on each bump.
        expected_version = gsa.EXPECTED_HOOK_BUNDLE_VERSION
        assert expected_version in combined_stderr, (
            f"Expected required version {expected_version!r} in stderr:\n{combined_stderr}"
        )
        assert "/tcs-git-helpers:git-setup" in combined_stderr, (
            f"Expected /tcs-git-helpers:git-setup suggestion in stderr:\n{combined_stderr}"
        )
        assert gh_calls == [], (
            f"Expected no gh calls on DRIFT, got: {gh_calls}"
        )

    # ------------------------------------------------------------------
    # 3. OK — refresh_stale_cache called exactly once before cache read
    # ------------------------------------------------------------------
    def test_ok_drift_calls_refresh_exactly_once(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        When drift check returns OK and gh is available, refresh_stale_cache
        must be called exactly once before the cache read.
        """
        repo_path = "/fake/repo/drift-ok"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        self._setup_cache(cache_dir, repo_path)

        ok_result = self._make_drift_result(dc, "OK", "h1")
        refresh_calls: list = []

        def fake_check_hook_bundle(rp, ver):
            return ok_result

        def fake_refresh(*, cache_dir, repo_path, default_branch="main"):
            refresh_calls.append((cache_dir, repo_path))

        def fake_run(cmd, **kwargs):
            if cmd[0] == "git":
                if "for-each-ref" in cmd:
                    return _git_result("feat/old-thing\nfix/another-thing\nmain")
                if "worktree" in cmd and "list" in cmd:
                    return _git_result("")
            # gh is "available": `gh --version` returns exit 0
            if cmd[0] == "gh" and "--version" in cmd:
                return _git_result("gh version 2.0.0")
            # gh is authenticated: `gh auth status` returns exit 0
            if cmd[0] == "gh" and "auth" in cmd and "status" in cmd:
                return _git_result("", returncode=0)
            return _git_result("")

        monkeypatch.setattr(gsa, "check_hook_bundle", fake_check_hook_bundle)
        monkeypatch.setattr(gsa, "refresh_stale_cache", fake_refresh)
        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: output_lines.append(s))

        gsa.cmd_cleanup(cache_dir=cache_dir, repo_path=repo_path, interactive=False)

        assert len(refresh_calls) == 1, (
            f"Expected refresh_stale_cache called once, got {len(refresh_calls)} calls"
        )

    # ------------------------------------------------------------------
    # 4. OK + gh unauthenticated → graceful fallback to existing cache
    # ------------------------------------------------------------------
    def test_ok_drift_gh_unauthenticated_falls_back_to_cache(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        When drift=OK but gh is unauthenticated (rc=4 on the gh pr list call),
        refresh is attempted, fails gracefully, stderr explains, and the
        existing cache content is used (candidates are listed, not "none").
        """
        repo_path = "/fake/repo/drift-ok-auth"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        self._setup_cache(cache_dir, repo_path)

        ok_result = self._make_drift_result(dc, "OK", "h1")
        refresh_calls: list = []

        def fake_check_hook_bundle(rp, ver):
            return ok_result

        def fake_refresh(*, cache_dir, repo_path, default_branch="main"):
            refresh_calls.append((cache_dir, repo_path))

        def fake_run(cmd, **kwargs):
            if cmd[0] == "gh":
                if "--version" in cmd:
                    m = MagicMock()
                    m.returncode = 0
                    m.stdout = "gh version 2.0.0"
                    m.stderr = ""
                    return m
                if "auth" in cmd and "status" in cmd:
                    # gh auth status returns non-zero when unauthenticated
                    m = MagicMock()
                    m.returncode = 1
                    m.stdout = ""
                    m.stderr = "You are not logged in"
                    return m
                return _git_result("")
            if cmd[0] == "git":
                if "for-each-ref" in cmd:
                    return _git_result("feat/old-thing\nfix/another-thing\nmain")
                if "worktree" in cmd and "list" in cmd:
                    return _git_result("")
            return _git_result("")

        monkeypatch.setattr(gsa, "check_hook_bundle", fake_check_hook_bundle)
        monkeypatch.setattr(gsa, "refresh_stale_cache", fake_refresh)
        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        stderr_lines: list[str] = []
        self._capture_print(monkeypatch, output_lines, stderr_lines)

        # Must not raise SystemExit
        try:
            gsa.cmd_cleanup(cache_dir=cache_dir, repo_path=repo_path, interactive=False)
        except SystemExit as exc:
            pytest.fail(f"cmd_cleanup raised SystemExit({exc.code}) on unauthenticated gh — must be fail-open")

        # Preflight contract: refresh_stale_cache must NOT be called when gh is unauthenticated
        assert len(refresh_calls) == 0, (
            f"Expected preflight to gate refresh (not called), but got {len(refresh_calls)} calls"
        )

        combined_stderr = "\n".join(stderr_lines)
        assert "unauthenticated" in combined_stderr.lower() or "falling back" in combined_stderr.lower(), (
            f"Expected unauthenticated/fallback explanation in stderr:\n{combined_stderr}"
        )

        # Cache content must still be shown (not silent "none")
        combined_output = "\n".join(output_lines)
        assert "feat/old-thing" in combined_output or "fix/another-thing" in combined_output, (
            f"Expected cached candidates in output on fallback, got:\n{combined_output}"
        )

    # ------------------------------------------------------------------
    # 5. OK + gh not installed → graceful fallback to existing cache
    # ------------------------------------------------------------------
    def test_ok_drift_gh_not_installed_falls_back_to_cache(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        When drift=OK but gh is not installed (OSError on subprocess.run),
        refresh is skipped, stderr explains, and existing cache content is used.
        """
        repo_path = "/fake/repo/drift-ok-nogh"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        self._setup_cache(cache_dir, repo_path)

        ok_result = self._make_drift_result(dc, "OK", "h1")

        def fake_check_hook_bundle(rp, ver):
            return ok_result

        def fake_run(cmd, **kwargs):
            if cmd[0] == "gh":
                raise OSError("gh not found")
            if cmd[0] == "git":
                if "for-each-ref" in cmd:
                    return _git_result("feat/old-thing\nfix/another-thing\nmain")
                if "worktree" in cmd and "list" in cmd:
                    return _git_result("")
            return _git_result("")

        monkeypatch.setattr(gsa, "check_hook_bundle", fake_check_hook_bundle)
        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        stderr_lines: list[str] = []
        self._capture_print(monkeypatch, output_lines, stderr_lines)

        try:
            gsa.cmd_cleanup(cache_dir=cache_dir, repo_path=repo_path, interactive=False)
        except SystemExit as exc:
            pytest.fail(f"cmd_cleanup raised SystemExit({exc.code}) on gh-not-installed — must be fail-open")

        combined_stderr = "\n".join(stderr_lines)
        assert "gh" in combined_stderr.lower() or "not installed" in combined_stderr.lower() or "not found" in combined_stderr.lower(), (
            f"Expected gh-not-installed explanation in stderr:\n{combined_stderr}"
        )

        # Cache content must still be shown
        combined_output = "\n".join(output_lines)
        assert "feat/old-thing" in combined_output or "fix/another-thing" in combined_output, (
            f"Expected cached candidates in output on fallback, got:\n{combined_output}"
        )

    # ------------------------------------------------------------------
    # 6. Pre-existing interactive prompt + delete path preserved end-to-end
    # ------------------------------------------------------------------
    def test_ok_drift_interactive_prompt_preserved(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        With drift=OK and a non-empty cache, the interactive prompt + delete
        path must be preserved. When user answers 'y', git branch -d is called.
        """
        repo_path = "/fake/repo/drift-ok-interactive"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        self._setup_cache(cache_dir, repo_path)

        ok_result = self._make_drift_result(dc, "OK", "h1")
        git_delete_calls: list = []

        def fake_check_hook_bundle(rp, ver):
            return ok_result

        def fake_refresh(*, cache_dir, repo_path, default_branch="main"):
            # No-op: do not overwrite cache; candidates from pre-seeded cache
            pass

        def fake_run(cmd, **kwargs):
            if cmd[0] == "gh" and "--version" in cmd:
                m = MagicMock()
                m.returncode = 0
                m.stdout = "gh version 2.0.0"
                m.stderr = ""
                return m
            if cmd[0] == "gh" and "auth" in cmd and "status" in cmd:
                return _git_result("", returncode=0)
            if cmd[0] == "git":
                if "for-each-ref" in cmd:
                    return _git_result("feat/old-thing\nfix/another-thing\nmain")
                if "worktree" in cmd and "list" in cmd:
                    return _git_result("")
                if "branch" in cmd and "-d" in cmd:
                    git_delete_calls.append(cmd)
                    return _git_result("")
            return _git_result("")

        monkeypatch.setattr(gsa, "check_hook_bundle", fake_check_hook_bundle)
        monkeypatch.setattr(gsa, "refresh_stale_cache", fake_refresh)
        monkeypatch.setattr("subprocess.run", fake_run)

        # Simulate user answering 'y' to first branch, 'n' to second
        answers = iter(["y", "n"])
        monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))

        output_lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: output_lines.append(s))

        gsa.cmd_cleanup(cache_dir=cache_dir, repo_path=repo_path, interactive=True)

        # git branch -d must have been called for the 'y' answer
        assert len(git_delete_calls) >= 1, (
            f"Expected at least one 'git branch -d' call, got: {git_delete_calls}"
        )

    # ------------------------------------------------------------------
    # 7. --yes deletes ALL candidates without prompting (agent/CI path)
    # ------------------------------------------------------------------
    def test_yes_flag_deletes_all_without_prompting(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        assume_yes=True with no TTY must delete every stale candidate via
        git branch -d and must NEVER call input(). This is the only deletion
        path available to agents/CI, which never get a TTY.
        """
        repo_path = "/fake/repo/cleanup-yes"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        self._setup_cache(cache_dir, repo_path)

        ok_result = self._make_drift_result(dc, "OK", "h1")
        git_delete_calls: list = []

        def fake_run(cmd, **kwargs):
            if cmd[0] == "gh" and "--version" in cmd:
                return _git_result("gh version 2.0.0")
            if cmd[0] == "gh" and "auth" in cmd and "status" in cmd:
                return _git_result("", returncode=0)
            if cmd[0] == "git":
                if "for-each-ref" in cmd:
                    return _git_result("feat/old-thing\nfix/another-thing\nmain")
                if "worktree" in cmd and "list" in cmd:
                    return _git_result("")
                if "branch" in cmd and ("-d" in cmd or "-D" in cmd):
                    git_delete_calls.append(cmd)
                    return _git_result("")
            return _git_result("")

        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: ok_result)
        monkeypatch.setattr(gsa, "refresh_stale_cache", lambda **kw: None)
        monkeypatch.setattr("subprocess.run", fake_run)

        def _no_input(prompt=""):
            raise AssertionError("input() must not be called when assume_yes=True")

        monkeypatch.setattr("builtins.input", _no_input)

        output_lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: output_lines.append(s))

        gsa.cmd_cleanup(
            cache_dir=cache_dir,
            repo_path=repo_path,
            interactive=False,
            assume_yes=True,
        )

        deleted = {c[-1] for c in git_delete_calls}
        assert deleted == {"feat/old-thing", "fix/another-thing"}, (
            f"Expected both candidates deleted, got: {git_delete_calls}"
        )
        combined = "\n".join(output_lines)
        assert "Deleted 2 branch(es)" in combined, combined

    # ------------------------------------------------------------------
    # 8. No TTY + no --yes → hint, delete nothing (not a silent no-op)
    # ------------------------------------------------------------------
    def test_no_tty_without_yes_prints_hint_and_deletes_nothing(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        Without a TTY and without --yes, cmd_cleanup must delete nothing and must
        print a hint pointing at --yes / manual deletion, rather than silently
        listing and exiting (the old behavior looked like a no-op).
        """
        repo_path = "/fake/repo/cleanup-no-tty"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        self._setup_cache(cache_dir, repo_path)

        ok_result = self._make_drift_result(dc, "OK", "h1")
        git_delete_calls: list = []

        def fake_run(cmd, **kwargs):
            if cmd[0] == "gh" and "--version" in cmd:
                return _git_result("gh version 2.0.0")
            if cmd[0] == "gh" and "auth" in cmd and "status" in cmd:
                return _git_result("", returncode=0)
            if cmd[0] == "git":
                if "for-each-ref" in cmd:
                    return _git_result("feat/old-thing\nfix/another-thing\nmain")
                if "worktree" in cmd and "list" in cmd:
                    return _git_result("")
                if "branch" in cmd and ("-d" in cmd or "-D" in cmd):
                    git_delete_calls.append(cmd)
                    return _git_result("")
            return _git_result("")

        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: ok_result)
        monkeypatch.setattr(gsa, "refresh_stale_cache", lambda **kw: None)
        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: output_lines.append(s))

        gsa.cmd_cleanup(
            cache_dir=cache_dir,
            repo_path=repo_path,
            interactive=False,
            assume_yes=False,
        )

        assert git_delete_calls == [], (
            f"Nothing should be deleted without a TTY or --yes: {git_delete_calls}"
        )
        combined = "\n".join(output_lines)
        assert "--yes" in combined, f"Expected a --yes hint in output:\n{combined}"


# ===========================================================================
# Tests for lazy drift_check loading (updated for T2.4)
# ===========================================================================

class TestLazyDriftCheckLoad:
    """
    Verify lazy drift_check loading behavior after T2.4 wiring.

    Post-T2.4 contract:
    - cmd_brief, cmd_json: NOW call _ensure_drift_check_loaded via _drift_gate.
      When drift_check.py is absent they exit(2) with a clear message.
    - cmd_overrides: still does NOT load drift_check — must succeed when absent.
    """

    def _make_module_with_broken_load(self, monkeypatch):
        """
        Return a freshly loaded gsa module with _load_drift_check patched to
        raise FileNotFoundError — simulating a missing drift_check.py.
        """
        import importlib
        import importlib.util

        spec = importlib.util.spec_from_file_location("git_status_audit_lazy", _MODULE_PATH)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        # Patch _load_drift_check on the freshly loaded module to always fail
        def broken_load():
            raise FileNotFoundError("drift_check.py not found (simulated)")

        monkeypatch.setattr(mod, "_load_drift_check", broken_load)
        # Reset lazy state so any _ensure_drift_check_loaded() call would attempt to load
        mod._drift_check_mod = None
        mod.check_hook_bundle = None
        mod.DriftStatus = None
        return mod

    def test_cmd_brief_exits_2_when_drift_check_missing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        cmd_brief calls _ensure_drift_check_loaded (via _drift_gate silent).
        When drift_check.py is absent the module must exit(2) with a clear
        error message — not silently succeed. This guards against accidental
        removal of the drift dependency.
        """
        mod = self._make_module_with_broken_load(monkeypatch)
        repo_path = "/fake/repo/lazy-brief"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", [])

        stderr_lines: list[str] = []

        import sys as _sys

        def _fake_print(*args, sep=" ", end="\n", file=None, flush=False):
            s = sep.join(str(a) for a in args)
            if file is _sys.stderr:
                stderr_lines.append(s)

        monkeypatch.setattr("builtins.print", _fake_print)
        monkeypatch.setattr(mod.subprocess, "run", lambda cmd, **kw: _git_result(""))

        with pytest.raises(SystemExit) as exc_info:
            mod.cmd_brief(cache_dir=cache_dir, repo_path=repo_path)

        assert exc_info.value.code == 2, (
            f"Expected exit(2) when drift_check.py is missing, got {exc_info.value.code}"
        )
        combined_stderr = "\n".join(stderr_lines)
        assert "drift_check.py" in combined_stderr or "Reinstall" in combined_stderr, (
            f"Expected clear error message, got: {combined_stderr!r}"
        )

    def test_cmd_json_exits_2_when_drift_check_missing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        cmd_json calls _ensure_drift_check_loaded (via _drift_gate non-silent).
        When drift_check.py is absent the module must exit(2).
        """
        mod = self._make_module_with_broken_load(monkeypatch)
        repo_path = "/fake/repo/lazy-json"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", STALE_ENTRIES)

        monkeypatch.setattr("builtins.print", lambda *a, **kw: None)

        with pytest.raises(SystemExit) as exc_info:
            mod.cmd_json(cache_dir=cache_dir, repo_path=repo_path)

        assert exc_info.value.code == 2, (
            f"Expected exit(2) when drift_check.py is missing, got {exc_info.value.code}"
        )

    def test_cmd_overrides_succeeds_without_drift_check(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """cmd_overrides must complete normally when drift_check.py is absent."""
        mod = self._make_module_with_broken_load(monkeypatch)
        repo_path = "/fake/repo/lazy-overrides"
        plugin_data = tmp_path / "plugin_data"
        (plugin_data / "audit").mkdir(parents=True)
        # No overrides.jsonl — exercises the "no overrides recorded yet" path

        monkeypatch.setattr("builtins.print", lambda s="", **_: None)

        mod.cmd_overrides(repo_path=repo_path, limit=20, plugin_data_dir=plugin_data)


# ===========================================================================
# Tests for T2.4: _drift_gate wired into cmd_default, cmd_brief, cmd_json
# ===========================================================================

class TestDriftGateAllModes:
    """
    T2.4: Verify _drift_gate is correctly wired into cmd_default (non-silent),
    cmd_brief (silent/fall-open), cmd_json (non-silent), and that cmd_overrides
    remains completely isolated from drift checks.

    CON-5: cmd_brief falls open on drift (SessionStart must not block).
    """

    def _make_drift_result(self, dc_mod, status_name: str, installed: str | None):
        status = dc_mod.DriftStatus[status_name]
        return dc_mod.DriftResult(status=status, installed_version=installed)

    def _capture_print(self, monkeypatch, output_lines, stderr_lines):
        import sys as _sys

        def _fake_print(*args, sep=" ", end="\n", file=None, flush=False):
            s = sep.join(str(a) for a in args)
            if file is _sys.stderr:
                stderr_lines.append(s)
            else:
                output_lines.append(s)

        monkeypatch.setattr("builtins.print", _fake_print)

    @pytest.fixture(scope="class")
    def dc(self):
        import sys
        _LIB_PATH = Path(__file__).parent.parent.parent / "scripts" / "lib" / "drift_check.py"
        spec = importlib.util.spec_from_file_location("drift_check_t24", _LIB_PATH)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["drift_check_t24"] = mod
        try:
            spec.loader.exec_module(mod)
        except Exception:
            del sys.modules["drift_check_t24"]
            raise
        return mod

    # ------------------------------------------------------------------
    # cmd_default: MISSING → exit 1, message contains 'hooks not installed'
    # ------------------------------------------------------------------

    def test_cmd_default_missing_exits_1_with_message(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        cmd_default with MISSING drift must exit 1 with a stderr message
        containing 'hooks not installed'.
        """
        repo_path = "/fake/repo/default-missing"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", [])

        missing_result = self._make_drift_result(dc, "MISSING", None)
        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: missing_result)

        output_lines: list[str] = []
        stderr_lines: list[str] = []
        self._capture_print(monkeypatch, output_lines, stderr_lines)

        with pytest.raises(SystemExit) as exc_info:
            gsa.cmd_default(cache_dir=cache_dir, repo_path=repo_path)

        assert exc_info.value.code == 1
        combined_stderr = "\n".join(stderr_lines)
        assert "hooks not installed" in combined_stderr, (
            f"Expected 'hooks not installed' in stderr:\n{combined_stderr}"
        )

    def test_cmd_default_drift_exits_1_with_versions(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        cmd_default with DRIFT must exit 1; stderr contains installed version,
        expected version, and /tcs-git-helpers:git-setup suggestion.
        """
        repo_path = "/fake/repo/default-drift"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", [])

        drift_result = self._make_drift_result(dc, "DRIFT", "h0")
        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: drift_result)

        output_lines: list[str] = []
        stderr_lines: list[str] = []
        self._capture_print(monkeypatch, output_lines, stderr_lines)

        with pytest.raises(SystemExit) as exc_info:
            gsa.cmd_default(cache_dir=cache_dir, repo_path=repo_path)

        assert exc_info.value.code == 1
        combined_stderr = "\n".join(stderr_lines)
        assert "h0" in combined_stderr
        assert "/tcs-git-helpers:git-setup" in combined_stderr

    def test_cmd_default_ok_produces_output(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        cmd_default with OK drift must not exit and must produce output.
        """
        repo_path = "/fake/repo/default-ok"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", [])

        ok_result = self._make_drift_result(dc, "OK", "h1")
        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: ok_result)

        def fake_run(cmd, **kwargs):
            if cmd[0] == "git":
                if "symbolic-ref" in cmd:
                    return _git_result("feat/my-feature")
                if "status" in cmd and "--porcelain" in cmd:
                    return _git_result("")
                if "rev-list" in cmd:
                    return _git_result("0\n0")
                if "for-each-ref" in cmd:
                    return _git_result("feat/my-feature\nmain")
                if "worktree" in cmd:
                    return _git_result("")
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        stderr_lines: list[str] = []
        self._capture_print(monkeypatch, output_lines, stderr_lines)

        gsa.cmd_default(cache_dir=cache_dir, repo_path=repo_path)

        assert output_lines, "cmd_default must produce output on OK drift"

    # ------------------------------------------------------------------
    # cmd_brief: MISSING → fall open, show '0 stale-merged', no exit
    # ------------------------------------------------------------------

    def test_cmd_brief_missing_falls_open_shows_zero_stale(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        cmd_brief with MISSING drift must NOT exit. CON-5: SessionStart is not
        the drift surface. The stale-count segment must show '0 stale-merged'
        when drift is not OK (fall-open / safe default).
        """
        repo_path = "/fake/repo/brief-missing"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        # Cache has entries but drift is MISSING → stale count must be 0
        _write_stale_cache(cache_dir, repo_path, "main", STALE_ENTRIES)

        missing_result = self._make_drift_result(dc, "MISSING", None)
        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: missing_result)

        def fake_run(cmd, **kwargs):
            if cmd[0] == "git":
                if "symbolic-ref" in cmd:
                    return _git_result("feat/my-feature")
                if "status" in cmd and "--porcelain" in cmd:
                    return _git_result("")
                if "rev-list" in cmd:
                    return _git_result("0\n0")
                if "for-each-ref" in cmd:
                    return _git_result("feat/my-feature\nmain")
                if "worktree" in cmd:
                    return _git_result("")
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        stderr_lines: list[str] = []
        self._capture_print(monkeypatch, output_lines, stderr_lines)

        # Must not raise SystemExit
        try:
            gsa.cmd_brief(cache_dir=cache_dir, repo_path=repo_path)
        except SystemExit as exc:
            pytest.fail(f"cmd_brief raised SystemExit({exc.code}) on MISSING drift — must fall open per CON-5")

        assert output_lines, "cmd_brief must still produce output on MISSING drift"
        brief_line = output_lines[0]
        parts = brief_line.split(" • ")
        assert len(parts) >= 4, f"Expected ≥4 segments, got: {brief_line!r}"
        assert "0 stale-merged" in parts[3], (
            f"On MISSING drift, stale-count segment must be '0 stale-merged', got: {parts[3]!r}"
        )

    def test_cmd_brief_drift_falls_open_shows_zero_stale(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        cmd_brief with DRIFT status must NOT exit. CON-5: SessionStart is not
        the drift surface. The stale-count segment must show '0 stale-merged'
        when drift is not OK (fall-open / safe default).

        Mirrors test_cmd_brief_missing_falls_open_shows_zero_stale but uses
        DRIFT status, locking in that drift_ok = drift.status.value == "OK"
        and both MISSING and DRIFT share the same fall-open code path.
        """
        repo_path = "/fake/repo/brief-drift"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        # Cache has entries but drift is DRIFT → stale count must be 0
        _write_stale_cache(cache_dir, repo_path, "main", STALE_ENTRIES)

        drift_result = self._make_drift_result(dc, "DRIFT", "h0")
        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: drift_result)

        def fake_run(cmd, **kwargs):
            if cmd[0] == "git":
                if "symbolic-ref" in cmd:
                    return _git_result("feat/my-feature")
                if "status" in cmd and "--porcelain" in cmd:
                    return _git_result("")
                if "rev-list" in cmd:
                    return _git_result("0\n0")
                if "for-each-ref" in cmd:
                    return _git_result("feat/my-feature\nmain")
                if "worktree" in cmd:
                    return _git_result("")
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        stderr_lines: list[str] = []
        self._capture_print(monkeypatch, output_lines, stderr_lines)

        # Must not raise SystemExit
        try:
            gsa.cmd_brief(cache_dir=cache_dir, repo_path=repo_path)
        except SystemExit as exc:
            pytest.fail(f"cmd_brief raised SystemExit({exc.code}) on DRIFT status — must fall open per CON-5")

        assert output_lines, "cmd_brief must still produce output on DRIFT status"
        brief_line = output_lines[0]
        parts = brief_line.split(" • ")
        assert len(parts) >= 4, f"Expected ≥4 segments, got: {brief_line!r}"
        assert "0 stale-merged" in parts[3], (
            f"On DRIFT status, stale-count segment must be '0 stale-merged', got: {parts[3]!r}"
        )

    def test_cmd_brief_ok_shows_real_stale_count(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        cmd_brief with OK drift must show the real stale count from cache.
        """
        repo_path = "/fake/repo/brief-ok"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", STALE_ENTRIES)

        ok_result = self._make_drift_result(dc, "OK", "h1")
        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: ok_result)

        def fake_run(cmd, **kwargs):
            if cmd[0] == "git":
                if "symbolic-ref" in cmd:
                    return _git_result("feat/my-feature")
                if "status" in cmd and "--porcelain" in cmd:
                    return _git_result("")
                if "rev-list" in cmd:
                    return _git_result("0\n0")
                if "for-each-ref" in cmd:
                    return _git_result("feat/my-feature\nfeat/old-thing\nfix/another-thing\nmain")
                if "worktree" in cmd:
                    return _git_result("")
            return _git_result("")

        monkeypatch.setattr("subprocess.run", fake_run)

        output_lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: output_lines.append(s))

        gsa.cmd_brief(cache_dir=cache_dir, repo_path=repo_path)

        assert output_lines, "cmd_brief must produce output"
        brief_line = output_lines[0]
        parts = brief_line.split(" • ")
        assert len(parts) >= 4
        assert f"{len(STALE_ENTRIES)} stale-merged" in parts[3], (
            f"On OK drift, stale-count must show {len(STALE_ENTRIES)}, got: {parts[3]!r}"
        )

    # ------------------------------------------------------------------
    # cmd_json: MISSING → exit 1; DRIFT → exit 1; OK → produces JSON
    # ------------------------------------------------------------------

    def test_cmd_json_missing_exits_1(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        cmd_json with MISSING drift must exit 1 with a stderr message.
        """
        repo_path = "/fake/repo/json-missing"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", [])

        missing_result = self._make_drift_result(dc, "MISSING", None)
        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: missing_result)

        output_lines: list[str] = []
        stderr_lines: list[str] = []
        self._capture_print(monkeypatch, output_lines, stderr_lines)

        with pytest.raises(SystemExit) as exc_info:
            gsa.cmd_json(cache_dir=cache_dir, repo_path=repo_path)

        assert exc_info.value.code == 1
        combined_stderr = "\n".join(stderr_lines)
        assert "hooks not installed" in combined_stderr, (
            f"Expected 'hooks not installed' in stderr:\n{combined_stderr}"
        )

    def test_cmd_json_drift_exits_1(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        cmd_json with DRIFT must exit 1 and mention installed/expected versions.
        """
        repo_path = "/fake/repo/json-drift"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", [])

        drift_result = self._make_drift_result(dc, "DRIFT", "h0")
        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: drift_result)

        output_lines: list[str] = []
        stderr_lines: list[str] = []
        self._capture_print(monkeypatch, output_lines, stderr_lines)

        with pytest.raises(SystemExit) as exc_info:
            gsa.cmd_json(cache_dir=cache_dir, repo_path=repo_path)

        assert exc_info.value.code == 1
        combined_stderr = "\n".join(stderr_lines)
        assert "h0" in combined_stderr

    def test_cmd_json_ok_emits_valid_json(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        cmd_json with OK drift must not exit and must emit valid JSON.
        """
        repo_path = "/fake/repo/json-ok"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", STALE_ENTRIES)

        ok_result = self._make_drift_result(dc, "OK", "h1")
        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: ok_result)

        output_lines: list[str] = []
        monkeypatch.setattr("builtins.print", lambda s="", **_: output_lines.append(s))

        gsa.cmd_json(cache_dir=cache_dir, repo_path=repo_path)

        combined = "\n".join(output_lines)
        data = json.loads(combined)
        assert "stale_branches" in data

    # ------------------------------------------------------------------
    # cmd_overrides: drift check NOT performed (isolation test)
    # ------------------------------------------------------------------

    def test_cmd_overrides_no_drift_check(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        cmd_overrides must NOT call check_hook_bundle — this mode does not
        depend on hook state.
        """
        repo_path = "/fake/repo/overrides-isolation"
        plugin_data = tmp_path / "plugin_data"
        (plugin_data / "audit").mkdir(parents=True)

        drift_calls: list = []

        def spy_check_hook_bundle(rp, ver):
            drift_calls.append((rp, ver))
            return self._make_drift_result(dc, "OK", "h1")

        monkeypatch.setattr(gsa, "check_hook_bundle", spy_check_hook_bundle)
        monkeypatch.setattr("builtins.print", lambda s="", **_: None)

        gsa.cmd_overrides(repo_path=repo_path, limit=20, plugin_data_dir=plugin_data)

        assert drift_calls == [], (
            f"cmd_overrides must NOT call check_hook_bundle, but got calls: {drift_calls}"
        )

    # ------------------------------------------------------------------
    # cmd_cleanup refactored to use _drift_gate: re-verify MISSING/DRIFT
    # still exit 1 (regression guard after _drift_gate refactor in T2.4)
    # ------------------------------------------------------------------

    def test_cmd_cleanup_still_exits_1_on_missing_after_refactor(
        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """
        After refactoring cmd_cleanup to use _drift_gate, MISSING drift must
        still exit 1 — regression guard.
        """
        repo_path = "/fake/repo/cleanup-refactor-missing"
        cache_dir = tmp_path / "cache"
        cache_dir.mkdir()
        _write_stale_cache(cache_dir, repo_path, "main", [])

        missing_result = self._make_drift_result(dc, "MISSING", None)
        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: missing_result)

        stderr_lines: list[str] = []
        self._capture_print(monkeypatch, [], stderr_lines)

        with pytest.raises(SystemExit) as exc_info:
            gsa.cmd_cleanup(cache_dir=cache_dir, repo_path=repo_path, interactive=False)

        assert exc_info.value.code == 1
        assert "hooks not installed" in "\n".join(stderr_lines)


# ===========================================================================
# #341: the drift gate says what to do first, then to re-run the command
# ===========================================================================

class TestDriftGateNextStep:
    """
    A user who ran /tcs-git-helpers:git-audit --cleanup on a repo with an
    outdated hook bundle was told only to update. The message now names the
    update that fits the direction of the drift and says to re-run the
    command afterwards. Hooks newer than the plugin need a plugin update:
    git-setup refuses to downgrade them (#221).
    """

    def _gate(self, gsa, monkeypatch, status_name, installed):
        gsa._ensure_drift_check_loaded()
        dc = gsa._drift_check_mod
        result = dc.DriftResult(status=dc.DriftStatus[status_name], installed_version=installed)
        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: result)
        monkeypatch.setattr(gsa, "EXPECTED_HOOK_BUNDLE_VERSION", "h16")
        with pytest.raises(SystemExit) as exc_info:
            gsa._drift_gate("/fake/repo", silent=False)
        assert exc_info.value.code == 1

    def test_older_hooks_name_the_update_then_the_rerun(self, gsa, monkeypatch, capsys):
        self._gate(gsa, monkeypatch, "DRIFT", "h15")
        err = capsys.readouterr().err
        assert "installed hooks are h15" in err
        assert "/tcs-git-helpers:git-setup --update" in err
        assert "then run this command again" in err

    def test_newer_hooks_name_a_plugin_update_not_git_setup(self, gsa, monkeypatch, capsys):
        self._gate(gsa, monkeypatch, "DRIFT", "h17")
        err = capsys.readouterr().err
        assert "newer than this plugin" in err
        assert "update the tcs-git-helpers plugin" in err
        assert "git-setup" not in err
        assert "then run this command again" in err

    def test_unparsable_marker_reads_as_older(self, gsa, monkeypatch, capsys):
        self._gate(gsa, monkeypatch, "DRIFT", "v2")
        err = capsys.readouterr().err
        assert "/tcs-git-helpers:git-setup --update" in err

    def test_missing_hooks_name_the_install_then_the_rerun(self, gsa, monkeypatch, capsys):
        self._gate(gsa, monkeypatch, "MISSING", None)
        err = capsys.readouterr().err
        assert "hooks not installed" in err
        assert "/tcs-git-helpers:git-setup" in err
        assert "then run this command again" in err


# ===========================================================================
# --harness mode (spec 028 F9, #345; SDD ADR-15)
# ===========================================================================

_LIB_HARNESS = (
    Path(__file__).parent.parent.parent / "templates" / "githooks" / "lib-harness.sh"
)

_PRINTABLE_LINE = re.compile(r"[\x20-\x7e]*")


def _harness_record(repo: str, ts: str, **overrides) -> dict:
    """One record in the ADR-13 layout, with every field present."""
    record = {
        "v": 1,
        "ts": ts,
        "repo": repo,
        "branch": "main",
        "hook": "post-merge",
        "op": "merge",
        "range": "abc1234..def5678",
        "gate": "ok",
        "tamper": [],
        "tamper_total": 0,
        "paths": [".githooks/pre-commit"],
        "paths_total": 1,
        "truncated": False,
        "escaped": False,
    }
    record.update(overrides)
    return record


def _bash_sanitize(value: bytes) -> str:
    """The hook's own sanitiser, run through bash on the raw bytes."""
    result = subprocess.run(
        ["bash", "-c", '. "$1" && harness_sanitize "$2"', "_", str(_LIB_HARNESS), value],
        capture_output=True,
        check=True,
    )
    return result.stdout.decode("ascii")


class TestHarnessMode:
    """git-audit --harness: the reader of audit/harness.jsonl (PRD AC-9.3, 9.6, 9.8-9.10)."""

    REPO = "/fake/repo/my-repo"
    OTHER = "/fake/repo/other-repo"

    @pytest.fixture()
    def data_dir(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        # Never the real ~/.claude: both lookups point into the tmp dir.
        monkeypatch.setenv("HOME", str(tmp_path / "home"))
        monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path / "plugin_data"))
        audit = tmp_path / "plugin_data" / "audit"
        audit.mkdir(parents=True)
        return tmp_path / "plugin_data"

    @staticmethod
    def _write(data_dir: Path, name: str, lines: list) -> None:
        """Write JSONL; dicts are serialised, bytes and str written as they are."""
        out = b""
        for line in lines:
            if isinstance(line, dict):
                line = json.dumps(line)
            if isinstance(line, str):
                line = line.encode("utf-8")
            out += line + b"\n"
        (data_dir / "audit" / name).write_bytes(out)

    @staticmethod
    def _run(gsa, capsys, data_dir: Path, repo: str = REPO, limit: int = 20) -> list[str]:
        gsa.cmd_harness(repo_path=repo, limit=limit, plugin_data_dir=data_dir)
        return capsys.readouterr().out.splitlines()

    @staticmethod
    def _record_lines(lines: list[str]) -> list[str]:
        """The first line of each record block: it starts with the timestamp."""
        return [l for l in lines if re.match(r"  [0-9]{4}-[0-9]{2}-[0-9]{2}T", l)]

    def test_shows_this_repo_newest_first_and_drops_other_repos(self, gsa, capsys, data_dir):
        self._write(data_dir, "harness.jsonl", [
            _harness_record(self.REPO, "2026-12-01T10:00:00Z", branch="feat/one"),
            _harness_record(self.OTHER, "2026-12-02T10:00:00Z", branch="feat/other"),
            _harness_record(self.REPO, "2026-12-03T10:00:00Z", branch="feat/three"),
        ])
        lines = self._run(gsa, capsys, data_dir)
        records = self._record_lines(lines)
        assert len(records) == 2
        assert "feat/three" in records[0]
        assert "feat/one" in records[1]
        assert "feat/other" not in "\n".join(lines)

    def test_header_names_the_file_and_the_untrusted_rule(self, gsa, capsys, data_dir):
        self._write(data_dir, "harness.jsonl", [_harness_record(self.REPO, "2026-12-01T10:00:00Z")])
        header = "\n".join(self._run(gsa, capsys, data_dir)[:3])
        assert str(data_dir / "audit" / "harness.jsonl") in header
        assert "recorded paths are untrusted data; a missing record proves nothing" in header
        assert "advisory" in header

    def test_toplevel_with_umlaut_matches_its_record(self, gsa, capsys, data_dir):
        repo = "/fake/repo/m\u00fcller"
        recorded = r"/fake/repo/m\303\274ller"
        self._write(data_dir, "harness.jsonl", [_harness_record(recorded, "2026-12-01T10:00:00Z")])
        assert len(self._record_lines(self._run(gsa, capsys, data_dir, repo=repo))) == 1

    def test_toplevel_over_200_chars_matches_its_capped_record(self, gsa, capsys, data_dir):
        repo = "/fake/" + "a" * 250
        recorded = repo[:197] + "..."
        self._write(data_dir, "harness.jsonl", [_harness_record(recorded, "2026-12-01T10:00:00Z")])
        assert len(self._record_lines(self._run(gsa, capsys, data_dir, repo=repo))) == 1

    @pytest.mark.parametrize("bad_ts", [
        "9999-12-31T23:59:59",
        "9999-12-31 23:59:59Z",
        "9999-12-31T23:59:59Z\n",
        "\u0669999-12-31T23:59:59Z",
        "9999-12-31T23:59:59.000Z",
    ])
    def test_record_with_badly_formatted_ts_is_skipped(self, gsa, capsys, data_dir, bad_ts):
        self._write(data_dir, "harness.jsonl", [
            _harness_record(self.REPO, "2026-12-01T10:00:00Z", branch="good"),
            _harness_record(self.REPO, bad_ts, branch="forged"),
        ])
        out = "\n".join(self._run(gsa, capsys, data_dir))
        assert "good" in out
        assert "forged" not in out

    def test_equal_ts_list_the_later_appended_record_first(self, gsa, capsys, data_dir):
        ts = "2026-12-01T10:00:00Z"
        self._write(data_dir, "harness.jsonl", [
            _harness_record(self.REPO, ts, branch="first"),
            _harness_record(self.REPO, "2026-12-02T10:00:00Z", branch="newest"),
            _harness_record(self.REPO, ts, branch="second"),
        ])
        records = self._record_lines(self._run(gsa, capsys, data_dir))
        assert ["newest" in records[0], "second" in records[1], "first" in records[2]] == [True] * 3

    def test_limit_under_equal_ts_keeps_the_later_appended_records(self, gsa, capsys, data_dir):
        ts = "2026-12-01T10:00:00Z"
        self._write(data_dir, "harness.jsonl.1", [_harness_record(self.REPO, ts, branch="t0")])
        self._write(data_dir, "harness.jsonl", [
            _harness_record(self.REPO, ts, branch=f"t{n}") for n in range(1, 4)
        ])
        records = self._record_lines(self._run(gsa, capsys, data_dir, limit=2))
        assert [r.split("branch ")[1].split("'")[1] for r in records] == ["t3", "t2"]

    def test_default_limit_shows_newest_20(self, gsa, capsys, data_dir):
        self._write(data_dir, "harness.jsonl", [
            _harness_record(self.REPO, f"2026-12-{d:02d}T10:00:00Z", branch=f"b{d:02d}")
            for d in range(1, 26)
        ])
        records = self._record_lines(self._run(gsa, capsys, data_dir))
        assert len(records) == 20
        assert "b25" in records[0]
        assert "b06" in records[-1]

    def test_limit_3_shows_newest_3(self, gsa, capsys, data_dir):
        self._write(data_dir, "harness.jsonl", [
            _harness_record(self.REPO, f"2026-12-{d:02d}T10:00:00Z", branch=f"b{d:02d}")
            for d in range(1, 10)
        ])
        records = self._record_lines(self._run(gsa, capsys, data_dir, limit=3))
        assert len(records) == 3
        assert "b09" in records[0]
        assert "b07" in records[2]

    def test_main_harness_defaults_to_20(self, gsa, capsys, data_dir, monkeypatch):
        self._write(data_dir, "harness.jsonl", [
            _harness_record(self.REPO, f"2026-12-{d:02d}T10:00:00Z") for d in range(1, 26)
        ])
        monkeypatch.setattr(gsa, "_get_repo_toplevel_bytes", lambda: self.REPO.encode())
        gsa.main(["--harness"])
        assert len(self._record_lines(capsys.readouterr().out.splitlines())) == 20

    def test_main_harness_honours_limit(self, gsa, capsys, data_dir, monkeypatch):
        self._write(data_dir, "harness.jsonl", [
            _harness_record(self.REPO, f"2026-12-{d:02d}T10:00:00Z") for d in range(1, 26)
        ])
        monkeypatch.setattr(gsa, "_get_repo_toplevel_bytes", lambda: self.REPO.encode())
        gsa.main(["--harness", "--limit", "3"])
        assert len(self._record_lines(capsys.readouterr().out.splitlines())) == 3

    @pytest.mark.parametrize("bad", ["0", "-1", "x"])
    def test_limit_below_one_is_rejected(self, gsa, capsys, bad):
        with pytest.raises(SystemExit) as exc:
            gsa.main(["--harness", "--limit", bad])
        assert exc.value.code == 2
        assert "--limit" in capsys.readouterr().err

    def test_limit_help_is_not_about_overrides_only(self, gsa, capsys):
        with pytest.raises(SystemExit):
            gsa.main(["--help"])
        help_text = " ".join(capsys.readouterr().out.split())
        assert "Number of override events" not in help_text
        assert "--harness" in help_text

    def test_equal_ts_across_rotated_files_list_current_file_first(self, gsa, capsys, data_dir):
        ts = "2026-12-01T10:00:00Z"
        for name, branch in [("harness.jsonl.3", "r3"), ("harness.jsonl.2", "r2"),
                             ("harness.jsonl.1", "r1"), ("harness.jsonl", "r0")]:
            self._write(data_dir, name, [_harness_record(self.REPO, ts, branch=branch)])
        records = self._record_lines(self._run(gsa, capsys, data_dir))
        assert [r.split("branch ")[1].split("'")[1] for r in records] == ["r0", "r1", "r2", "r3"]

    def test_rotated_records_sort_by_ts_across_files(self, gsa, capsys, data_dir):
        self._write(data_dir, "harness.jsonl.2", [_harness_record(self.REPO, "2026-12-01T10:00:00Z", branch="old")])
        self._write(data_dir, "harness.jsonl", [_harness_record(self.REPO, "2026-12-09T10:00:00Z", branch="new")])
        records = self._record_lines(self._run(gsa, capsys, data_dir))
        assert ["'new'" in records[0], "'old'" in records[1]] == [True, True]

    @pytest.mark.parametrize("gate,unconfirmed", [("ok", False), ("tamper", True), ("unavailable", True)])
    def test_gate_other_than_ok_is_marked_unconfirmed(self, gsa, capsys, data_dir, gate, unconfirmed):
        self._write(data_dir, "harness.jsonl", [_harness_record(self.REPO, "2026-12-01T10:00:00Z", gate=gate)])
        records = self._record_lines(self._run(gsa, capsys, data_dir))
        assert ("[unconfirmed]" in records[0]) is unconfirmed

    def test_tamper_entries_and_cut_lists_are_shown(self, gsa, capsys, data_dir):
        tamper = [{"file": f"hook{i}", "reason": "differs"} for i in range(10)]
        paths = [f"p{i}" for i in range(20)]
        self._write(data_dir, "harness.jsonl", [_harness_record(
            self.REPO, "2026-12-01T10:00:00Z", gate="tamper", tamper=tamper, tamper_total=12,
            paths=paths, paths_total=25, truncated=True,
        )])
        out = self._run(gsa, capsys, data_dir)
        assert sum(1 for l in out if l.strip().startswith("tamper: ")) == 10
        assert sum(1 for l in out if l.strip().startswith("path: ")) == 20
        assert "    tamper: 'hook0' (differs)" in out
        assert "    (+2 more, list cut)" in out
        assert "    (+5 more, list cut)" in out

    def test_forged_long_lists_are_cut_at_the_hook_limits(self, gsa, capsys, data_dir):
        # A hand-written record may carry far more entries than the hook writes
        # (10 tamper, 20 paths) and totals that undercount them.
        tamper = [{"file": f"h{i}", "reason": "x"} for i in range(80)]
        paths = [f"p{i}" for i in range(400)]
        self._write(data_dir, "harness.jsonl", [_harness_record(
            self.REPO, "2026-12-01T10:00:00Z", gate="tamper", tamper=tamper, tamper_total=1,
            paths=paths, paths_total=1, truncated=True,
        )])
        out = self._run(gsa, capsys, data_dir)
        assert sum(1 for l in out if l.strip().startswith("tamper: ")) == 10
        assert sum(1 for l in out if l.strip().startswith("path: ")) == 20
        assert "    (+70 more, list cut)" in out
        assert "    (+380 more, list cut)" in out

    @pytest.mark.parametrize("size,kept", [(8192, True), (8193, False)])
    def test_line_cap_is_8_kib_without_the_newline(self, gsa, capsys, data_dir, size, kept):
        assert gsa.HARNESS_MAX_LINE == 8192
        base = json.dumps(_harness_record(self.REPO, "2026-12-01T10:00:00Z", branch="b-cap"))
        pad = size - len(base.encode())
        line = json.dumps(_harness_record(self.REPO, "2026-12-01T10:00:00Z", branch="b-cap" + "x" * pad))
        assert len(line.encode()) == size
        self._write(data_dir, "harness.jsonl", [line])
        out = "\n".join(self._run(gsa, capsys, data_dir))
        assert ("b-cap" in out) is kept

    @pytest.mark.parametrize("with_record", [False, True])
    def test_hostile_log_path_is_shown_with_question_marks(self, gsa, capsys, tmp_path, with_record):
        # The header path comes from HOME / CLAUDE_PLUGIN_DATA, not from the log.
        hostile = tmp_path / "pd\x1b[31m\u202e"
        (hostile / "audit").mkdir(parents=True)
        if with_record:
            self._write(hostile, "harness.jsonl", [_harness_record(self.REPO, "2026-12-01T10:00:00Z")])
        out = self._run(gsa, capsys, hostile)
        assert all(_PRINTABLE_LINE.fullmatch(l) for l in out), out
        assert "pd?[31m?" in "\n".join(out)
        assert len(self._record_lines(out)) == (1 if with_record else 0)

    def test_quote_in_path_is_escaped_like_the_terminal_warning(self, gsa, capsys, data_dir):
        self._write(data_dir, "harness.jsonl", [_harness_record(
            self.REPO, "2026-12-01T10:00:00Z", paths=["it's"], paths_total=1)])
        assert "    path: 'it'\\''s'" in self._run(gsa, capsys, data_dir)

    def test_hostile_lines_are_skipped_or_shown_with_question_marks(self, gsa, capsys, data_dir):
        ts = "2026-12-01T10:00:00Z"
        rec = lambda **kw: _harness_record(self.REPO, ts, **kw)  # noqa: E731
        lines = [
            rec(paths=["esc\u001b[31mred"], branch="b-esc"),
            rec(paths=["line\u2028sep"], branch="b-ls"),
            rec(paths=["bidi\u202egnp.exe"], branch="b-bidi\u2066"),
            rec(paths=["lone\ud800surrogate"], branch="b-sur"),
            json.dumps(rec(branch="b-raw")).replace("b-raw", "b-raw\xff").encode("latin-1"),
            "[1, 2, 3]",
            '"just a string"',
            "null",
            "{not json",
            "[" * 4000 + "]" * 4000,
            rec(paths="not-a-list", branch="b-wrong1"),
            rec(tamper_total="3", branch="b-wrong2"),
            rec(truncated=1, branch="b-wrong3"),
            rec(paths_total=True, branch="b-wrong4"),
            rec(tamper=[{"file": 1, "reason": "differs"}], branch="b-wrong5"),
            rec(tamper=["x"], branch="b-wrong6"),
            rec(v="1", branch="b-wrong7"),
            {k: v for k, v in rec(branch="b-missing").items() if k != "gate"},
            rec(paths=["x" * 9216], branch="b-9kib"),
            b"\xff\xfe\x00garbage",
            "",
            rec(branch="b-last"),
        ]
        self._write(data_dir, "harness.jsonl", lines)
        out = self._run(gsa, capsys, data_dir, limit=100)
        assert all(_PRINTABLE_LINE.fullmatch(l) for l in out), out
        text = "\n".join(out)
        for shown in ["b-esc", "b-ls", "b-bidi?", "b-sur", "b-raw?", "b-last",
                      "'esc?[31mred'", "'line?sep'", "'bidi?gnp.exe'", "'lone?surrogate'"]:
            assert shown in text, shown
        for skipped in ["b-wrong", "b-missing", "b-9kib"]:
            assert skipped not in text, skipped
        assert len(self._record_lines(out)) == 6

    def test_missing_log_prints_one_line_naming_the_file(self, gsa, capsys, data_dir):
        out = self._run(gsa, capsys, data_dir)
        assert len(out) == 1
        assert "no harness warnings recorded for this repository" in out[0]
        assert str(data_dir / "audit" / "harness.jsonl") in out[0]

    def test_no_matching_record_prints_one_line(self, gsa, capsys, data_dir):
        self._write(data_dir, "harness.jsonl", [_harness_record(self.OTHER, "2026-12-01T10:00:00Z")])
        out = self._run(gsa, capsys, data_dir)
        assert len(out) == 1
        assert "no harness warnings recorded for this repository" in out[0]

    def test_unreadable_log_exits_zero(self, gsa, capsys, data_dir, monkeypatch):
        (data_dir / "audit" / "harness.jsonl").mkdir()
        monkeypatch.setattr(gsa, "_get_repo_toplevel_bytes", lambda: self.REPO.encode())
        gsa.main(["--harness"])
        out = capsys.readouterr().out.splitlines()
        assert len(out) == 1
        assert "no harness warnings recorded" in out[0]

    @pytest.mark.parametrize("value", [
        "/repo/m\u00fcller".encode(),
        ("/repo/" + "a" * 250).encode(),
        ("/" + "a" * 196 + "\u00fc" + "tail").encode(),
        ("/" + "a" * 199 + "\u00fc").encode(),
        b"/repo/it's",
        b"/repo/back\\slash",
        b"/repo/tab\there\x1b[0m",
        b"/repo/raw\xff",
        b"",
    ])
    @pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash to run the hook sanitiser")
    def test_sanitize_like_hook_matches_the_bash_function(self, gsa, value):
        assert gsa._sanitize_like_hook(value) == _bash_sanitize(value)


class TestOverridesUntrustedLog:
    """git-audit --overrides reads overrides.jsonl as untrusted input (#363)."""

    REPO = "/fake/repo/my-repo"

    @pytest.fixture()
    def data_dir(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        monkeypatch.setenv("HOME", str(tmp_path / "home"))
        monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path / "plugin_data"))
        (tmp_path / "plugin_data" / "audit").mkdir(parents=True)
        return tmp_path / "plugin_data"

    @classmethod
    def _event(cls, n: int, **over) -> dict:
        event = {
            "ts": f"2026-11-0{n}T10:00:00Z", "repo": cls.REPO, "branch": f"feat/b{n}",
            "hook": "block-bad-git-ops", "env_var": f"CLAUDE_ALLOW_RULE_{n}", "master": False,
            "command": "git push --force", "pattern": "", "tool_input_truncated": False,
        }
        event.update(over)
        return event

    @staticmethod
    def _write(data_dir: Path, name: str, lines: list) -> None:
        out = b""
        for line in lines:
            if isinstance(line, dict):
                line = json.dumps(line)
            if isinstance(line, str):
                line = line.encode("utf-8")
            out += line + b"\n"
        (data_dir / "audit" / name).write_bytes(out)

    def test_bad_lines_are_skipped_and_the_valid_events_listed(self, gsa, data_dir, capsys):
        self._write(data_dir, "overrides.jsonl", [
            self._event(1),
            b'{"repo": "/fake/repo/my-repo", "env_var": "CLAUDE_ALLOW_X\xff", "ts": "2026-11-02T10:00:00Z"}',
            "[1, 2]",
            json.dumps(self._event(3, branch="x" * (1024 * 1024))),
            self._event(4, ts=12345),
            self._event(5, branch="feat/\u001b[31mred"),
            self._event(6),
        ])

        gsa.cmd_overrides(repo_path=self.REPO, limit=20, plugin_data_dir=data_dir)

        out = capsys.readouterr().out
        assert "CLAUDE_ALLOW_RULE_1" in out and "CLAUDE_ALLOW_RULE_6" in out
        assert "CLAUDE_ALLOW_X?" in out          # invalid UTF-8 shown as ?
        assert "CLAUDE_ALLOW_RULE_3" not in out  # a line over 1 MiB is skipped
        assert "CLAUDE_ALLOW_RULE_4" in out      # a non-string ts reads as ?
        assert "\u001b" not in out and "feat/?[31mred" in out
        # the non-object and the oversized line: dropped, but not silently
        assert "WARNING: 2 line(s) of the overrides log could not be read" in out

    def test_a_long_command_does_not_drop_the_event(self, gsa, data_dir, capsys):
        # ask-guard.sh logs the whole command; the row must still be listed.
        self._write(data_dir, "overrides.jsonl", [self._event(1, command="echo " + "y" * 20000)])

        gsa.cmd_overrides(repo_path=self.REPO, limit=20, plugin_data_dir=data_dir)

        out = capsys.readouterr().out
        assert "CLAUDE_ALLOW_RULE_1" in out and "WARNING" not in out

    def test_a_clean_log_carries_no_warning(self, gsa, data_dir, capsys):
        self._write(data_dir, "overrides.jsonl", [self._event(1)])

        gsa.cmd_overrides(repo_path=self.REPO, limit=20, plugin_data_dir=data_dir)

        assert "WARNING" not in capsys.readouterr().out

    def test_only_unreadable_lines_do_not_read_as_no_overrides(self, gsa, data_dir, capsys):
        self._write(data_dir, "overrides.jsonl", [json.dumps(self._event(1, branch="x" * (1024 * 1024)))])

        gsa.cmd_overrides(repo_path=self.REPO, limit=20, plugin_data_dir=data_dir)

        out = capsys.readouterr().out
        assert "no overrides recorded yet" not in out
        assert "1 line(s) of the overrides log could not be read" in out

    @pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-000 file")
    def test_an_unreadable_log_file_is_reported_not_taken_as_empty(self, gsa, data_dir, capsys):
        self._write(data_dir, "overrides.jsonl.1", [self._event(1)])
        self._write(data_dir, "overrides.jsonl", [self._event(2)])
        locked = data_dir / "audit" / "overrides.jsonl"
        locked.chmod(0)
        try:
            gsa.cmd_overrides(repo_path=self.REPO, limit=20, plugin_data_dir=data_dir)
        finally:
            locked.chmod(0o600)

        out = capsys.readouterr().out
        assert "WARNING: could not read" in out and "overrides.jsonl" in out
        assert "CLAUDE_ALLOW_RULE_1" in out
        assert "CLAUDE_ALLOW_RULE_2" not in out

    def test_rotated_files_are_read_oldest_first(self, gsa, data_dir, capsys):
        self._write(data_dir, "overrides.jsonl.2", [self._event(1)])
        self._write(data_dir, "overrides.jsonl.1", [self._event(2)])
        self._write(data_dir, "overrides.jsonl", [self._event(3)])

        gsa.cmd_overrides(repo_path=self.REPO, limit=20, plugin_data_dir=data_dir)

        out = capsys.readouterr().out
        positions = [out.find(f"CLAUDE_ALLOW_RULE_{n}") for n in (1, 2, 3)]
        assert -1 not in positions and positions == sorted(positions), out

    def test_only_rotated_files_still_list(self, gsa, data_dir, capsys):
        self._write(data_dir, "overrides.jsonl.1", [self._event(2)])

        gsa.cmd_overrides(repo_path=self.REPO, limit=20, plugin_data_dir=data_dir)

        assert "CLAUDE_ALLOW_RULE_2" in capsys.readouterr().out

    def test_the_skill_documents_the_default_the_code_uses(self):
        skill = (Path(__file__).resolve().parents[2] / "skills/git-audit/SKILL.md").read_text()
        assert "7 days" not in skill
        assert "default 20" in skill

#!/usr/bin/env python3
"""
git_status_audit.py — backend for /tcs-git-helpers:git-audit

Five modes:
  --brief      One-line repo state summary (no gh calls; reads cache + git).
  --cleanup    List stale-merged branches; prompt for deletion (interactive).
  --json       Emit current stale-branch cache as JSON to stdout.
  --overrides  Print last N override audit events for the current repo.
  --harness    Print the newest N recorded harness warnings for the current repo.

Pure stdlib. No third-party imports. Python 3.9+.

Spec refs:
  SDD §Building Block View — git_status_audit.py
  SDD §Cache Schemas (TSV+JSON)
  SDD §Audit Log Schema (overrides.jsonl)
  SDD §Brief Output Layout / §Status output structure
  PRD M4, M6, M12 acceptance criteria
  ADR-2 (Python only for this file), ADR-4 (both TSV+JSON atomically)
  research/integration.md §2 (batched gh pr list)
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from typing import NamedTuple
from datetime import datetime, timezone
from pathlib import Path


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Protected branch names for the --brief warning marker.
# The bash hot-path reads from .githooks/.config TCS_PROTECTED_BRANCHES;
# for Python we use a hardcoded default. (ADR decision: simpler for v1.)
PROTECTED_BRANCHES: frozenset[str] = frozenset(["main", "master", "production", "release"])

# Expected hook bundle version — single source of truth (ADR-2).
# Read from the plugin's own template file at module startup.
_VERSION_FILE = (
    Path(__file__).parent.parent / "templates" / "githooks" / "tcs-git-helpers-version"
)
EXPECTED_HOOK_BUNDLE_VERSION: str = (
    _VERSION_FILE.read_text().strip() if _VERSION_FILE.exists() else "h1"
)


# ---------------------------------------------------------------------------
# drift_check module — loaded dynamically (not installed as a package)
# ---------------------------------------------------------------------------

def _load_drift_check():
    """Load scripts/lib/drift_check.py via importlib. Returns the module."""
    lib_path = Path(__file__).parent / "lib" / "drift_check.py"
    spec = importlib.util.spec_from_file_location("_tcs_drift_check", lib_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_tcs_drift_check"] = mod
    try:
        spec.loader.exec_module(mod)
    except Exception:
        del sys.modules["_tcs_drift_check"]
        raise
    return mod


_drift_check_mod = None
check_hook_bundle = None
DriftStatus = None


def _drift_gate(repo_path: str, *, silent: bool):
    """
    Centralized drift check for hook-state-dependent commands.

    When silent=False (default for user-invoked commands): print stderr
    drift message and sys.exit(1) on MISSING/DRIFT; otherwise return result.

    When silent=True (used by cmd_brief — CON-5: SessionStart is not the
    drift surface): return the result without printing or exiting. Caller
    handles fall-open behavior.
    """
    _ensure_drift_check_loaded()
    drift = check_hook_bundle(Path(repo_path), EXPECTED_HOOK_BUNDLE_VERSION)
    if silent:
        return drift
    # #341: name the step that unblocks the command, then the re-run.
    if drift.status.value == "MISSING":
        print(
            "tcs-git-helpers: hooks not installed in this repo. "
            "Run /tcs-git-helpers:git-setup to install, then run this command again.",
            file=sys.stderr,
        )
        sys.exit(1)
    if drift.status.value == "DRIFT":
        installed = drift.installed_version
        if _bundle_marker_newer(installed, EXPECTED_HOOK_BUNDLE_VERSION):
            # git-setup refuses to downgrade hooks (#221): the plugin is stale.
            step = (
                "These hooks are newer than this plugin: update the tcs-git-helpers "
                "plugin (/plugin, then /reload-plugins), then run this command again."
            )
        else:
            step = "Run /tcs-git-helpers:git-setup --update, then run this command again."
        print(
            f"tcs-git-helpers: installed hooks are {installed}; "
            f"this command needs {EXPECTED_HOOK_BUNDLE_VERSION}. {step}",
            file=sys.stderr,
        )
        sys.exit(1)
    return drift


def _bundle_marker_newer(installed: str | None, expected: str) -> bool:
    """True when hook bundle marker `installed` (e.g. "h17") is newer than
    `expected` ("h16"). Anything not of the form h<digits> is not newer, so
    the caller falls back to the git-setup advice."""
    pattern = re.compile(r"h([0-9]+)", re.ASCII)
    a = pattern.fullmatch(installed or "")
    b = pattern.fullmatch(expected)
    return bool(a and b) and int(a.group(1)) > int(b.group(1))


def _ensure_drift_check_loaded() -> None:
    """Load drift_check.py module on demand. Raise SystemExit with a clear message
    if the file is missing or fails to load, since drift-dependent commands cannot
    function without it."""
    global _drift_check_mod, check_hook_bundle, DriftStatus
    if _drift_check_mod is not None:
        return
    # check_hook_bundle may already be set (e.g. patched by tests) — respect that.
    if check_hook_bundle is not None:
        return
    try:
        _drift_check_mod = _load_drift_check()
        check_hook_bundle = _drift_check_mod.check_hook_bundle
        DriftStatus = _drift_check_mod.DriftStatus
    except FileNotFoundError as e:
        print(
            f"[tcs-git-helpers] ERROR: drift_check.py not found ({e}). Reinstall plugin.",
            file=sys.stderr,
        )
        sys.exit(2)


# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------

def _plugin_data_dir(override: Path | None = None) -> Path:
    """
    Resolve this repo's plugin data directory.

    The canonical rule, shared with lib/plugin_data.sh and the installed
    lib-bundle.sh: CLAUDE_PLUGIN_DATA when the harness set it, otherwise the
    same shape reconstructed from $HOME and the repo basename. Falling back
    anywhere else puts the reader in a different directory from the hook that
    writes the cache, which shows up as stale data rather than as an error.

    tests/bats/cache-path-parity.bats asserts this agrees with the shell copies.
    """
    if override is not None:
        return override
    raw = os.environ.get("CLAUDE_PLUGIN_DATA")
    if raw:
        return Path(raw)
    repo_path = _get_repo_toplevel()
    if repo_path is None:
        raise RuntimeError(
            "cannot resolve the plugin data directory outside a git repository"
        )
    return (
        Path.home() / ".claude" / "plugins" / "data"
        / f"tcs-git-helpers-{Path(repo_path).name}"
    )


def _cache_dir(plugin_data: Path) -> Path:
    return plugin_data / "cache"


def _audit_dir(plugin_data: Path) -> Path:
    """The hooks write audit/harness.jsonl to `${_resolve_data_dir%/cache}/audit`."""
    return plugin_data / "audit"


def _repo_hash(repo_path: str) -> str:
    """SHA1 of the repo top-level path, truncated to 12 hex chars."""
    return hashlib.sha1(repo_path.encode()).hexdigest()[:12]


def _stale_tsv_path(cache_dir: Path, repo_path: str) -> Path:
    return cache_dir / f"{_repo_hash(repo_path)}-stale-cache.tsv"


def _stale_json_path(cache_dir: Path, repo_path: str) -> Path:
    return cache_dir / f"{_repo_hash(repo_path)}-stale-cache.json"


# ---------------------------------------------------------------------------
# Subprocess helpers
# ---------------------------------------------------------------------------

def _run_git(args: list[str], cwd: str | None = None) -> tuple[int, str, str]:
    """Run git with args; return (returncode, stdout, stderr). Never raises."""
    try:
        result = subprocess.run(
            ["git"] + args,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
            cwd=cwd,
        )
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except (subprocess.TimeoutExpired, OSError) as exc:
        return 1, "", f"<error: {exc}>"


def _run_gh(args: list[str], cwd: str | None = None) -> tuple[int, str, str]:
    """Run gh with args; return (returncode, stdout, stderr). Never raises."""
    try:
        result = subprocess.run(
            ["gh"] + args,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            cwd=cwd,
        )
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except (subprocess.TimeoutExpired, OSError) as exc:
        return 1, "", f"<error: {exc}>"


def _gh_available() -> bool:
    """Return True if the gh CLI is installed (exits 0 on --version)."""
    rc, _, _ = _run_gh(["--version"])
    return rc == 0


def _gh_authenticated() -> bool:
    """Return True if gh is installed and authenticated (exits 0 on auth status)."""
    rc, _, _ = _run_gh(["auth", "status"])
    return rc == 0


# ---------------------------------------------------------------------------
# Git queries
# ---------------------------------------------------------------------------

def _get_repo_toplevel(cwd: str | None = None) -> str | None:
    rc, out, _ = _run_git(["rev-parse", "--show-toplevel"], cwd=cwd)
    return out if rc == 0 and out else None


def _get_current_branch(repo_path: str) -> str | None:
    rc, out, _ = _run_git(["symbolic-ref", "--short", "HEAD"], cwd=repo_path)
    return out if rc == 0 and out else None


def _get_working_tree_status(repo_path: str) -> str:
    """Returns porcelain status output (empty = clean)."""
    rc, out, _ = _run_git(["status", "--porcelain"], cwd=repo_path)
    return out if rc == 0 else ""


def _get_ahead_behind(repo_path: str) -> tuple[int, int]:
    """Return (ahead, behind) vs upstream. (0, 0) on any failure."""
    rc, out, _ = _run_git(
        ["rev-list", "--left-right", "--count", "@{upstream}...HEAD"],
        cwd=repo_path,
    )
    if rc != 0 or not out:
        return 0, 0
    parts = out.split()
    if len(parts) == 2:
        try:
            return int(parts[1]), int(parts[0])
        except ValueError:
            pass
    return 0, 0


def _get_local_branches(repo_path: str) -> list[str]:
    """List all local branch names."""
    rc, out, _ = _run_git(
        ["for-each-ref", "refs/heads/", "--format=%(refname:short)"],
        cwd=repo_path,
    )
    if rc != 0 or not out:
        return []
    return [b for b in out.splitlines() if b]


# An `isolation: "worktree"` agent works in .claude/worktrees/agent-<id>, on a
# worktree-agent-<id> base branch it usually leaves for a feature branch.
AGENT_WORKTREE_PREFIX = "agent-"
AGENT_BASE_BRANCH_PREFIX = "worktree-agent-"


def _get_worktrees(repo_path: str) -> list[dict]:
    """
    Return every worktree as {"path": str, "branch": str | None}, parsed from
    `git worktree list --porcelain`. A detached worktree has branch None.
    """
    rc, out, _ = _run_git(["worktree", "list", "--porcelain"], cwd=repo_path)
    if rc != 0 or not out:
        return []
    worktrees: list[dict] = []
    for line in out.splitlines():
        if line.startswith("worktree "):
            worktrees.append({"path": line[len("worktree "):], "branch": None})
        elif line.startswith("branch refs/heads/") and worktrees:
            worktrees[-1]["branch"] = line[len("branch refs/heads/"):]
    return worktrees


def _is_agent_worktree(path: str) -> bool:
    """True for <repo>/.claude/worktrees/agent-<id>, the harness's layout."""
    p = Path(path)
    return (
        p.name.startswith(AGENT_WORKTREE_PREFIX)
        and p.parent.name == "worktrees"
        and p.parent.parent.name == ".claude"
    )


def _worktree_is_clean(path: str) -> bool:
    rc, out, _ = _run_git(["status", "--porcelain"], cwd=path)
    return rc == 0 and not out


def _is_ancestor(branch: str, target: str, repo_path: str) -> bool:
    """True if branch is contained in target or in origin/<target>."""
    for ref in (target, f"origin/{target}"):
        rc, _, _ = _run_git(["merge-base", "--is-ancestor", branch, ref], cwd=repo_path)
        if rc == 0:
            return True
    return False


def _display_path(path: str, repo_path: str) -> str:
    try:
        return str(Path(path).relative_to(repo_path))
    except ValueError:
        return path


def _get_cache_age_hours(tsv_path: Path) -> float | None:
    """
    Read the `updated_iso` header from the TSV and return age in hours.
    Returns None if file is missing or header is absent.
    """
    if not tsv_path.exists():
        return None
    try:
        for line in tsv_path.read_text().splitlines():
            if line.startswith("# updated_iso="):
                iso = line[len("# updated_iso="):]
                # Parse RFC3339 UTC: 2026-05-09T14:23:11Z
                dt = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(
                    tzinfo=timezone.utc
                )
                now = datetime.now(tz=timezone.utc)
                delta = now - dt
                return delta.total_seconds() / 3600
    except (ValueError, OSError):
        pass
    return None


# ---------------------------------------------------------------------------
# Cache read / write
# ---------------------------------------------------------------------------

def _read_stale_cache(cache_dir: Path, repo_path: str) -> dict:
    """
    Read the JSON stale-branch cache. Returns the parsed dict or a minimal
    default structure on any failure.
    """
    json_path = _stale_json_path(cache_dir, repo_path)
    if json_path.exists():
        try:
            data = json.loads(json_path.read_text())
            if isinstance(data, dict) and "stale_branches" in data:
                return data
        except (json.JSONDecodeError, OSError):
            pass
    return {
        "version": 1,
        "updated_iso": "",
        "repo_path": repo_path,
        "default_branch": "main",
        "stale_branches": [],
    }


def write_stale_cache(
    *,
    cache_dir: Path,
    repo_path: str,
    default_branch: str,
    updated_iso: str,
    entries: list[dict],
) -> bool:
    """
    Write both TSV and JSON stale-branch cache atomically.

    Atomic order (per spec): write JSON .tmp, write TSV .tmp, os.replace JSON,
    os.replace TSV. TSV is the "freshness signal" for the bash hot path.

    A write that fails (Claude Code's Bash sandbox denies the plugin data dir,
    #216) is a warning, not a crash: leftover .tmp files are removed and the
    function returns False. Returns True when both files were written.

    entries: list of {"name": str, "pr_number": int, "merged_at": str}
    """
    rh = _repo_hash(repo_path)
    tsv_path = cache_dir / f"{rh}-stale-cache.tsv"
    json_path = cache_dir / f"{rh}-stale-cache.json"

    tsv_tmp = Path(str(tsv_path) + ".tmp")
    json_tmp = Path(str(json_path) + ".tmp")

    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        _write_stale_cache_files(
            json_tmp=json_tmp,
            tsv_tmp=tsv_tmp,
            json_path=json_path,
            tsv_path=tsv_path,
            repo_path=repo_path,
            default_branch=default_branch,
            updated_iso=updated_iso,
            entries=entries,
        )
    except OSError as exc:
        for tmp in (json_tmp, tsv_tmp):
            try:
                tmp.unlink()
            except OSError:
                pass
        _warn_cache_write_skipped(exc, cache_dir)
        return False
    return True


def _warn_cache_write_skipped(exc: OSError, cache_dir: Path) -> None:
    """Same wording as lib-bundle.sh _emit_cache_write_skip (#160)."""
    reason = exc.strerror or str(exc)
    if os.environ.get("SANDBOX_RUNTIME") == "1":
        reason += f" (Claude Code's Bash sandbox denies {cache_dir})"
        suggestion = "Harmless: the next pull or merge outside the sandbox refreshes the cache"
    else:
        suggestion = f"Check write permissions on {cache_dir}"
    print(f"tcs-git-helpers: cache-write skipped — {reason}. {suggestion}.", file=sys.stderr)


def _write_stale_cache_files(
    *,
    json_tmp: Path,
    tsv_tmp: Path,
    json_path: Path,
    tsv_path: Path,
    repo_path: str,
    default_branch: str,
    updated_iso: str,
    entries: list[dict],
) -> None:
    """Write both .tmp files, then move them into place. Raises OSError."""
    # JSON tmp
    json_data = {
        "version": 1,
        "updated_iso": updated_iso,
        "repo_path": repo_path,
        "default_branch": default_branch,
        "stale_branches": [
            {
                "name": e["name"],
                "pr_number": int(e["pr_number"]),
                "merged_at": e["merged_at"],
            }
            for e in entries
        ],
    }
    json_tmp.write_text(json.dumps(json_data, indent=2))  # json-ascii: machine-read

    # TSV tmp
    lines = [
        "# tcs-git-helpers stale cache v1",
        f"# updated_iso={updated_iso}",
        f"# repo_path={repo_path}",
        f"# default_branch={default_branch}",
    ]
    for e in entries:
        name = e["name"]
        # Skip entries with tabs in the branch name (schema requirement)
        if "\t" in name:
            continue
        lines.append(f"{name}\t{int(e['pr_number'])}\t{e['merged_at']}")
    tsv_tmp.write_text("\n".join(lines) + "\n")

    # Atomic commit: JSON first, then TSV (TSV = freshness signal)
    os.replace(json_tmp, json_path)
    os.replace(tsv_tmp, tsv_path)


# ---------------------------------------------------------------------------
# gh stale-branch query (batched — one call regardless of branch count)
# ---------------------------------------------------------------------------

def _fetch_merged_prs(repo_path: str) -> list[dict]:
    """
    Single batched `gh pr list --state merged --limit 100 --json ...` call.
    Returns list of {"headRefName": str, "number": int, "mergedAt": str}.

    Failure modes (fail-open, never block):
      exit 4 (auth missing)    → stderr warn + return []
      exit 1 "no GitHub remote" → silent + return []
      timeout / network         → stderr warn + return []
    """
    rc, out, err = _run_gh(
        [
            "pr",
            "list",
            "--state",
            "merged",
            "--limit",
            "100",
            "--json",
            "number,headRefName,mergedAt",
        ],
        cwd=repo_path,
    )
    if rc == 4:
        print(
            "[tcs-git-helpers] WARNING: gh auth missing — skipping stale-branch detection",
            file=sys.stderr,
        )
        return []
    if rc != 0:
        if "no GitHub remote" in err or "not a git repository" in err.lower():
            return []  # silent fail-open
        print(
            f"[tcs-git-helpers] WARNING: gh pr list failed (exit {rc}): {err}",
            file=sys.stderr,
        )
        return []
    try:
        data = json.loads(out)
        if isinstance(data, list):
            return data
    except (json.JSONDecodeError, ValueError):
        pass
    return []


def refresh_stale_cache(
    *,
    cache_dir: Path,
    repo_path: str,
    default_branch: str,
) -> list[dict]:
    """
    Fetch merged PRs via a single batched gh call, cross-reference against
    local branches, and write the stale-branch cache.

    Returns the stale entries found live, whether or not the cache could be
    written (#216).
    """
    local_branches = set(_get_local_branches(repo_path))
    merged_prs = _fetch_merged_prs(repo_path)

    stale: list[dict] = []
    seen: set[str] = set()
    for pr in merged_prs:
        ref = pr.get("headRefName", "")
        if ref and ref in local_branches and ref not in seen:
            seen.add(ref)
            stale.append(
                {
                    "name": ref,
                    "pr_number": pr.get("number", 0),
                    "merged_at": pr.get("mergedAt") or "",
                }
            )

    now_iso = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    write_stale_cache(
        cache_dir=cache_dir,
        repo_path=repo_path,
        default_branch=default_branch,
        updated_iso=now_iso,
        entries=stale,
    )
    return stale


# ---------------------------------------------------------------------------
# Mode: --brief
# ---------------------------------------------------------------------------

def _brief_output(*, cache_dir: Path, repo_path: str, drift_ok: bool) -> None:
    """
    Emit one line matching the SDD wireframe:
      [tcs-git-helpers] <branch> • <state> • <ahead/behind> • <stale-count> [• <staleness>] [• <suggestion>]

    When drift_ok=False (silent drift, CON-5 fall-open): stale-count is shown
    as '0 stale-merged' regardless of cache content, and cleanup suggestion
    is suppressed. This avoids exposing a potentially stale cache to the user
    when hooks are in an unknown state.

    Does NOT call gh (M4 AC4 — hot path is gh-free; python --brief is on-demand
    but we keep it consistent with the bash session-start-brief.sh contract).
    """
    branch = _get_current_branch(repo_path) or "<detached>"
    porcelain = _get_working_tree_status(repo_path)

    # Working-tree state
    if not porcelain:
        state = "clean"
    else:
        modified = sum(
            1
            for line in porcelain.splitlines()
            if line and (line[0] in ("M", "D", "A", "R", "C") or line[1] in ("M", "D", "A", "R", "C"))
        )
        state = f"dirty ({modified} modified)" if modified else "dirty"

    # Ahead/behind
    ahead, behind = _get_ahead_behind(repo_path)
    if ahead == 0 and behind == 0:
        ab_str = "up to date"
    elif ahead > 0 and behind == 0:
        ab_str = f"{ahead} ahead"
    elif behind > 0 and ahead == 0:
        ab_str = f"{behind} behind"
    else:
        ab_str = f"{ahead} ahead, {behind} behind"

    # Stale count — fall open to 0 when drift is not OK (CON-5)
    if drift_ok:
        tsv_path = _stale_tsv_path(cache_dir, repo_path)
        cache_data = _read_stale_cache(cache_dir, repo_path)
        cached = cache_data.get("stale_branches", [])
        # #203: the cache can name branches deleted after it was written
        # (`gh pr merge --delete-branch` pulls first, deletes second).
        if cached:
            local_branches = set(_get_local_branches(repo_path))
            cached = [e for e in cached if e.get("name") in local_branches]
        stale_count = len(cached)
        age_hours = _get_cache_age_hours(tsv_path)
    else:
        stale_count = 0
        age_hours = None

    stale_str = f"{stale_count} stale-merged"
    parts = [f"[tcs-git-helpers] {branch}", state, ab_str, stale_str]

    if age_hours is not None and age_hours > 24:
        h = int(age_hours)
        parts.append(f"cache {h}h old")

    # Suggest cleanup only when drift is OK and stale branches present
    if drift_ok and stale_count > 0:
        parts.append("run /tcs-git-helpers:git-audit --cleanup")

    line = " • ".join(parts)

    # Warning marker for protected branches
    if branch in PROTECTED_BRANCHES:
        line = "⚠ " + line

    print(line)


def cmd_default(*, cache_dir: Path, repo_path: str) -> None:
    """
    Default mode (no --flag): emit brief output after a non-silent drift gate.
    Exits 1 if hooks are MISSING or DRIFT (user-invoked, drift surface).
    """
    _drift_gate(repo_path, silent=False)
    _brief_output(cache_dir=cache_dir, repo_path=repo_path, drift_ok=True)


def cmd_brief(*, cache_dir: Path, repo_path: str) -> None:
    """
    --brief mode: emit brief output with a silent drift gate (CON-5 fall-open).
    SessionStart callers must not be blocked by drift; stale count shows 0 on
    MISSING/DRIFT to avoid surfacing unreliable data.
    """
    drift = _drift_gate(repo_path, silent=True)
    drift_ok = drift.status.value == "OK"
    _brief_output(cache_dir=cache_dir, repo_path=repo_path, drift_ok=drift_ok)


# ---------------------------------------------------------------------------
# Mode: --cleanup
# ---------------------------------------------------------------------------

def _delete_stale_branch(branch_name: str, repo_path: str) -> bool:
    """
    Delete a single local branch. Tries `git branch -d` first, then falls back
    to `-D` (a squash-merged branch is not "fully merged" in git's view even
    though its PR landed). Prints the outcome. Returns True on deletion.
    """
    rc, _, _ = _run_git(["branch", "-d", branch_name], cwd=repo_path)
    if rc == 0:
        print(f"  Deleted {branch_name}")
        return True
    rc2, _, err2 = _run_git(["branch", "-D", branch_name], cwd=repo_path)
    if rc2 == 0:
        print(f"  Deleted {branch_name} (forced — squash-merged)")
        return True
    print(
        f"  [tcs-git-helpers] ERROR: could not delete {branch_name}: {err2}",
        file=sys.stderr,
    )
    return False


def _remove_agent_worktree(worktree: dict, repo_path: str) -> bool:
    """`git worktree remove` without force: git itself refuses a dirty tree."""
    shown = _display_path(worktree["path"], repo_path)
    rc, _, err = _run_git(["worktree", "remove", worktree["path"]], cwd=repo_path)
    if rc == 0:
        print(f"  Removed worktree {shown}")
        return True
    print(
        f"  [tcs-git-helpers] ERROR: could not remove worktree {shown}: {err}",
        file=sys.stderr,
    )
    return False


def _approve(question: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    try:
        return input(f"{question} [y/N] ").strip().lower() == "y"
    except EOFError:
        return False


def cmd_cleanup(
    *,
    cache_dir: Path,
    repo_path: str,
    interactive: bool = True,
    assume_yes: bool = False,
) -> None:
    """
    List stale-merged local branches and delete them.

    Deletion path is chosen in this order:
      - assume_yes=True (--yes): delete ALL candidates without prompting. This is
        the path for non-interactive callers (agents, CI) — Claude's Bash tool
        always gets a piped stdin (never a TTY) in every environment, host or
        container, so the per-branch prompt can never run for them.
      - interactive=True (real TTY): per-branch y/N prompt (human at a terminal).
      - neither: list only, then explain how to delete (--yes or manual git).

    M6 AC3: branches checked out in a worktree are excluded, except a clean
    agent worktree (.claude/worktrees/agent-*) of a merged PR, which is removed
    first (#226); its worktree-agent-* base branch goes once merged.
    T2.3: drift gate first; live refresh before cache read (PRD/AC-F2.1).
    T2.4: refactored to use _drift_gate for consistency with other modes.
    """
    _drift_gate(repo_path, silent=False)

    # --- Live refresh (T2.3, Bug 1 fix) ---
    default_branch = _read_stale_cache(cache_dir, repo_path).get("default_branch", "main")
    live_entries: list[dict] | None = None
    if not _gh_available():
        print(
            "tcs-git-helpers: gh CLI not found — "
            "falling back to cached state (may be stale).",
            file=sys.stderr,
        )
    elif not _gh_authenticated():
        print(
            "tcs-git-helpers: gh CLI unauthenticated — "
            "falling back to cached state (may be stale).",
            file=sys.stderr,
        )
    else:
        live_entries = refresh_stale_cache(
            cache_dir=cache_dir,
            repo_path=repo_path,
            default_branch=default_branch,
        )

    # --- Live result, or the cache when no refresh ran ---
    # The live list wins even when the cache write failed (#216); re-reading
    # the cache would show the old state, or nothing.
    if live_entries is not None:
        stale_entries = live_entries
    else:
        stale_entries = _read_stale_cache(cache_dir, repo_path).get("stale_branches", [])

    stale_names = {e["name"] for e in stale_entries}
    worktrees = _get_worktrees(repo_path)

    # Agent worktrees whose branch belongs to a merged PR. A clean one is
    # removed and frees its branch; a dirty one is only reported. Every other
    # worktree keeps its branch out of the candidates (M6 AC3).
    merged_agent_wts = [
        w for w in worktrees
        if _is_agent_worktree(w["path"]) and w["branch"] in stale_names
    ]
    removable_wts = [w for w in merged_agent_wts if _worktree_is_clean(w["path"])]
    dirty_wts = [w for w in merged_agent_wts if w not in removable_wts]
    removable_paths = {w["path"] for w in removable_wts}
    worktree_branches = {
        w["branch"] for w in worktrees
        if w["branch"] and w["path"] not in removable_paths
    }

    # Also get local branches to verify stale entries still exist locally
    local_branches = _get_local_branches(repo_path)
    local_set = set(local_branches)

    candidates = [
        e
        for e in stale_entries
        if e["name"] not in worktree_branches and e["name"] in local_set
    ]

    # A worktree-agent-<id> base branch has no PR. It goes once the default
    # branch contains it and no agent-<id> worktree remains to need it.
    agent_dirs = {
        Path(w["path"]).name: w["path"]
        for w in worktrees
        if _is_agent_worktree(w["path"]) and w["path"] not in removable_paths
    }
    base_candidates = [
        b for b in local_branches
        if b.startswith(AGENT_BASE_BRANCH_PREFIX)
        and b not in worktree_branches
        and b[len("worktree-"):] not in agent_dirs
        and _is_ancestor(b, default_branch, repo_path)
    ]

    if not (candidates or merged_agent_wts or base_candidates):
        print("[tcs-git-helpers] No stale-merged branches to clean up.")
        return

    if merged_agent_wts:
        print(f"[tcs-git-helpers] Agent worktrees of merged PRs ({len(merged_agent_wts)}):")
        pr_of = {e["name"]: e.get("pr_number", 0) for e in stale_entries}
        for w in merged_agent_wts:
            note = "" if w in removable_wts else "  (uncommitted changes: left alone)"
            print(
                f"  {_display_path(w['path'], repo_path):<40}  {w['branch']}"
                f"  PR #{pr_of[w['branch']]}{note}"
            )

    if candidates:
        print(f"[tcs-git-helpers] Stale-merged branches ({len(candidates)}):")
        for e in candidates:
            pr_num = e.get("pr_number", 0)
            merged_at = e.get("merged_at", "unknown")
            # Trim to date only for readability
            merged_date = merged_at[:10] if merged_at else "unknown"
            print(f"  {e['name']:<40}  PR #{pr_num}  merged {merged_date}")

    if base_candidates:
        print(f"[tcs-git-helpers] Merged agent base branches ({len(base_candidates)}):")
        for b in base_candidates:
            print(f"  {b}")

    if not (candidates or removable_wts or base_candidates):
        return

    # No TTY and no --yes: cannot prompt. Explain how to proceed instead of
    # silently listing and exiting (the old behavior looked like a no-op).
    if not assume_yes and not interactive:
        print()
        print(
            "[tcs-git-helpers] No TTY for per-branch prompts. Re-run with "
            "--yes to remove everything listed, or delete individually with "
            "'git branch -d <name>'."
        )
        return

    # --yes deletes everything listed (the only path for agents/CI, which
    # never get a TTY); at a real terminal each item gets a y/N prompt.
    # Worktrees go first: git refuses to delete a branch still checked out.
    print()
    kept_wt_branches: set[str] = set()
    for w in removable_wts:
        shown = _display_path(w["path"], repo_path)
        if not (
            _approve(f"Remove worktree {shown!r} ({w['branch']})?", assume_yes)
            and _remove_agent_worktree(w, repo_path)
        ):
            kept_wt_branches.add(w["branch"])
            agent_dirs[Path(w["path"]).name] = w["path"]

    deleted: list[str] = []
    for e in candidates:
        branch_name = e["name"]
        if branch_name in kept_wt_branches:
            continue
        if _approve(f"Delete {branch_name!r}?", assume_yes):
            if _delete_stale_branch(branch_name, repo_path):
                deleted.append(branch_name)

    # Contained in the default branch (checked above), so the -D fallback in
    # _delete_stale_branch only covers `-d` judging against another HEAD.
    for b in base_candidates:
        if b[len("worktree-"):] in agent_dirs:
            continue
        if _approve(f"Delete {b!r}?", assume_yes):
            if _delete_stale_branch(b, repo_path):
                deleted.append(b)

    if deleted:
        print(f"\n[tcs-git-helpers] Deleted {len(deleted)} branch(es).")


# ---------------------------------------------------------------------------
# Mode: --json
# ---------------------------------------------------------------------------

def cmd_json(*, cache_dir: Path, repo_path: str) -> None:
    """
    Emit the stale-branch cache as JSON to stdout.
    T2.4: guarded by non-silent drift gate — user-invoked, drift surface.
    """
    _drift_gate(repo_path, silent=False)
    data = _read_stale_cache(cache_dir, repo_path)
    print(json.dumps(data, indent=2))  # json-ascii: machine-read


# ---------------------------------------------------------------------------
# Mode: --overrides
# ---------------------------------------------------------------------------

def cmd_overrides(
    *,
    repo_path: str,
    limit: int = 20,
    plugin_data_dir: Path | None = None,
) -> None:
    """
    Print the last `limit` override events for the current repo in human-readable form.
    Reads ${CLAUDE_PLUGIN_DATA}/audit/overrides.jsonl.

    Per PRD M12 AC6: when the file is missing, print "no overrides recorded yet", exit 0.

    Writer and reader resolve the directory through the same rule
    (_plugin_data_dir), so they agree whether or not CLAUDE_PLUGIN_DATA is set.
    """
    if plugin_data_dir is None:
        plugin_data_dir = _plugin_data_dir()

    audit_path = _audit_dir(plugin_data_dir) / OVERRIDES_LOG_NAME

    # Oldest first: the rotation chain is .jsonl -> .1 -> .2 -> .3 (audit_log.sh).
    repo_events: list[dict] = []
    skipped = 0
    unreadable: list[Path] = []
    for suffix in (".3", ".2", ".1", ""):
        path = audit_path.with_name(OVERRIDES_LOG_NAME + suffix)
        result = _scan_untrusted_jsonl(path, accept=_is_override_event, max_line=OVERRIDES_MAX_LINE)
        repo_events.extend(e for e in result.records if e["repo"] == repo_path)
        skipped += result.skipped
        if result.unreadable:
            unreadable.append(path)

    # An audit trail must not look complete when part of it was not read. On
    # stdout: the skill passes stdout on verbatim, stderr only on failure.
    for path in unreadable:
        print(f"[tcs-git-helpers] WARNING: could not read {_display_safe(path)}")
    if skipped:
        print(
            f"[tcs-git-helpers] WARNING: {skipped} line(s) of the overrides log could not be read "
            "and were skipped (too long, not JSON, or not an event); they may belong to any repository"
        )

    if not repo_events:
        if unreadable or skipped:
            print("no readable override events for this repository (see the warning above)")
        else:
            print("no overrides recorded yet")
        return

    # Return last N in chronological order (tail -n limit)
    shown = repo_events[-limit:]

    print(f"[tcs-git-helpers] Last {len(shown)} override event(s) for {_display_safe(repo_path)}:")
    for ev in shown:
        ts = _override_field(ev, "ts")[:16]  # 2026-05-09T14:23
        env_var = _override_field(ev, "env_var")
        branch = _override_field(ev, "branch")
        master_flag = " (master ⚠)" if ev.get("master") is True else ""
        print(f"  {ts}Z  {env_var:<40}  {branch}{master_flag}")


# overrides.jsonl is written by block-bad-git-ops.sh from a command the agent
# chose, so its lines are untrusted like harness.jsonl: read with the same
# reader, shown through _display_safe (#363).
OVERRIDES_LOG_NAME = "overrides.jsonl"
# A row carries the command, and ask-guard.sh logs it whole, so the harness
# cap of 8 KiB would drop genuine rows. The log rotates at about 1 MB
# (audit_log.sh), so one MiB still bounds the memory one line can take.
OVERRIDES_MAX_LINE = 1024 * 1024


def _is_override_event(obj: object) -> bool:
    return isinstance(obj, dict) and isinstance(obj.get("repo"), str)


def _override_field(event: dict, name: str) -> str:
    """A string field made display-safe; anything else reads as "?"."""
    value = event.get(name)
    return _display_safe(value) if isinstance(value, str) else "?"


# ---------------------------------------------------------------------------
# Mode: --harness
# ---------------------------------------------------------------------------
#
# audit/harness.jsonl is written by the git hooks (lib-audit.sh) from data a
# pulled commit controls: path names, branch names. Every line is untrusted
# input, read so that no content can crash the listing, add or hide a record,
# or carry a terminal escape to the reader (SDD ADR-15, PRD AC-9.6).

HARNESS_LOG_NAME = "harness.jsonl"
HARNESS_MAX_LINE = 8192
_HARNESS_SANITIZE_CAP = 200
# The hook writes at most this many entries per record (lib-audit.sh
# _TCS_AUDIT_MAX_TAMPER / _TCS_AUDIT_MAX_PATHS); a hand-written record
# with more is cut here so it cannot flood the terminal.
_HARNESS_SHOW_TAMPER = 10
_HARNESS_SHOW_PATHS = 20
_HARNESS_TS = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")

# ADR-13 field types. bool is checked apart from int: True is an int in Python.
_HARNESS_FIELDS: dict[str, type] = {
    "v": int,
    "ts": str,
    "repo": str,
    "branch": str,
    "hook": str,
    "op": str,
    "range": str,
    "gate": str,
    "tamper": list,
    "tamper_total": int,
    "paths": list,
    "paths_total": int,
    "truncated": bool,
    "escaped": bool,
}


# Not _get_repo_toplevel: _run_git decodes strictly as text, and the
# sanitiser needs the raw bytes the hook saw.
def _get_repo_toplevel_bytes() -> bytes | None:
    """`git rev-parse --show-toplevel` as raw bytes, trailing newlines cut as `$(...)` does."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            timeout=2,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        return None
    out = result.stdout.rstrip(b"\n")
    return out if result.returncode == 0 and out else None


def _sanitize_like_hook(value: bytes | str) -> str:
    """
    Python twin of lib-harness.sh `_harness_sanitize_into`, so the reader's
    toplevel compares equal to the `repo` the hook recorded: every byte outside
    0x20-0x7e becomes a 3-digit octal escape; output is capped at 200
    characters including a trailing "..." that marks the cut, and an escape is
    never split.
    """
    raw = os.fsencode(value) if isinstance(value, str) else value
    out = ""
    cut = ""
    for b in raw:
        out += chr(b) if 32 <= b <= 126 else f"\\{b:03o}"
        if len(out) <= _HARNESS_SANITIZE_CAP - 3:
            cut = out
        elif len(out) > _HARNESS_SANITIZE_CAP:
            return cut + "..."
    return out


def _display_safe(value: object) -> str:
    """Every character outside printable ASCII 0x20-0x7e becomes "?"."""
    return "".join(c if " " <= c <= "~" else "?" for c in str(value))


def _harness_quote(value: object) -> str:
    """Single-quote a display-safe string, "'" as '\\'' like the terminal warning."""
    return "'" + _display_safe(value).replace("'", "'\\''") + "'"


def _is_harness_record(obj: object) -> bool:
    if not isinstance(obj, dict):
        return False
    for name, kind in _HARNESS_FIELDS.items():
        value = obj.get(name)
        if kind is bool:
            if not isinstance(value, bool):
                return False
        elif not isinstance(value, kind) or isinstance(value, bool):
            return False
    if not all(isinstance(p, str) for p in obj["paths"]):
        return False
    return all(
        isinstance(t, dict) and isinstance(t.get("file"), str) and isinstance(t.get("reason"), str)
        for t in obj["tamper"]
    )


class _JsonlRead(NamedTuple):
    records: list[dict]
    skipped: int        # non-blank lines dropped: too long, not JSON, or not accepted
    unreadable: bool    # the file exists but could not be read; a missing file is not


def _scan_untrusted_jsonl(
    path: Path,
    accept: Callable[[object], bool] = _is_harness_record,
    max_line: int = HARNESS_MAX_LINE,
) -> _JsonlRead:
    """
    One JSONL file that is not trusted: binary read, lines over `max_line`
    bytes skipped without being held in memory, invalid UTF-8 replaced, only
    objects `accept` passes kept (by default the ADR-13 field types). Never
    raises on content, and counts what it dropped so a caller can say so.
    """
    records: list[dict] = []
    skipped = 0
    try:
        with open(path, "rb") as fh:
            while True:
                chunk = fh.readline(max_line + 1)
                if not chunk:
                    break
                if len(chunk) > max_line and not chunk.endswith(b"\n"):
                    while chunk and not chunk.endswith(b"\n"):
                        chunk = fh.readline(65536)
                    skipped += 1
                    continue
                line = chunk.rstrip(b"\n")
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line.decode("utf-8", errors="replace"))
                except (ValueError, RecursionError):
                    skipped += 1
                    continue
                if accept(obj):
                    records.append(obj)
                else:
                    skipped += 1
    except FileNotFoundError:
        return _JsonlRead([], 0, False)
    except OSError:
        return _JsonlRead(records, skipped, True)
    return _JsonlRead(records, skipped, False)


def _read_untrusted_jsonl(
    path: Path,
    accept: Callable[[object], bool] = _is_harness_record,
    max_line: int = HARNESS_MAX_LINE,
) -> list[dict]:
    """The records of `_scan_untrusted_jsonl`; an unreadable file yields none."""
    result = _scan_untrusted_jsonl(path, accept, max_line)
    return [] if result.unreadable else result.records


def _harness_more(total: int, listed: int, shown: int) -> str | None:
    """The cut line; a total that undercounts the listed entries is not trusted."""
    more = max(total, listed) - shown
    return f"    (+{more} more, list cut)" if more > 0 else None


def cmd_harness(
    *,
    repo_path: str,
    limit: int = 20,
    plugin_data_dir: Path | None = None,
) -> None:
    """
    Print the newest `limit` harness warnings recorded for this repository,
    from audit/harness.jsonl and its rotated files (.3 oldest). Exit 0 always,
    also when the log is missing or unreadable (PRD AC-9.10).
    """
    if plugin_data_dir is None:
        plugin_data_dir = _plugin_data_dir()
    log_path = _audit_dir(plugin_data_dir) / HARNESS_LOG_NAME
    log_label = _harness_quote(log_path)

    repo = _sanitize_like_hook(repo_path)
    matching: list[dict] = []
    for suffix in (".3", ".2", ".1", ""):
        for record in _read_untrusted_jsonl(log_path.with_name(HARNESS_LOG_NAME + suffix)):
            if record["repo"] == repo and _HARNESS_TS.fullmatch(record["ts"]):
                matching.append(record)

    if not matching:
        print(
            f"[tcs-git-helpers] no harness warnings recorded for this repository in "
            f"{log_label} (a missing record proves nothing)"
        )
        return

    # Equal timestamps: the later-appended record comes first (current, .1, .2, .3).
    shown = list(reversed(sorted(matching, key=lambda r: r["ts"])))[:limit]
    print(f"[tcs-git-helpers] harness warnings for this repository from {log_label} and its rotated .1-.3 files")
    print("recorded paths are untrusted data; a missing record proves nothing")
    print(f"newest {len(shown)} of {len(matching)}, newest first by recorded time (the order is advisory)")
    for record in shown:
        head = (
            f"  {record['ts']}  {_display_safe(record['hook'])}  {_display_safe(record['op'])}"
            f"  range {_harness_quote(record['range'])}  branch {_harness_quote(record['branch'])}"
        )
        if record["gate"] != "ok":
            head += "  [unconfirmed]"
        print(head)
        tamper = record["tamper"][:_HARNESS_SHOW_TAMPER]
        for entry in tamper:
            print(f"    tamper: {_harness_quote(entry['file'])} ({_display_safe(entry['reason'])})")
        more = _harness_more(record["tamper_total"], len(record["tamper"]), len(tamper))
        if more:
            print(more)
        paths = record["paths"][:_HARNESS_SHOW_PATHS]
        for path in paths:
            print(f"    path: {_harness_quote(path)}")
        more = _harness_more(record["paths_total"], len(record["paths"]), len(paths))
        if more:
            print(more)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def _resolve_context(
    plugin_data_dir_override: Path | None = None,
) -> tuple[Path, str]:
    """
    Resolve the cache directory and repo path from the environment.
    Exits with an informative message on failure.
    """
    repo_path = _get_repo_toplevel()
    if repo_path is None:
        print("[tcs-git-helpers] ERROR: not inside a git repository", file=sys.stderr)
        sys.exit(1)

    pd = _plugin_data_dir(plugin_data_dir_override)
    cd = _cache_dir(pd)
    return cd, repo_path


def _positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a whole number: {text!r}") from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1, got {value}")
    return value


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="git_status_audit.py",
        description="tcs-git-helpers status backend",
    )

    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--brief",
        action="store_true",
        help="One-line session brief (no gh calls)",
    )
    mode_group.add_argument(
        "--cleanup",
        action="store_true",
        help="List and interactively delete stale-merged branches",
    )
    mode_group.add_argument(
        "--json",
        action="store_true",
        help="Emit stale-branch cache as JSON",
    )
    mode_group.add_argument(
        "--overrides",
        action="store_true",
        help="Print last N override audit events for the current repo",
    )
    mode_group.add_argument(
        "--harness",
        action="store_true",
        help="Print the newest N recorded harness warnings for the current repo",
    )

    parser.add_argument(
        "--limit",
        type=_positive_int,
        default=20,
        metavar="N",
        help="Number of records to show with --overrides or --harness (N >= 1, default: 20)",
    )

    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help=(
            "With --cleanup: delete ALL listed stale-merged branches without "
            "prompting. Required for non-interactive callers (agents, CI) that "
            "have no TTY for the per-branch y/N prompt."
        ),
    )

    args = parser.parse_args(argv)

    if args.brief:
        cd, repo_path = _resolve_context()
        cmd_brief(cache_dir=cd, repo_path=repo_path)

    elif args.cleanup:
        cd, repo_path = _resolve_context()
        interactive = sys.stdin.isatty()
        cmd_cleanup(
            cache_dir=cd,
            repo_path=repo_path,
            interactive=interactive,
            assume_yes=args.yes,
        )

    elif args.json:
        cd, repo_path = _resolve_context()
        cmd_json(cache_dir=cd, repo_path=repo_path)

    elif args.overrides:
        repo_path = _get_repo_toplevel()
        if repo_path is None:
            print("[tcs-git-helpers] ERROR: not inside a git repository", file=sys.stderr)
            sys.exit(1)
        pd = _plugin_data_dir()
        cmd_overrides(repo_path=repo_path, limit=args.limit, plugin_data_dir=pd)

    elif args.harness:
        toplevel = _get_repo_toplevel_bytes()
        if toplevel is None:
            print("[tcs-git-helpers] ERROR: not inside a git repository", file=sys.stderr)
            sys.exit(1)
        cmd_harness(
            repo_path=os.fsdecode(toplevel), limit=args.limit, plugin_data_dir=_plugin_data_dir()
        )

    else:
        # No mode flag — user-invoked default; applies non-silent drift gate
        cd, repo_path = _resolve_context()
        cmd_default(cache_dir=cd, repo_path=repo_path)


if __name__ == "__main__":
    main()

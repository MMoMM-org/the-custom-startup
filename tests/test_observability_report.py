"""`scripts/observability/report.py` must turn the JSONL record into PRD F4's answers.

Why this exists: `report.py` is the only place the raw record becomes an answer
to "what loaded, how often, and what never did" (spec-018 SDD-AC-13, PRD F4--
spec-019's own AC-13 is the unrelated no-op-removal criterion; this module
predates spec-019 and the two tables collide on several numbers below AC-20,
so every bare reference in this file that means spec-018's table says so).
Two of
T2.1's phase-2 findings constrain every test here (see
docs/XDD/specs/018-observability-load-and-fire-log/plan/phase-3.md, Key
Decisions): an empty `reason` must be counted as unknown rather than folded
into a named reason's count -- the fabricated `session_start` default it
replaced would make a real anomaly permanently indistinguishable from a
genuine session-start load -- and the rotation chain (`.jsonl` plus
`.1`-`.3`) must be read as one logical record, oldest generation first,
without double-counting a line.

The module must be importable and unit-testable without a live session: every
test here builds its own fixture files under tmp_path rather than touching a
real $HOME or a real events.jsonl.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "observability"))

import report  # noqa: E402  (sys.path must be extended first)
import sources  # noqa: E402  (spec-019 T3.3: Source/HomeStatus fixtures for the per-source tests below)
import denials  # noqa: E402  (spec-024 T3.1: Period and the transcript-dir encoding for fixtures)

REPORT_PY = REPO_ROOT / "scripts" / "observability" / "report.py"
LOGWRITE_SH = REPO_ROOT / "plugins" / "tcs-helper" / "scripts" / "observability" / "logwrite.sh"


def _write_jsonl(path: Path, records: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")


def _write_source_events(repo_root: Path, home: Path, records: list[dict]) -> None:
    """spec-019 T3.3: place a fixture events file at the exact path
    `report._resolve_events_path` resolves for `(repo_root, home)` -- the
    same real resolution `_build_source_report` uses per home, not a
    hand-picked location a test happens to read from."""
    path = report._resolve_events_path(None, repo_root, home)
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_jsonl(path, records)


def _init_git_repo(repo_root: Path) -> None:
    """A real git repo fixture for `git check-ignore` to run against.

    House rule (docs/ai/memory/active.md): a failed `git init` in a fixture
    can fall back to the parent `.git/` and leak commits onto this session's
    own branch. `repo_root` is created first so `git init` has somewhere of
    its own to put `.git`, `-C` is used instead of `cd`, and both config
    scopes are pointed at `os.devnull` so no real user/global git config
    (and no stray identity) leaks into the fixture.
    """
    repo_root.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    result = subprocess.run(
        ["git", "-C", str(repo_root), "init", "-q"], env=env, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def _git_add(repo_root: Path, *relative_paths: str) -> None:
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    result = subprocess.run(
        ["git", "-C", str(repo_root), "add", *relative_paths],
        env=env, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr


def _instruction(
    path: str,
    reason: str,
    session: str = "s1",
    bytes_value: str | bool | None = None,  # bool case is deliberate corruption for _parse_bytes guard test
    ts: str = "2026-09-06T16:43:28Z",
    repo: str | None = "the-custom-startup",  # spec-019 T3.1: pass "" or None to exercise the unknown bucket
) -> dict:
    record = {
        "ts": ts,
        "kind": "instruction",
        "session": session,
        "repo": repo,
        "path": path,
        "scope": "Project",
        "reason": reason,
    }
    if repo is None:
        del record["repo"]  # spec-019 T3.1: a truncated/hand-built record can lack the key entirely
    if bytes_value is not None:
        record["bytes"] = bytes_value
    return record


def _state(
    enabled: str,
    detail: str = "0",
    note: str = "selfcheck probe x",
    ts: str = "2026-09-06T16:43:28Z",
    session: str = "s1",
) -> dict:
    """A `kind: state` record, as `selfcheck.sh` writes it (T2.4).

    `enabled` and `detail` are the strings `"1"`/`"0"` -- the same generic
    quoting `_instruction`'s `bytes_value` goes through, and the truthiness
    trap this task's tests exist to catch (module docstring point 3 of the
    T3.2 task text).
    """
    return {
        "ts": ts,
        "kind": "state",
        "session": session,
        "repo": "the-custom-startup",
        "enabled": enabled,
        "detail": detail,
        "note": note,
    }


def _hook(
    hook_event: str = "PreToolUse",
    matcher: str = "Skill",
    ms: str | bool | None = "0.001",
    exit_value: str | bool | None = "0",
    scope_note: str | None = "single",
    session: str = "s1",
    ts: str = "2026-09-07T12:56:26Z",
) -> dict:
    """A `kind: hook` record, as `timed-wrapper.sh` writes it (T3.5).

    `ms` and `exit_value` default to the quoted-string shape the wrapper's
    generic writer actually produces (`"0.001"`, `"0"`) -- never bare JSON
    numbers -- the same convention `_instruction`'s `bytes_value` uses above.
    `scope_note` defaults to `"single"` (the only value the wrapper itself
    ever writes); tests exercising ADR-7's `batch`/absent cases override it
    explicitly, including passing `None` to omit the key entirely (a real
    pre-T3.5 or corrupted record would simply lack it).
    """
    record = {
        "ts": ts,
        "kind": "hook",
        "session": session,
        "repo": "the-custom-startup",
        "hook_event": hook_event,
        "matcher": matcher,
    }
    if ms is not None:
        record["ms"] = ms
    if exit_value is not None:
        record["exit"] = exit_value
    if scope_note is not None:
        record["scope_note"] = scope_note
    return record


# --- per-file load counts and reasons observed -----------------------------


def test_per_file_load_counts_and_reasons(tmp_path):
    events = tmp_path / "events.jsonl"
    _write_jsonl(
        events,
        [
            _instruction("docs/ai/memory/active.md", "session_start"),
            _instruction("docs/ai/memory/active.md", "session_start"),
            _instruction("docs/ai/memory/general.md", "path_glob_match"),
        ],
    )

    records, unparseable = report.read_events(events)
    assert unparseable == 0

    stats = report.instruction_stats(records)
    assert stats["docs/ai/memory/active.md"].load_count == 2
    assert stats["docs/ai/memory/active.md"].reason_counts == {"session_start": 2}
    assert stats["docs/ai/memory/general.md"].load_count == 1
    assert stats["docs/ai/memory/general.md"].reason_counts == {"path_glob_match": 1}


def test_non_instruction_kinds_are_ignored_not_fatal(tmp_path):
    events = tmp_path / "events.jsonl"
    lines = [
        {"ts": "2026-09-06T16:43:28Z", "kind": "hook", "session": "x", "repo": "notarepo"},
        _instruction("a.md", "session_start"),
        {"ts": "2026-09-06T16:43:29Z", "kind": "skill", "session": "x", "repo": "notarepo", "skill": "foo"},
        {"ts": "2026-09-06T16:43:30Z", "kind": "agent", "session": "x", "repo": "notarepo",
         "agent_type": "general-purpose", "agent_id": "1"},
        {"ts": "2026-09-06T16:43:31Z", "kind": "state", "session": "x", "repo": "notarepo",
         "enabled": True, "detail": False, "note": "check"},
    ]
    events.write_text("\n".join(json.dumps(r) for r in lines) + "\n", encoding="utf-8")

    records, unparseable = report.read_events(events)
    assert unparseable == 0
    stats = report.instruction_stats(records)
    assert set(stats.keys()) == {"a.md"}


# --- always-loaded vs conditionally loaded, including a file showing both --


def test_always_vs_conditional_classification(tmp_path):
    events = tmp_path / "events.jsonl"
    _write_jsonl(
        events,
        [
            _instruction("docs/ai/memory/active.md", "session_start"),
            _instruction("docs/ai/memory/general.md", "path_glob_match"),
            _instruction("docs/ai/memory/mixed.md", "session_start"),
            _instruction("docs/ai/memory/mixed.md", "path_glob_match"),
        ],
    )
    records, _ = report.read_events(events)
    stats = report.instruction_stats(records)

    assert stats["docs/ai/memory/active.md"].always_loaded is True
    assert stats["docs/ai/memory/active.md"].conditionally_loaded is False

    assert stats["docs/ai/memory/general.md"].always_loaded is False
    assert stats["docs/ai/memory/general.md"].conditionally_loaded is True

    # A file loaded both ways shows both -- neither flag suppresses the other.
    assert stats["docs/ai/memory/mixed.md"].always_loaded is True
    assert stats["docs/ai/memory/mixed.md"].conditionally_loaded is True


def test_compact_reason_also_counts_as_always_loaded(tmp_path):
    events = tmp_path / "events.jsonl"
    _write_jsonl(events, [_instruction("docs/ai/memory/active.md", "compact")])
    records, _ = report.read_events(events)
    stats = report.instruction_stats(records)
    assert stats["docs/ai/memory/active.md"].always_loaded is True


# --- an empty reason is unknown, never folded into a named reason's count --


def test_empty_reason_counted_as_unknown_never_folded(tmp_path):
    events = tmp_path / "events.jsonl"
    _write_jsonl(
        events,
        [
            _instruction("docs/ai/memory/active.md", "session_start"),
            _instruction("docs/ai/memory/active.md", ""),
            _instruction("docs/ai/memory/active.md", ""),
        ],
    )
    records, _ = report.read_events(events)
    stats = report.instruction_stats(records)
    entry = stats["docs/ai/memory/active.md"]

    assert entry.load_count == 3
    assert entry.reason_counts == {"session_start": 1}
    assert entry.unknown_count == 2
    assert "" not in entry.reason_counts
    # An unknown-only file is neither always-loaded nor conditionally loaded.
    only_unknown = report.instruction_stats(
        [_instruction("docs/ai/memory/only-unknown.md", "")]
    )["docs/ai/memory/only-unknown.md"]
    assert only_unknown.always_loaded is False
    assert only_unknown.conditionally_loaded is False


def test_missing_reason_key_also_counted_as_unknown(tmp_path):
    """A record missing `reason` entirely (not just empty) must not crash or fold in."""
    events = tmp_path / "events.jsonl"
    rec = _instruction("docs/ai/memory/active.md", "session_start")
    del rec["reason"]
    _write_jsonl(events, [rec])
    records, _ = report.read_events(events)
    stats = report.instruction_stats(records)
    entry = stats["docs/ai/memory/active.md"]
    assert entry.load_count == 1
    assert entry.unknown_count == 1
    assert entry.reason_counts == {}


def test_non_string_reason_is_counted_as_unknown_not_folded(tmp_path):
    """A malformed record (producer bug) with a non-string truthy `reason` must not
    become a non-string key in `reason_counts` -- it must fall through to unknown,
    the same as an empty or missing reason (module's stated defensive posture)."""
    entry = report.InstructionFileStats(path="a.md")
    entry.record(7)  # a truthy non-string, e.g. from a malformed producer
    assert entry.load_count == 1
    assert entry.unknown_count == 1
    assert entry.reason_counts == {}


# --- repo as a first-class dimension (spec-019 T3.1) ------------------------
#
# `instruction_stats` itself is NOT changed (see report.py's docstring on
# `instruction_stats_by_repo` for why: ~20 pre-existing tests above index its
# result by bare path string, and both `never_loaded()` and
# `build_load_report()` consume that exact shape). This baseline test pins
# down -- and documents -- the merge defect `instruction_stats` still has by
# design: a file of the same name in two repositories collapses into one
# entry. `instruction_stats_by_repo` below is the parallel function that
# fixes this without disturbing `instruction_stats`.


def test_instruction_stats_still_collapses_same_filename_across_repos(tmp_path):
    """Baseline/regression pin, not a bug to fix here: `instruction_stats`
    keys on bare path only, so two repos' records for the same filename
    still merge into one entry (spec-019 SDD-AC-19's defect -- spec-018 has
    its own, unrelated AC-19 about the resolver directory match, so this is
    named explicitly). `instruction_stats_by_repo` is the fix; this function
    is deliberately left alone (spec-019 T3.1 R1)."""
    events = tmp_path / "events.jsonl"
    _write_jsonl(
        events,
        [
            _instruction("CLAUDE.md", "session_start", repo="repo-alpha"),
            _instruction("CLAUDE.md", "session_start", repo="repo-beta"),
        ],
    )
    records, _ = report.read_events(events)
    assert {r["repo"] for r in records} == {"repo-alpha", "repo-beta"}  # guard: fixture repos differ

    stats = report.instruction_stats(records)
    assert set(stats.keys()) == {"CLAUDE.md"}  # the two repos' records collapsed into one entry
    assert stats["CLAUDE.md"].load_count == 2  # ...and their loads were merged, not kept separate


def test_instruction_stats_by_repo_counts_same_filename_separately_per_repo(tmp_path):
    events = tmp_path / "events.jsonl"
    _write_jsonl(
        events,
        [
            _instruction("CLAUDE.md", "session_start", repo="repo-alpha"),
            _instruction("CLAUDE.md", "session_start", repo="repo-beta"),
            _instruction("CLAUDE.md", "session_start", repo="repo-beta"),
        ],
    )
    records, _ = report.read_events(events)
    assert {r["repo"] for r in records} == {"repo-alpha", "repo-beta"}  # guard: fixture repos differ

    by_repo = report.instruction_stats_by_repo(records)

    assert set(by_repo.keys()) == {"repo-alpha", "repo-beta"}
    assert by_repo["repo-alpha"]["CLAUDE.md"].load_count == 1
    assert by_repo["repo-beta"]["CLAUDE.md"].load_count == 2
    # each inner dict is exactly instruction_stats's own per-file shape
    assert isinstance(by_repo["repo-alpha"]["CLAUDE.md"], report.InstructionFileStats)


def test_instruction_stats_by_repo_per_repo_counts_sum_to_per_file_totals(tmp_path):
    events = tmp_path / "events.jsonl"
    _write_jsonl(
        events,
        [
            _instruction("CLAUDE.md", "session_start", repo="repo-alpha"),
            _instruction("CLAUDE.md", "session_start", repo="repo-alpha"),
            _instruction("CLAUDE.md", "path_glob_match", repo="repo-beta"),
            _instruction("other.md", "session_start", repo="repo-beta"),
        ],
    )
    records, _ = report.read_events(events)

    by_repo = report.instruction_stats_by_repo(records)
    merged = report.instruction_stats(records)  # the pre-existing, repo-blind totals

    for path, file_stats in merged.items():
        summed = sum(
            per_repo[path].load_count for per_repo in by_repo.values() if path in per_repo
        )
        assert summed == file_stats.load_count


def test_instruction_stats_by_repo_empty_repo_lands_in_unknown_bucket(tmp_path):
    events = tmp_path / "events.jsonl"
    _write_jsonl(
        events,
        [
            _instruction("CLAUDE.md", "session_start", repo=""),
            _instruction("CLAUDE.md", "session_start", repo="repo-alpha"),
        ],
    )
    records, _ = report.read_events(events)

    by_repo = report.instruction_stats_by_repo(records)

    assert None in by_repo  # keyed on Python None, never the string "unknown" (spec-019 T3.1 R2)
    assert by_repo[None]["CLAUDE.md"].load_count == 1
    assert by_repo["repo-alpha"]["CLAUDE.md"].load_count == 1  # did not join the empty-repo bucket


def test_instruction_stats_by_repo_missing_repo_key_also_lands_in_unknown_bucket(tmp_path):
    events = tmp_path / "events.jsonl"
    rec = _instruction("CLAUDE.md", "session_start", repo=None)
    assert "repo" not in rec  # guard: the key is genuinely absent, not merely falsy
    other = _instruction("CLAUDE.md", "session_start", repo="repo-alpha")
    _write_jsonl(events, [rec, other])
    records, _ = report.read_events(events)

    by_repo = report.instruction_stats_by_repo(records)

    assert None in by_repo
    assert by_repo[None]["CLAUDE.md"].load_count == 1
    assert by_repo["repo-alpha"]["CLAUDE.md"].load_count == 1  # did not join the absent-key bucket
    assert "unknown" not in by_repo  # never a string key (spec-019 T3.1 R2)


def test_instruction_stats_by_repo_missing_and_empty_repo_share_one_unknown_bucket(tmp_path):
    """A missing `repo` key and an empty-string `repo` are the same unification
    `InstructionFileStats.record()` already applies to `reason` (report.py:79-84)
    -- both land in the SAME unknown bucket, not two separate ones."""
    events = tmp_path / "events.jsonl"
    missing = _instruction("a.md", "session_start", repo=None)
    empty = _instruction("a.md", "session_start", repo="")
    _write_jsonl(events, [missing, empty])
    records, _ = report.read_events(events)

    by_repo = report.instruction_stats_by_repo(records)

    assert set(by_repo.keys()) == {None}
    assert by_repo[None]["a.md"].load_count == 2


# --- the rotated chain is one logical record, read once --------------------


def test_rotated_chain_read_as_one_logical_record_without_double_counting(tmp_path):
    base = tmp_path / "events.jsonl"
    _write_jsonl(tmp_path / "events.jsonl.3", [_instruction("a.md", "session_start")])
    _write_jsonl(tmp_path / "events.jsonl.2", [_instruction("b.md", "session_start")])
    _write_jsonl(tmp_path / "events.jsonl.1", [_instruction("c.md", "session_start")])
    _write_jsonl(base, [_instruction("d.md", "session_start")])

    records, unparseable = report.read_events(base)
    assert unparseable == 0

    stats = report.instruction_stats(records)
    assert set(stats.keys()) == {"a.md", "b.md", "c.md", "d.md"}
    for entry in stats.values():
        assert entry.load_count == 1  # no generation counted twice


def test_rotated_chain_skips_missing_generations(tmp_path):
    base = tmp_path / "events.jsonl"
    # Only .2 and the base exist -- .3 and .1 were never created (or already
    # aged out). A missing generation is skipped, not an error.
    _write_jsonl(tmp_path / "events.jsonl.2", [_instruction("only-two.md", "session_start")])
    _write_jsonl(base, [_instruction("only-base.md", "session_start")])

    records, unparseable = report.read_events(base)
    assert unparseable == 0
    stats = report.instruction_stats(records)
    assert set(stats.keys()) == {"only-two.md", "only-base.md"}


def test_rotation_chain_order_is_oldest_first(tmp_path):
    base = tmp_path / "events.jsonl"
    for suffix in (".3", ".2", ".1", ""):
        (tmp_path / f"events.jsonl{suffix}").write_text("{}\n", encoding="utf-8")

    chain = report.rotation_chain(base)
    assert [p.name for p in chain] == [
        "events.jsonl.3",
        "events.jsonl.2",
        "events.jsonl.1",
        "events.jsonl",
    ]


def test_rotation_chain_on_nonexistent_log_is_empty(tmp_path):
    assert report.rotation_chain(tmp_path / "events.jsonl") == []


# --- unparseable lines are counted, never fatal (CON-10) --------------------


def test_unparseable_line_is_counted_and_skipped_not_fatal(tmp_path):
    events = tmp_path / "events.jsonl"
    events.write_text(
        json.dumps(_instruction("a.md", "session_start")) + "\n"
        "{this is not json\n"
        + json.dumps(_instruction("b.md", "session_start")) + "\n",
        encoding="utf-8",
    )

    records, unparseable = report.read_events(events)
    assert unparseable == 1
    stats = report.instruction_stats(records)
    assert set(stats.keys()) == {"a.md", "b.md"}


def test_blank_lines_are_not_counted_as_unparseable(tmp_path):
    events = tmp_path / "events.jsonl"
    events.write_text(
        json.dumps(_instruction("a.md", "session_start")) + "\n\n\n",
        encoding="utf-8",
    )
    records, unparseable = report.read_events(events)
    assert unparseable == 0
    assert len(records) == 1


# --- never-loaded, named from the instruction inventory --------------------


def test_never_loaded_named_from_inventory(tmp_path):
    events = tmp_path / "events.jsonl"
    _write_jsonl(events, [_instruction("docs/ai/memory/active.md", "session_start")])
    records, _ = report.read_events(events)
    stats = report.instruction_stats(records)

    inventory = [
        "docs/ai/memory/active.md",
        "docs/ai/memory/general.md",
        "docs/ai/memory/context.md",
    ]
    assert report.never_loaded(inventory, stats) == [
        "docs/ai/memory/context.md",
        "docs/ai/memory/general.md",
    ]


def test_never_loaded_is_empty_when_everything_configured_loaded(tmp_path):
    events = tmp_path / "events.jsonl"
    _write_jsonl(events, [_instruction("a.md", "session_start")])
    records, _ = report.read_events(events)
    stats = report.instruction_stats(records)
    assert report.never_loaded(["a.md"], stats) == []


def test_walk_instruction_inventory_finds_configured_sources(tmp_path):
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    (repo_root / "docs" / "ai" / "memory").mkdir(parents=True)
    (repo_root / ".claude" / "rules").mkdir(parents=True)
    (home_dir / ".claude" / "rules").mkdir(parents=True)
    (home_dir / "Kouzou" / "standards").mkdir(parents=True)

    (repo_root / "CLAUDE.md").write_text(
        "# root\n@docs/ai/memory/active.md\n@~/Kouzou/standards/general.md\n",
        encoding="utf-8",
    )
    (repo_root / "docs" / "ai" / "memory" / "active.md").write_text("active\n", encoding="utf-8")
    (repo_root / "docs" / "ai" / "memory" / "general.md").write_text("general\n", encoding="utf-8")
    (repo_root / ".claude" / "rules" / "local.md").write_text("local rule\n", encoding="utf-8")
    (home_dir / ".claude" / "rules" / "global.md").write_text("global rule\n", encoding="utf-8")
    (home_dir / ".claude" / "CLAUDE.md").write_text("home claude\n", encoding="utf-8")
    (home_dir / "Kouzou" / "standards" / "general.md").write_text("standards\n", encoding="utf-8")

    inventory = report.walk_instruction_inventory(repo_root, home_dir).entries

    assert "CLAUDE.md" in inventory  # the root file itself
    assert "docs/ai/memory/active.md" in inventory  # reached via the @-import
    assert "docs/ai/memory/general.md" in inventory  # reached via the memory-dir glob
    assert ".claude/rules/local.md" in inventory
    assert "global.md" in inventory  # outside repo_root -> basename only (R-3)
    assert "general.md" in inventory  # the transitively-imported standards file, basename only


def test_walk_instruction_inventory_transitive_import_is_reached(tmp_path):
    """@-imports resolve transitively, not just one hop deep."""
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    repo_root.mkdir(parents=True)
    (repo_root / "docs").mkdir()

    # @-imports resolve relative to the importing file's own directory,
    # matching Claude Code's own import semantics -- so level1.md (itself
    # under docs/) reaches its sibling with a bare "level2.md", not a
    # repo-root-relative path.
    (repo_root / "CLAUDE.md").write_text("@docs/level1.md\n", encoding="utf-8")
    (repo_root / "docs" / "level1.md").write_text("@level2.md\n", encoding="utf-8")
    (repo_root / "docs" / "level2.md").write_text("leaf\n", encoding="utf-8")

    inventory = report.walk_instruction_inventory(repo_root, home_dir).entries
    assert "docs/level1.md" in inventory
    assert "docs/level2.md" in inventory


def test_walk_instruction_inventory_missing_sources_do_not_crash(tmp_path):
    """A repo with none of the four sources present must still return an empty list."""
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    repo_root.mkdir()
    home_dir.mkdir()
    assert report.walk_instruction_inventory(repo_root, home_dir).entries == []


def test_walk_instruction_inventory_deduplicates_redacted_paths(tmp_path):
    """Paths redacting to the same string must appear only once in entries.

    _redact_path is many-to-one by design: paths outside the repo collapse to
    their basename (R-3), so ~/path/CLAUDE.md and repo_root/CLAUDE.md both
    redact to "CLAUDE.md". De-duplicating Path objects before redaction is
    insufficient -- the redaction itself must produce a set to remove duplicates.
    """
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    repo_root.mkdir(parents=True)
    (home_dir / ".claude" / "rules").mkdir(parents=True)

    # Create repo-root CLAUDE.md
    (repo_root / "CLAUDE.md").write_text("# root\n", encoding="utf-8")

    # Create home-dir CLAUDE.md -- will redact to the same string
    (home_dir / ".claude" / "CLAUDE.md").write_text("# home\n", encoding="utf-8")

    inventory = report.walk_instruction_inventory(repo_root, home_dir)

    # Both files exist but redact to "CLAUDE.md"
    assert "CLAUDE.md" in inventory.entries
    # The critical assertion: no duplicates in the entries list
    assert len(inventory.entries) == len(set(inventory.entries))
    # And "CLAUDE.md" should appear exactly once
    assert inventory.entries.count("CLAUDE.md") == 1


# --- nested CLAUDE.md files (SDD amendment, 2026-09-07, T3.1 review) --------
#
# A nested CLAUDE.md is one of the five verified `load_reason` values
# (`nested_traversal`). Before the amendment, a nested file could appear in
# the numerator (a real load record) but never in the denominator, so a
# nested file that never loaded was invisible to "configured but never
# loaded". The exclusion keeps a `tests/fixtures/` CLAUDE.md -- test data,
# not configuration -- from inflating the count.


def test_walk_instruction_inventory_finds_nested_claude_md(tmp_path):
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    (repo_root / "docs").mkdir(parents=True)
    home_dir.mkdir()
    (repo_root / "CLAUDE.md").write_text("# root\n", encoding="utf-8")
    (repo_root / "docs" / "CLAUDE.md").write_text("# docs\n", encoding="utf-8")

    inventory = report.walk_instruction_inventory(repo_root, home_dir).entries

    assert "docs/CLAUDE.md" in inventory


def test_walk_instruction_inventory_excludes_tests_fixtures_claude_md(tmp_path):
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    fixtures_dir = repo_root / "plugins" / "example" / "tests" / "fixtures" / "sample-docs"
    fixtures_dir.mkdir(parents=True)
    home_dir.mkdir()
    (repo_root / "CLAUDE.md").write_text("# root\n", encoding="utf-8")
    (fixtures_dir / "CLAUDE.md").write_text("# fixture\n", encoding="utf-8")

    inventory = report.walk_instruction_inventory(repo_root, home_dir).entries

    assert "plugins/example/tests/fixtures/sample-docs/CLAUDE.md" not in inventory


def test_walk_instruction_inventory_similarly_named_dir_is_not_wrongly_excluded(tmp_path):
    """`tests/fixtures` must be matched as path segments, not a substring.

    A directory legitimately named `tests-fixtures` (one segment, hyphenated)
    or `my-tests/fixtures-sample` (segments that merely contain the words)
    must not trip the exclusion -- only an exact `tests` segment immediately
    followed by an exact `fixtures` segment does.
    """
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    (repo_root / "CLAUDE.md").parent.mkdir(parents=True, exist_ok=True)
    (repo_root / "CLAUDE.md").write_text("# root\n", encoding="utf-8")

    one_segment = repo_root / "tests-fixtures"
    one_segment.mkdir(parents=True)
    (one_segment / "CLAUDE.md").write_text("# one-segment\n", encoding="utf-8")

    two_segments = repo_root / "my-tests" / "fixtures-sample"
    two_segments.mkdir(parents=True)
    (two_segments / "CLAUDE.md").write_text("# two-segments\n", encoding="utf-8")

    inventory = report.walk_instruction_inventory(repo_root, home_dir).entries

    assert "tests-fixtures/CLAUDE.md" in inventory
    assert "my-tests/fixtures-sample/CLAUDE.md" in inventory


def test_walk_instruction_inventory_reaches_deeply_nested_claude_md(tmp_path):
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    deep = repo_root / "a" / "b" / "c"
    deep.mkdir(parents=True)
    home_dir.mkdir()
    (repo_root / "CLAUDE.md").write_text("# root\n", encoding="utf-8")
    (deep / "CLAUDE.md").write_text("# deep\n", encoding="utf-8")

    inventory = report.walk_instruction_inventory(repo_root, home_dir).entries

    assert "a/b/c/CLAUDE.md" in inventory


def test_walk_instruction_inventory_root_claude_md_not_double_counted(tmp_path):
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    repo_root.mkdir()
    home_dir.mkdir()
    (repo_root / "CLAUDE.md").write_text("# root\n", encoding="utf-8")

    inventory = report.walk_instruction_inventory(repo_root, home_dir).entries

    assert inventory.count("CLAUDE.md") == 1


def test_walk_instruction_inventory_nested_entries_are_redacted(tmp_path):
    """Nested CLAUDE.md entries go through the same `_redact_path` as everything
    else, so they compare equal to what the bash writer puts in a record's
    `path` field -- a repo-relative posix path, not an absolute one."""
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    nested = repo_root / "docs" / "ai" / "CLAUDE.md"
    nested.parent.mkdir(parents=True)
    home_dir.mkdir()
    (repo_root / "CLAUDE.md").write_text("# root\n", encoding="utf-8")
    nested.write_text("# nested\n", encoding="utf-8")

    inventory = report.walk_instruction_inventory(repo_root, home_dir).entries

    assert "docs/ai/CLAUDE.md" in inventory
    assert not any(str(repo_root) in entry for entry in inventory)


# --- gitignore-aware filtering (SDD second amendment, 2026-09-07) ----------
#
# The walk had no `.gitignore` awareness, and widening it to nested files
# (above) made that visible: a gitignored local mount inside a real repo
# root can contain a full second checkout of the same repo, so the walk
# counted several real CLAUDE.md files a second time each -- duplicates of
# the very files the report is trying to reason about, corrupting the
# specific answer rather than merely padding a total. `walk_instruction_
# inventory` now asks `git check-ignore` at walk time and reports, via
# `InstructionInventory.git_filtered`, whether it could.


def test_walk_instruction_inventory_gitignored_nested_claude_md_is_excluded(tmp_path):
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    _init_git_repo(repo_root)
    (repo_root / "CLAUDE.md").write_text("# root\n", encoding="utf-8")
    mounted = repo_root / "mount" / "docs"
    mounted.mkdir(parents=True)
    (mounted / "CLAUDE.md").write_text("# second copy from a local mount\n", encoding="utf-8")
    (repo_root / ".gitignore").write_text("mount/\n", encoding="utf-8")

    inventory = report.walk_instruction_inventory(repo_root, home_dir)

    assert "mount/docs/CLAUDE.md" not in inventory.entries
    assert inventory.git_filtered is True


def test_walk_instruction_inventory_tracked_nested_claude_md_is_included(tmp_path):
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    _init_git_repo(repo_root)
    (repo_root / "CLAUDE.md").write_text("# root\n", encoding="utf-8")
    (repo_root / "docs").mkdir()
    (repo_root / "docs" / "CLAUDE.md").write_text("# docs\n", encoding="utf-8")
    _git_add(repo_root, "CLAUDE.md", "docs/CLAUDE.md")

    inventory = report.walk_instruction_inventory(repo_root, home_dir)

    assert "docs/CLAUDE.md" in inventory.entries
    assert inventory.git_filtered is True


def test_walk_instruction_inventory_outside_repo_path_not_dropped_by_filter(tmp_path):
    """When partitioning candidates into inside-repo and outside-repo before
    calling git, the filter must never drop the outside-repo partition.

    Outside-repo paths (e.g., home_dir entries) sit outside the repository's
    working tree entirely -- they are out of scope for `git check-ignore`, not
    ignored by it. Asking git about an out-of-repo path can itself fail with
    a fatal "outside repository" error rather than a clean answer. The
    implementation must partition inside/outside BEFORE calling git to avoid
    that error entirely, and this test pins that the outside-repo partition
    is retained in the result.

    This test distinguishes the outside-repo file with a unique basename
    (`only-outside.md` vs `CLAUDE.md`) so its presence is directly observable,
    unlike a name collision where both redact to the same string.
    (SDD amendment: 'this is the subtlest part')
    """
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    _init_git_repo(repo_root)
    (repo_root / "CLAUDE.md").write_text("# root\n", encoding="utf-8")

    # Outside-repo file with a unique basename
    (home_dir / ".claude" / "rules").mkdir(parents=True)
    (home_dir / ".claude" / "rules" / "only-outside.md").write_text("# home\n", encoding="utf-8")

    inventory = report.walk_instruction_inventory(repo_root, home_dir)

    # The outside-repo entry must be present with its distinct name
    assert "only-outside.md" in inventory.entries
    # Confirms the filter genuinely ran (otherwise fail-open would trivially pass)
    assert inventory.git_filtered is True
    # Confirm the inside-repo file is also found (exercises the partition)
    assert "CLAUDE.md" in inventory.entries


def test_walk_instruction_inventory_not_a_git_repo_is_unfiltered(tmp_path):
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    repo_root.mkdir()
    home_dir.mkdir()
    (repo_root / "CLAUDE.md").write_text("# root\n", encoding="utf-8")
    # Deliberately no `git init` -- repo_root is a plain directory.

    inventory = report.walk_instruction_inventory(repo_root, home_dir)

    assert "CLAUDE.md" in inventory.entries
    assert inventory.git_filtered is False


def test_walk_instruction_inventory_git_unavailable_fails_open(tmp_path, monkeypatch):
    repo_root = tmp_path / "repo"
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    _init_git_repo(repo_root)
    (repo_root / "CLAUDE.md").write_text("# root\n", encoding="utf-8")
    ignored = repo_root / "mount"
    ignored.mkdir()
    (ignored / "CLAUDE.md").write_text("# would be ignored, if git ran\n", encoding="utf-8")
    (repo_root / ".gitignore").write_text("mount/\n", encoding="utf-8")

    def _raise_missing_git(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(report.subprocess, "run", _raise_missing_git)

    inventory = report.walk_instruction_inventory(repo_root, home_dir)

    # Fails open: everything is kept, including what a working filter would
    # have dropped -- an empty or partial inventory would be worse.
    assert "CLAUDE.md" in inventory.entries
    assert "mount/CLAUDE.md" in inventory.entries
    assert inventory.git_filtered is False


# --- byte accounting: always-loaded vs conditional, honestly (T3.2) -------
#
# spec-018 SDD-AC-14, and the three typing traps in the T3.2 task text: `bytes` is a
# quoted string ("2048", never a bare 2048), it is ABSENT (never "0") when
# `logwrite.sh` could not stat the file, and it must never be silently
# folded into a total as if it were free.


def test_byte_accounting_separates_always_loaded_from_conditional():
    records = [
        _instruction("a.md", "session_start", bytes_value="1000"),
        _instruction("a.md", "compact", bytes_value="500"),
        _instruction("b.md", "path_glob_match", bytes_value="300"),
        _instruction("c.md", "include", bytes_value="200"),
    ]

    totals = report.byte_accounting(records)

    assert totals.always_loaded_bytes == 1500
    assert totals.conditional_bytes == 500
    assert totals.unmeasurable_count == 0


def test_byte_accounting_casts_quoted_string_bytes_to_int():
    # A naive `+=` over the raw string would concatenate ("2048" + "2048"),
    # not add -- this pins the cast, not just the total.
    records = [
        _instruction("a.md", "session_start", bytes_value="2048"),
        _instruction("a.md", "session_start", bytes_value="2048"),
    ]

    totals = report.byte_accounting(records)

    assert totals.always_loaded_bytes == 4096


def test_byte_accounting_excludes_unstatable_file_never_counts_as_zero():
    records = [
        _instruction("a.md", "session_start", bytes_value="1000"),
        _instruction("b.md", "session_start"),  # no `bytes` key: could not be stat'ed
    ]

    totals = report.byte_accounting(records)

    # b.md contributes nothing -- not a real zero, an absence -- so the
    # total must equal exactly a.md's measured cost, and the absence must
    # be surfaced, not dropped.
    assert totals.always_loaded_bytes == 1000
    assert totals.unmeasurable_count == 1


def test_byte_accounting_non_numeric_bytes_is_unmeasurable_not_zero_not_fatal():
    records = [_instruction("a.md", "session_start", bytes_value="not-a-number")]

    totals = report.byte_accounting(records)  # must not raise

    assert totals.always_loaded_bytes == 0
    assert totals.unmeasurable_count == 1


def test_byte_accounting_boolean_bytes_is_unmeasurable_not_a_measurement():
    # `int(True) == 1` and `int(False) == 0` both succeed in plain Python --
    # so a mis-serialized `"bytes": false` must not be recorded as a
    # measured zero (or a measured one). `bool` is a subtype of `int`, so
    # this only holds if the bool check runs before the `int()` cast.
    records = [_instruction("a.md", "session_start", bytes_value=False)]

    totals = report.byte_accounting(records)  # must not raise

    assert totals.always_loaded_bytes == 0
    assert totals.conditional_bytes == 0
    assert totals.unmeasurable_count == 1


def test_byte_accounting_unknown_reason_bytes_not_silently_dropped():
    records = [_instruction("a.md", "", bytes_value="42")]

    totals = report.byte_accounting(records)

    assert totals.always_loaded_bytes == 0
    assert totals.conditional_bytes == 0
    assert totals.unknown_reason_bytes == 42


def test_byte_accounting_ignores_non_instruction_kinds():
    records = [_state("1"), {"kind": "skill", "bytes": "999"}]

    totals = report.byte_accounting(records)

    assert totals.always_loaded_bytes == 0
    assert totals.conditional_bytes == 0
    assert totals.unmeasurable_count == 0


def test_byte_accounting_file_loaded_both_ways_attributes_each_event_by_its_own_reason():
    # A file can show up as BOTH always-loaded and conditional (loaded
    # eagerly, then re-triggered later by a glob match). Attribution is per
    # LOAD EVENT, not per file: each record's own reason decides its
    # bucket, so this is never a double-count, and never a dropped read.
    records = [
        _instruction("a.md", "session_start", bytes_value="100"),
        _instruction("a.md", "path_glob_match", bytes_value="100"),
    ]

    totals = report.byte_accounting(records)

    assert totals.always_loaded_bytes == 100
    assert totals.conditional_bytes == 100


# --- recording state honesty (spec-018 SDD-AC-15) ---------------------------
#
# `recording_status` takes an injected `now` rather than reading the wall
# clock, so every case here is deterministic (module docstring / T3.2 task
# text: "inject the clock").

_NOW = datetime(2026, 9, 7, 12, 0, 0, tzinfo=timezone.utc)


def test_recording_status_no_records_at_all_is_unknown_not_off():
    status = report.recording_status([], _NOW)

    assert status.state_known is False
    assert status.enabled is None
    assert status.stale is False
    assert status.newest_ts is None


def test_recording_status_no_state_record_present_is_unknown():
    records = [_instruction("a.md", "session_start", ts="2026-09-07T11:00:00Z")]

    status = report.recording_status(records, _NOW)

    assert status.state_known is False
    assert status.enabled is None


def test_recording_status_enabled_string_zero_is_not_recording():
    # The truthiness trap: a Python `if "0":` is True. This must compare
    # against "1" explicitly, never rely on str truthiness.
    records = [_state("0", ts="2026-09-07T11:00:00Z")]

    status = report.recording_status(records, _NOW)

    assert status.state_known is True
    assert status.enabled is False


def test_recording_status_enabled_string_one_is_recording():
    records = [_state("1", ts="2026-09-07T11:00:00Z")]

    status = report.recording_status(records, _NOW)

    assert status.enabled is True


def test_recording_status_stale_when_newest_entry_predates_threshold():
    old_ts = "2026-09-06T00:00:00Z"  # 36h before _NOW
    records = [_state("1", ts=old_ts)]

    status = report.recording_status(records, _NOW)

    assert status.stale is True
    assert status.newest_ts == old_ts


def test_recording_status_not_stale_when_newest_entry_recent():
    recent_ts = "2026-09-07T11:55:00Z"  # 5 minutes before _NOW
    records = [_state("1", ts=recent_ts)]

    status = report.recording_status(records, _NOW)

    assert status.stale is False


def test_recording_status_not_stale_at_exactly_the_threshold():
    # Finding 4 (T3.2 code review): pin the `>` (not `>=`) semantics at
    # STALE_THRESHOLD_SECONDS exactly -- the pre-existing tests (36h and 5m)
    # are both far from the 6h line, so `>` and `>=` pass either one
    # equally. Exactly at the threshold must NOT be stale.
    assert report.STALE_THRESHOLD_SECONDS == 6 * 60 * 60
    boundary_ts = "2026-09-07T06:00:00Z"  # exactly 6h before _NOW
    records = [_state("1", ts=boundary_ts)]

    status = report.recording_status(records, _NOW)

    assert status.stale is False


def test_recording_status_stale_one_second_past_the_threshold():
    assert report.STALE_THRESHOLD_SECONDS == 6 * 60 * 60
    just_past_ts = "2026-09-07T05:59:59Z"  # 6h and 1s before _NOW
    records = [_state("1", ts=just_past_ts)]

    status = report.recording_status(records, _NOW)

    assert status.stale is True


def test_recording_status_newest_ts_is_max_across_all_records_not_last_in_list():
    records = [
        _instruction("a.md", "session_start", ts="2026-09-07T11:59:00Z"),
        _state("1", ts="2026-09-06T00:00:00Z"),  # written earlier, listed later
    ]

    status = report.recording_status(records, _NOW)

    assert status.newest_ts == "2026-09-07T11:59:00Z"
    assert status.stale is False


def test_recording_status_enabled_reflects_newest_state_record_by_ts_not_position():
    # Two `state` records, interleaved the way the SDD says concurrent
    # sessions' append-only writes can be: the list-LAST record carries the
    # EARLIER `ts`. The chronologically newer record (`enabled="1"`, listed
    # first) must win, not the positionally-last one (`enabled="0"`).
    records = [
        _state("1", ts="2026-09-07T11:00:00Z"),  # chronologically newer, listed first
        _state("0", ts="2026-09-06T00:00:00Z"),  # chronologically older, listed last
    ]

    status = report.recording_status(records, _NOW)

    assert status.enabled is True


def test_recording_status_enabled_ignores_state_record_with_unusable_ts():
    # A `state` record with a missing/malformed `ts` must not crash the
    # selection and must not win over a record with a valid, newer `ts`,
    # regardless of list position.
    records = [
        _state("0", ts="not-a-timestamp"),  # unusable ts, listed first
        _state("1", ts="2026-09-07T11:00:00Z"),  # usable, actually newest
    ]

    status = report.recording_status(records, _NOW)  # must not raise

    assert status.enabled is True


def test_recording_status_unparseable_ts_is_ignored_not_fatal():
    records = [_state("1", ts="not-a-timestamp")]

    status = report.recording_status(records, _NOW)  # must not raise

    assert status.newest_ts is None
    assert status.stale is False


def test_recording_status_fallback_to_last_on_all_unparseable_ts():
    # The fallback path (when NO state record has a usable ts) should select
    # the LAST state record encountered, not the first or a fixed one.
    # With multiple records all bearing unparseable ts, the fallback must
    # pick the last-listed one to correctly report the newest observable state.
    records = [
        _state("0", ts="not-a-date"),  # unparseable, listed first
        _state("0", ts=""),            # unparseable (empty), listed second
        _state("1", ts="invalid"),     # unparseable, listed last -- should win
    ]

    status = report.recording_status(records, _NOW)

    # The result must not crash and must select the last record (enabled="1")
    assert status.enabled is True
    assert status.newest_ts is None


# --- the report leads with recording state, never with a load figure ------
# (spec-018 SDD-AC-15, and spec-019's Quality Requirements' Honesty row):
# an empty or stale record
# must report the recording state as the headline, not present emptiness or
# a stale figure as if it were a finding.


def test_build_load_report_states_byte_cost_always_vs_conditional():
    byte_stats = report.byte_accounting([
        _instruction("a.md", "session_start", bytes_value="1000"),
        _instruction("b.md", "path_glob_match", bytes_value="300"),
    ])

    text = report.build_load_report({}, [], byte_stats=byte_stats)

    # Finding 5 (T3.2 code review): assert the number is attached to its
    # own label, not merely present anywhere in the text -- a bare "1000"
    # / "300" check would still pass if `_render_byte_accounting` swapped
    # which figure it calls always-loaded vs. conditional.
    assert "always-loaded layer: 1000" in text
    assert "conditional loads: 300" in text


def test_build_load_report_states_unmeasurable_count():
    byte_stats = report.byte_accounting([_instruction("a.md", "session_start")])

    text = report.build_load_report({}, [], byte_stats=byte_stats)

    assert "1" in text
    assert "unmeasurable" in text.lower()


def test_build_load_report_empty_record_leads_with_recording_state_unknown():
    status = report.recording_status([], _NOW)

    text = report.build_load_report({}, [], recording=status)

    lines = [line for line in text.splitlines() if line.strip()]
    assert "recording" in lines[0].lower()
    assert "unknown" in lines[0].lower()


def test_build_load_report_states_not_recording_for_enabled_zero():
    status = report.recording_status([_state("0", ts="2026-09-07T11:00:00Z")], _NOW)

    text = report.build_load_report({}, [], recording=status)

    assert "not recording" in text.lower()


def test_build_load_report_states_recording_for_enabled_one():
    status = report.recording_status([_state("1", ts="2026-09-07T11:55:00Z")], _NOW)

    text = report.build_load_report({}, [], recording=status)

    lines = [line for line in text.splitlines() if line.strip()]
    assert "recording" in lines[0].lower()
    assert "not recording" not in lines[0].lower()


def test_build_load_report_states_stale():
    status = report.recording_status([_state("1", ts="2026-09-06T00:00:00Z")], _NOW)

    text = report.build_load_report({}, [], recording=status)

    assert "stale" in text.lower()


def test_build_load_report_unknown_state_when_no_state_record_present():
    records = [_instruction("a.md", "session_start")]
    status = report.recording_status(records, _NOW)

    text = report.build_load_report(
        report.instruction_stats(records), ["a.md"], recording=status
    )

    lines = [line for line in text.splitlines() if line.strip()]
    assert "unknown" in lines[0].lower()


def test_build_load_report_recording_state_line_precedes_loaded_files_line():
    status = report.recording_status([], _NOW)

    text = report.build_load_report({}, [], recording=status)
    lines = text.splitlines()

    recording_idx = next(i for i, line in enumerate(lines) if "recording" in line.lower())
    loaded_idx = next(
        i for i, line in enumerate(lines) if line.lower().startswith("loaded instruction files")
    )
    assert recording_idx < loaded_idx


# --- the assembled text report ---------------------------------------------


def test_build_load_report_mentions_counts_reasons_and_never_loaded(tmp_path):
    events = tmp_path / "events.jsonl"
    _write_jsonl(
        events,
        [_instruction("a.md", "session_start"), _instruction("a.md", "")],
    )
    records, unparseable = report.read_events(events)
    stats = report.instruction_stats(records)

    text = report.build_load_report(stats, ["a.md", "b.md"], unparseable)

    assert "a.md" in text
    assert "session_start=1" in text
    assert "unknown=1" in text
    assert "b.md" in text  # named as configured-but-never-loaded
    assert "2" in text  # the inventory count is stated (SDD/The two inventories)


def test_build_load_report_states_unparseable_count():
    text = report.build_load_report({}, [], unparseable=3)
    assert "3" in text


# --- the report states which walk mode produced its denominator ------------
# (SDD/The two inventories, second amendment, 2026-09-07): a reader must be
# able to tell whether the count came from a gitignore-filtered walk or an
# unfiltered fallback, in both directions.


def test_build_load_report_states_gitignore_filtered_mode():
    text = report.build_load_report({}, ["a.md"], git_filtered=True)
    assert "gitignore" in text.lower()


def test_build_load_report_states_unfiltered_mode():
    text = report.build_load_report({}, ["a.md"], git_filtered=False)
    assert "unfiltered" in text.lower()


# --- CLI wiring (main / _resolve_events_path) -------------------------------
#
# Everything above drives the pure functions directly. Nothing calls
# report.main(...), so a wiring bug -- a wrong argument order into
# build_load_report, or a --data-dir override that resolves to a different
# shape than the writer's -- would ship undetected. This follows the
# subprocess-against-the-real-script pattern of tests/test_spec_tier.py
# (another stdlib-only Python CLI script in this repo) rather than
# tests/test_check_docs_sync.py's bash-script variant of the same idea: it
# exercises the actual `__main__` / argparse / sys.exit path a user hits from
# the command line, not just an imported function call.


def _run_report_cli(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(REPORT_PY), *args],
        capture_output=True,
        text=True,
    )


def test_cli_end_to_end_prints_report_for_fixture_events(tmp_path):
    events = tmp_path / "events.jsonl"
    _write_jsonl(
        events,
        [
            _instruction("docs/ai/memory/active.md", "session_start", bytes_value="123"),
            _instruction("docs/ai/memory/active.md", "session_start", bytes_value="123"),
            _hook("PreToolUse", "Skill", ms="0.001", exit_value="0", scope_note="single"),
            _hook("PreToolUse", "Skill", ms="77.0", scope_note="batch"),
        ],
    )
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    _make_nested_skill(repo_root, "tcs-team", "quality", "test-strategy")

    result = _run_report_cli(
        ["--events", str(events), "--repo-root", str(repo_root), "--home", str(home_dir)]
    )

    assert result.returncode == 0, result.stderr
    assert "docs/ai/memory/active.md: 2 load(s)" in result.stdout
    assert "session_start=2" in result.stdout
    assert "Configured but never loaded (0):" in result.stdout

    # T3.3 wiring: main() must pass the unreachable nested-skill data through
    # to build_load_report -- assert it actually reaches real stdout, same
    # posture as the Recording state/Byte cost assertions below.
    assert "unreachable" in result.stdout.lower()
    assert "plugins/tcs-team/skills/quality/test-strategy/SKILL.md" in result.stdout

    # Finding 3 (T3.2 code review): main() is the only real caller that
    # wires byte_stats=/recording= into build_load_report -- every other
    # test in this file calls build_load_report directly with hand-built
    # objects, bypassing main() entirely. Assert the actual CLI stdout
    # carries both honesty sections (with their computed values, not just
    # the section headers) so a future edit that drops or misorders those
    # keyword arguments fails here, rather than silently shipping the
    # "half a report" mode this task exists to prevent.
    assert "Recording state: UNKNOWN" in result.stdout
    assert "Byte cost -- always-loaded layer: 246 byte(s)" in result.stdout

    # T3.4 wiring: main() must pass hook_duration_stats(records) through to
    # build_load_report -- assert the single-scope duration reaches real
    # stdout, traceable to its hook_event/matcher, and that the batch-scoped
    # record's own figure (77.0) never appears as if it were a single hook's
    # own duration (ADR-7's misreading).
    assert "PreToolUse" in result.stdout
    assert "Skill" in result.stdout
    assert "0.001" in result.stdout
    assert "77.0" not in result.stdout
    assert "batch" in result.stdout.lower()


def test_cli_default_events_path_matches_writer_directory_shape(tmp_path):
    """No --events and no --data-dir: main() must resolve the events path the
    same way logwrite.sh's writer lays its directory out (ADR-1) -- checked
    here by placing the fixture at that exact resolved path and confirming
    the CLI actually reads it, not merely that the two resolvers agree in
    the abstract."""
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    home_dir = tmp_path / "home"
    events_dir = (
        home_dir / ".claude" / "plugins" / "data" / f"observability-{repo_root.name}" / "observability"
    )
    events_dir.mkdir(parents=True)
    _write_jsonl(events_dir / "events.jsonl", [_instruction("a.md", "session_start")])

    result = _run_report_cli(["--repo-root", str(repo_root), "--home", str(home_dir)])

    assert result.returncode == 0, result.stderr
    assert "a.md: 1 load(s)" in result.stdout


def test_cli_data_dir_override_is_honoured(tmp_path):
    """--data-dir must win over the default derivation -- the fixture is only
    reachable through the override, never through --home's default shape."""
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    home_dir = tmp_path / "home"  # left empty: must not be consulted
    home_dir.mkdir()
    data_dir = tmp_path / "custom-data"
    (data_dir / "observability").mkdir(parents=True)
    _write_jsonl(data_dir / "observability" / "events.jsonl", [_instruction("b.md", "compact")])

    result = _run_report_cli(
        ["--repo-root", str(repo_root), "--home", str(home_dir), "--data-dir", str(data_dir)]
    )

    assert result.returncode == 0, result.stderr
    assert "b.md: 1 load(s)" in result.stdout


def test_cli_missing_events_reports_none_found_and_exits_zero(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    missing_events = tmp_path / "nope.jsonl"

    result = _run_report_cli(
        ["--events", str(missing_events), "--repo-root", str(repo_root), "--home", str(home_dir)]
    )

    assert result.returncode == 0, result.stderr
    assert "No record found" in result.stdout


# --- the import-cycle guard (_collect_claude_md_imports / `seen`) ----------
#
# The reviewer hand-verified that a two-file @-import cycle and a self-import
# both terminate today. Nothing pinned that: a future edit that stops
# threading `seen` through the recursive call, or that adds to `found`
# before checking `seen`, would hang or blow the recursion limit against a
# real repo's CLAUDE.md hierarchy. These assert on the actual returned
# inventory (`found`), not merely that the call returned at all.


def test_collect_claude_md_imports_two_file_cycle_terminates(tmp_path):
    a = tmp_path / "a.md"
    b = tmp_path / "b.md"
    a.write_text("@b.md\n", encoding="utf-8")
    b.write_text("@a.md\n", encoding="utf-8")

    found: set[Path] = set()
    report._collect_claude_md_imports(a, tmp_path, found)

    assert found == {a.resolve(), b.resolve()}


def test_collect_claude_md_imports_self_import_terminates(tmp_path):
    a = tmp_path / "a.md"
    a.write_text("@a.md\n", encoding="utf-8")

    found: set[Path] = set()
    report._collect_claude_md_imports(a, tmp_path, found)

    assert found == {a.resolve()}


# --- redaction parity with logwrite.sh's _observability_redact_path --------
#
# report._redact_path (the reader) must produce the same string as
# _observability_redact_path in logwrite.sh (the writer) for the same path:
# the writer puts `path` into a record, this reader builds the inventory
# that record is matched against, and a divergence between the two makes a
# loaded file silently read as "never loaded" -- a wrong answer, not a
# missing one (CON-9). Same precedent as
# plugins/tcs-helper/tests/bats/observability-writer.bats's resolver-parity
# assertion and plugins/tcs-git-helpers/tests/bats/cache-path-parity.bats:
# both sides are actually executed, not restated as two copies of the same
# expected string. Kept in this file (not a new bats suite) because one side
# under test -- report._redact_path -- is a Python function this suite
# already imports; shelling out from here to bash mirrors the direction
# cache-path-parity.bats's print_resolved_path.py helper shells out from
# bats into python3, just reversed.


def _bash_redact_path(path: str, top: str) -> str:
    result = subprocess.run(
        ["bash", "-c", '. "$1"; _observability_redact_path "$2" "$3"',
         "_", str(LOGWRITE_SH), path, top],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def _assert_redact_parity(path: Path, repo_root: Path) -> None:
    python_result = report._redact_path(path, repo_root)
    bash_result = _bash_redact_path(str(path), str(repo_root))
    assert python_result == bash_result, (
        f"reader/writer redaction diverge for {path!r} under {repo_root!r}: "
        f"python={python_result!r} bash={bash_result!r}"
    )


# --- the skill and agent inventory (T3.3, SDD/The two inventories, second
# table; PRD F8; spec-018 SDD-AC-18) -------------------------------------------
# (spec-019 also has an AC-18, tracing to its OWN PRD F8 -- a configured
# source whose path no longer exists is reported missing, not "recorded
# nothing"; that is tests/test_observability_sources.py's territory, not
# this single-source inventory/coverage content.)
#
# The namespace hazard this task exists to avoid: SDD/The two inventories
# says literally "agent name from frontmatter `name:`", but a real plugin
# agent is DISPATCHED under a qualified form, `<plugin>:<path under agents/,
# without extension, "/" -> ":">` (verified in this repo:
# plugins/tcs-team/agents/the-tester/test-strategy.md has frontmatter
# `name: test-strategy` but dispatches as `tcs-team:the-tester:test-strategy`).
# Every test below either pins that both forms are carried, or that the join
# accepts either without ever double-crediting an ambiguous bare name.


def _skill_record(skill: str, session: str = "s1", ts: str = "2026-09-06T16:43:28Z") -> dict:
    return {"ts": ts, "kind": "skill", "session": session, "repo": "the-custom-startup", "skill": skill}


def _agent_record(agent_type: str, session: str = "s1", ts: str = "2026-09-06T16:43:28Z") -> dict:
    return {
        "ts": ts, "kind": "agent", "session": session, "repo": "the-custom-startup",
        "agent_type": agent_type, "agent_id": "1",
    }


def _make_skill(repo_root: Path, plugin: str, name: str) -> Path:
    skill_dir = repo_root / "plugins" / plugin / "skills" / name
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(f"# {name}\n", encoding="utf-8")
    return skill_dir


def _make_agent(repo_root: Path, plugin: str, relative: str, frontmatter_name: str | None) -> Path:
    agent_path = repo_root / "plugins" / plugin / "agents" / relative
    agent_path.parent.mkdir(parents=True, exist_ok=True)
    if frontmatter_name is None:
        agent_path.write_text("# no frontmatter here\n", encoding="utf-8")
    else:
        agent_path.write_text(f"---\nname: {frontmatter_name}\ndescription: x\n---\nbody\n", encoding="utf-8")
    return agent_path


# --- walk_skill_agent_inventory: building the inventory ---------------------


def test_walk_skill_agent_inventory_finds_skill_qualified_and_bare(tmp_path):
    _make_skill(tmp_path, "tcs-patterns", "observability")

    inventory = report.walk_skill_agent_inventory(tmp_path)

    entry = next(e for e in inventory.entries if e.kind == "skill")
    assert entry.qualified == "tcs-patterns:observability"
    assert entry.bare == "observability"
    assert inventory.skill_count == 1
    assert inventory.agent_count == 0


def test_walk_skill_agent_inventory_skill_dir_without_skill_md_excluded(tmp_path):
    """A category directory that merely CONTAINS skill dirs (tcs-team's real
    layout: plugins/tcs-team/skills/the-tester/test-strategy/SKILL.md is two
    levels deep) must not itself be counted as a skill -- SDD/The two
    inventories' glob is one level (`skills/*/SKILL.md`), not recursive."""
    category_dir = tmp_path / "plugins" / "tcs-team" / "skills" / "quality"
    category_dir.mkdir(parents=True)
    (category_dir / "nested-skill").mkdir()
    (category_dir / "nested-skill" / "SKILL.md").write_text("nested\n", encoding="utf-8")

    inventory = report.walk_skill_agent_inventory(tmp_path)

    assert inventory.skill_count == 0
    assert all(e.qualified != "tcs-team:quality" for e in inventory.entries)


def test_walk_skill_agent_inventory_agent_name_from_frontmatter_not_filename(tmp_path):
    _make_agent(tmp_path, "tcs-team", "leader.md", frontmatter_name="the-leader")

    inventory = report.walk_skill_agent_inventory(tmp_path)

    entry = next(e for e in inventory.entries if e.kind == "agent")
    assert entry.bare == "the-leader"  # from frontmatter, not the "leader" filename
    assert entry.qualified == "tcs-team:leader"  # path-derived, disambiguating


def test_walk_skill_agent_inventory_nested_agent_qualified_name(tmp_path):
    """Mirrors the real repo: plugins/tcs-team/agents/the-tester/test-strategy.md
    has frontmatter `name: test-strategy` but dispatches qualified as
    `tcs-team:the-tester:test-strategy` -- the exact namespace hazard this
    task exists to close."""
    _make_agent(tmp_path, "tcs-team", "the-tester/test-strategy.md", frontmatter_name="test-strategy")

    inventory = report.walk_skill_agent_inventory(tmp_path)

    entry = next(e for e in inventory.entries if e.kind == "agent")
    assert entry.bare == "test-strategy"
    assert entry.qualified == "tcs-team:the-tester:test-strategy"


def test_walk_skill_agent_inventory_deeply_nested_agent_is_found(tmp_path):
    """The `**` glob under agents/ must genuinely recurse two levels deep,
    mirroring the real
    plugins/tcs-team/agents/the-architect/reference/robustness-checklists.md."""
    _make_agent(
        tmp_path, "tcs-team", "the-architect/reference/robustness-checklists.md",
        frontmatter_name=None,
    )

    inventory = report.walk_skill_agent_inventory(tmp_path)

    entry = next(e for e in inventory.entries if e.kind == "agent")
    assert entry.qualified == "tcs-team:the-architect:reference:robustness-checklists"


def test_walk_skill_agent_inventory_missing_frontmatter_name_falls_back_to_filename(tmp_path):
    """A real file in this repo
    (plugins/tcs-team/agents/the-architect/reference/robustness-checklists.md)
    has no frontmatter at all. It must not crash the walk, and must still be
    included -- Claude Code's own harness lists it as a real dispatchable
    agent, deriving a name from its path when frontmatter supplies none."""
    _make_agent(tmp_path, "tcs-team", "reference/robustness-checklists.md", frontmatter_name=None)

    inventory = report.walk_skill_agent_inventory(tmp_path)

    entry = next(e for e in inventory.entries if e.kind == "agent")
    assert entry.bare == "robustness-checklists"  # falls back to the file stem
    assert entry.qualified == "tcs-team:reference:robustness-checklists"


def test_walk_skill_agent_inventory_local_claude_agents_dir(tmp_path):
    local_dir = tmp_path / ".claude" / "agents"
    local_dir.mkdir(parents=True)
    (local_dir / "helper.md").write_text("---\nname: helper\n---\nbody\n", encoding="utf-8")

    inventory = report.walk_skill_agent_inventory(tmp_path)

    entry = next(e for e in inventory.entries if e.kind == "agent")
    assert entry.qualified == "helper"  # no plugin prefix -- repo-local
    assert entry.bare == "helper"


def test_walk_skill_agent_inventory_missing_local_agents_dir_does_not_crash(tmp_path):
    """`.claude/agents/` does not exist in this repo at all -- the real case
    this glob must handle without error."""
    tmp_path.mkdir(exist_ok=True)
    inventory = report.walk_skill_agent_inventory(tmp_path)
    assert inventory.entries == []


def test_walk_skill_agent_inventory_missing_plugins_dir_does_not_crash(tmp_path):
    inventory = report.walk_skill_agent_inventory(tmp_path)
    assert inventory.entries == []
    assert inventory.skill_count == 0
    assert inventory.agent_count == 0


def test_walk_skill_agent_inventory_states_skill_and_agent_counts(tmp_path):
    _make_skill(tmp_path, "tcs-patterns", "observability")
    _make_skill(tmp_path, "tcs-patterns", "testing")
    _make_agent(tmp_path, "tcs-team", "the-chief.md", frontmatter_name="the-chief")

    inventory = report.walk_skill_agent_inventory(tmp_path)

    assert inventory.skill_count == 2
    assert inventory.agent_count == 1
    assert len(inventory.entries) == 3


# --- unreachable nested skills (SDD/The two inventories, third amendment,
# 2026-09-07 / T3.3): a SKILL.md nested deeper than one level under
# `skills/` cannot be discovered by the harness at all, so it must never be
# counted in the coverage denominator and never reported as "never fired" --
# but it must not be silently dropped either. -------------------------------


def _make_nested_skill(repo_root: Path, plugin: str, *segments: str) -> Path:
    """A SKILL.md nested `len(segments)` levels deep under `skills/` --
    e.g. `_make_nested_skill(root, "tcs-team", "quality", "test-strategy")`
    mirrors the real `plugins/tcs-team/skills/quality/test-strategy/SKILL.md`."""
    skill_dir = repo_root / "plugins" / plugin / "skills"
    for segment in segments:
        skill_dir = skill_dir / segment
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("nested\n", encoding="utf-8")
    return skill_dir / "SKILL.md"


def test_walk_skill_agent_inventory_two_levels_deep_is_unreachable(tmp_path):
    _make_nested_skill(tmp_path, "tcs-team", "quality", "test-strategy")

    inventory = report.walk_skill_agent_inventory(tmp_path)

    assert len(inventory.unreachable) == 1
    assert "quality/test-strategy/SKILL.md" in inventory.unreachable[0]


def test_walk_skill_agent_inventory_unreachable_skill_not_in_entries(tmp_path):
    """It must not be in the coverage denominator -- i.e. never one of the
    entries `firing_coverage` joins against at all."""
    _make_nested_skill(tmp_path, "tcs-team", "quality", "test-strategy")

    inventory = report.walk_skill_agent_inventory(tmp_path)

    assert inventory.skill_count == 0
    assert inventory.entries == []


def test_walk_skill_agent_inventory_unreachable_skill_does_not_change_denominator(tmp_path):
    """Requirement 1: the coverage fraction and its denominator are
    unchanged by an unreachable entry's presence -- assert the SAME
    denominator with and without the nested file."""
    _make_skill(tmp_path, "tcs-patterns", "observability")
    before = report.walk_skill_agent_inventory(tmp_path)
    before_coverage = report.firing_coverage(before.entries, set())

    _make_nested_skill(tmp_path, "tcs-team", "quality", "test-strategy")
    after = report.walk_skill_agent_inventory(tmp_path)
    after_coverage = report.firing_coverage(after.entries, set())

    assert after_coverage.denominator == before_coverage.denominator == 1
    assert len(after.unreachable) == 1


def test_walk_skill_agent_inventory_three_levels_deep_is_also_unreachable(tmp_path):
    """Don't hard-code exactly two levels -- three (or more) must also be
    caught."""
    _make_nested_skill(tmp_path, "tcs-team", "quality", "batch", "test-strategy")

    inventory = report.walk_skill_agent_inventory(tmp_path)

    assert len(inventory.unreachable) == 1
    assert inventory.entries == []


def test_walk_skill_agent_inventory_one_level_deep_still_counted_normally(tmp_path):
    """The normal case must keep working: a one-level-deep SKILL.md is a
    real entry, not unreachable, alongside an unreachable nested one."""
    _make_skill(tmp_path, "tcs-patterns", "observability")
    _make_nested_skill(tmp_path, "tcs-team", "quality", "test-strategy")

    inventory = report.walk_skill_agent_inventory(tmp_path)

    assert inventory.skill_count == 1
    assert len(inventory.unreachable) == 1
    entry = next(e for e in inventory.entries if e.kind == "skill")
    assert entry.qualified == "tcs-patterns:observability"


def test_walk_skill_agent_inventory_no_nested_skills_reports_zero_unreachable(tmp_path):
    _make_skill(tmp_path, "tcs-patterns", "observability")

    inventory = report.walk_skill_agent_inventory(tmp_path)

    assert inventory.unreachable == ()


def test_walk_skill_agent_inventory_skill_md_directly_under_skills_dir_is_unreachable(tmp_path):
    """T3.3 code review, advisory finding A: a SKILL.md placed directly at
    `skills/SKILL.md` (one relative part, SHALLOWER than the discoverable
    `skills/<name>/SKILL.md` shape) is neither a normal entry nor a crash --
    it lands in `unreachable`, the same bucket as a too-deep nested one,
    because it likewise cannot be discovered by the harness."""
    _make_nested_skill(tmp_path, "tcs-team")

    inventory = report.walk_skill_agent_inventory(tmp_path)

    assert inventory.entries == []
    assert len(inventory.unreachable) == 1
    assert inventory.unreachable[0].endswith("skills/SKILL.md")


def test_build_load_report_unreachable_not_in_never_fired_list(tmp_path):
    """It must not appear in the 'never fired' / unused list at all --
    unreachable and unused are different findings with different fixes."""
    nested = _make_nested_skill(tmp_path, "tcs-team", "quality", "test-strategy")
    _make_skill(tmp_path, "tcs-patterns", "observability")

    inventory = report.walk_skill_agent_inventory(tmp_path)
    coverage = report.firing_coverage(inventory.entries, set())

    text = report.build_load_report({}, [], skill_agent_inventory=inventory, firing=coverage)

    # the unreachable path appears (named, not dropped) ...
    redacted = report._redact_path(nested, tmp_path)
    assert redacted in text
    # ... but never inside the "never fired" section as if it were unused
    never_fired_start = text.lower().index("never fired")
    unreachable_start = text.lower().index("unreachable")
    never_fired_section = text[never_fired_start:unreachable_start]
    assert redacted not in never_fired_section


def test_build_load_report_unreachable_section_names_them_as_unreachable_not_unused(tmp_path):
    _make_nested_skill(tmp_path, "tcs-team", "quality", "test-strategy")
    _make_skill(tmp_path, "tcs-patterns", "observability")

    inventory = report.walk_skill_agent_inventory(tmp_path)
    coverage = report.firing_coverage(inventory.entries, set())

    text = report.build_load_report({}, [], skill_agent_inventory=inventory, firing=coverage)

    assert "unreachable" in text.lower()
    assert "cannot" in text.lower()  # states they cannot be discovered/fire


def test_build_load_report_zero_unreachable_omits_awkward_empty_section(tmp_path):
    """No nested skills at all: no empty/awkward 'Unreachable (0):' section
    with nothing under it -- the section is omitted entirely."""
    _make_skill(tmp_path, "tcs-patterns", "observability")

    inventory = report.walk_skill_agent_inventory(tmp_path)
    coverage = report.firing_coverage(inventory.entries, set())

    text = report.build_load_report({}, [], skill_agent_inventory=inventory, firing=coverage)

    assert "unreachable" not in text.lower()


# --- fired_names: the numerator, empty values counted as unknown -----------


def test_fired_names_collects_skill_and_agent_values():
    records = [_skill_record("tcs-patterns:observability"), _agent_record("Explore")]
    assert report.fired_names(records) == {("skill", "tcs-patterns:observability"), ("agent", "Explore")}


def test_fired_names_empty_skill_value_counted_as_unknown_not_a_named_entry():
    records = [_skill_record("")]
    assert report.fired_names(records) == set()


def test_fired_names_empty_agent_type_value_counted_as_unknown_not_a_named_entry():
    records = [_agent_record("")]
    assert report.fired_names(records) == set()


def test_fired_names_ignores_non_skill_agent_kinds():
    records = [_instruction("a.md", "session_start"), _state("1")]
    assert report.fired_names(records) == set()


# --- firing_coverage: the join, and the ambiguity guard ---------------------


def test_firing_coverage_record_with_qualified_name_matches():
    entries = [report.InventoryEntry(qualified="tcs-team:the-tester:test-strategy", bare="test-strategy", kind="agent")]
    coverage = report.firing_coverage(entries, {("agent", "tcs-team:the-tester:test-strategy")})
    assert coverage.fired == entries
    assert coverage.unused == []


def test_firing_coverage_record_with_bare_name_matches():
    entries = [report.InventoryEntry(qualified="tcs-team:the-tester:test-strategy", bare="test-strategy", kind="agent")]
    coverage = report.firing_coverage(entries, {("agent", "test-strategy")})
    assert coverage.fired == entries
    assert coverage.unused == []


def test_firing_coverage_unused_entry_is_unused_not_missing():
    entries = [report.InventoryEntry(qualified="tcs-patterns:observability", bare="observability", kind="skill")]
    coverage = report.firing_coverage(entries, set())
    assert coverage.unused == entries
    assert coverage.fired == []


def test_firing_coverage_ambiguous_bare_name_collision_marks_neither_fired():
    """Two plugins each ship a same-named skill -- an ambiguous bare-name
    record must not mark BOTH (or either) as fired."""
    a = report.InventoryEntry(qualified="plugin-a:testing", bare="testing", kind="skill")
    b = report.InventoryEntry(qualified="plugin-b:testing", bare="testing", kind="skill")
    coverage = report.firing_coverage([a, b], {("skill", "testing")})

    assert coverage.fired == []
    assert set(coverage.unused) == {a, b}
    assert "testing [skill]" in coverage.ambiguous_record_names


def test_firing_coverage_qualified_name_disambiguates_collision():
    """The same collision as above, but the record carries the qualified
    name -- exactly one of the two entries must be marked fired."""
    a = report.InventoryEntry(qualified="plugin-a:testing", bare="testing", kind="skill")
    b = report.InventoryEntry(qualified="plugin-b:testing", bare="testing", kind="skill")
    coverage = report.firing_coverage([a, b], {("skill", "plugin-a:testing")})

    assert coverage.fired == [a]
    assert coverage.unused == [b]


def test_firing_coverage_cross_kind_bare_name_is_not_a_collision():
    """T3.3 code review, finding 1: a skill and an agent sharing a bare name
    is NOT the same hazard as two same-kind entries sharing one -- the
    record's own `kind` already says which one it means. A `kind: skill`
    record naming the shared bare name must credit the SKILL as fired, must
    NOT credit the agent, and must mark neither as ambiguous."""
    skill_entry = report.InventoryEntry(qualified="plugin-a:shared", bare="shared", kind="skill")
    agent_entry = report.InventoryEntry(qualified="plugin-b:shared", bare="shared", kind="agent")
    coverage = report.firing_coverage([skill_entry, agent_entry], {("skill", "shared")})

    assert coverage.fired == [skill_entry]
    assert coverage.unused == [agent_entry]
    assert coverage.ambiguous_record_names == []
    assert coverage.unmatched_record_names == []


def test_firing_coverage_record_naming_absent_entry_is_reported_not_dropped():
    entries = [report.InventoryEntry(qualified="tcs-patterns:observability", bare="observability", kind="skill")]
    coverage = report.firing_coverage(entries, {("agent", "Explore")})

    assert coverage.unused == entries
    assert coverage.unmatched_record_names == ["Explore [agent]"]


def test_firing_coverage_unmatched_records_of_different_kinds_render_as_two_lines():
    """T3.3 code review, finding 1 (reopened): a `kind: skill` record and a
    `kind: agent` record that share a bare name and BOTH fail to match any
    inventory entry are two distinct findings -- collapsing them to one bare
    name throws away exactly the `kind` information `fired_names` carries
    for this purpose (see its docstring). Assert on the RENDERED text, not
    just the NamedTuple fields -- a prior round's bug was a render-layer
    collapse that field-level assertions alone did not catch."""
    coverage = report.firing_coverage([], {("skill", "Explore"), ("agent", "Explore")})
    inventory = report.SkillAgentInventory(entries=[], skill_count=0, agent_count=0)

    text = report.build_load_report({}, [], skill_agent_inventory=inventory, firing=coverage)

    unmatched_start = text.lower().index("not found in this inventory at all")
    unmatched_section = text[unmatched_start:]
    rendered_lines = [line.strip() for line in unmatched_section.splitlines() if line.strip()]

    assert rendered_lines.count("Explore [skill]") == 1
    assert rendered_lines.count("Explore [agent]") == 1
    assert "('agent', 'Explore')" not in text
    assert "('skill', 'Explore')" not in text


def test_firing_coverage_ambiguous_records_of_different_kinds_render_as_two_lines():
    """Same collapse, other bucket: two ambiguous skill entries named `dup`
    and two ambiguous agent entries named `dup` must surface as two
    ambiguity findings, not one. Assert on the RENDERED text."""
    skill_a = report.InventoryEntry(qualified="plugin-a:dup", bare="dup", kind="skill")
    skill_b = report.InventoryEntry(qualified="plugin-b:dup", bare="dup", kind="skill")
    agent_a = report.InventoryEntry(qualified="plugin-a:dup", bare="dup", kind="agent")
    agent_b = report.InventoryEntry(qualified="plugin-b:dup", bare="dup", kind="agent")
    entries = [skill_a, skill_b, agent_a, agent_b]
    coverage = report.firing_coverage(entries, {("skill", "dup"), ("agent", "dup")})
    inventory = report.SkillAgentInventory(entries=entries, skill_count=2, agent_count=2)

    text = report.build_load_report({}, [], skill_agent_inventory=inventory, firing=coverage)

    ambiguous_start = text.lower().index("shared by two or more inventory entries")
    ambiguous_section = text[ambiguous_start:]
    rendered_lines = [line.strip() for line in ambiguous_section.splitlines() if line.strip()]

    assert rendered_lines.count("dup [skill]") == 1
    assert rendered_lines.count("dup [agent]") == 1
    assert "('agent', 'dup')" not in text
    assert "('skill', 'dup')" not in text


def test_firing_coverage_is_a_fraction():
    entries = [
        report.InventoryEntry(qualified="a:x", bare="x", kind="skill"),
        report.InventoryEntry(qualified="a:y", bare="y", kind="skill"),
        report.InventoryEntry(qualified="a:z", bare="z", kind="skill"),
    ]
    coverage = report.firing_coverage(entries, {("skill", "a:x")})

    assert coverage.numerator == 1
    assert coverage.denominator == 3


# --- the report renders the join: coverage, unused entries, and the
# inventory size (spec-018 SDD-AC-18, PRD F8) --------------------------------


def test_build_load_report_states_skill_agent_inventory_size_and_coverage():
    inventory = report.SkillAgentInventory(
        entries=[report.InventoryEntry(qualified="a:x", bare="x", kind="skill")],
        skill_count=1,
        agent_count=0,
    )
    coverage = report.firing_coverage(inventory.entries, set())

    text = report.build_load_report({}, [], skill_agent_inventory=inventory, firing=coverage)

    assert "1 entries found" in text or "1 entrie" in text  # inventory size stated
    assert "0/1" in text  # coverage as a fraction


def test_build_load_report_never_fired_skill_reported_as_unused_not_missing():
    inventory = report.SkillAgentInventory(
        entries=[report.InventoryEntry(qualified="tcs-patterns:observability", bare="observability", kind="skill")],
        skill_count=1,
        agent_count=0,
    )
    coverage = report.firing_coverage(inventory.entries, set())

    text = report.build_load_report({}, [], skill_agent_inventory=inventory, firing=coverage)

    assert "tcs-patterns:observability" in text
    assert "unused" in text.lower()


def test_build_load_report_fired_skill_not_listed_as_unused():
    inventory = report.SkillAgentInventory(
        entries=[report.InventoryEntry(qualified="tcs-patterns:observability", bare="observability", kind="skill")],
        skill_count=1,
        agent_count=0,
    )
    coverage = report.firing_coverage(inventory.entries, {("skill", "tcs-patterns:observability")})

    text = report.build_load_report({}, [], skill_agent_inventory=inventory, firing=coverage)

    assert "1/1" in text


def test_build_load_report_without_skill_agent_inventory_omits_section():
    """Pre-existing callers/tests that never pass skill_agent_inventory=/
    firing= must keep working unchanged -- same posture as byte_stats=/
    recording= in spec-019 T3.2."""
    text = report.build_load_report({}, [])
    assert "never fired" not in text.lower()


def test_build_load_report_ambiguous_and_unmatched_render_under_correct_headings():
    """T3.3 code review, finding 2: `ambiguous_record_names` and
    `unmatched_record_names` render under two DIFFERENT headings. A
    mutation swapping which list is iterated under which heading would pass
    every other test in this file (they only assert on the `FiringCoverage`
    NamedTuple's fields, never on the rendered text) -- populate both lists
    at once, with distinguishable names, and pin each name to its own
    heading's section of the rendered text."""
    inventory = report.SkillAgentInventory(
        entries=[report.InventoryEntry(qualified="a:x", bare="x", kind="skill")],
        skill_count=1,
        agent_count=0,
    )
    coverage = report.FiringCoverage(
        fired=[],
        unused=inventory.entries,
        unmatched_record_names=["totally-unknown-name"],
        ambiguous_record_names=["shared-bare-name"],
    )

    text = report.build_load_report({}, [], skill_agent_inventory=inventory, firing=coverage)
    lowered = text.lower()

    ambiguous_heading_idx = lowered.index("shared by two or more inventory entries")
    unmatched_heading_idx = lowered.index("not found in this inventory at all")

    if ambiguous_heading_idx < unmatched_heading_idx:
        ambiguous_section = text[ambiguous_heading_idx:unmatched_heading_idx]
        unmatched_section = text[unmatched_heading_idx:]
    else:
        unmatched_section = text[unmatched_heading_idx:ambiguous_heading_idx]
        ambiguous_section = text[ambiguous_heading_idx:]

    assert "shared-bare-name" in ambiguous_section
    assert "totally-unknown-name" not in ambiguous_section
    assert "totally-unknown-name" in unmatched_section
    assert "shared-bare-name" not in unmatched_section


def test_redact_path_parity_nested_inside_repo(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    nested = repo_root / "docs" / "ai" / "memory" / "active.md"
    _assert_redact_parity(nested, repo_root)
    assert report._redact_path(nested, repo_root) == "docs/ai/memory/active.md"


def test_redact_path_parity_repo_root_itself(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    _assert_redact_parity(repo_root, repo_root)
    assert report._redact_path(repo_root, repo_root) == "."


def test_redact_path_parity_absolute_path_outside_repo(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    outside = tmp_path / "home" / ".claude" / "CLAUDE.md"
    _assert_redact_parity(outside, repo_root)
    assert report._redact_path(outside, repo_root) == "CLAUDE.md"


# ---------------------------------------------------------------------------
# Hook durations: wrapper-sourced, single-invocation-scoped (T3.4, spec-018 SDD-AC-17)
# ---------------------------------------------------------------------------
#
# `timed-wrapper.sh` (T3.5) is the only producer of `kind: hook` records, and
# it always writes `scope_note: single` -- it times exactly one invocation.
# `batch` remains in the enum only as a label for the HARNESS's own aggregate
# "Slow PreToolUse hooks" warning, never written by this design (solution.md,
# Integration Points). ADR-7's whole point: a record that does not carry
# `scope_note: single` must never be rendered as if it were one hook's own
# duration -- whether it says `batch` or says nothing about scope at all.
#
# `ms` and `exit` arrive as quoted strings ("0.001", "0"), never bare JSON
# numbers (confirmed against a real record produced by the shipped wrapper) --
# the same typing hazard `_parse_bytes` exists to catch for `bytes`, and this
# phase's `enabled="0"` bug for `exit`'s legitimate zero value.


def test_hook_duration_stats_single_scope_recorded_against_its_hook():
    records = [_hook("PreToolUse", "Skill", ms="12.5", exit_value="0", scope_note="single")]

    result = report.hook_duration_stats(records)

    assert result.installed is True
    assert len(result.entries) == 1
    entry = result.entries[0]
    assert entry.hook_event == "PreToolUse"
    assert entry.matcher == "Skill"
    assert entry.invocations == [report.HookInvocation(ms=12.5, exit=0)]


def test_hook_duration_stats_batch_scope_never_rendered_as_single():
    records = [_hook("PreToolUse", "Skill", ms="99.9", scope_note="batch")]

    result = report.hook_duration_stats(records)

    assert result.entries == []
    assert result.batch_count == 1


def test_hook_duration_stats_missing_scope_note_refused_as_single():
    records = [_hook("PreToolUse", "Skill", ms="5.0", scope_note=None)]

    result = report.hook_duration_stats(records)

    assert result.entries == []
    assert result.unscoped_count == 1


def test_hook_duration_stats_non_single_non_batch_scope_note_is_excluded_too():
    # Defensive: any value other than the two documented ones must still
    # never be folded into `entries` as if it meant "single".
    records = [_hook(scope_note="weird")]

    result = report.hook_duration_stats(records)

    assert result.entries == []
    assert result.unscoped_count == 1


def test_hook_duration_stats_no_hook_records_reports_not_installed():
    records = [_instruction("a.md", "session_start"), _state("1")]

    result = report.hook_duration_stats(records)

    assert result.installed is False
    assert result.entries == []
    assert result.batch_count == 0
    assert result.unscoped_count == 0


def test_hook_duration_stats_casts_quoted_string_ms_to_float():
    # A naive comparison against the raw string would never equal 0.001 --
    # this pins the cast, not just presence.
    records = [_hook(ms="0.001")]

    result = report.hook_duration_stats(records)

    assert result.entries[0].invocations[0].ms == 0.001
    assert isinstance(result.entries[0].invocations[0].ms, float)


def test_hook_duration_stats_non_numeric_ms_is_unmeasurable_not_zero():
    records = [_hook(ms="not-a-number")]

    result = report.hook_duration_stats(records)  # must not raise

    assert result.entries[0].invocations[0].ms is None


def test_hook_duration_stats_absent_ms_is_unmeasurable_not_zero():
    records = [_hook(ms=None)]

    result = report.hook_duration_stats(records)

    assert result.entries[0].invocations[0].ms is None


def test_hook_duration_stats_boolean_ms_is_rejected_not_coerced():
    # `float(True) == 1.0` / `float(False) == 0.0` both succeed silently in
    # plain Python -- a mis-serialized `"ms": false` must not become a
    # measured 0.0 (or 1.0).
    records = [_hook(ms=False)]

    result = report.hook_duration_stats(records)

    assert result.entries[0].invocations[0].ms is None


def test_hook_duration_stats_exit_zero_string_parsed_as_int_zero_not_falsy():
    records = [_hook(exit_value="0")]

    result = report.hook_duration_stats(records)

    invocation = result.entries[0].invocations[0]
    # Pin against the truthiness trap this phase already hit once
    # (`enabled="0"` read as True): a clean exit 0 must parse to the int
    # 0, distinguishable from "no exit code recorded" (`None`).
    assert invocation.exit == 0
    assert invocation.exit is not None


def test_hook_duration_stats_boolean_exit_is_rejected_not_coerced():
    records = [_hook(exit_value=True)]

    result = report.hook_duration_stats(records)

    assert result.entries[0].invocations[0].exit is None


def test_hook_duration_stats_non_numeric_exit_is_unmeasurable_not_fatal():
    records = [_hook(exit_value="not-a-number")]

    result = report.hook_duration_stats(records)  # must not raise

    assert result.entries[0].invocations[0].exit is None


def test_hook_duration_stats_multiple_hooks_kept_distinct():
    records = [
        _hook("PreToolUse", "Skill", ms="1.0"),
        _hook("PostToolUse", "Bash", ms="2.0"),
        _hook("PreToolUse", "Skill", ms="3.0"),
    ]

    result = report.hook_duration_stats(records)

    keyed = {(e.hook_event, e.matcher): e for e in result.entries}
    assert set(keyed) == {("PreToolUse", "Skill"), ("PostToolUse", "Bash")}
    assert len(keyed[("PreToolUse", "Skill")].invocations) == 2
    assert len(keyed[("PostToolUse", "Bash")].invocations) == 1


def test_hook_duration_stats_ignores_non_hook_kinds():
    records = [_instruction("a.md", "session_start"), _state("1"), {"kind": "skill", "skill": "x"}]

    result = report.hook_duration_stats(records)

    assert result.installed is False
    assert result.entries == []


# --- the report renders hook durations, honestly (spec-018 SDD-AC-17) ------
# (spec-019's own AC-21 -- timing installed in one SOURCE not presented as
# available for others -- is the different, multi-source criterion; its own
# test is test_build_multi_source_report_hook_timing_installed_only_where_wrapper_was
# further down in this file.)


def test_build_load_report_without_hooks_omits_hook_section():
    """Pre-existing callers/tests that never pass `hooks=` must keep working
    unchanged -- same posture as byte_stats=/recording=/skill_agent_inventory=
    above."""
    text = report.build_load_report({}, [])
    assert "hook" not in text.lower()


def test_build_load_report_no_hook_records_states_timing_not_installed():
    hooks = report.hook_duration_stats([_instruction("a.md", "session_start")])

    text = report.build_load_report({}, [], hooks=hooks)

    assert "not installed" in text.lower()
    assert "0 hooks" not in text.lower()


def test_build_load_report_single_scope_hook_duration_traceable_to_hook_event_and_matcher():
    hooks = report.hook_duration_stats([_hook("PreToolUse", "Skill", ms="0.5", exit_value="0")])

    text = report.build_load_report({}, [], hooks=hooks)

    assert "PreToolUse" in text
    assert "Skill" in text
    assert "0.5" in text


def test_build_load_report_renders_known_whole_millisecond_value_without_trailing_zero():
    # REGRESSION (1000x unit bug, #153): `timed-wrapper.sh` now converts
    # %3R seconds to integer milliseconds before writing `ms`, so a real
    # record for a ~500ms hook carries `"ms": "502"`, not `"ms": "0.502"`.
    # Assert the report renders that known value as "502 ms" -- proving
    # both that the magnitude survived (not 1000x off in either direction)
    # and that a whole-number ms value prints without a noisy ".0".
    hooks = report.hook_duration_stats([_hook("PreToolUse", "Skill", ms="502", exit_value="0")])

    text = report.build_load_report({}, [], hooks=hooks)

    assert "502 ms" in text
    assert "502.0 ms" not in text


def test_build_load_report_empty_matcher_rendered_as_no_matcher_not_unknown():
    # An empty-string matcher is the correct, documented value for
    # `SubagentStart` (and `InstructionsLoaded`) -- it means "every load,
    # regardless of reason/subagent type" (observability README), not
    # "we don't know the matcher". Rendering it as "(unknown matcher)"
    # would tell the reader data is missing when it is not.
    hooks = report.hook_duration_stats(
        [_hook("SubagentStart", "", ms="10", exit_value="0")]
    )

    text = report.build_load_report({}, [], hooks=hooks)

    assert "SubagentStart / (no matcher)" in text
    assert "(unknown matcher)" not in text


def test_build_load_report_missing_matcher_still_rendered_as_unknown():
    # Contrast case: a matcher that is genuinely ABSENT (not an explicit
    # empty string) is a malformed/anomalous record, and stays "(unknown
    # matcher)" -- distinct from the legitimate empty-string case above.
    record = _hook("SubagentStart", "", ms="10", exit_value="0")
    del record["matcher"]
    hooks = report.hook_duration_stats([record])

    text = report.build_load_report({}, [], hooks=hooks)

    assert "SubagentStart / (unknown matcher)" in text
    assert "(no matcher)" not in text


def test_build_load_report_batch_scope_never_shown_as_single_duration():
    hooks = report.hook_duration_stats([_hook(ms="999.0", scope_note="batch")])

    text = report.build_load_report({}, [], hooks=hooks)

    assert "999.0" not in text


def test_build_load_report_batch_count_is_surfaced_not_silently_dropped():
    hooks = report.hook_duration_stats([_hook(scope_note="batch"), _hook(scope_note="batch")])

    text = report.build_load_report({}, [], hooks=hooks)

    assert "batch" in text.lower()
    assert "2" in text


def test_build_load_report_missing_scope_note_never_shown_as_single_duration():
    hooks = report.hook_duration_stats([_hook(ms="42.0", scope_note=None)])

    text = report.build_load_report({}, [], hooks=hooks)

    assert "42.0" not in text


def test_build_load_report_unscoped_count_is_surfaced_not_silently_dropped():
    hooks = report.hook_duration_stats([_hook(scope_note=None)])

    text = report.build_load_report({}, [], hooks=hooks)

    assert "1" in text
    assert "scope_note" in text.lower()


def test_build_load_report_hook_section_appears_after_no_hooks_call_too():
    # Symmetry check: the "not installed" branch and the populated branch
    # both go through the same optional-parameter posture.
    hooks_none = report.hook_duration_stats([])
    text = report.build_load_report({}, [], hooks=hooks_none)
    assert "not installed" in text.lower()


# ---------------------------------------------------------------------------
# Per-source rendering, and the honesty rules (spec-019 T3.3, ADR-7).
#
# ADR-7: merging several sources' records without introducing the `repo`
# dimension produces a plausible, wrong number -- recording status and byte
# accounting both collapse to a single winner across a merged stream, so one
# live source would report the whole set as fresh and hide a source that
# stopped recording months ago. `build_multi_source_report` (report.py) is
# what this section tests: one section per configured `sources.Source`,
# never pooled.
# ---------------------------------------------------------------------------


def test_recording_status_merged_across_sources_reports_only_the_freshest():
    """spec-019 T3.3 ruling (a): pins the COLLAPSE the per-source split
    exists to fix, against TODAY'S unmodified `recording_status` -- kept
    permanently, right beside the split test below, so the contrast between
    "merged" and "split" stays legible in the test suite itself.

    Source A's newest `kind: state` record is 5 minutes old (fresh); source
    B's is ~101 days old (stale). Concatenated into one flat list and run
    through `recording_status` exactly as a naive merge would, the result
    reports `stale=False` and `newest_ts` equal to A's -- the whole set
    reads as fresh, and B's staleness is invisible. This PASSES today, and
    that is the point: it demonstrates the defect, not a fix for it.
    """
    now = datetime(2026, 9, 10, 8, 5, tzinfo=timezone.utc)
    source_a_state = _state(enabled="1", ts="2026-09-10T08:00:00Z")
    source_b_state = _state(enabled="1", ts="2026-06-01T08:00:00Z")
    merged = [source_a_state, source_b_state]

    status = report.recording_status(merged, now)

    assert status.stale is False
    assert status.newest_ts == "2026-09-10T08:00:00Z"


def test_build_multi_source_report_splits_recording_status_per_source_and_names_the_stale_one(tmp_path):
    """spec-019 T3.3 ruling (a)/(b): the SPLIT half of the test above -- same
    fixture (source A fresh, source B ~101 days stale), through the new
    per-source path. Each source must report its OWN recording state: A
    fresh, B stale, and B's label present in the rendered output so a reader
    can tell which source went stale. Before the split is implemented this
    must fail on VALUES (the rendered text does not distinguish the two
    sources), never on a missing symbol.
    """
    now = datetime(2026, 9, 10, 8, 5, tzinfo=timezone.utc)

    root_a = tmp_path / "repo-a"
    root_a.mkdir()
    home_a = tmp_path / "home-a"
    home_a.mkdir()
    _write_source_events(root_a, home_a, [_state(enabled="1", ts="2026-09-10T08:00:00Z")])

    root_b = tmp_path / "repo-b"
    root_b.mkdir()
    home_b = tmp_path / "home-b"
    home_b.mkdir()
    _write_source_events(root_b, home_b, [_state(enabled="1", ts="2026-06-01T08:00:00Z")])

    source_a = sources.Source(
        label="source-a", repo_root=root_a, homes=[sources.HomeStatus(home=home_a, state=sources.RECORDING)]
    )
    source_b = sources.Source(
        label="source-b", repo_root=root_b, homes=[sources.HomeStatus(home=home_b, state=sources.RECORDING)]
    )

    text, _ = report.build_multi_source_report([source_a, source_b], now)

    assert "=== source-a ===" in text
    assert "=== source-b ===" in text
    section_a, section_b = text.split("=== source-b ===")
    assert "Recording state: recording" in section_a
    assert "Recording state: STALE" in section_b
    assert "source-b" in text  # the stale source is named, not merely a status flag


def test_combine_inventories_unions_entries_and_ands_git_filtered():
    """spec-019 T3.3 ruling (i): `entries` unions (safe -- the walk already
    over-lists by design); `git_filtered` combines with AND, not OR --
    reporting the LESS confident state when two homes' walks disagree, since
    `or` would overclaim filtering the other home never achieved. Tested
    directly against hand-built `InstructionInventory` values rather than
    real `git check-ignore` runs, because the two homes of one source always
    share a `repo_root` and so agree in practice -- this is the one place
    the disagreement branch can be exercised deterministically.
    """
    a = report.InstructionInventory(entries=["a.md", "shared.md"], git_filtered=True)
    b = report.InstructionInventory(entries=["b.md", "shared.md"], git_filtered=False)

    combined = report._combine_inventories([a, b])

    assert combined.entries == ["a.md", "b.md", "shared.md"]
    assert combined.git_filtered is False


def test_build_multi_source_report_inventory_union_includes_file_present_in_only_one_home(tmp_path):
    """spec-019 T3.3 ruling (i)/SDD-AC-25: `walk_instruction_inventory` is
    called once per entry in `source.homes` and the results combined -- a
    file present in only ONE home must still appear in the denominator, or
    it shows up as neither loaded nor never-loaded and vanishes with nothing
    to say it was gone (the primary-home-rule failure the SDD warns about).
    """
    repo_root = tmp_path / "twohome-repo"
    (repo_root / "docs" / "ai" / "memory").mkdir(parents=True)
    (repo_root / "docs" / "ai" / "memory" / "only-in-repo.md").write_text("x", encoding="utf-8")

    home_container = tmp_path / "home-container"
    home_container.mkdir()
    home_host = tmp_path / "home-host"
    (home_host / ".claude" / "rules").mkdir(parents=True)
    (home_host / ".claude" / "rules" / "only-in-host-home.md").write_text("x", encoding="utf-8")

    source = sources.Source(
        label="twohome",
        repo_root=repo_root,
        homes=[
            sources.HomeStatus(home=home_container, state=sources.NOT_YET_RECORDING),
            sources.HomeStatus(home=home_host, state=sources.NOT_YET_RECORDING),
        ],
    )

    text, _ = report.build_multi_source_report([source], datetime(2026, 9, 10, tzinfo=timezone.utc))

    assert "2 configured file(s) found" in text
    assert "only-in-repo.md" in text
    assert "only-in-host-home.md" in text


def test_build_multi_source_report_never_loaded_is_per_source_not_pooled(tmp_path):
    """spec-019 T3.3, 'Also test': the never-loaded list is a per-source
    difference against that source's own inventory walk, never a pooled
    set. Source A has a configured-but-unloaded file; it must appear ONLY in
    A's section, never leaking into B's."""
    root_a = tmp_path / "repo-a"
    (root_a / "docs" / "ai" / "memory").mkdir(parents=True)
    (root_a / "docs" / "ai" / "memory" / "unused-in-a.md").write_text("x", encoding="utf-8")
    home_a = tmp_path / "home-a"
    home_a.mkdir()

    root_b = tmp_path / "repo-b"
    root_b.mkdir()
    home_b = tmp_path / "home-b"
    home_b.mkdir()

    source_a = sources.Source(
        label="a", repo_root=root_a, homes=[sources.HomeStatus(home=home_a, state=sources.NOT_YET_RECORDING)]
    )
    source_b = sources.Source(
        label="b", repo_root=root_b, homes=[sources.HomeStatus(home=home_b, state=sources.NOT_YET_RECORDING)]
    )

    text, _ = report.build_multi_source_report([source_a, source_b], datetime(2026, 9, 10, tzinfo=timezone.utc))

    section_a, section_b = text.split("=== b ===")
    assert "unused-in-a.md" in section_a
    assert "unused-in-a.md" not in section_b


def test_build_multi_source_report_concatenates_homes_within_one_source_never_across_sources(tmp_path):
    """spec-019 T3.3 ruling (j): within a source, homes' streams
    CONCATENATE -- both of source A's homes' loads must appear in A's own
    section. Across sources, records never touch: a load recorded only in
    source A's home must never appear in source B's section, and vice
    versa."""
    root_a = tmp_path / "repo-a"
    root_a.mkdir()
    home_a1 = tmp_path / "home-a1"
    home_a1.mkdir()
    home_a2 = tmp_path / "home-a2"
    home_a2.mkdir()
    _write_source_events(root_a, home_a1, [_instruction("only-in-a1.md", "session_start", repo="repo-a")])
    _write_source_events(root_a, home_a2, [_instruction("only-in-a2.md", "compact", repo="repo-a")])

    root_b = tmp_path / "repo-b"
    root_b.mkdir()
    home_b = tmp_path / "home-b"
    home_b.mkdir()
    _write_source_events(root_b, home_b, [_instruction("only-in-b.md", "session_start", repo="repo-b")])

    source_a = sources.Source(
        label="a",
        repo_root=root_a,
        homes=[
            sources.HomeStatus(home=home_a1, state=sources.RECORDING),
            sources.HomeStatus(home=home_a2, state=sources.RECORDING),
        ],
    )
    source_b = sources.Source(
        label="b", repo_root=root_b, homes=[sources.HomeStatus(home=home_b, state=sources.RECORDING)]
    )

    text, _ = report.build_multi_source_report([source_a, source_b], datetime(2026, 9, 10, tzinfo=timezone.utc))

    section_a, section_b = text.split("=== b ===")
    assert "only-in-a1.md" in section_a
    assert "only-in-a2.md" in section_a
    assert "only-in-b.md" not in section_a
    assert "only-in-b.md" in section_b
    assert "only-in-a1.md" not in section_b
    assert "only-in-a2.md" not in section_b


def test_build_multi_source_report_byte_accounting_is_per_source(tmp_path):
    """spec-019 T3.3, 'Also test': byte accounting is reported per source --
    source A's 100 bytes must not bleed into B's total (50), and vice
    versa."""
    root_a = tmp_path / "repo-a"
    root_a.mkdir()
    home_a = tmp_path / "home-a"
    home_a.mkdir()
    _write_source_events(
        root_a, home_a, [_instruction("a.md", "session_start", bytes_value="100", repo="repo-a")]
    )

    root_b = tmp_path / "repo-b"
    root_b.mkdir()
    home_b = tmp_path / "home-b"
    home_b.mkdir()
    _write_source_events(
        root_b, home_b, [_instruction("b.md", "session_start", bytes_value="50", repo="repo-b")]
    )

    source_a = sources.Source(
        label="a", repo_root=root_a, homes=[sources.HomeStatus(home=home_a, state=sources.RECORDING)]
    )
    source_b = sources.Source(
        label="b", repo_root=root_b, homes=[sources.HomeStatus(home=home_b, state=sources.RECORDING)]
    )

    text, _ = report.build_multi_source_report([source_a, source_b], datetime(2026, 9, 10, tzinfo=timezone.utc))

    section_a, section_b = text.split("=== b ===")
    assert "Byte cost -- always-loaded layer: 100 byte(s)" in section_a
    assert "Byte cost -- always-loaded layer: 50 byte(s)" in section_b


def test_build_multi_source_report_looks_up_by_repo_root_basename_headed_by_label(tmp_path):
    """spec-019 T3.3 ruling (f): `instruction_stats_by_repo`'s outer key is
    the record's own `repo` field (frozen by `logwrite.sh` to `repo_root`'s
    basename), while `Source.label` is free text a human chose -- the two
    are not interchangeable. Without this test (which the plan lacked),
    looking a section up by label instead of basename -- or heading it with
    the basename instead of the label -- would both pass every other test in
    this file, since every other fixture happens to use the same string for
    both."""
    repo_root = tmp_path / "actual-basename"
    repo_root.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    _write_source_events(
        repo_root, home, [_instruction("a.md", "session_start", repo="actual-basename")]
    )

    source = sources.Source(
        label="Human Label", repo_root=repo_root, homes=[sources.HomeStatus(home=home, state=sources.RECORDING)]
    )

    text, _ = report.build_multi_source_report([source], datetime(2026, 9, 10, tzinfo=timezone.utc))

    assert "=== Human Label ===" in text
    assert "a.md: 1 load(s)" in text


def test_build_multi_source_report_wires_hook_timing_in_but_leaves_firing_coverage_out(tmp_path):
    """spec-019 T3.4 ruling (q): retires
    `test_build_multi_source_report_leaves_skill_agent_and_hook_sections_out`
    (T3.3 ruling (k)) ON PURPOSE -- captured RED verbatim before this rewrite,
    in this task's report, per the T3.4 gate. Ruling (k) fixed `hooks=None`
    at `_build_source_report`'s call site as T3.3's clean insertion point for
    T3.4; ruling (q) is what completes that stub -- hook timing is per
    repository (ADR-7: only firing coverage unions), so it is wired into
    `_build_source_report` itself, the exact function this test inspects.
    Its firing-coverage half stays VALID but is now MISLEADING as a
    same-function assertion: the union renders in `main()` (ruling (n)),
    which `build_multi_source_report` never calls, so "absent from this
    function's output" proves nothing about whether the union exists --
    see `test_cli_multi_source_config_denominator_walked_from_shipping_repo_only`
    and the other T3.4 tests below for the union's own coverage."""
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    _write_source_events(repo_root, home, [_instruction("a.md", "session_start", repo="repo")])
    source = sources.Source(
        label="repo", repo_root=repo_root, homes=[sources.HomeStatus(home=home, state=sources.RECORDING)]
    )

    text, _ = report.build_multi_source_report([source], datetime(2026, 9, 10, tzinfo=timezone.utc))

    assert "hook timing" in text.lower()  # T3.4 ruling (q): now wired in, per source
    assert "skill and agent inventory" not in text.lower()  # still true -- rendered only in main()


# ---------------------------------------------------------------------------
# Per-home sub-lines within one source's section (spec-019 T3.2 ruling (a),
# implemented here in T3.3 since T3.2 could only deliver the per-home DATA --
# see ruling (a)'s own text: "the two streams merge exactly as `read_events`
# already merges a rotation chain, one level up -- and each home's own state
# is listed beneath it"). `HomeStatus.state` and `Source.verdict` were
# computed and tested in `test_observability_sources.py` since T3.2 but never
# read by `report.py` until now -- these tests pin that they are read.
# ---------------------------------------------------------------------------


def test_build_multi_source_report_renders_per_home_sublines_for_two_homes(tmp_path):
    """spec-019 T3.3 ruling (a): a two-home source renders one headline
    verdict -- "recording if ANY home is" (`sources.Source.verdict`) -- plus
    a sub-line PER home beneath it. The missing home's identifying text is
    the assertion that matters: the whole point of the ruling is that a
    second home that died cannot hide behind a healthy headline."""
    root = tmp_path / "repo-two-homes"
    root.mkdir()
    home_recording = tmp_path / "home-recording"
    home_recording.mkdir()
    _write_source_events(root, home_recording, [_state(enabled="1", ts="2026-09-10T08:12:00Z")])

    home_missing = tmp_path / "home-missing-does-not-exist"  # deliberately never created

    source = sources.Source(
        label="repo-two-homes",
        repo_root=root,
        homes=[
            sources.HomeStatus(home=home_recording, state=sources.RECORDING),
            sources.HomeStatus(home=home_missing, state=sources.MISSING),
        ],
    )

    text, _ = report.build_multi_source_report([source], datetime(2026, 9, 10, 8, 30, tzinfo=timezone.utc))

    assert "Recording state: recording" in text  # any home recording wins the headline
    assert str(home_recording) in text  # the healthy home is named
    assert str(home_missing) in text  # the dead home is named -- it cannot hide
    assert "missing" in text.lower()


def test_build_multi_source_report_dead_second_home_not_identical_to_healthy_single_home(tmp_path):
    """spec-019 T3.3 ruling (a): the ruling's own rejection criterion, made a
    direct comparison rather than two separate substring checks -- "a source
    whose second home died months ago would look identical to a healthy one"
    is exactly the collapse this must NOT reproduce. Same `repo_root`, same
    recording home, same records; the only difference between the two
    fixtures is whether a second, dead home is also configured."""
    now = datetime(2026, 9, 10, 8, 30, tzinfo=timezone.utc)
    root = tmp_path / "repo"
    root.mkdir()
    home_recording = tmp_path / "home-recording"
    home_recording.mkdir()
    _write_source_events(root, home_recording, [_state(enabled="1", ts="2026-09-10T08:12:00Z")])
    home_missing = tmp_path / "home-missing-does-not-exist"

    source_healthy = sources.Source(
        label="repo", repo_root=root, homes=[sources.HomeStatus(home=home_recording, state=sources.RECORDING)]
    )
    source_dying = sources.Source(
        label="repo",
        repo_root=root,
        homes=[
            sources.HomeStatus(home=home_recording, state=sources.RECORDING),
            sources.HomeStatus(home=home_missing, state=sources.MISSING),
        ],
    )

    text_healthy, _ = report.build_multi_source_report([source_healthy], now)
    text_dying, _ = report.build_multi_source_report([source_dying], now)

    assert text_healthy != text_dying


def test_build_multi_source_report_reads_home_status_state_not_just_records(tmp_path):
    """Guard against `HomeStatus.state` going write-only again (the defect
    this whole ruling responds to: computed and tested since T3.2, read by
    `report.py` nowhere until this task). Two sources are identical in every
    way -- same `repo_root`, same two homes, same on-disk records (home_b's
    stream is empty in both) -- and differ ONLY in `home_b`'s `HomeStatus.state`.
    If `_build_source_report` ever stops reading that field, nothing else
    in these fixtures differs and this test goes red."""
    now = datetime(2026, 9, 10, 8, 30, tzinfo=timezone.utc)
    root = tmp_path / "repo"
    root.mkdir()
    home_a = tmp_path / "home-a"
    home_a.mkdir()
    home_b = tmp_path / "home-b"
    home_b.mkdir()
    _write_source_events(root, home_a, [_state(enabled="1", ts="2026-09-10T08:00:00Z")])
    # home_b's own record stream is never written in either variant below --
    # both fixtures see it as empty; only its HomeStatus.state differs.

    source_state_missing = sources.Source(
        label="repo",
        repo_root=root,
        homes=[
            sources.HomeStatus(home=home_a, state=sources.RECORDING),
            sources.HomeStatus(home=home_b, state=sources.MISSING),
        ],
    )
    source_state_not_yet = sources.Source(
        label="repo",
        repo_root=root,
        homes=[
            sources.HomeStatus(home=home_a, state=sources.RECORDING),
            sources.HomeStatus(home=home_b, state=sources.NOT_YET_RECORDING),
        ],
    )

    text_missing, _ = report.build_multi_source_report([source_state_missing], now)
    text_not_yet, _ = report.build_multi_source_report([source_state_not_yet], now)

    assert text_missing != text_not_yet


def test_build_multi_source_report_per_home_timestamp_is_that_homes_own_not_the_merged_one(tmp_path):
    """spec-019 T3.3 ruling (a): each RECORDING home's sub-line must show
    THAT home's own newest `ts`, computed from that home's own stream before
    the homes concatenate -- never the source's merged `newest_ts` borrowed
    from a fresher sibling. Two homes, both `recording`, at different
    timestamps: the older home's line must carry its own (older) timestamp
    and must NOT carry the fresher home's timestamp. `newest_ts(home_records)`
    changed to `newest_ts(records)` (the merged stream) makes this fail while
    leaving every other assertion in this file green -- the older home would
    silently advertise its sibling's fresher timestamp, exactly the
    dishonesty the sub-lines exist to prevent."""
    now = datetime(2026, 9, 10, 8, 30, tzinfo=timezone.utc)
    root = tmp_path / "repo"
    root.mkdir()
    home_fresh = tmp_path / "home-fresh"
    home_fresh.mkdir()
    home_older = tmp_path / "home-older"
    home_older.mkdir()
    _write_source_events(root, home_fresh, [_state(enabled="1", ts="2026-09-10T08:12:00Z")])
    _write_source_events(root, home_older, [_state(enabled="1", ts="2026-09-09T09:00:00Z")])

    source = sources.Source(
        label="repo",
        repo_root=root,
        homes=[
            sources.HomeStatus(home=home_fresh, state=sources.RECORDING),
            sources.HomeStatus(home=home_older, state=sources.RECORDING),
        ],
    )

    text, _ = report.build_multi_source_report([source], now)

    fresh_line = next(line for line in text.splitlines() if str(home_fresh) in line)
    older_line = next(line for line in text.splitlines() if str(home_older) in line)
    assert "2026-09-10T08:12:00Z" in fresh_line
    assert "2026-09-09T09:00:00Z" in older_line
    assert "2026-09-10T08:12:00Z" not in older_line  # never borrows the fresher sibling's ts


def test_build_multi_source_report_single_home_source_has_no_sublines(tmp_path):
    """spec-019 T3.3 ruling (a), scope decision: a source with exactly one
    home renders NO per-home sub-line. The headline already reports that
    one home's own state exactly -- no collapse has happened yet to hide
    anything -- so a sub-line would only restate the headline. Pins the
    choice against the pre-existing T3.3 tests, all of which use single-home
    sources and must keep rendering unchanged."""
    root = tmp_path / "repo"
    root.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    _write_source_events(root, home, [_state(enabled="1", ts="2026-09-10T08:12:00Z")])
    source = sources.Source(
        label="repo", repo_root=root, homes=[sources.HomeStatus(home=home, state=sources.RECORDING)]
    )

    text, _ = report.build_multi_source_report([source], datetime(2026, 9, 10, 8, 30, tzinfo=timezone.utc))

    assert str(home) not in text


def test_build_multi_source_report_reads_two_homes_that_are_one_directory_once(tmp_path):
    """#245: inside a dev container, `~` and the repo's `claude-docker-home`
    are one bind mount, so a config listing both names one record file twice.
    Reading it per configured home doubled every count. A home is read once
    per physical directory; both configured homes still get their sub-line."""
    now = datetime(2026, 9, 10, 8, 30, tzinfo=timezone.utc)
    root = tmp_path / "repo"
    root.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    alias = tmp_path / "home-alias"
    alias.symlink_to(home, target_is_directory=True)
    records = [
        _state(enabled="1", ts="2026-09-10T08:12:00Z"),
        _skill_record("tcs-workflow:verify", ts="2026-09-10T08:13:00Z"),
    ]
    _write_source_events(root, home, records)
    single = sources.Source(label="repo", repo_root=root, homes=[sources.HomeStatus(home=home, state=sources.RECORDING)])
    aliased = sources.Source(
        label="repo",
        repo_root=root,
        homes=[
            sources.HomeStatus(home=home, state=sources.RECORDING),
            sources.HomeStatus(home=alias, state=sources.RECORDING),
        ],
    )

    _, [(_, single_records)] = report.build_multi_source_report([single], now)
    text, [(_, aliased_records)] = report.build_multi_source_report([aliased], now)

    assert aliased_records == single_records
    assert str(home) in text
    assert str(alias) in text


def test_cli_absent_config_and_empty_config_both_fall_back_to_single_record(tmp_path):
    """spec-019 T3.3 ruling (h): an absent config file and a config with
    zero `[[source]]` entries both fall back to the single-record path
    identically -- there is no third case. Same fixture placed at the
    default resolved events path in both trees; stdout must match exactly,
    and neither carries a `=== ... ===` per-source section header."""

    def _fixture(root: Path) -> tuple[Path, Path]:
        repo_root = root / "repo"
        repo_root.mkdir(parents=True)
        home_dir = root / "home"
        home_dir.mkdir()
        _write_source_events(repo_root, home_dir, [_instruction("a.md", "session_start", repo=repo_root.name)])
        return repo_root, home_dir

    no_config_root, no_config_home = _fixture(tmp_path / "no-config")
    result_no_config = _run_report_cli(["--repo-root", str(no_config_root), "--home", str(no_config_home)])

    empty_config_root, empty_config_home = _fixture(tmp_path / "empty-config")
    (empty_config_root / ".claude").mkdir(parents=True, exist_ok=True)
    (empty_config_root / ".claude" / "observability-sources.toml").write_text("", encoding="utf-8")
    result_empty_config = _run_report_cli(
        ["--repo-root", str(empty_config_root), "--home", str(empty_config_home)]
    )

    assert result_no_config.returncode == 0, result_no_config.stderr
    assert result_empty_config.returncode == 0, result_empty_config.stderr
    assert result_no_config.stdout == result_empty_config.stdout
    assert "a.md: 1 load(s)" in result_no_config.stdout
    assert "===" not in result_no_config.stdout


def test_cli_multi_source_config_renders_a_section_per_source(tmp_path):
    """spec-019 T3.3: main()'s config-driven branch, exercised end-to-end
    through the real CLI (not `build_multi_source_report` called directly)
    -- proves `main()` actually loads the config file and wires it through,
    the same wiring posture `test_cli_end_to_end_prints_report_for_fixture_events`
    already holds spec-019 T3.1/T3.2/T3.4 to."""
    repo_root = tmp_path / "repo"
    claude_dir = repo_root / ".claude"
    claude_dir.mkdir(parents=True)

    source_a_repo = tmp_path / "source-a-repo"
    source_a_repo.mkdir()
    source_a_home = tmp_path / "source-a-home"
    source_a_home.mkdir()
    _write_source_events(
        source_a_repo, source_a_home, [_instruction("a.md", "session_start", repo="source-a-repo")]
    )

    source_b_repo = tmp_path / "source-b-repo"
    source_b_repo.mkdir()
    source_b_home = tmp_path / "source-b-home"
    source_b_home.mkdir()
    _write_source_events(
        source_b_repo, source_b_home, [_instruction("b.md", "session_start", repo="source-b-repo")]
    )

    (claude_dir / "observability-sources.toml").write_text(
        f'[[source]]\nlabel = "Source A"\nrepo_root = "{source_a_repo}"\nhomes = ["{source_a_home}"]\n\n'
        f'[[source]]\nlabel = "Source B"\nrepo_root = "{source_b_repo}"\nhomes = ["{source_b_home}"]\n',
        encoding="utf-8",
    )

    result = _run_report_cli(["--repo-root", str(repo_root), "--home", str(tmp_path / "unused-home")])

    assert result.returncode == 0, result.stderr
    assert "=== Source A ===" in result.stdout
    assert "=== Source B ===" in result.stdout
    assert "a.md: 1 load(s)" in result.stdout
    assert "b.md: 1 load(s)" in result.stdout


# ---------------------------------------------------------------------------
# T3.4: the one union -- firing coverage across sources (ADR-8, rulings (l)-(q)).
# ---------------------------------------------------------------------------


def test_build_multi_source_report_union_and_per_source_firing_coverage(tmp_path):
    """spec-019 T3.4's own required test (rulings (m)/(p), ADR-8). Skill X
    fires only in source A, skill Y only in source B, skill Z in BOTH, skill
    W in neither -- deliberately NOT a fixture where both sources fire
    identical sets, which "cannot tell a union from an intersection, and
    cannot tell whether the second source was silently dropped" (T3.4 gate).

    The denominator (`inventory`) is walked from a THIRD root standing in for
    the shipping repository -- never from either source's own `repo_root` --
    matching how `main()` actually calls `walk_skill_agent_inventory` (ruling
    (l)). `union_fired_names`/`firing_coverage` are the same pure functions
    `main()` composes; this test exercises that composition directly rather
    than through the CLI, since the union renders in `main()` and
    `build_multi_source_report` never calls it (ruling (n))."""
    shipping_root = tmp_path / "shipping-repo"
    _make_skill(shipping_root, "plugin", "skill-x")
    _make_skill(shipping_root, "plugin", "skill-y")
    _make_skill(shipping_root, "plugin", "skill-z")
    _make_skill(shipping_root, "plugin", "skill-w")
    inventory = report.walk_skill_agent_inventory(shipping_root)

    root_a = tmp_path / "repo-a"
    root_a.mkdir()
    home_a = tmp_path / "home-a"
    home_a.mkdir()
    _write_source_events(
        root_a, home_a, [_skill_record("plugin:skill-x"), _skill_record("plugin:skill-z")]
    )

    root_b = tmp_path / "repo-b"
    root_b.mkdir()
    home_b = tmp_path / "home-b"
    home_b.mkdir()
    _write_source_events(
        root_b, home_b, [_skill_record("plugin:skill-y"), _skill_record("plugin:skill-z")]
    )

    source_a = sources.Source(
        label="source-a", repo_root=root_a, homes=[sources.HomeStatus(home=home_a, state=sources.RECORDING)]
    )
    source_b = sources.Source(
        label="source-b", repo_root=root_b, homes=[sources.HomeStatus(home=home_b, state=sources.RECORDING)]
    )

    _, source_records = report.build_multi_source_report(
        [source_a, source_b], datetime(2026, 9, 10, tzinfo=timezone.utc)
    )
    fired_by_source = [(source.label, report.fired_names(records)) for source, records in source_records]

    union_fired = report.union_fired_names(fired for _, fired in fired_by_source)
    union_coverage = report.firing_coverage(inventory.entries, union_fired)
    union_qualified = {e.qualified for e in union_coverage.fired}

    # The union counts X, Y and Z as fired -- never W, which fired nowhere.
    assert union_qualified == {"plugin:skill-x", "plugin:skill-y", "plugin:skill-z"}

    # Source A's OWN credited-as-fired-here set is X and Z -- never Y, which
    # fired only in B. Source B's own set is Y and Z -- never X.
    fired_a = report.firing_coverage(inventory.entries, fired_by_source[0][1]).fired
    fired_b = report.firing_coverage(inventory.entries, fired_by_source[1][1]).fired
    assert {e.qualified for e in fired_a} == {"plugin:skill-x", "plugin:skill-z"}
    assert {e.qualified for e in fired_b} == {"plugin:skill-y", "plugin:skill-z"}

    # Ruling (p): the per-source DETAIL still names the divergence -- Y fired
    # in B but not A is exactly the gap the PRD's "fired in both places it
    # should" question exists to surface, so it appears in A's own detail
    # (never in A's credited-as-fired-here set, asserted above) and
    # symmetrically for X in B's.
    detail_text = "\n".join(report._render_per_source_firing_detail(inventory, fired_by_source))
    section_a, section_b = detail_text.split("  source-b:")
    assert "plugin:skill-y [skill]" in section_a
    assert "plugin:skill-x [skill]" not in section_a
    assert "plugin:skill-x [skill]" in section_b
    assert "plugin:skill-y [skill]" not in section_b


def test_per_source_firing_gap_does_not_assert_the_entry_did_not_run_here(tmp_path):
    """A per-source gap is an absence of RECORDS, never evidence of absence.

    Measured 2026-09-22 against the live record: `the-custom-startup` listed
    `tcs-workflow:spec-compliance-reviewer` and `tcs-workflow:tdd-guardian`
    under "fired in another source but not here", while the session
    transcripts show they ran there 23 and 15 times. The hook payload's
    `agent_type` is the agent's NAME, not its type -- the official hooks
    documentation defines it as "Agent name (for example, `Explore` or
    `security-reviewer`)" -- so a subagent dispatched with a `name:` records
    that name and is unattributable to its inventory entry.

    The rendering must therefore not claim the entry did not run here, and
    must say why a gap is not proof. Asserted on the text because the text is
    the claim: the counts were already right.
    """
    shipping_root = tmp_path / "shipping-repo"
    _make_skill(shipping_root, "plugin", "skill-x")
    _make_skill(shipping_root, "plugin", "skill-y")
    inventory = report.walk_skill_agent_inventory(shipping_root)

    fired_by_source = [
        ("source-a", {("skill", "plugin:skill-x")}),
        ("source-b", {("skill", "plugin:skill-y")}),
    ]
    text = "\n".join(report._render_per_source_firing_detail(inventory, fired_by_source))

    # The gap is still named -- that is the divergence the section exists for.
    assert "plugin:skill-y [skill]" in text

    # But it is never asserted as "did not fire here".
    assert "but not here" not in text

    # Each gap says only that no record names it -- one line per source.
    assert text.count("no record here names it") == 2

    # And the reason a gap is not proof is stated ONCE, at the section head,
    # rather than repeated per source where it would read as boilerplate.
    assert text.count("it is not shown to be") == 1
    assert "agent_type" in text


def test_build_multi_source_report_union_reports_unrecognised_name_not_dropped(tmp_path):
    """spec-019 T3.4 task text: "a record naming something outside the
    inventory is reported as unrecognised rather than dropped" -- exercised
    at the union, which is where unmatched/ambiguous names render (ruling
    (p): pooled on the union figure only, never attributed per source)."""
    shipping_root = tmp_path / "shipping-repo"
    _make_skill(shipping_root, "plugin", "skill-x")
    inventory = report.walk_skill_agent_inventory(shipping_root)

    root_a = tmp_path / "repo-a"
    root_a.mkdir()
    home_a = tmp_path / "home-a"
    home_a.mkdir()
    _write_source_events(root_a, home_a, [_agent_record("Explore")])

    source_a = sources.Source(
        label="source-a", repo_root=root_a, homes=[sources.HomeStatus(home=home_a, state=sources.RECORDING)]
    )

    _, source_records = report.build_multi_source_report(
        [source_a], datetime(2026, 9, 10, tzinfo=timezone.utc)
    )
    fired_by_source = [(source.label, report.fired_names(records)) for source, records in source_records]
    union_fired = report.union_fired_names(fired for _, fired in fired_by_source)
    union_coverage = report.firing_coverage(inventory.entries, union_fired)

    assert union_coverage.unmatched_record_names == ["Explore [agent]"]


def test_build_multi_source_report_hook_timing_installed_only_where_wrapper_was(tmp_path):
    """spec-019 T3.4 task text: hook timing's `installed` is per source, so a
    wrapper installed in one source does not present timing as available for
    the others (ruling (q): hook timing is wired into `_build_source_report`
    itself, never unioned -- ADR-7)."""
    root_a = tmp_path / "repo-a"
    root_a.mkdir()
    home_a = tmp_path / "home-a"
    home_a.mkdir()
    _write_source_events(root_a, home_a, [_hook()])

    root_b = tmp_path / "repo-b"
    root_b.mkdir()
    home_b = tmp_path / "home-b"
    home_b.mkdir()
    _write_source_events(root_b, home_b, [_instruction("b.md", "session_start", repo="repo-b")])

    source_a = sources.Source(
        label="a", repo_root=root_a, homes=[sources.HomeStatus(home=home_a, state=sources.RECORDING)]
    )
    source_b = sources.Source(
        label="b", repo_root=root_b, homes=[sources.HomeStatus(home=home_b, state=sources.RECORDING)]
    )

    text, _ = report.build_multi_source_report(
        [source_a, source_b], datetime(2026, 9, 10, tzinfo=timezone.utc)
    )

    section_a, section_b = text.split("=== b ===")
    assert "Hook durations" in section_a  # wrapper installed here: real durations render
    assert "NOT INSTALLED" in section_b  # no wrapper here: never borrows A's installed state


def test_cli_multi_source_config_denominator_walked_from_shipping_repo_only(tmp_path):
    """spec-019 T3.4 ruling (l): the denominator is walked ONCE, from
    `args.repo_root` -- the shipping repository -- never from any
    `Source.repo_root`, which are targets. A target's own `.claude/agents/`
    entry must therefore never enter the denominator. THIS repository has
    zero repo-local agents today (measured), so a real-repo fixture would
    prove nothing here -- ruling (l) requires a synthetic source root
    carrying one, exercised end-to-end through the real CLI so `main()`'s
    own wiring (not just the pure functions) is what is pinned."""
    shipping_root = tmp_path / "shipping"
    _make_skill(shipping_root, "plugin", "skill-x")
    claude_dir = shipping_root / ".claude"
    claude_dir.mkdir(parents=True)

    target_root = tmp_path / "target-with-local-agent"
    (target_root / ".claude" / "agents").mkdir(parents=True)
    (target_root / ".claude" / "agents" / "local-only.md").write_text(
        "---\nname: local-only\n---\nbody\n", encoding="utf-8"
    )
    target_home = tmp_path / "target-home"
    target_home.mkdir()

    (claude_dir / "observability-sources.toml").write_text(
        f'[[source]]\nlabel = "target"\nrepo_root = "{target_root}"\nhomes = ["{target_home}"]\n',
        encoding="utf-8",
    )

    result = _run_report_cli(["--repo-root", str(shipping_root), "--home", str(tmp_path / "unused-home")])

    assert result.returncode == 0, result.stderr
    assert "local-only" not in result.stdout
    assert "1 entries found (1 skill(s), 0 agent(s))" in result.stdout


def test_cli_multi_source_union_names_a_skill_that_fired_only_in_the_second_source(tmp_path):
    """spec-019 T3.4: `main()`'s union CALL SITE itself, exercised through
    the real CLI -- not `union_fired_names`/`firing_coverage` called
    directly, the way `test_build_multi_source_report_union_and_per_source_firing_coverage`
    does. That test proves the pure functions are correct; it does not prove
    `main()` actually feeds every source's records into them (verified by
    review: `main()`'s union line is uncovered by any test that inspects
    real CLI stdout). Same discipline as
    `test_cli_end_to_end_prints_report_for_fixture_events`, which exists for
    exactly this hazard on `build_load_report`'s own wiring.

    The shipping inventory holds exactly ONE skill, which fires only in the
    SECOND configured source -- so the union's own rendered "Coverage: X/Y
    fired." line is unambiguous evidence main() read past the first source,
    not just that a header string is present (a header-only assertion would
    survive a mutation that unions only `fired_by_source[:1]`)."""
    shipping_root = tmp_path / "shipping"
    _make_skill(shipping_root, "plugin", "skill-only-in-second")
    claude_dir = shipping_root / ".claude"
    claude_dir.mkdir(parents=True)

    source_a_repo = tmp_path / "source-a-repo"
    source_a_repo.mkdir()
    source_a_home = tmp_path / "source-a-home"
    source_a_home.mkdir()
    _write_source_events(
        source_a_repo, source_a_home, [_instruction("a.md", "session_start", repo="source-a-repo")]
    )

    source_b_repo = tmp_path / "source-b-repo"
    source_b_repo.mkdir()
    source_b_home = tmp_path / "source-b-home"
    source_b_home.mkdir()
    _write_source_events(source_b_repo, source_b_home, [_skill_record("plugin:skill-only-in-second")])

    (claude_dir / "observability-sources.toml").write_text(
        f'[[source]]\nlabel = "Source A"\nrepo_root = "{source_a_repo}"\nhomes = ["{source_a_home}"]\n\n'
        f'[[source]]\nlabel = "Source B"\nrepo_root = "{source_b_repo}"\nhomes = ["{source_b_home}"]\n',
        encoding="utf-8",
    )

    result = _run_report_cli(["--repo-root", str(shipping_root), "--home", str(tmp_path / "unused-home")])

    assert result.returncode == 0, result.stderr
    union_start = result.stdout.index("=== Firing coverage: union across all sources")
    union_text = result.stdout[union_start:]
    assert "Coverage: 1/1 fired." in union_text
    assert "Never fired -- unused, not missing (0):" in union_text


# ---------------------------------------------------------------------------
# T3.5: backwards compatibility and phase validation (SDD-AC-24).
#
# Step 1 names three assertions. Two are already delivered elsewhere and are
# not repeated here: "--events <path> behaves exactly as it did in
# spec-018" is the T3.0 golden fixture (test_observability_report_t30_golden.py,
# frozen against commit eb9b529 -- approved deviation, see phase-3.md); "no
# argument reads the config" is exercised by
# test_cli_multi_source_config_renders_a_section_per_source above, which runs
# the CLI with no --events and a real config on disk. The two tests below are
# what step 1 leaves for T3.5 itself: the negative half of ruling (h)
# (--events makes the config irrelevant) and --data-dir's silent no-op once a
# config is in play.
# ---------------------------------------------------------------------------


def test_cli_events_flag_ignores_config_even_when_config_is_unparseable(tmp_path):
    """Ruling (h): "--events given -> single-record mode unconditionally,
    config never consulted."

    A well-formed config at `<repo-root>/.claude/observability-sources.toml`
    would not kill a mutant that reads the config and then discards the
    result -- the rendered report would come out identical either way, since
    the --events path never uses what the config says. A config that
    `sources.load_sources` would raise `ConfigSyntaxError` on IF it were ever
    parsed (confirmed by test_malformed_toml_names_the_line in
    test_observability_sources.py) makes non-consultation provable rather
    than merely plausible: if main() ever loads this file on the --events
    path, the process crashes non-zero instead of quietly printing the right
    report.
    """
    repo_root = tmp_path / "repo"
    claude_dir = repo_root / ".claude"
    claude_dir.mkdir(parents=True)
    # Syntactically broken TOML (unterminated key assignment) -- a syntax
    # error, not a schema error, so sources.load_sources raises
    # ConfigSyntaxError while parsing rather than after.
    (claude_dir / "observability-sources.toml").write_text(
        '[[source]]\nlabel = "x"\nrepo_root = \n', encoding="utf-8"
    )

    events = tmp_path / "events.jsonl"
    _write_jsonl(events, [_instruction("a.md", "session_start")])
    home_dir = tmp_path / "home"
    home_dir.mkdir()

    result = _run_report_cli(
        ["--events", str(events), "--repo-root", str(repo_root), "--home", str(home_dir)]
    )

    assert result.returncode == 0, result.stderr
    assert "a.md: 1 load(s)" in result.stdout


def test_cli_data_dir_has_no_effect_once_a_config_is_in_play(tmp_path):
    """--data-dir meant, in spec-018: override the derived data directory
    when --events is not given. `_build_source_report` always calls
    `_resolve_events_path(None, ...)` per home, regardless of what the CLI
    was given (documented in a comment there, asserted nowhere before this).

    A source's real events (a.md) live at the path the config drives the
    reader to; a DIFFERENT record (decoy.md) lives at the path --data-dir
    points to. If --data-dir were honoured in multi-source mode, every
    home's resolution would collapse onto that one decoy path and a.md
    would vanish from the report in favour of decoy.md.
    """
    repo_root = tmp_path / "repo"
    claude_dir = repo_root / ".claude"
    claude_dir.mkdir(parents=True)

    source_repo = tmp_path / "source-repo"
    source_repo.mkdir()
    source_home = tmp_path / "source-home"
    source_home.mkdir()
    _write_source_events(
        source_repo, source_home, [_instruction("a.md", "session_start", repo="source-repo")]
    )

    (claude_dir / "observability-sources.toml").write_text(
        f'[[source]]\nlabel = "Source A"\nrepo_root = "{source_repo}"\nhomes = ["{source_home}"]\n',
        encoding="utf-8",
    )

    data_dir = tmp_path / "decoy-data"
    (data_dir / "observability").mkdir(parents=True)
    _write_jsonl(data_dir / "observability" / "events.jsonl", [_instruction("decoy.md", "session_start")])

    result = _run_report_cli(
        [
            "--repo-root", str(repo_root),
            "--home", str(tmp_path / "unused-home"),
            "--data-dir", str(data_dir),
        ]
    )

    assert result.returncode == 0, result.stderr
    assert "=== Source A ===" in result.stdout
    assert "a.md: 1 load(s)" in result.stdout
    assert "decoy.md" not in result.stdout


# ---------------------------------------------------------------------------
# spec-021 T4.1: firings -- routes, dispatches, dedupe, legacy caveat
# (SDD/Runtime View/Complex Logic, ADR-7, ADR-8; PRD F4 AC1/AC2/AC4,
# F1 AC5, F2 AC3).
#
# Every expected coverage figure below is counted by hand from the fixture
# and written as a literal -- never computed with report.py's own helpers.
# ---------------------------------------------------------------------------


def _routed_skill_record(skill: str, route: str, session: str = "s1") -> dict:
    """A post-h2 `kind: skill` record, shaped as log_tool.sh (`route: tool`)
    or log_expansion.sh (`route: typed`) writes it."""
    record = _skill_record(skill, session=session)
    record["route"] = route
    if route == "typed":
        record["args_present"] = "no"
        record["source"] = "plugin"
    return record


def _dispatch_record(subagent_type: str, name: str = "", session: str = "s1") -> dict:
    """A `kind: dispatch` record, shaped as log_tool.sh writes it (ADR-8)."""
    return {
        "ts": "2026-09-06T16:43:28Z", "kind": "dispatch", "session": session,
        "repo": "the-custom-startup", "subagent_type": subagent_type, "name": name,
        "tool_use_id": "toolu_1", "caller": "main",
    }


def _section(text: str, start_marker: str, end_marker: str | None = None) -> str:
    start = text.index(start_marker)
    if end_marker is None:
        return text[start:]
    return text[start:text.index(end_marker, start)]


def test_firing_events_on_sdd_traced_session_yields_the_table_outcomes():
    """SDD/Runtime View/Complex Logic, the traced session table, row by row."""
    records = [
        _dispatch_record("tcs-workflow:tdd-guardian", name="tdd-T1"),
        _agent_record("tdd-T1"),
        _dispatch_record("Explore", name=""),
        _agent_record("Explore"),
        _agent_record("impl-t41"),
    ]

    events = report.firing_events(records)

    assert events == [
        ("agent", "tcs-workflow:tdd-guardian", "dispatch", "s1"),  # row 1: credited to its type
        # row 2 (`agent tdd-T1`) yields nothing: the name is in the session's dispatch set
        ("agent", "Explore", "dispatch", "s1"),  # row 3
        ("agent", "Explore", "start", "s1"),  # row 4: same (kind, name) set entry
        ("agent", "impl-t41", "start", "s1"),  # row 5: classified at the inventory join, below
    ]

    entries = [report.InventoryEntry(qualified="tcs-workflow:tdd-guardian", bare="tdd-guardian", kind="agent")]
    coverage = report.firing_coverage(
        entries, report.fired_names(records), report.firing_route_counts(events)
    )

    assert coverage.fired == entries
    assert coverage.unmatched_record_names == ["Explore [agent]"]  # built-in, outside inventory
    assert coverage.uncreditable_record_names == ["impl-t41 [agent]"]  # row 5
    assert coverage.ambiguous_record_names == []


def test_pre_h2_skill_record_without_route_counts_as_tool():
    assert report.firing_events([_skill_record("tcs-issues:issue")]) == [
        ("skill", "tcs-issues:issue", "tool", "s1")
    ]


def test_skill_record_with_unrecognised_route_yields_no_firing():
    """Only `tool` and `typed` exist; any other value is a producer bug and is
    excluded, never folded into either route (module docstring posture)."""
    assert report.firing_events([_routed_skill_record("tcs-issues:issue", "bogus")]) == []


def test_tool_and_typed_records_for_one_skill_both_count_and_route_counts_render():
    """PRD F4 AC1: both routes count toward the one skill -- including a tool
    record carrying the bare name alongside a typed record carrying the
    qualified one -- and the report shows the per-route counts."""
    inventory = report.SkillAgentInventory(
        entries=[report.InventoryEntry(qualified="tcs-issues:issue", bare="issue", kind="skill")],
        skill_count=1,
        agent_count=0,
    )
    records = [
        _routed_skill_record("issue", "tool"),
        _skill_record("tcs-issues:issue"),  # pre-h2, read as tool
        _routed_skill_record("tcs-issues:issue", "typed"),
    ]
    events = report.firing_events(records)

    coverage = report.firing_coverage(
        inventory.entries, report.fired_names(records), report.firing_route_counts(events)
    )
    text = report.build_load_report({}, [], skill_agent_inventory=inventory, firing=coverage)

    assert coverage.fired == inventory.entries
    assert coverage.unmatched_record_names == []  # the bare tool record is not "not in inventory"
    assert "Coverage: 1/1 fired." in text
    assert "  tcs-issues:issue [skill]: tool=2, typed=1" in text


def test_typed_bare_name_is_not_a_skill_firing_while_typed_qualified_name_is():
    """ADR-7, PRD F1 AC5: a custom command `/test` arrives as typed `test`
    and must not satisfy the bare-name fallback; typed `tcs-issues:issue`
    is an exact qualified inventory name and counts."""
    test_skill = report.InventoryEntry(qualified="tcs-workflow:test", bare="test", kind="skill")
    issue_skill = report.InventoryEntry(qualified="tcs-issues:issue", bare="issue", kind="skill")
    records = [_routed_skill_record("test", "typed"), _routed_skill_record("tcs-issues:issue", "typed")]

    coverage = report.firing_coverage(
        [test_skill, issue_skill],
        report.fired_names(records),
        report.firing_route_counts(report.firing_events(records)),
    )

    assert coverage.fired == [issue_skill]
    assert coverage.unused == [test_skill]
    assert coverage.unmatched_record_names == ["test [skill]"]  # listed as not in inventory


def test_tool_record_keeps_the_bare_name_fallback_when_a_typed_record_shares_the_name():
    """The exact-match rule is scoped to the typed route: a Skill tool call
    naming bare `test` still credits the unique `test` entry."""
    test_skill = report.InventoryEntry(qualified="tcs-workflow:test", bare="test", kind="skill")
    records = [_routed_skill_record("test", "typed"), _routed_skill_record("test", "tool")]

    coverage = report.firing_coverage(
        [test_skill], report.fired_names(records), report.firing_route_counts(report.firing_events(records))
    )

    assert coverage.fired == [test_skill]
    assert coverage.unmatched_record_names == []


def test_typed_count_of_a_bare_name_is_not_credited_beside_a_tool_record():
    """ADR-7: a typed record whose skill is not the qualified name never
    counts -- not even in the route split of an entry a tool record credits
    through the bare-name fallback."""
    test_skill = report.InventoryEntry(qualified="tcs-workflow:test", bare="test", kind="skill")
    records = [_routed_skill_record("test", "typed"), _routed_skill_record("test", "tool")]

    coverage = report.firing_coverage(
        [test_skill], report.fired_names(records), report.firing_route_counts(report.firing_events(records))
    )

    assert coverage.skill_routes == (("tcs-workflow:test", (("tool", 1), ("typed", 0))),)


def test_unhashable_route_on_a_skill_record_yields_no_firing():
    record = _routed_skill_record("tcs-workflow:test", "tool")
    record["route"] = ["tool"]

    assert report.firing_events([record]) == []


def test_unhashable_agent_type_beside_a_dispatch_name_yields_no_firing():
    start = _agent_record("worker")
    start["agent_type"] = ["worker"]

    assert report.firing_events([_dispatch_record("general-purpose", name="worker"), start]) == [
        report.FiringEvent("agent", "general-purpose", "dispatch", "s1")
    ]


def test_typed_bare_name_shared_by_two_entries_is_not_in_inventory_rather_than_ambiguous():
    """A typed bare name cannot be attributed by bare name at all, so it is
    not an ambiguous inventory name either -- it is not in the inventory."""
    a = report.InventoryEntry(qualified="plugin-a:test", bare="test", kind="skill")
    b = report.InventoryEntry(qualified="plugin-b:test", bare="test", kind="skill")
    records = [_routed_skill_record("test", "typed")]

    coverage = report.firing_coverage(
        [a, b], report.fired_names(records), report.firing_route_counts(report.firing_events(records))
    )

    assert coverage.ambiguous_record_names == []
    assert coverage.unmatched_record_names == ["test [skill]"]


def test_dispatch_with_empty_subagent_type_yields_no_firing():
    assert report.firing_events([_dispatch_record("", name="worker")]) == []
    assert report.fired_names([_dispatch_record("")]) == set()


def test_named_dispatch_credits_its_subagent_type_and_its_subagent_start_adds_nothing():
    """PRD F2 AC3 / F4 AC2."""
    records = [_dispatch_record("tcs-team:the-tester:test-strategy", name="tester-1"), _agent_record("tester-1")]

    assert report.fired_names(records) == {("agent", "tcs-team:the-tester:test-strategy")}


def test_dispatch_name_dedupes_only_within_its_own_session():
    """ADR-8: dedupe is per session -- the same spawn name in another session
    with no dispatch there is still that session's own agent record."""
    records = [
        _dispatch_record("tcs-workflow:tdd-guardian", name="tdd-T1", session="s1"),
        _agent_record("tdd-T1", session="s1"),
        _agent_record("tdd-T1", session="s2"),
    ]

    assert report.firing_events(records) == [
        ("agent", "tcs-workflow:tdd-guardian", "dispatch", "s1"),
        ("agent", "tdd-T1", "start", "s2"),
    ]


def test_spawn_name_agent_record_without_dispatch_is_listed_uncreditable_and_not_counted():
    """PRD F4 AC4: neither an inventory name, a built-in type nor a dispatch
    name -- listed as uncreditable (may be a spawn name), never counted and
    never listed as an ordinary not-in-inventory name."""
    inventory = report.SkillAgentInventory(
        entries=[report.InventoryEntry(qualified="tcs-workflow:tdd-guardian", bare="tdd-guardian", kind="agent")],
        skill_count=0,
        agent_count=1,
    )
    records = [_agent_record("impl-t41")]

    coverage = report.firing_coverage(
        inventory.entries, report.fired_names(records), report.firing_route_counts(report.firing_events(records))
    )
    text = report.build_load_report({}, [], skill_agent_inventory=inventory, firing=coverage)

    assert coverage.numerator == 0
    assert coverage.unmatched_record_names == []
    assert coverage.uncreditable_record_names == ["impl-t41 [agent]"]
    uncreditable_section = _section(text, "uncreditable (may be a spawn name)")
    assert "  impl-t41 [agent]" in uncreditable_section
    assert "not found in this inventory at all" not in text


BUILTIN_AGENT_TYPES_BY_HAND = ["general-purpose", "Explore", "Plan", "statusline-setup", "claude-code-guide", "fork"]


def test_builtin_agent_types_constant_is_the_phase_4_list():
    assert report.BUILTIN_AGENT_TYPES == frozenset(BUILTIN_AGENT_TYPES_BY_HAND)


def test_builtin_agent_types_are_not_called_uncreditable():
    records = [_agent_record(name) for name in BUILTIN_AGENT_TYPES_BY_HAND]

    coverage = report.firing_coverage(
        [], report.fired_names(records), report.firing_route_counts(report.firing_events(records))
    )

    assert coverage.uncreditable_record_names == []
    assert sorted(coverage.unmatched_record_names) == sorted(f"{n} [agent]" for n in BUILTIN_AGENT_TYPES_BY_HAND)


def test_agent_record_naming_a_dispatched_type_is_not_called_uncreditable():
    """An unnamed dispatch of a personal agent `my-reviewer` (outside the
    shipped inventory) writes `dispatch subagent_type=my-reviewer` and then
    `agent agent_type=my-reviewer`: a dispatch named it as a TYPE, so it is
    not a spawn name -- reported as not in inventory, not as uncreditable."""
    records = [_dispatch_record("my-reviewer"), _agent_record("my-reviewer")]

    coverage = report.firing_coverage(
        [], report.fired_names(records), report.firing_route_counts(report.firing_events(records))
    )

    assert coverage.uncreditable_record_names == []
    assert coverage.unmatched_record_names == ["my-reviewer [agent]"]


def test_per_source_detail_scopes_the_spawn_name_caveat_to_records_without_dispatch():
    """The legacy caveat: only records written before dispatch recording are
    blind to a named dispatch; a `dispatch` record credits its type."""
    inventory = report.SkillAgentInventory(
        entries=[report.InventoryEntry(qualified="a:x", bare="x", kind="skill")], skill_count=1, agent_count=0
    )

    text = "\n".join(report._render_per_source_firing_detail(inventory, [("source-a", set())]))

    assert "before dispatch recording" in text
    assert "a `dispatch` record credits its `subagent_type`" in text


def _write_firing_inventory(shipping_root: Path) -> None:
    """Four entries: skills plugin:alpha, plugin:beta, plugin:test (bare
    `test`), and agent tcs-team:the-x:reviewer (bare `reviewer`)."""
    _make_skill(shipping_root, "plugin", "alpha")
    _make_skill(shipping_root, "plugin", "beta")
    _make_skill(shipping_root, "plugin", "test")
    _make_agent(shipping_root, "tcs-team", "the-x/reviewer.md", "reviewer")


def test_cli_single_source_firing_figures_equal_hand_derived_values(tmp_path):
    """Hand count over the 4-entry inventory:
    alpha   <- tool `alpha` (bare, unique)                      fired
    beta    <- typed `plugin:beta` (exact qualified)            fired
    test    <- typed `test` only (bare, typed: no fallback)     unused
    reviewer <- dispatch subagent_type=reviewer name=rev-1      fired
    `agent rev-1` deduped; `agent Explore` built-in, not in inventory;
    `agent impl-t41` uncreditable. Coverage 3/4."""
    shipping_root = tmp_path / "shipping"
    _write_firing_inventory(shipping_root)
    events = tmp_path / "events.jsonl"
    _write_jsonl(
        events,
        [
            _routed_skill_record("alpha", "tool"),
            _routed_skill_record("plugin:beta", "typed"),
            _routed_skill_record("test", "typed"),
            _dispatch_record("reviewer", name="rev-1"),
            _agent_record("rev-1"),
            _agent_record("Explore"),
            _agent_record("impl-t41"),
        ],
    )

    result = _run_report_cli(
        ["--events", str(events), "--repo-root", str(shipping_root), "--home", str(tmp_path / "home")]
    )

    assert result.returncode == 0, result.stderr
    out = result.stdout
    assert "Coverage: 3/4 fired." in out
    assert "  plugin:alpha [skill]: tool=1, typed=0" in out
    assert "  plugin:beta [skill]: tool=0, typed=1" in out
    unused = _section(out, "Never fired -- unused, not missing (1):", "record(s)")
    assert "  plugin:test [skill]" in unused
    unmatched = _section(out, "not found in this inventory at all", "uncreditable")
    assert "  Explore [agent]" in unmatched
    assert "  test [skill]" in unmatched
    assert "  impl-t41 [agent]" in _section(out, "uncreditable (may be a spawn name)")
    assert "rev-1" not in out


def test_cli_multi_source_firing_figures_equal_hand_derived_values(tmp_path):
    """Hand count, same 4-entry inventory:
    source-a: tool `alpha` -> alpha; typed `test` -> nothing; `agent rev-1`
              with NO dispatch in this source -> uncreditable.     1/4
    source-b: dispatch reviewer name=rev-1 -> reviewer; `agent rev-1`
              deduped; typed `plugin:beta` -> beta.                2/4
    union:    alpha, beta, reviewer.                               3/4"""
    shipping_root = tmp_path / "shipping"
    _write_firing_inventory(shipping_root)
    claude_dir = shipping_root / ".claude"
    claude_dir.mkdir(parents=True)

    roots = {}
    for label, records in (
        ("source-a", [_routed_skill_record("alpha", "tool"), _routed_skill_record("test", "typed"), _agent_record("rev-1")]),
        (
            "source-b",
            [_dispatch_record("reviewer", name="rev-1"), _agent_record("rev-1"), _routed_skill_record("plugin:beta", "typed")],
        ),
    ):
        repo, home = tmp_path / f"{label}-repo", tmp_path / f"{label}-home"
        repo.mkdir()
        home.mkdir()
        _write_source_events(repo, home, records)
        roots[label] = (repo, home)

    (claude_dir / "observability-sources.toml").write_text(
        "".join(
            f'[[source]]\nlabel = "{label}"\nrepo_root = "{repo}"\nhomes = ["{home}"]\n\n'
            for label, (repo, home) in roots.items()
        ),
        encoding="utf-8",
    )

    result = _run_report_cli(["--repo-root", str(shipping_root), "--home", str(tmp_path / "unused-home")])

    assert result.returncode == 0, result.stderr
    union = _section(result.stdout, "=== Firing coverage: union across all sources", "Per-source firing detail:")
    assert "Coverage: 3/4 fired." in union
    assert "  plugin:test [skill]" in _section(union, "Never fired -- unused, not missing (1):", "record(s)")
    assert "  plugin:beta [skill]: tool=0, typed=1" in union
    assert "  rev-1 [agent]" in _section(union, "uncreditable (may be a spawn name)")
    detail = _section(result.stdout, "Per-source firing detail:")
    assert "  source-a: 1/4 of the shipped inventory fired here." in detail
    assert "  source-b: 2/4 of the shipped inventory fired here." in detail


# ---------------------------------------------------------------------------
# spec-021 T4.2: the git section (PRD F4 AC3/AC5, SDD/Acceptance Criteria/F4
# 4.3 and 4.5, SDD/Application Data Models kind = git).
#
# Every expected line below is a hand-written literal -- never built with
# report.py's own helpers.
# ---------------------------------------------------------------------------


def _git_record(
    subcommand: str,
    *,
    action: str = "",
    flags: str = "",
    overrides: str = "",
    override_first: str = "",
    session: str = "s1",
    caller: tuple[str, str] | None = None,
) -> dict:
    """A `kind: git` record, shaped as log_tool.sh writes it: every field is
    present (empty as ""), caller=main unless `caller` gives the subagent's
    (agent_type, agent_id)."""
    record = {
        "ts": "2026-10-12T09:00:00Z", "kind": "git", "session": session, "repo": "the-custom-startup",
        "subcommand": subcommand, "action": action, "flags": flags, "overrides": overrides,
        "override_first": override_first, "caller": "main", "tool_use_id": "toolu_1",
    }
    if caller is not None:
        record["caller"] = "subagent"
        record["caller_agent_type"], record["caller_agent_id"] = caller
    return record


def _git_text(records: list) -> str:
    return report.build_load_report({}, [], git_ops=report.git_operations(records))


def test_git_records_render_grouped_by_session_then_caller():
    records = [
        _git_record("push", flags="--force", overrides="CLAUDE_ALLOW_FORCE_PUSH", override_first="CLAUDE_ALLOW_FORCE_PUSH"),
        _git_record("commit", flags="-m", caller=("tcs-team:the-developer:build-feature", "a1b2")),
        _git_record("commit", flags="-m"),
        _git_record("stash", action="drop", session="s2"),
    ]

    text = _git_text(records)

    assert (
        "Git operations (4 record(s), grouped by session, then caller):\n"
        "  session s1:\n"
        "    main:\n"
        "      push -- flags: --force; overrides: CLAUDE_ALLOW_FORCE_PUSH (first position)\n"
        "      commit -- flags: -m\n"
        "    tcs-team:the-developer:build-feature a1b2:\n"
        "      commit -- flags: -m\n"
        "  session s2:\n"
        "    main:\n"
        "      stash drop\n"
    ) in text


def test_git_action_is_rendered_only_when_non_empty():
    text = _git_text([_git_record("remote", action="add"), _git_record("remote")])

    assert "      remote add\n" in text
    assert "      remote\n" in text


def test_git_overrides_mark_override_first_and_name_one_set_on_another_clause():
    text = _git_text(
        [
            _git_record("reset", flags="--hard", overrides="CLAUDE_ALLOW_A CLAUDE_ALLOW_B", override_first="CLAUDE_ALLOW_B"),
            _git_record("push", override_first="CLAUDE_ALLOW_C"),
            _git_record("rebase", overrides="CLAUDE_ALLOW_D"),
        ]
    )

    assert "      reset -- flags: --hard; overrides: CLAUDE_ALLOW_A, CLAUDE_ALLOW_B (first position)\n" in text
    assert "      push -- overrides: CLAUDE_ALLOW_C (first position, on another clause)\n" in text
    assert "      rebase -- overrides: CLAUDE_ALLOW_D\n" in text


def test_git_markers_executor_oversize_and_truncated_render_as_is():
    truncated = _git_record("commit", flags="-a -b -c")
    truncated["truncated"] = True

    text = _git_text([_git_record("reset", flags="(executor)"), _git_record("?", flags="(oversize)"), truncated])

    assert "      reset -- flags: (executor)\n" in text
    assert "      ? -- flags: (oversize)\n" in text
    assert "      commit -- flags: -a -b -c [truncated]\n" in text


def test_identical_git_operations_of_one_caller_collapse_with_a_count():
    text = _git_text([_git_record("commit", flags="-m"), _git_record("push"), _git_record("commit", flags="-m")])

    assert "    main:\n      commit -- flags: -m (2 records)\n      push\n" in text
    assert "Git operations (3 record(s)," in text


def test_source_without_git_records_says_none_recorded_and_that_this_is_not_proof():
    """PRD F4 AC5 / 018 F4 AC4: absence of records is never absence of activity."""
    text = _git_text([_skill_record("tcs-issues:issue")])

    git_line = next(line for line in text.splitlines() if line.startswith("Git operations"))
    assert "no git activity was recorded" in git_line
    assert "not proof none happened" in git_line
    assert "record(s)" not in git_line


def test_build_load_report_without_git_ops_omits_the_git_section():
    assert "Git operations" not in report.build_load_report({}, [])


def test_malformed_git_records_are_dropped_without_exception():
    good = _git_record("push")
    bad_records = []
    for field, value in (
        ("subcommand", ["push"]), ("subcommand", ""), ("action", {"a": 1}), ("flags", 3),
        ("overrides", None), ("override_first", ["x"]), ("caller", {"main": 1}), ("caller", "bogus"),
    ):
        record = _git_record("reset")
        record[field] = value
        bad_records.append(record)
    no_subcommand = _git_record("reset")
    del no_subcommand["subcommand"]
    bad_subagent = _git_record("reset", caller=("x", "1"))
    bad_subagent["caller_agent_type"] = ["x"]

    text = _git_text([*bad_records, no_subcommand, bad_subagent, ["not", "a", "dict"], "text", good])

    assert "Git operations (1 record(s), grouped by session, then caller):" in text
    assert "      push\n" in text
    assert "reset" not in text


def test_git_section_never_renders_a_field_outside_the_documented_names():
    record = _git_record("commit", flags="-m")
    record["command"] = "git commit -m SECRET-MESSAGE"
    record["message"] = "SECRET-MESSAGE"
    record["path"] = "/Users/someone/secret.txt"

    text = _git_text([record])

    assert "SECRET" not in text
    assert "/Users/someone" not in text
    assert "      commit -- flags: -m\n" in text


def test_git_subagent_caller_with_empty_type_or_id_says_unknown():
    text = _git_text([_git_record("push", caller=("", "a1")), _git_record("push", caller=("Explore", ""))])

    assert "    (unknown type) a1:\n" in text
    assert "    Explore (unknown id):\n" in text


def test_git_record_with_empty_session_is_grouped_under_no_session():
    text = _git_text([_git_record("push", session="")])

    assert "  session (none recorded):\n" in text


def test_cli_single_source_renders_git_section(tmp_path):
    events = tmp_path / "events.jsonl"
    _write_jsonl(events, [_git_record("push", flags="-u"), _skill_record("tcs-issues:issue")])

    result = _run_report_cli(["--events", str(events), "--repo-root", str(tmp_path), "--home", str(tmp_path / "home")])

    assert result.returncode == 0, result.stderr
    assert "Git operations (1 record(s), grouped by session, then caller):\n  session s1:\n    main:\n      push -- flags: -u\n" in result.stdout


def test_only_kind_git_records_enter_the_git_section():
    """A `dispatch` record also carries `caller: main`; a stray `subcommand`
    on it must not make it a git operation."""
    dispatch = _dispatch_record("Explore")
    dispatch["subcommand"] = "push"

    text = _git_text([dispatch])

    assert "no git activity was recorded" in text
    assert "push" not in text


def test_truncated_marker_requires_the_boolean_true_not_a_truthy_string():
    as_bool = _git_record("commit", flags="-a")
    as_bool["truncated"] = True
    as_string = _git_record("push", flags="-f")
    as_string["truncated"] = "true"

    text = _git_text([as_bool, as_string])

    assert "      commit -- flags: -a [truncated]\n" in text
    assert "      push -- flags: -f\n" in text


# --- background check-ins (spec 030 T2.1, PRD F6, ADR-7) ----------------------
#
# The two check-in hooks write `kind: bg_checkin` records (SDD Data Storage
# Changes); every value is a string. The section counts them; a number field
# that is missing or not a decimal string drops that value from its statistic,
# never the record.

CHECKIN_NONE_LINE = (
    "Background check-ins: none recorded. That is not proof none happened -- "
    "recording may be off or check-ins did not arm."
)
CHECKIN_DURATION_NOTE = (
    "  (a window length is the time to the first stop with nothing running, not the end of the work)"
)
CHECKIN_OVERRIDE_NOTE = "  (refusals are not recorded while CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1 is set)"


def _checkin(event: str, session: str = "s1", **fields: str) -> dict:
    return {
        "ts": "2026-12-28T09:00:00Z", "kind": "bg_checkin", "session": session,
        "repo": "the-custom-startup", "event": event, **fields,
    }


def _armed(step: str, interval_min: str = "15") -> dict:
    return _checkin("armed", step=step, interval_min=interval_min, tasks_shell="1", tasks_subagent="0", tasks_other="0")


def _capped(window_min: str = "240") -> dict:
    return _checkin("capped", tasks_running="2", window_min=window_min)


def _window_end(window_min: str | None, last_step: str = "2", capped: str = "no") -> dict:
    record = _checkin("window_end", last_step=last_step, capped=capped)
    if window_min is not None:
        record["window_min"] = window_min
    return record


def _refused(caller_type: str) -> dict:
    return _checkin("guard_refused", caller_type=caller_type)


def _checkin_text(records: list) -> str:
    return report.build_load_report({}, [], checkins=report.background_checkins(records))


def test_checkin_records_of_all_four_events_render_their_counts():
    """AC-6.1: arms per step, cap hits, window ends with median and longest, refusals per caller."""
    records = [
        _armed("1"), _armed("2"), _armed("1"), _armed("3"), _armed("1"),
        _capped("240"),
        _window_end("30"), _window_end("40"), _window_end("260", capped="yes"),
        _refused("general-purpose"), _refused("unknown"), _refused("general-purpose"),
    ]

    text = _checkin_text(records)

    assert (
        "Background check-ins: 5 arm(s), 1 cap hit(s), 3 window end(s), 3 guard refusal(s)\n"
        "  arms by step: 1: 3, 2: 1, 3: 1\n"
        "  window length (minutes to the first stop with nothing running): median 40, longest 260\n"
        "  guard refusals by caller: general-purpose: 2, unknown: 1\n"
    ) in text


def test_checkin_median_of_an_even_count_keeps_its_half_minute():
    text = _checkin_text([_window_end("30"), _window_end("41")])

    assert "median 35.5, longest 41\n" in text


def test_checkin_steps_sort_numerically_not_as_text():
    text = _checkin_text([_armed("10"), _armed("2"), _armed("1")])

    assert "  arms by step: 1: 1, 2: 1, 10: 1\n" in text


def test_no_checkin_records_render_the_none_recorded_line():
    """AC-6.2: like the report's other sections, absence is stated and not read as proof."""
    text = _checkin_text([_skill_record("tcs-issues:issue")])

    assert CHECKIN_NONE_LINE + "\n" in text
    assert "arm(s)" not in text
    assert CHECKIN_DURATION_NOTE not in text


def test_a_capped_window_that_ends_counts_one_cap_hit():
    """AC-6.3: cap hits come from `capped` records only; `capped=yes` on the end is not counted again."""
    text = _checkin_text([_armed("1"), _capped("240"), _window_end("240", capped="yes")])

    assert "Background check-ins: 1 arm(s), 1 cap hit(s), 1 window end(s), 0 guard refusal(s)\n" in text


def test_a_window_end_with_capped_yes_but_no_capped_record_counts_no_cap_hit():
    text = _checkin_text([_window_end("240", capped="yes")])

    assert "0 cap hit(s), 1 window end(s)" in text


def test_checkin_section_states_both_notes():
    """AC-6.4: what a window length means, and that the override is not recorded."""
    text = _checkin_text([_window_end("30"), _refused("Explore")])

    assert CHECKIN_DURATION_NOTE + "\n" + CHECKIN_OVERRIDE_NOTE + "\n" in text


def test_a_window_end_without_any_armed_record_still_counts():
    """AC-6.5: older records rotated away leave orphan window ends; they count and nothing fails."""
    text = _checkin_text([_window_end("55")])

    assert "Background check-ins: 0 arm(s), 0 cap hit(s), 1 window end(s), 0 guard refusal(s)\n" in text
    assert "median 55, longest 55\n" in text
    assert "arms by step" not in text


def test_non_numeric_or_missing_numbers_drop_the_value_not_the_record():
    """AC-6.5 / SDD counting rules: an int guard like `_parse_bytes`, never a crash or a silent zero."""
    records = [
        _armed("1"), _armed("two"), _armed("-1"), _armed(" 3"),
        _window_end("20"), _window_end("abc"), _window_end(None), _window_end("1.5"), _window_end("true"),
    ]
    bad_type = _window_end("20")
    bad_type["window_min"] = 900
    no_step = _armed("1")
    del no_step["step"]

    text = _checkin_text([*records, bad_type, no_step])

    assert "Background check-ins: 5 arm(s), 0 cap hit(s), 6 window end(s), 0 guard refusal(s)\n" in text
    assert "  arms by step: 1: 1\n" in text
    assert "median 20, longest 20\n" in text
    assert "900" not in text


def test_an_oversized_number_drops_the_value_and_the_report_still_renders():
    """AC-6.5: a digit string past Python's int-string limit (4300) must not crash the report."""
    huge = "9" * 5000

    text = _checkin_text([_armed(huge), _armed("1"), _window_end(huge), _window_end("20")])

    assert "Background check-ins: 2 arm(s), 0 cap hit(s), 2 window end(s), 0 guard refusal(s)\n" in text
    assert "  arms by step: 1: 1\n" in text
    assert "median 20, longest 20\n" in text
    assert "9999999999" not in text


def test_caller_allow_list_matches_the_subagent_guard():
    """The report's caller allow-list mirrors subagent_bg_guard.sh; drift must fail here."""
    guard = (REPO_ROOT / "plugins" / "tcs-helper" / "scripts" / "subagent_bg_guard.sh").read_text()

    assert report._CHECKIN_CALLER_RE.pattern == r"[A-Za-z0-9_:.-]{1,64}"
    assert "*[!A-Za-z0-9_:.-]*" in guard
    assert '"${#agent_kind}" -le 64' in guard


def test_window_ends_without_any_window_min_omit_the_length_line():
    text = _checkin_text([_window_end(None), _window_end("x")])

    assert "2 window end(s)" in text
    assert "window length (minutes" not in text


def test_only_kind_bg_checkin_records_are_counted():
    impostor = _armed("1")
    impostor["kind"] = "git"
    unknown_event = _checkin("fired", step="1")
    not_a_string = _checkin("armed", step="1")
    not_a_string["event"] = ["armed"]

    text = _checkin_text([impostor, unknown_event, not_a_string, "text", ["armed"], None])

    assert CHECKIN_NONE_LINE in text


def test_checkin_section_never_renders_a_field_outside_the_data_table():
    armed = _armed("1")
    armed["command"] = "sleep 600 # SECRET-COMMAND"
    armed["path"] = "/Users/someone/secret.txt"
    refused = _refused("Explore")
    refused["agent_id"] = "SECRET-AGENT-ID"

    text = _checkin_text([armed, refused])

    assert "SECRET" not in text
    assert "/Users/someone" not in text
    assert "  guard refusals by caller: Explore: 1\n" in text


def test_a_caller_type_outside_the_guard_allow_list_renders_as_unknown():
    """The guard writes only `[A-Za-z0-9_:.-]{1,64}` or `unknown`; anything else is not rendered raw."""
    no_caller = _refused("Explore")
    del no_caller["caller_type"]

    text = _checkin_text([_refused("evil type\nINJECTED"), _refused(""), _refused("x" * 65), no_caller, _refused("Explore")])

    assert "INJECTED" not in text
    assert "x" * 65 not in text
    assert "  guard refusals by caller: unknown: 4, Explore: 1\n" in text


def test_checkin_section_sits_after_git_operations_and_before_hook_durations():
    text = report.build_load_report(
        {}, [],
        git_ops=report.git_operations([]),
        checkins=report.background_checkins([]),
        hooks=report.hook_duration_stats([]),
    )

    git_at = text.index("Git operations")
    checkin_at = text.index("Background check-ins")
    hooks_at = text.index("Hook timing: NOT INSTALLED")
    assert git_at < checkin_at < hooks_at


def test_build_load_report_without_checkins_omits_the_section():
    assert "Background check-ins" not in report.build_load_report({}, [])


def test_cli_single_source_renders_checkin_section(tmp_path):
    events = tmp_path / "events.jsonl"
    _write_jsonl(events, [_armed("1"), _window_end("12"), _skill_record("tcs-issues:issue")])

    result = _run_report_cli(["--events", str(events), "--repo-root", str(tmp_path), "--home", str(tmp_path / "home")])

    assert result.returncode == 0, result.stderr
    assert "Background check-ins: 1 arm(s), 0 cap hit(s), 1 window end(s), 0 guard refusal(s)\n" in result.stdout
    assert "  arms by step: 1: 1\n" in result.stdout


def test_source_report_renders_checkin_section(tmp_path):
    repo_root = tmp_path / "repo"
    home = tmp_path / "home"
    repo_root.mkdir()
    home.mkdir()
    _write_source_events(repo_root, home, [_capped("240"), _refused("Explore")])
    source = sources.Source(label="repo-a", repo_root=repo_root, homes=[sources.HomeStatus(home=home, state=sources.RECORDING)])

    text, _ = report._build_source_report(source, DENIALS_NOW, DENIALS_PERIOD)

    assert "Background check-ins: 0 arm(s), 1 cap hit(s), 0 window end(s), 1 guard refusal(s)\n" in text

# --- scope as a dimension of one path (#262) ---------------------------------
#
# Outside-repo paths redact to their basename (R-3), so User ~/.claude/CLAUDE.md
# and Project CLAUDE.md both arrive as "CLAUDE.md". The key shape stays bare
# path (see the spec-019 T3.1 note above); each entry tallies its scopes, and
# the load report splits a path that loaded under more than one scope.


def _scoped(path: str, reason: str, scope: str | None) -> dict:
    record = _instruction(path, reason)
    if scope is None:
        record.pop("scope")
    else:
        record["scope"] = scope
    return record


def _scoped_stats(tmp_path, records):
    events = tmp_path / "events.jsonl"
    _write_jsonl(events, records)
    parsed, _ = report.read_events(events)
    return report.instruction_stats(parsed)


def test_instruction_stats_tallies_each_scope_of_one_path(tmp_path):
    stats = _scoped_stats(tmp_path, [
        _scoped("CLAUDE.md", "session_start", "User"),
        _scoped("CLAUDE.md", "session_start", "Project"),
        _scoped("CLAUDE.md", "compact", "Project"),
    ])
    entry = stats["CLAUDE.md"]
    assert entry.load_count == 3
    assert {s: e.load_count for s, e in entry.scope_stats.items()} == {"User": 1, "Project": 2}
    assert entry.scope_stats["Project"].reason_counts == {"session_start": 1, "compact": 1}


def test_load_report_splits_a_path_loaded_under_two_scopes(tmp_path):
    stats = _scoped_stats(tmp_path, [
        _scoped("CLAUDE.md", "session_start", "User"),
        _scoped("CLAUDE.md", "session_start", "Project"),
        _scoped("CLAUDE.md", "compact", "Project"),
    ])
    text = report.build_load_report(stats, [])
    assert "  CLAUDE.md [Project]: 2 load(s) [always] (compact=1, session_start=1)" in text
    assert "  CLAUDE.md [User]: 1 load(s) [always] (session_start=1)" in text
    assert "CLAUDE.md: 3 load(s)" not in text


def test_load_report_keeps_one_line_for_a_single_scope(tmp_path):
    stats = _scoped_stats(tmp_path, [
        _scoped("docs/ai/memory/active.md", "include", "Project"),
        _scoped("docs/ai/memory/active.md", "include", "Project"),
    ])
    text = report.build_load_report(stats, [])
    assert "  docs/ai/memory/active.md: 2 load(s) [conditional] (include=2)" in text
    assert "[Project]" not in text


def test_load_report_names_unscoped_loads_when_splitting(tmp_path):
    stats = _scoped_stats(tmp_path, [
        _scoped("CLAUDE.md", "session_start", "User"),
        _scoped("CLAUDE.md", "session_start", None),
    ])
    text = report.build_load_report(stats, [])
    assert "  CLAUDE.md [User]: 1 load(s)" in text
    assert "  CLAUDE.md [unknown scope]: 1 load(s)" in text


# ---------------------------------------------------------------------------
# spec-024 T3.1: the denials section, per source, after the existing section.
# Transcripts live under tmp_path homes only -- never a real ~/.claude.
# ---------------------------------------------------------------------------

DENIALS_NOW = datetime(2026, 11, 26, 15, 30, tzinfo=timezone.utc)
DENIALS_PERIOD = denials.period_from_args(None, None, DENIALS_NOW)
DENY_TEXT = "PreToolUse:Bash hook error: tcs-git-helpers DENIED: 1 rule(s) matched\n  - [{rule}] explanation"


def _denials_transcript(home: Path, cwd: Path, entries: list[tuple[str, str]], ts: str, name: str = "s1") -> None:
    """One session transcript under `home`'s project dir for `cwd`: a Bash
    tool_use plus an error tool_result per `(tool_use_id, text)`."""
    project = home / ".claude" / "projects" / denials._encode(cwd)
    project.mkdir(parents=True, exist_ok=True)
    lines = []
    for tool_use_id, text in entries:
        lines.append({"type": "assistant", "timestamp": ts, "sessionId": name,
                      "message": {"content": [{"type": "tool_use", "id": tool_use_id, "name": "Bash",
                                               "input": {"command": "git reset --hard SENTINEL_CMD"}}]}})
        lines.append({"type": "user", "timestamp": ts, "sessionId": name, "cwd": str(cwd),
                      "version": "2.1.320", "isSidechain": False,
                      "message": {"content": [{"type": "tool_result", "tool_use_id": tool_use_id,
                                               "content": text, "is_error": True}]}})
    (project / f"{name}.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")


def _denials_source(tmp_path: Path, name: str, enabled: bool, homes: list[Path] | None = None) -> sources.Source:
    root = tmp_path / name
    root.mkdir(exist_ok=True)
    homes = homes or [tmp_path / f"{name}-home"]
    for home in homes:
        home.mkdir(exist_ok=True)
    statuses = [sources.HomeStatus(home=home, state=sources.NOT_YET_RECORDING) for home in homes]
    return sources.Source(label=name, repo_root=root, homes=statuses, denials=enabled)


def _denials_part(text: str) -> str:
    return text[text.index("Denials"):]


def test_denials_enabled_source_section_ends_with_the_denials_lines(tmp_path):
    source = _denials_source(tmp_path, "app", enabled=True)
    _denials_transcript(source.homes[0].home, source.repo_root, [("t1", DENY_TEXT.format(rule="RESET_HARD"))],
                        "2026-11-20T10:00:00Z")

    text, _ = report._build_source_report(source, DENIALS_NOW, DENIALS_PERIOD)

    tail = _denials_part(text)
    assert tail.startswith("Denials (2026-10-29 .. 2026-11-26, 28 days; transcripts: 1 file(s) read")
    assert "RESET_HARD" in tail
    assert text.index("Hook timing") < text.index("Denials")
    assert text.endswith("\n") and not text.endswith("\n\n")


def test_denials_disabled_source_section_ends_with_the_not_enabled_lines(tmp_path):
    source = _denials_source(tmp_path, "app", enabled=False)

    text, _ = report._build_source_report(source, DENIALS_NOW, DENIALS_PERIOD)

    assert _denials_part(text) == "\n".join(denials.render_not_enabled("app"))


def test_denials_two_sources_each_carry_only_their_own_counts_and_no_total(tmp_path):
    first = _denials_source(tmp_path, "one", enabled=True)
    second = _denials_source(tmp_path, "two", enabled=True)
    _denials_transcript(first.homes[0].home, first.repo_root,
                        [("t1", DENY_TEXT.format(rule="RESET_HARD")), ("t2", DENY_TEXT.format(rule="RESET_HARD"))],
                        "2026-11-20T10:00:00Z")
    _denials_transcript(second.homes[0].home, second.repo_root, [("t9", DENY_TEXT.format(rule="CLEAN_FORCE"))],
                        "2026-11-21T10:00:00Z")

    text, _ = report.build_multi_source_report([first, second], DENIALS_NOW, DENIALS_PERIOD)

    section_one, section_two = text.split("=== two ===")
    assert "RESET_HARD" in section_one and "CLEAN_FORCE" not in section_one
    assert "CLEAN_FORCE" in section_two and "RESET_HARD" not in section_two
    assert "(main 2, subagent 0)" in section_one and "(main 1, subagent 0)" in section_two
    assert "(main 3" not in text
    assert text.count("Denials (") == 2


def test_denials_section_joints_have_one_blank_line(tmp_path):
    first = _denials_source(tmp_path, "one", enabled=True)
    second = _denials_source(tmp_path, "two", enabled=False)

    text, _ = report.build_multi_source_report([first, second], DENIALS_NOW, DENIALS_PERIOD)

    # Only the joints this section adds: build_load_report's own git/hook
    # spacing is pinned by the --events golden fixture and stays as it is.
    assert "\n\n\n=== two ===" not in text and "\n\n=== two ===" in text
    assert "\n\n\nDenials" not in text and text.count("\n\nDenials") == 2
    assert text.endswith("\n") and not text.endswith("\n\n")


def test_denials_worktree_session_counts_for_the_configured_repo_root(tmp_path):
    source = _denials_source(tmp_path, "app", enabled=True)
    worktree = source.repo_root / ".claude" / "worktrees" / "w1"
    _denials_transcript(source.homes[0].home, worktree, [("t1", DENY_TEXT.format(rule="RESET_HARD"))],
                        "2026-11-20T10:00:00Z")

    text, _ = report._build_source_report(source, DENIALS_NOW, DENIALS_PERIOD)

    assert "transcripts: 1 file(s) read" in text
    assert "RESET_HARD" in text and "(main 1, subagent 0)" in text


def test_denials_home_reached_twice_is_read_once(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    alias = tmp_path / "home-alias"
    alias.symlink_to(home, target_is_directory=True)
    source = _denials_source(tmp_path, "app", enabled=True, homes=[home, alias])
    _denials_transcript(home, source.repo_root, [("t1", DENY_TEXT.format(rule="RESET_HARD"))],
                        "2026-11-20T10:00:00Z")

    text, _ = report._build_source_report(source, DENIALS_NOW, DENIALS_PERIOD)

    assert "transcripts: 1 file(s) read" in text
    assert "(main 1, subagent 0)" in text


def _forbid_reads_under(monkeypatch, forbidden: Path) -> None:
    """Make every listing, stat, glob or open under `forbidden` raise (filesystem boundary)."""
    prefix = str(forbidden)

    def guard(original):
        def wrapper(self, *args, **kwargs):
            if str(self).startswith(prefix):
                raise AssertionError(f"disabled source's transcripts touched: {self}")
            return original(self, *args, **kwargs)
        return wrapper

    for name in ("iterdir", "glob", "rglob", "open", "stat", "is_dir", "exists", "read_text"):
        monkeypatch.setattr(Path, name, guard(getattr(Path, name)))
    original_scandir = os.scandir

    def scandir(path="."):
        if str(path).startswith(prefix):
            raise AssertionError(f"disabled source's transcripts touched: {path}")
        return original_scandir(path)

    monkeypatch.setattr(os, "scandir", scandir)


def test_denials_disabled_source_never_opens_its_transcript_dir(tmp_path, monkeypatch):
    disabled = _denials_source(tmp_path, "off", enabled=False)
    enabled = _denials_source(tmp_path, "on", enabled=True)
    _denials_transcript(disabled.homes[0].home, disabled.repo_root, [("t1", DENY_TEXT.format(rule="RESET_HARD"))],
                        "2026-11-20T10:00:00Z")
    _denials_transcript(enabled.homes[0].home, enabled.repo_root, [("t2", DENY_TEXT.format(rule="CLEAN_FORCE"))],
                        "2026-11-20T10:00:00Z")
    _forbid_reads_under(monkeypatch, disabled.homes[0].home / ".claude" / "projects")

    text, _ = report.build_multi_source_report([disabled, enabled], DENIALS_NOW, DENIALS_PERIOD)

    assert 'Denials: not enabled for source "off"' in text
    assert "CLEAN_FORCE" in text and "RESET_HARD" not in text


def test_denials_default_period_is_the_last_28_days(tmp_path):
    source = _denials_source(tmp_path, "app", enabled=False)
    enabled = _denials_source(tmp_path, "on", enabled=True)

    text, _ = report.build_multi_source_report([source, enabled], DENIALS_NOW)

    assert "Denials (2026-10-29 .. 2026-11-26, 28 days)" in text


# --- main(): the CLI options ------------------------------------------------


def _denials_cli_tree(tmp_path: Path, ts: str) -> tuple[Path, Path]:
    """A shipping repo whose config lists one enabled and one disabled source."""
    shipping = tmp_path / "shipping"
    (shipping / ".claude").mkdir(parents=True)
    on = _denials_source(tmp_path, "on", enabled=True)
    off = _denials_source(tmp_path, "off", enabled=False)
    sentinel = DENY_TEXT.format(rule="RESET_HARD") + " SENTINEL_RULE_TEXT /secret/SENTINEL_PATH"
    _denials_transcript(on.homes[0].home, on.repo_root, [("t1", sentinel)], ts)
    (shipping / ".claude" / sources.CONFIG_FILENAME).write_text(
        f'[[source]]\nlabel = "on"\nrepo_root = "{on.repo_root}"\nhomes = ["{on.homes[0].home}"]\ndenials = true\n\n'
        f'[[source]]\nlabel = "off"\nrepo_root = "{off.repo_root}"\nhomes = ["{off.homes[0].home}"]\n',
        encoding="utf-8",
    )
    return shipping, tmp_path / "unused-home"


def _recent_ts() -> str:
    return (datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=1)).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def _run_main(capsys, argv: list[str]) -> str:
    assert report.main(argv) == 0
    return capsys.readouterr().out


def test_denials_cli_end_to_end_places_sections_and_leaks_no_transcript_text(tmp_path, capsys):
    shipping, home = _denials_cli_tree(tmp_path, _recent_ts())

    out = _run_main(capsys, ["--repo-root", str(shipping), "--home", str(home)])

    section_on, section_off = out.split("=== off ===")
    assert "RESET_HARD" in section_on and "transcripts: 1 file(s) read" in section_on
    assert 'Denials: not enabled for source "off"' in section_off
    assert out.index('Denials: not enabled for source "off"') < out.index("=== Firing coverage")
    for sentinel in ("SENTINEL_RULE_TEXT", "SENTINEL_PATH", "SENTINEL_CMD", "explanation"):
        assert sentinel not in out
    for joint in ("\n\n\nDenials", "\n\n\n=== off ===", "\n\n\n=== Firing coverage"):
        assert joint not in out


def test_denials_cli_weeks_option_changes_the_printed_period(tmp_path, capsys):
    shipping, home = _denials_cli_tree(tmp_path, _recent_ts())
    start = denials.week_start(datetime.now(timezone.utc)) - timedelta(weeks=1)

    out = _run_main(capsys, ["--repo-root", str(shipping), "--home", str(home), "--denials-weeks", "2"])

    assert f"Denials ({start:%Y-%m-%d} .. " in out


def test_denials_cli_since_option_changes_the_printed_period(tmp_path, capsys):
    shipping, home = _denials_cli_tree(tmp_path, _recent_ts())

    out = _run_main(capsys, ["--repo-root", str(shipping), "--home", str(home), "--denials-since", "2026-11-01"])

    assert "Denials (2026-11-01 .. " in out


@pytest.mark.parametrize("options", [
    ["--denials-weeks", "0"],
    ["--denials-weeks", "two"],
    ["--denials-since", "2026-13-01"],
    ["--denials-since", "26-11-01"],
    ["--denials-since", "2999-01-01"],
    ["--denials-weeks", "2", "--denials-since", "2026-11-01"],
])
def test_denials_cli_bad_or_combined_options_exit_before_any_source_is_read(tmp_path, monkeypatch, capsys, options):
    shipping, home = _denials_cli_tree(tmp_path, _recent_ts())

    def no_load(*_args, **_kwargs):
        raise AssertionError("a source was read")

    monkeypatch.setattr(sources, "load_sources", no_load)
    monkeypatch.setattr(report, "_print_single_record_report", no_load)

    with pytest.raises(SystemExit) as exc:
        report.main(["--repo-root", str(shipping), "--home", str(home), *options])

    assert exc.value.code == 2
    assert "denials" in capsys.readouterr().err


def test_denials_cli_events_path_carries_no_denials_section(tmp_path, capsys):
    shipping, home = _denials_cli_tree(tmp_path, _recent_ts())
    events = tmp_path / "events.jsonl"
    _write_jsonl(events, [_instruction("a.md", "session_start")])

    out = _run_main(capsys, ["--events", str(events), "--repo-root", str(shipping), "--home", str(home)])

    assert "Denials" not in out

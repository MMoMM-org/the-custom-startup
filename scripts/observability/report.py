#!/usr/bin/env python3
"""scripts/observability/report.py -- offline analysis over the observability record.

Spec 018 (observability of what loads and fires), phase 3. T3.1 turned the
JSONL record `logwrite.sh` and its adapters write into PRD F4's answers --
which instruction files loaded, how often, under which reasons, and which
configured files never did (SDD-AC-13). T3.2 adds this file's honesty
layer: the always-loaded layer's measured byte cost, separate from
conditional loads (SDD-AC-14), and reporting the recording state itself --
never a load figure -- when the record is empty, has no `kind: state`
probe, or is stale (SDD-AC-15). T3.3 adds the second join PRD F8 needs:
coverage of the shipped skill/agent inventory against what actually fired,
naming the unused entries rather than treating an unfired one as missing
(SDD-AC-18). T3.4 adds the report-side half of SDD-AC-17: wrapper-sourced
hook durations, each traceable to the one hook invocation that produced it
via `scope_note: single` -- a `batch`-scoped or unscoped record is counted
but never rendered as if it were one hook's own duration (ADR-7), and no
`kind: hook` record at all reports hook timing as not installed, never as
zero hooks.

spec-019 T3.3 adds a second, independent dimension on top of all of the
above: several SOURCES (repositories, each possibly recorded from more than
one `home`), read via `sources.py`'s locations config, rendered as one
section per source rather than merged into one pooled analysis -- ADR-7,
because recording status and byte accounting both collapse to a single
misleading winner across a merged stream (see `build_multi_source_report`
below). `--events <path>` keeps meaning exactly what it always has: this one
record, config never consulted (SDD/Interface Specifications).

ADR-6: this file is Python, pytest-covered, and runs offline -- nowhere near
the hook path, so the sub-millisecond budget (CON-7) does not apply here.
Every function below is pure over the paths and records it is handed: no
global state, no reliance on a real `$HOME` or a live session, so the whole
module is importable and unit-testable without one (tests/test_observability_report.py).

Three phase-2 findings this reader must respect (SDD/Application Data Models):

  1. `bytes` is written as a quoted string ("2048"), never a bare JSON number
     -- out of scope for T3.1, closed by T3.2's `_parse_bytes`/`byte_accounting`
     below, which cast on read (the SDD's chosen fix) and treat an absent
     or non-numeric `bytes` as unmeasurable, never as zero.
  2. `reason` can be an empty string. T2.1 deliberately removed a fabricated
     `session_start` default for a payload missing `load_reason`, because
     defaulting would make a real anomaly permanently indistinguishable from
     a genuine session-start load once it reaches this file. An empty (or
     absent) `reason` is therefore counted as UNKNOWN here, never folded
     into any named reason's count.
  3. A record with no usable `path` is never written upstream at all. This
     reader does not need to re-filter for that itself, but treats `path`
     as optional defensively rather than assuming every record it reads was
     necessarily well-formed.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, NamedTuple, Sequence

import denials  # spec-024 T3.1: the denials section per source; one-way import, like sources below.
import sources  # spec-019 T3.3: one-way import only -- sources.py's own module docstring explains why it can never import this module back (a real circular import, not style debt).

# The five verified `load_reason` values (SDD/Application Data Models).
# `session_start` and `compact` are the always-loaded layer -- they cost on
# every session. The other three fire because something specific triggered
# them.
ALWAYS_LOADED_REASONS = frozenset({"session_start", "compact"})
CONDITIONAL_REASONS = frozenset({"nested_traversal", "include", "path_glob_match"})


@dataclass
class InstructionFileStats:
    """Per-file tally: how often it loaded, and under which reasons.

    `reason_counts` holds only named (non-empty) reasons -- an empty or
    missing `reason` increments `unknown_count` instead and is never folded
    in here (T2.1 finding, see module docstring point 2).

    `scope_stats` holds the same tally per record `scope` (#262): outside-repo
    paths redact to their basename, so a User and a Project file can share
    one `path`. A record without a scope is tallied under `""`.
    """

    path: str
    load_count: int = 0
    reason_counts: dict[str, int] = field(default_factory=dict)
    unknown_count: int = 0
    scope_stats: dict[str, "InstructionFileStats"] = field(default_factory=dict)

    def record(self, reason: str | None, scope: str | None = None) -> None:
        key = scope if isinstance(scope, str) else ""
        self.scope_stats.setdefault(key, InstructionFileStats(path=self.path))._tally(reason)
        self._tally(reason)

    def _tally(self, reason: str | None) -> None:
        self.load_count += 1
        if isinstance(reason, str) and reason:
            self.reason_counts[reason] = self.reason_counts.get(reason, 0) + 1
        else:
            self.unknown_count += 1

    @property
    def always_loaded(self) -> bool:
        """True if this file was observed loading at session_start or compact."""
        return bool(set(self.reason_counts) & ALWAYS_LOADED_REASONS)

    @property
    def conditionally_loaded(self) -> bool:
        """True if this file was observed loading for a triggered reason.

        Independent of `always_loaded` -- a file can be both (loaded eagerly
        AND also re-triggered by a glob match, say), and both flags are true
        at once in that case. Classification is on the reasons actually
        observed, never a single label that would hide one or the other.
        """
        return bool(set(self.reason_counts) & CONDITIONAL_REASONS)


# ---------------------------------------------------------------------------
# Reading the record: the rotation chain, as one logical file.
# ---------------------------------------------------------------------------


def rotation_chain(base_path: Path) -> list[Path]:
    """The generations of a rotated log, oldest first, skipping absent ones.

    SDD/Data Storage Changes: rotation runs `.jsonl -> .1 -> .2 -> .3`, with
    `.3` the oldest surviving generation and no `.4` ever created. Reading
    the chain "as one logical record without double-counting" means: `.3`,
    then `.2`, then `.1`, then the base file -- each read exactly once, in
    chronological order. A generation that does not exist is simply skipped,
    not an error.
    """
    ordered = [base_path.with_name(base_path.name + suffix) for suffix in (".3", ".2", ".1")]
    ordered.append(base_path)
    return [p for p in ordered if p.is_file()]


def read_events(base_path: Path) -> tuple[list[dict], int]:
    """Read every generation of the rotated log as one logical stream.

    Returns `(records, unparseable_line_count)`. CON-10 / the SDD's error
    handling: reads with `errors="replace"` and counts -- rather than
    raises on -- a line `json.loads` cannot parse. A silently-dropped line
    is exactly the failure mode this whole spec exists to prevent, so the
    count is returned rather than swallowed.
    """
    records: list[dict] = []
    unparseable = 0
    for path in rotation_chain(base_path):
        text = path.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                unparseable += 1
    return records, unparseable


# ---------------------------------------------------------------------------
# The load report: per-file counts and reasons.
# ---------------------------------------------------------------------------


def _render_instruction_line(label: str, entry: InstructionFileStats) -> str:
    """One load-report line: count, layer and reasons for `label`."""
    reason_parts = [f"{r}={c}" for r, c in sorted(entry.reason_counts.items())]
    if entry.unknown_count:
        reason_parts.append(f"unknown={entry.unknown_count}")
    reasons = ", ".join(reason_parts) if reason_parts else "no reason recorded"
    if entry.always_loaded and entry.conditionally_loaded:
        layer = "always+conditional"
    elif entry.always_loaded:
        layer = "always"
    elif entry.conditionally_loaded:
        layer = "conditional"
    else:
        layer = "unknown"
    return f"  {label}: {entry.load_count} load(s) [{layer}] ({reasons})"


def instruction_stats(records: Iterable[dict]) -> dict[str, InstructionFileStats]:
    """Group `kind: instruction` records by path, counting loads and reasons.

    Ignores every other `kind` (skill, agent, hook, state) without choking
    on it. A record with no usable `path` is defensively skipped rather
    than assumed impossible -- see module docstring point 3.
    """
    stats: dict[str, InstructionFileStats] = {}
    for rec in records:
        if rec.get("kind") != "instruction":
            continue
        path = rec.get("path")
        if not path:
            continue
        entry = stats.setdefault(path, InstructionFileStats(path=path))
        entry.record(rec.get("reason"), rec.get("scope"))
    return stats


def instruction_stats_by_repo(records: Iterable[dict]) -> dict[str | None, dict[str, InstructionFileStats]]:
    """Group `kind: instruction` records by `(repo, path)`, per repository.

    spec-019 T3.1 (SDD-AC-19, ADR-7): `instruction_stats` above keys on bare
    path alone, so a file of the same name in two repositories silently
    merges into one entry -- the naive-merge defect ADR-7 calls out.
    Rather than change `instruction_stats` (~20 pre-existing tests index its
    result by bare path string, and `never_loaded()`/`build_load_report()`
    both consume that exact `dict[str, InstructionFileStats]` shape), this
    is a parallel function: outer key is the repo, inner dict is EXACTLY
    `instruction_stats`'s own shape, grouped internally on `(repo, path)` so
    the two repos' records never collide. Because each inner dict already
    matches what `never_loaded()`/`build_load_report()` expect, a later task
    can hand one straight through with no adaptation.

    The unknown bucket is keyed on Python `None`, never a string like
    `"unknown"` -- `repo` is an environment-controlled, unconstrained
    directory basename (a clone genuinely named "unknown" is not far-
    fetched), and a JSON-decoded string can never equal `None`, so `None` is
    the only key that cannot collide with a real repo name. A record with an
    empty `repo`, one with the `repo` key entirely absent, and one with a
    non-string `repo` (a corrupted record) all land in this same bucket --
    the same unification `InstructionFileStats.record()` already applies to
    `reason` via the identical `isinstance` guard (report.py:79-84),
    applied here to `repo` instead. Rendering `None` as a human label is a
    later task's job, not this function's.
    """
    by_repo: dict[str | None, dict[str, InstructionFileStats]] = {}
    for rec in records:
        if rec.get("kind") != "instruction":
            continue
        path = rec.get("path")
        if not path:
            continue
        repo = rec.get("repo")
        repo_key = repo if isinstance(repo, str) and repo else None
        stats = by_repo.setdefault(repo_key, {})
        entry = stats.setdefault(path, InstructionFileStats(path=path))
        entry.record(rec.get("reason"), rec.get("scope"))
    return by_repo


def never_loaded(inventory: Iterable[str], stats: dict[str, InstructionFileStats]) -> list[str]:
    """Configured instruction files with no load record at all, sorted.

    The denominator is the instruction inventory (SDD/The two inventories);
    the numerator is whatever the hook actually recorded. A hook supplies
    only the numerator, so "never loaded" is a set difference against a
    denominator this reader is handed, not something it can infer alone.
    """
    return sorted(set(inventory) - set(stats.keys()))


# ---------------------------------------------------------------------------
# Byte accounting: the always-loaded layer's cost, separate from conditional
# loads (T3.2, SDD-AC-14).
# ---------------------------------------------------------------------------


def _parse_bytes(value: object) -> int | None:
    """Cast a record's `bytes` field to `int`, or `None` when it cannot be.

    The SDD deliberately left `bytes` a quoted string in the record shape
    ("(b) `report.py` casts on read -- no change to this shape at all") --
    so this is the one place that cast happens. `None` covers both typing
    traps this task exists to catch: the key is ABSENT (T2.1: the file
    could not be stat'ed) and the key is PRESENT but not a valid integer (a
    producer bug). Both are "unmeasurable", never a silent zero -- callers
    must exclude a `None` from any total rather than adding it in.

    `bool` is checked and rejected before the `int()` cast: `bool` is a
    subtype of `int` in Python, so `int(True) == 1` and `int(False) == 0`
    both succeed silently. A mis-serialized `"bytes": false` is exactly the
    "present but not a valid integer" producer bug above, and must be
    unmeasurable -- never a measured zero (or worse, a measured one).
    """
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class ByteAccounting(NamedTuple):
    """The measured byte cost of the always-loaded layer, separate from
    conditional loads (SDD-AC-14), plus what could not be measured at all.

    Attribution is per LOAD EVENT (per record), not per file: each `kind:
    instruction` record's own `bytes` reading is counted toward exactly one
    of `always_loaded_bytes` / `conditional_bytes` / `unknown_reason_bytes`,
    chosen by THAT record's own `reason` -- never toward more than one
    bucket, and never dropped. A file that shows up as both always-loaded
    and conditional overall (loaded eagerly at session start, and also
    re-triggered later by a glob match -- `InstructionFileStats.always_loaded`
    and `.conditionally_loaded` can both be true for one path) is not a
    double-counting hazard under this rule: the ambiguity lives at the
    per-file summary level, but each individual load event still carries
    exactly one reason, so its own bytes land in exactly one bucket.

    `unknown_reason_bytes` exists so a record with an empty/missing/non-string
    `reason` (T2.1's "unknown" reason, module docstring point 2) still has
    its measurable bytes accounted for somewhere, rather than silently
    disappearing because they could not be classified into a layer.

    `unmeasurable_count` is the number of `kind: instruction` records whose
    `bytes` could not be cast to `int` at all (absent, or present but not
    numeric) -- see `_parse_bytes`. These contribute to NONE of the byte
    totals above; counting them as zero would be exactly the dishonesty
    SDD-AC-14/-15 exist to prevent.
    """

    always_loaded_bytes: int
    conditional_bytes: int
    unknown_reason_bytes: int
    unmeasurable_count: int


def byte_accounting(records: Iterable[dict]) -> ByteAccounting:
    """Sum `kind: instruction` records' `bytes` into the buckets above.

    Ignores every other `kind`, the same way `instruction_stats` does.
    """
    always_loaded_bytes = 0
    conditional_bytes = 0
    unknown_reason_bytes = 0
    unmeasurable_count = 0

    for rec in records:
        if rec.get("kind") != "instruction":
            continue
        size = _parse_bytes(rec.get("bytes"))
        if size is None:
            unmeasurable_count += 1
            continue
        reason = rec.get("reason")
        if isinstance(reason, str) and reason in ALWAYS_LOADED_REASONS:
            always_loaded_bytes += size
        elif isinstance(reason, str) and reason in CONDITIONAL_REASONS:
            conditional_bytes += size
        else:
            unknown_reason_bytes += size

    return ByteAccounting(
        always_loaded_bytes=always_loaded_bytes,
        conditional_bytes=conditional_bytes,
        unknown_reason_bytes=unknown_reason_bytes,
        unmeasurable_count=unmeasurable_count,
    )


# ---------------------------------------------------------------------------
# The honesty rule: report the recording state, not a load figure, when the
# record is empty or stale (T3.2, SDD-AC-15, Quality Requirements/Honesty).
# ---------------------------------------------------------------------------

# `ts` is UTC RFC3339 at second precision (e.g. "2026-09-06T16:43:28Z"),
# per the SDD's Application Data Models. `datetime.fromisoformat` before
# Python 3.11 rejects the trailing "Z", so this parses explicitly rather
# than assuming a runtime new enough to accept it.
_TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

# How old the newest record in the whole log may be before this report calls
# it stale relative to `now` -- SDD-AC-15's "a record whose newest entry is
# older than the current session." The SDD does not pin a value. Six hours
# is chosen as a deliberately generous upper bound on a single interactive
# session's length: long enough that a genuinely active session's own
# writes will always fall inside it, short enough that a log left over from
# a previous day is reliably caught. Stated here, and in the report output,
# rather than left as an unexplained magic number.
STALE_THRESHOLD_SECONDS = 6 * 60 * 60


def _parse_ts(value: object) -> datetime | None:
    """Parse a record's `ts` field, or `None` if it is missing or malformed.

    Malformed input must never crash the report -- an unparseable `ts` is
    simply excluded from `newest_ts`'s comparison, the same posture as an
    unmeasurable `bytes` value above.
    """
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value, _TS_FORMAT).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def newest_ts(records: Iterable[dict]) -> str | None:
    """The latest `ts` value across ALL records, regardless of `kind`, as
    the original string (not the parsed `datetime`) -- or `None` if no
    record carries a parseable one.

    Computed by explicit comparison rather than assumed from read order:
    `read_events` reads generations oldest-first and appends lines in
    file order, so records are USUALLY chronological, but "the newest
    entry" should not silently depend on that ordering holding for every
    caller of this function.
    """
    best: datetime | None = None
    best_raw: str | None = None
    for rec in records:
        parsed = _parse_ts(rec.get("ts"))
        if parsed is not None and (best is None or parsed > best):
            best = parsed
            best_raw = rec.get("ts")
    return best_raw


def latest_state_record(records: Sequence[dict]) -> dict | None:
    """The most recent `kind: state` record (selfcheck's probe), or `None`
    if the log carries none at all.

    "Most recent" by `ts`, mirroring `newest_ts` above -- NOT by position.
    The SDD's append-only, single-line-write log lets two concurrent
    sessions interleave their lines (never losing one, but also never
    guaranteeing global chronological order across sessions), so the
    positionally-last `state` record is not guaranteed to be the
    chronologically newest one. Trusting position here would let a stale
    toggle be reported as the current `enabled` verdict -- the exact
    silent-wrongness this module exists to prevent.

    A `state` record with an absent or malformed `ts` is never selected
    over one with a valid, newer `ts`, and never crashes the comparison
    (`_parse_ts` returns `None` for it, same as `newest_ts`'s handling).
    If NO `state` record has a usable `ts` at all, this falls back to
    positional order (the last `state` record encountered) rather than
    reporting `None` -- a record with no other signal is still worth
    surfacing, and this fallback is the one place position is trusted.
    """
    best: datetime | None = None
    best_rec: dict | None = None
    for rec in records:
        if rec.get("kind") != "state":
            continue
        best_rec = best_rec if best is not None else rec  # positional fallback
        parsed = _parse_ts(rec.get("ts"))
        if parsed is not None and (best is None or parsed > best):
            best = parsed
            best_rec = rec
    return best_rec


def _state_enabled(state: dict) -> bool:
    """Whether a `kind: state` record reports recording as on.

    `enabled` is the string `"1"` or `"0"` (`selfcheck.sh` writes
    `_enabled=0`/`_enabled=1` through the same generic quoting writer every
    field goes through) -- NOT a JSON bool despite the SDD's `bool` type
    annotation for it. A plain Python truthiness check (`if state["enabled"]`)
    would treat the string `"0"` as truthy and report recording as on when
    it is actually off -- the exact inversion SDD-AC-15 exists to prevent.
    Compared against `"1"` explicitly for that reason.
    """
    return state.get("enabled") == "1"


class RecordingStatus(NamedTuple):
    """What the report can honestly say about whether recording was on.

    Built by `recording_status`, a pure function of the records and an
    injected clock -- never wall time, so every case is deterministic and
    test fixtures never depend on when the test happens to run.
    """

    # Whether a `kind: state` record (selfcheck's probe) exists anywhere in
    # the log. False means the recording state is UNKNOWN -- not "off" and
    # not "on": nothing ever wrote the one record that could answer the
    # question, per the T3.2 task text ("do not assume it was on, and do
    # not assume it was off").
    state_known: bool
    # `None` when `state_known` is False; otherwise the last known value
    # from the newest `kind: state` record, decoded with `_state_enabled`.
    enabled: bool | None
    # The newest `ts` across every record in the log, regardless of kind,
    # or `None` if no record carries a parseable one (including an empty
    # log).
    newest_ts: str | None
    # True if `newest_ts` exists and is more than `STALE_THRESHOLD_SECONDS`
    # older than `now` -- i.e. the log's newest entry predates what this
    # report considers "the current session."
    stale: bool


def recording_status(records: Sequence[dict], now: datetime) -> RecordingStatus:
    """Assemble the honesty-rule verdict: is a `kind: state` record present,
    what did it last say, and is the whole log stale relative to `now`.

    `now` is an explicit parameter, never `datetime.now()` read inside this
    function -- see the module's purity note and the STALE_THRESHOLD_SECONDS
    comment above. The CLI entry point (`main`) is the only caller that ever
    supplies a real wall-clock value.
    """
    state = latest_state_record(records)
    latest = newest_ts(records)
    stale = False
    if latest is not None:
        parsed = _parse_ts(latest)
        if parsed is not None and (now - parsed).total_seconds() > STALE_THRESHOLD_SECONDS:
            stale = True
    return RecordingStatus(
        state_known=state is not None,
        enabled=_state_enabled(state) if state is not None else None,
        newest_ts=latest,
        stale=stale,
    )


# ---------------------------------------------------------------------------
# The instruction inventory: what *could* have loaded (SDD/The two inventories).
# ---------------------------------------------------------------------------

# An `@`-import token: `@` preceded by start-of-line or whitespace (so an
# email-shaped "user@host" mid-line is never mistaken for one), followed by
# a non-whitespace path.
#
# This also matches a non-import `@token` (a markdown table cell, a stray
# mention) that was never meant as an import. That is safe only because
# `_collect_claude_md_imports` below drops any candidate that does not
# resolve to a real file (`resolved.is_file()`), and the inventory this
# feeds is documented to over-list rather than under-list (SDD/The two
# inventories) -- a false-positive token simply never makes it into `found`.
_IMPORT_RE = re.compile(r"(?:^|(?<=\s))@(\S+)", re.MULTILINE)


def _redact_path(path: Path, repo_root: Path) -> str:
    """Repo-relative when inside the repo, else basename only (R-3).

    Mirrors `_observability_redact_path` in `logwrite.sh` so an inventory
    entry reads the same way a real record's `path` field would, and the
    two can be compared for equality.
    """
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return path.name


def _collect_claude_md_imports(
    start: Path,
    home_dir: Path,
    found: set[Path],
    seen: set[Path] | None = None,
) -> None:
    """Walk a CLAUDE.md and every `@`-import reachable from it, transitively."""
    if seen is None:
        seen = set()
    resolved = start.resolve()
    if resolved in seen or not resolved.is_file():
        return
    seen.add(resolved)
    found.add(resolved)

    text = resolved.read_text(encoding="utf-8", errors="replace")
    for token in _IMPORT_RE.findall(text):
        if token.startswith("~/"):
            candidate = home_dir / token[2:]
        elif token.startswith("/"):
            candidate = Path(token)
        else:
            candidate = resolved.parent / token
        _collect_claude_md_imports(candidate, home_dir, found, seen)


# Directories never descended into while walking the repo for nested
# CLAUDE.md files -- version control internals and dependency trees the
# loader itself never reads as instructions.
_WALK_SKIP_DIRS = frozenset({".git", "node_modules", ".venv"})


def _is_test_fixture_path(relative: Path) -> bool:
    """True if `relative`'s parts contain a `tests` segment immediately
    followed by a `fixtures` segment.

    SDD/The two inventories, exclusion: a CLAUDE.md under a `tests/fixtures/`
    path segment is test data, not configuration. Matched by path *segment*,
    not substring, so a directory named e.g. `tests-fixtures` or
    `my-tests/fixtures-sample` -- which merely contains the words -- is not
    wrongly excluded, at any depth.
    """
    parts = relative.parts
    return any(
        parts[i] == "tests" and parts[i + 1] == "fixtures" for i in range(len(parts) - 1)
    )


def _walk_nested_claude_md(repo_root: Path) -> set[Path]:
    """Every CLAUDE.md under `repo_root`, excluding the root file itself and
    any under a `tests/fixtures/` path segment (test data, not
    configuration).

    Amendment, 2026-09-07 (T3.1 review, SDD/The two inventories): the
    original inventory only walked the CLAUDE.md hierarchy from `repo_root`
    upward, missing nested subdirectory CLAUDE.md files entirely -- even
    though `nested_traversal` is a verified `load_reason`, so the record can
    demonstrably show one loading. A nested file that never loads was
    therefore invisible to "configured but never loaded" (PRD F4). This
    closes that gap with a plain filesystem walk, skipping `.git`,
    `node_modules`, and `.venv`.
    """
    found: set[Path] = set()
    root_resolved = repo_root.resolve()
    for candidate in repo_root.rglob("CLAUDE.md"):
        if not candidate.is_file():
            continue
        resolved = candidate.resolve()
        if resolved == root_resolved / "CLAUDE.md":
            continue
        try:
            relative = resolved.relative_to(root_resolved)
        except ValueError:
            continue
        if any(part in _WALK_SKIP_DIRS for part in relative.parts):
            continue
        if _is_test_fixture_path(relative):
            continue
        found.add(resolved)
    return found


class InstructionInventory(NamedTuple):
    """`walk_instruction_inventory`'s result: the redacted paths found, and
    whether gitignore filtering could actually be applied to the walk
    (SDD/The two inventories, second amendment, 2026-09-07).

    `git_filtered` is False only when git is unavailable or `repo_root` is
    not a git repository -- in which case `entries` is the walk unfiltered,
    never partial (fail open: silently under-reporting the denominator is
    worse than not filtering at all). `build_load_report` renders this so a
    reader can tell which mode produced a given count.
    """

    entries: list[str]
    git_filtered: bool


def _is_inside(path: Path, root_resolved: Path) -> bool:
    """True if `path` (already resolved) sits inside `root_resolved`.

    A path outside the repo (e.g. a `home_dir` entry) is not "ignored" by
    git -- it is simply out of `git check-ignore`'s scope, and asking git
    about it can produce a fatal "outside repository" error rather than a
    clean answer. Splitting on this BEFORE calling git is what lets that
    error never occur in the first place, rather than having to parse it.
    """
    try:
        path.relative_to(root_resolved)
        return True
    except ValueError:
        return False


def _git_ignored(paths: Sequence[Path], repo_root: Path) -> set[Path] | None:
    """Which of `paths` (already known to be inside `repo_root`) git ignores.

    One batched `git check-ignore --stdin -z` call rather than one per
    candidate. Exit codes, per `git-check-ignore(1)`: 0 = at least one path
    is ignored, 1 = none are -- both are normal, successful answers -- and
    128 = error (not a repository, or some other failure). Returns `None`
    for 128, for a missing `git` executable (`FileNotFoundError`), or for
    any other exec failure (`OSError`): this is the fail-open signal
    `walk_instruction_inventory` uses to keep every candidate rather than
    return an empty or partial inventory.
    """
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_root), "check-ignore", "--stdin", "-z"],
            input="\0".join(str(p) for p in paths),
            capture_output=True,
            text=True,
        )
    except OSError:
        return None
    if result.returncode not in (0, 1):
        return None
    return {Path(p) for p in result.stdout.split("\0") if p}


def walk_instruction_inventory(repo_root: Path, home_dir: Path) -> InstructionInventory:
    """The instruction inventory: what could load, enumerated by filesystem walk.

    SDD/The two inventories -- a filesystem walk at report time, not a
    maintained manifest, because a manifest would drift and the walk is
    exactly the set the loader itself can reach:

      - the CLAUDE.md hierarchy from `repo_root` upward, plus every
        `@`-import reachable from it, resolved transitively
      - every nested CLAUDE.md within the repo, excluding any under a
        `tests/fixtures/` path segment (amendment, 2026-09-07, T3.1 review --
        see docs/XDD/specs/018-observability-load-and-fire-log/solution.md,
        "The two inventories")
      - docs/ai/memory/*.md
      - .claude/rules/**/*.md, in the repo and under `home_dir`
      - `home_dir`/.claude/CLAUDE.md

    A path git ignores is excluded (second amendment, 2026-09-07): it is not
    this repo's configuration, and counting it would corrupt the specific
    answer the report is trying to give -- not merely pad a total -- when,
    say, a gitignored local mount contains a second copy of a real
    CLAUDE.md. Determined with `git check-ignore` at walk time, over
    candidates inside `repo_root` only (see `_is_inside`); when git is
    absent or `repo_root` is not a repository the walk proceeds unfiltered,
    and `InstructionInventory.git_filtered` says so.

    Pure over the paths handed in: no reliance on a real `$HOME` or `cwd` --
    `repo_root` is passed explicitly as git's working directory (`-C`). A
    CLI entry point passes `Path.home()`; every test passes an explicit
    `tmp_path` fixture instead.
    """
    found: set[Path] = set()

    root_claude = repo_root / "CLAUDE.md"
    if root_claude.is_file():
        _collect_claude_md_imports(root_claude, home_dir, found)

    if repo_root.is_dir():
        found.update(_walk_nested_claude_md(repo_root))

    memory_dir = repo_root / "docs" / "ai" / "memory"
    if memory_dir.is_dir():
        found.update(p for p in memory_dir.glob("*.md") if p.is_file())

    repo_rules = repo_root / ".claude" / "rules"
    if repo_rules.is_dir():
        found.update(p for p in repo_rules.rglob("*.md") if p.is_file())

    home_rules = home_dir / ".claude" / "rules"
    if home_rules.is_dir():
        found.update(p for p in home_rules.rglob("*.md") if p.is_file())

    home_claude_md = home_dir / ".claude" / "CLAUDE.md"
    if home_claude_md.is_file():
        found.add(home_claude_md)

    found = {p.resolve() for p in found}
    root_resolved = repo_root.resolve()
    inside_repo = {p for p in found if _is_inside(p, root_resolved)}
    outside_repo = found - inside_repo

    ignored = _git_ignored(sorted(inside_repo), repo_root)
    if ignored is None:
        git_filtered = False
        kept = found
    else:
        git_filtered = True
        kept = (inside_repo - ignored) | outside_repo

    return InstructionInventory(
        # De-duplicate after redaction: _redact_path is many-to-one by design
        # (outside-repo paths collapse to basename), so distinct Path objects
        # can redact to the same string. De-duplicating Path objects upstream
        # is insufficient -- the set here removes the redacted duplicates.
        entries=sorted({_redact_path(p, repo_root) for p in kept}),
        git_filtered=git_filtered,
    )


def _combine_inventories(inventories: Sequence[InstructionInventory]) -> InstructionInventory:
    """spec-019 T3.3 ruling (i), SDD-AC-25: union a source's several homes'
    inventories into one, for `walk_instruction_inventory(repo_root, home)`
    called once per `source.homes` entry.

    `entries` is a plain set union -- safe by construction, because
    `walk_instruction_inventory` already redacts to strings and is
    documented to over-list rather than under-list, so unioning is the same
    collapse it already performs internally, one level up. A file present in
    only ONE home must still appear here, or it shows up as neither loaded
    nor never-loaded and vanishes with nothing to say it was gone -- exactly
    the failure the SDD says a primary-home rule causes.

    `git_filtered` combines with AND, never OR: both walks share a
    `repo_root` so they should always agree, but if they ever disagree,
    reporting the LESS confident state is honest -- `or` would overclaim
    filtering the other home never actually achieved.
    """
    entries: set[str] = set()
    git_filtered = True
    for inventory in inventories:
        entries |= set(inventory.entries)
        git_filtered = git_filtered and inventory.git_filtered
    return InstructionInventory(entries=sorted(entries), git_filtered=git_filtered)


# ---------------------------------------------------------------------------
# The skill and agent inventory: what never fired (T3.3, SDD-AC-18, PRD F8).
# ---------------------------------------------------------------------------
#
# SDD/The two inventories' second table says, literally, "agent name from
# frontmatter `name:`". Taken alone that is NOT a safe join key against a
# real record: verified in this repo, a plugin agent's frontmatter `name:`
# is a short, bare identifier (`test-strategy`,
# plugins/tcs-team/agents/the-tester/test-strategy.md) but Claude Code
# dispatches it under a QUALIFIED form, `<plugin>:<path under agents/,
# without extension, "/" -> ":">` (`tcs-team:the-tester:test-strategy`) --
# confirmed against this session's own agent-type listing. A join built on
# the bare frontmatter name alone would report every plugin skill and agent
# as never-fired the instant a real record carries the qualified form
# instead: a confident 0% coverage figure that would be pure artifact, not a
# finding.
#
# A record may carry either form. Spec 018 T3.6 (2026-09-08, a live session)
# measured plugin-dispatched records carrying the qualified name
# (`tcs-workflow:verify`, `tcs-workflow:code-quality-reviewer`), while a
# BUILT-IN agent's `agent_type` is bare (`"Explore"`). So every inventory
# entry below carries both its `qualified` name (always derivable from the
# file's own path, always unambiguous) and its `bare` name (the frontmatter
# `name:`, or -- when that is absent -- the file/directory's own name), and
# `firing_coverage` accepts a match on EITHER rather than silently
# discarding one form.
#
# Two different entries of the SAME kind can legitimately share a bare name
# (two plugins each shipping a "testing" skill, say). The qualified name is
# what disambiguates them, so a record naming only the shared bare form must
# never mark BOTH -- or either -- as fired; see `firing_coverage`'s
# `bare_counts` guard below. A skill and an agent sharing a bare name is a
# DIFFERENT case: the record's own `kind` already says which one it means,
# so `firing_coverage` scopes its uniqueness check to `(kind, bare)`, not
# `bare` alone -- a cross-kind share is not a collision (fourth amendment,
# 2026-09-07, T3.3 code review, finding 1).


class InventoryEntry(NamedTuple):
    """One shipped skill or agent, named two ways for the firing join.

    `qualified` is always unique and always derivable from the file's own
    path alone -- see the module comment above -- and is what this report
    renders an entry by, because it is never ambiguous. `bare` is the short
    form a real record might carry instead (SDD/The two inventories'
    literal "agent name from frontmatter `name:`", or a skill's own
    directory name).
    """

    qualified: str
    bare: str
    kind: str  # "skill" or "agent"


class SkillAgentInventory(NamedTuple):
    """`walk_skill_agent_inventory`'s result: every shipped entry, plus the
    per-kind counts `build_load_report` states alongside them -- the same
    "say which count produced this denominator" posture as
    `InstructionInventory.git_filtered`.

    `unreachable` (third amendment, 2026-09-07, T3.3) is a DIFFERENT list,
    never merged into `entries`: a `SKILL.md` NOT exactly one level deep
    under a plugin's `skills/` directory -- nested deeper (e.g.
    `skills/<category>/<name>/SKILL.md`), or placed directly at
    `skills/SKILL.md` with no `<name>` directory at all -- cannot be
    discovered by the harness, which only ever looks at
    `skills/<name>/SKILL.md`, so it cannot fire either way -- it belongs in
    neither the coverage numerator nor its denominator. It is still worth
    naming, because a file the harness can never reach is exactly the dead
    weight this whole report exists to find; each entry is a repo-relative
    path (via `_redact_path`), not a bare name, so a human can go find and
    fix it. Defaults to `()` so every pre-existing caller/test that builds a
    `SkillAgentInventory` without it
    keeps working unchanged (same posture as `byte_stats`/`recording` in
    `build_load_report`).
    """

    entries: list[InventoryEntry]
    skill_count: int
    agent_count: int
    unreachable: tuple[str, ...] = ()


def _read_frontmatter_name(path: Path) -> str | None:
    """The `name:` value from a Markdown file's YAML frontmatter, or `None`.

    Stdlib only (no YAML parser, per the task constraint): a bounded
    line-by-line scan between the opening and closing `---` fences, looking
    for a top-level `name:` key. Returns `None` -- never raises -- for a
    file with no frontmatter at all, an unterminated or otherwise malformed
    frontmatter block, or a frontmatter block with no `name:` line.

    `plugins/tcs-team/agents/the-architect/reference/robustness-checklists.md`
    is a real file in this repo with NO frontmatter at all -- a reference
    checklist meant to be `Read` by another agent, not dispatched itself --
    and this function must not crash on it. Claude Code's own harness still
    lists it as a real, dispatchable agent
    (`tcs-team:the-architect:reference:robustness-checklists`), deriving
    both a name and a description from the file's path when frontmatter
    supplies neither (verified directly in the session that authored this
    function). Callers (`_plugin_agent_entry`, `_local_agent_entry`)
    therefore fall back to a path-derived bare name rather than dropping the
    file from the inventory when this returns `None`.

    Ordering assumption (T3.3 code review, advisory finding B): this is a
    bounded line scan, not a YAML parser (stdlib-only is a hard constraint),
    so it returns the FIRST line inside the fences that starts with `name:`
    after stripping -- including an indented line that is actually inside a
    `description: |` block scalar, if `name:` happened to come after such a
    block and a line within it started with the literal text `name:`. Every
    agent file in this repo puts `name:` before `description:`, so this
    cannot trigger here today; a `name:` placed after a block scalar
    containing a `name:`-prefixed line would misparse.
    """
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:]:
        stripped = line.strip()
        if stripped == "---":
            break
        if stripped.startswith("name:"):
            value = stripped[len("name:"):].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            return value or None
    return None


def _skill_entry(skill_dir: Path, plugin_name: str) -> InventoryEntry:
    """One `plugins/<plugin>/skills/<name>/SKILL.md` entry.

    SDD/The two inventories' skill glob is one level deep
    (`skills/*/SKILL.md`), so there is no nested-path ambiguity to resolve
    here -- `bare` and the tail of `qualified` are the same directory name.
    """
    bare = skill_dir.name
    return InventoryEntry(qualified=f"{plugin_name}:{bare}", bare=bare, kind="skill")


def _plugin_agent_entry(agent_path: Path, agents_root: Path, plugin_name: str) -> InventoryEntry:
    """One `plugins/<plugin>/agents/**/*.md` entry.

    `qualified` is built from the file's OWN path -- `<plugin>:<relative
    path under agents/, without extension, "/" -> ":">` -- matching how
    Claude Code actually dispatches a plugin agent (see the module comment
    above), never from the frontmatter `name:` alone. `bare` is the
    frontmatter `name:` when present; when it is not (`_read_frontmatter_name`
    returned `None`), it falls back to the file's own stem rather than
    dropping the entry.
    """
    relative = agent_path.relative_to(agents_root).with_suffix("")
    qualified = f"{plugin_name}:" + ":".join(relative.parts)
    bare = _read_frontmatter_name(agent_path) or relative.parts[-1]
    return InventoryEntry(qualified=qualified, bare=bare, kind="agent")


def _local_agent_entry(agent_path: Path) -> InventoryEntry:
    """One `.claude/agents/*.md` entry -- repo-local, never plugin-namespaced.

    Unlike a plugin agent there is no plugin prefix to disambiguate it, so
    `qualified` and `bare` are the same value: the frontmatter `name:` when
    present, else the file's own stem.
    """
    bare = _read_frontmatter_name(agent_path) or agent_path.stem
    return InventoryEntry(qualified=bare, bare=bare, kind="agent")


def walk_skill_agent_inventory(repo_root: Path) -> SkillAgentInventory:
    """The skill and agent inventory: what could fire (SDD/The two
    inventories, second table; PRD F8; SDD-AC-18).

    A glob at report time, per the SDD -- `plugins/*/skills/*/SKILL.md`,
    `plugins/*/agents/**/*.md` (genuinely recursive: this repo has agents
    nested one level deep, e.g. `the-tester/test-strategy.md`, and two deep,
    e.g. `the-architect/reference/robustness-checklists.md`), and
    `.claude/agents/*.md` -- the last of which does not exist in this repo
    at all today and must not error when absent, nor when `plugins/` itself
    is absent.

    Pure over `repo_root`: no reliance on `cwd`, matching
    `walk_instruction_inventory`'s posture.

    A `SKILL.md` NOT exactly one level deep under `skills/` -- e.g. nested
    deeper (`skills/<category>/<name>/SKILL.md`, `tcs-team`'s real layout),
    or shallower (`skills/SKILL.md` directly, no `<name>` directory at all)
    -- is found by this same walk but is NOT added to `entries`: the
    harness only ever discovers `skills/<name>/SKILL.md`, so neither shape
    can fire (third amendment, 2026-09-07, T3.3; both shapes share this one
    bucket per finding A of the T3.3 code review). It is recorded instead in
    the returned `unreachable` list, by its repo-relative path, so it is named
    rather than silently dropped -- see `SkillAgentInventory.unreachable`
    and `_render_unreachable_skills`.
    """
    entries: list[InventoryEntry] = []
    unreachable: list[str] = []

    plugins_dir = repo_root / "plugins"
    if plugins_dir.is_dir():
        for plugin_dir in sorted(p for p in plugins_dir.iterdir() if p.is_dir()):
            plugin_name = plugin_dir.name

            skills_dir = plugin_dir / "skills"
            if skills_dir.is_dir():
                for skill_md in sorted(skills_dir.rglob("SKILL.md")):
                    if not skill_md.is_file():
                        continue
                    # `skills/<name>/SKILL.md` is 2 parts relative to
                    # skills_dir -- exactly the one-level-deep glob the SDD
                    # specifies. Anything deeper (3+ parts) is unreachable;
                    # deliberately not hard-coded to "== 3" so a third,
                    # fourth, ... level is caught the same way.
                    relative_parts = skill_md.relative_to(skills_dir).parts
                    if len(relative_parts) == 2:
                        entries.append(_skill_entry(skill_md.parent, plugin_name))
                    else:
                        unreachable.append(_redact_path(skill_md, repo_root))

            agents_dir = plugin_dir / "agents"
            if agents_dir.is_dir():
                for agent_path in sorted(agents_dir.rglob("*.md")):
                    if agent_path.is_file():
                        entries.append(_plugin_agent_entry(agent_path, agents_dir, plugin_name))

    local_agents_dir = repo_root / ".claude" / "agents"
    if local_agents_dir.is_dir():
        for agent_path in sorted(local_agents_dir.glob("*.md")):
            if agent_path.is_file():
                entries.append(_local_agent_entry(agent_path))

    return SkillAgentInventory(
        entries=entries,
        skill_count=sum(1 for e in entries if e.kind == "skill"),
        agent_count=sum(1 for e in entries if e.kind == "agent"),
        unreachable=tuple(sorted(unreachable)),
    )


# ---------------------------------------------------------------------------
# Firings: routes, dispatches, dedupe (spec-021 T4.1, SDD/Runtime View/
# Complex Logic, ADR-7, ADR-8).
#
# A `kind: skill` record arrives by one of two routes: `tool` (a Skill tool
# call, PreToolUse:Skill) or `typed` (a slash command, UserPromptExpansion).
# A pre-h2 record carries no `route` at all and is read as `tool` -- the only
# route PreToolUse:Skill could ever see. A `kind: dispatch` record (the Agent
# tool call) carries both the agent's TYPE (`subagent_type`) and its spawn
# `name`; SubagentStart's `agent_type` is the spawn name when one was given,
# so within one session an `agent` record naming a dispatch's `name` adds
# nothing -- the dispatch already credited the type (ADR-8).
# ---------------------------------------------------------------------------

# Agent types Claude Code ships itself: never in the plugin inventory, never
# a spawn name. Extended when a probe shows a new one.
BUILTIN_AGENT_TYPES = frozenset(
    {"general-purpose", "Explore", "Plan", "statusline-setup", "claude-code-guide", "fork"}
)

_SKILL_ROUTES = frozenset({"tool", "typed"})


class FiringEvent(NamedTuple):
    """One normalised firing: `route` is `tool`/`typed` for a skill,
    `dispatch` (Agent tool call) or `start` (SubagentStart) for an agent."""

    kind: str
    name: str
    route: str
    session: str


def _session_of(record: dict) -> str:
    session = record.get("session")
    return session if isinstance(session, str) else ""


def _dispatch_names_by_session(records: Sequence[dict]) -> dict[str, set[str]]:
    """Per session, every non-empty dispatch `name` (ADR-8's dedupe set)."""
    names: dict[str, set[str]] = {}
    for rec in records:
        name = rec.get("name")
        if rec.get("kind") == "dispatch" and isinstance(name, str) and name:
            names.setdefault(_session_of(rec), set()).add(name)
    return names


def _named_event(kind: str, name: object, route: str, session: str) -> FiringEvent | None:
    """An empty or non-string name is unknown and yields no firing -- the
    same posture T3.1 took for an empty `reason` (module docstring)."""
    if isinstance(name, str) and name:
        return FiringEvent(kind, name, route, session)
    return None


def _firing_event(record: dict, dispatch_names: dict[str, set[str]]) -> FiringEvent | None:
    kind = record.get("kind")
    session = _session_of(record)
    if kind == "skill":
        route = record.get("route", "tool")
        if not isinstance(route, str) or route not in _SKILL_ROUTES:
            return None
        return _named_event("skill", record.get("skill"), route, session)
    if kind == "dispatch":
        return _named_event("agent", record.get("subagent_type"), "dispatch", session)
    if kind == "agent":
        agent_type = record.get("agent_type")
        if isinstance(agent_type, str) and agent_type in dispatch_names.get(session, ()):
            return None
        return _named_event("agent", agent_type, "start", session)
    return None


def firing_events(records: Iterable[dict]) -> list[FiringEvent]:
    """One normalised firing per record, in record order, after the ADR-8
    dedupe. Whether an `agent` start names an inventory entry, a built-in
    type or nothing creditable is decided at the inventory join
    (`firing_coverage`), which is the only place the inventory is known.
    """
    records = list(records)
    dispatch_names = _dispatch_names_by_session(records)
    events = (_firing_event(rec, dispatch_names) for rec in records)
    return [event for event in events if event is not None]


def _fired_pairs(events: Iterable[FiringEvent]) -> set[tuple[str, str]]:
    return {(event.kind, event.name) for event in events}


def firing_route_counts(events: Iterable[FiringEvent]) -> dict[tuple[str, str], Counter]:
    """Per `(kind, name)`, how many firings arrived by each route."""
    counts: dict[tuple[str, str], Counter] = {}
    for event in events:
        counts.setdefault((event.kind, event.name), Counter())[event.route] += 1
    return counts


def fired_names(records: Iterable[dict]) -> set[tuple[str, str]]:
    """Distinct `(kind, name)` pairs -- the numerator PRD F8's coverage
    fraction needs: a set projection of `firing_events`, so it carries no
    session or route (spec-021 T4.1).

    Carries `kind` alongside the name (rather than the bare name alone, as
    an earlier version did) so `firing_coverage` can join on `(kind, name)`
    instead of discarding which inventory a bare name came from -- see the
    fourth amendment note above `firing_coverage`'s `bare_counts` guard: a
    `kind: skill` record can only ever mean a skill, never an agent that
    happens to share its bare name.

    An empty string counts as unknown and is excluded here -- never folded
    into a named entry -- the same posture T3.1 took for an empty `reason`
    and T3.2 took for an unmeasurable `bytes` (module docstring points 1-2).
    """
    return _fired_pairs(firing_events(records))


class FiringCoverage(NamedTuple):
    """The inventory join result: what fired, what did not, and what a
    record named that this inventory does not recognize at all.

    `fired`/`unused` partition `entries` completely -- SDD-AC-18: an
    inventory entry absent from the record is UNUSED, never reported as
    missing. `unmatched_record_names` is the opposite case (Other
    constraints: "a record naming something absent from the inventory") --
    a record naming something this inventory glob never found at all (a
    built-in agent like `Explore`, or a skill/agent this report's glob does
    not cover) -- reported rather than silently dropped.
    `ambiguous_record_names` is the third case: a bare name shared by two or
    more entries, present in a record, that could not be attributed to any
    one of them (see `firing_coverage`) -- distinct from "not found at all"
    so a reader is not misled into thinking the inventory has no such name.

    Both `unmatched_record_names` and `ambiguous_record_names` render each
    entry as `f"{name} [{kind}]"` (the same convention `_render_firing_coverage`
    already uses for `unused` entries) rather than the bare name alone --
    fourth amendment, T3.3 code review round 2, finding 1: a same-named
    skill and agent are two distinct findings and must render as two lines,
    never collapsed into one bare name that discards which inventory each
    came from.

    `uncreditable_record_names` (spec-021 T4.1, PRD F4 AC4) holds `agent`
    start names that are neither an inventory name, a built-in type
    (`BUILTIN_AGENT_TYPES`) nor a type any dispatch named -- possibly a spawn
    name from a record without its dispatch; never counted, and never also
    listed as unmatched. `skill_routes` holds, per fired skill entry, its
    `(route, count)` pairs for `tool` and `typed` (PRD F4 AC1). Both stay
    empty unless `firing_coverage` is given route counts.
    """

    fired: list[InventoryEntry]
    unused: list[InventoryEntry]
    unmatched_record_names: list[str]
    ambiguous_record_names: list[str]
    uncreditable_record_names: Sequence[str] = ()
    skill_routes: Sequence[tuple[str, tuple[tuple[str, int], ...]]] = ()

    @property
    def numerator(self) -> int:
        return len(self.fired)

    @property
    def denominator(self) -> int:
        return len(self.fired) + len(self.unused)


RouteCounts = dict[tuple[str, str], Counter]


def _exact_only_pairs(route_counts: RouteCounts | None) -> set[tuple[str, str]]:
    """Pairs that arrived ONLY by the typed route: these credit an entry by
    its exact qualified name, never by the bare-name fallback (ADR-7, PRD
    F1 AC5) -- a custom command `/test` arrives as `test`."""
    if route_counts is None:
        return set()
    return {pair for pair, counts in route_counts.items() if set(counts) == {"typed"}}


def _uncreditable_pairs(
    unresolved: set[tuple[str, str]], route_counts: RouteCounts | None
) -> set[tuple[str, str]]:
    """Unresolved `agent` names that only a SubagentStart record carried --
    no dispatch named them as a type -- and that are not built-in: possibly
    a spawn name (ADR-8, PRD F4 AC4)."""
    if route_counts is None:
        return set()
    return {
        (kind, name)
        for kind, name in unresolved
        if kind == "agent"
        and name not in BUILTIN_AGENT_TYPES
        and set(route_counts.get((kind, name), {})) == {"start"}
    }


def _matching_keys(
    entry: InventoryEntry,
    fired: set[tuple[str, str]],
    bare_counts: Counter,
    exact_only: set[tuple[str, str]],
) -> list[tuple[str, str]]:
    """Every fired pair that credits `entry`: its qualified pair, and its
    bare pair when that bare name is unique within its kind and not
    typed-only. Both can hold at once (a tool record naming the bare form
    beside a typed record naming the qualified one); both are credited to
    the entry, so neither is left behind as unmatched."""
    qualified_key = (entry.kind, entry.qualified)
    bare_key = (entry.kind, entry.bare)
    keys = [qualified_key] if qualified_key in fired else []
    if (
        bare_key != qualified_key
        and bare_counts[bare_key] == 1
        and bare_key in fired
        and bare_key not in exact_only
    ):
        keys.append(bare_key)
    return keys


def _credited_counts(entry: InventoryEntry, key: tuple[str, str], route_counts: RouteCounts) -> Counter:
    """What `key` contributes to `entry`'s route split. Only the qualified key
    carries typed counts: a typed record naming the bare form never counts
    (ADR-7), so a bare key credited by a tool record yields its tool count."""
    counts = route_counts.get(key, Counter())
    if key == (entry.kind, entry.qualified):
        return counts
    return Counter({"tool": counts["tool"]})


def _skill_route_rows(
    keys_by_entry: Sequence[tuple[InventoryEntry, list[tuple[str, str]]]], route_counts: RouteCounts | None
) -> tuple[tuple[str, tuple[tuple[str, int], ...]], ...]:
    """Per fired skill entry, its tool/typed record counts (PRD F4 AC1)."""
    if route_counts is None:
        return ()
    rows = []
    for entry, keys in sorted(keys_by_entry, key=lambda item: item[0].qualified):
        if entry.kind != "skill" or not keys:
            continue
        total = sum((_credited_counts(entry, key, route_counts) for key in keys), Counter())
        rows.append((entry.qualified, tuple((route, total[route]) for route in ("tool", "typed"))))
    return tuple(rows)


def _render_pairs(pairs: set[tuple[str, str]]) -> list[str]:
    """`kind` is carried all the way to the rendered string -- see the
    FiringCoverage docstring above `unmatched_record_names` -- so a
    same-named skill and agent render as two distinct lines, never collapsed
    into one bare name (fourth amendment, T3.3 code review round 2, finding
    1). Sorted by name first so same-named pairs across kinds land next to
    each other in the rendered output."""
    return [f"{name} [{kind}]" for kind, name in sorted(pairs, key=lambda pair: (pair[1], pair[0]))]


def firing_coverage(
    entries: Sequence[InventoryEntry],
    fired: set[tuple[str, str]],
    route_counts: RouteCounts | None = None,
) -> FiringCoverage:
    """Join `entries` against `fired` (the `(kind, name)` pairs `fired_names`
    extracted -- see its docstring).

    A record matches an entry by its `(kind, qualified)` pair (always safe),
    or by its `(kind, bare)` pair ONLY when that pair is unique across
    `entries` -- two entries of the SAME kind sharing one bare name (two
    plugins each shipping a same-named skill, say) can never both be marked
    fired by one ambiguous bare-name record; only the qualified form can
    single one of them out. Matching is scoped by `kind` throughout
    (fourth amendment, 2026-09-07, T3.3 code review, finding 1): a `kind:
    skill` record naming "testing" can only ever mean the skill, never an
    agent that happens to share that bare name, so a skill/agent bare-name
    collision across kinds is not a collision at all here -- each is
    tracked under its own `(kind, bare)` key and neither blocks the other
    from being credited. A collision WITHIN one kind (two skills, or two
    agents, sharing a bare name) is still real and still marks neither
    fired. See the module comment above `InventoryEntry` for why both the
    qualified and bare forms must be accepted at all: a record may carry
    either, and the join accepts both under the uniqueness rule above.

    `route_counts` (`firing_route_counts` over the same records; spec-021
    T4.1) is optional so a caller without routes keeps the pre-h2 join.
    When given, a typed-only pair matches on the exact qualified name alone
    and, unattributable by bare name, is reported as not in the inventory
    rather than ambiguous; uncreditable agent names are split out of the
    unmatched list; and per-route counts are attached to fired skills.
    """
    bare_counts = Counter((entry.kind, entry.bare) for entry in entries)
    exact_only = _exact_only_pairs(route_counts)
    keys_by_entry = [(entry, _matching_keys(entry, fired, bare_counts, exact_only)) for entry in entries]
    fired_entries = [entry for entry, keys in keys_by_entry if keys]
    unused_entries = [entry for entry, keys in keys_by_entry if not keys]

    unresolved = fired - {key for _, keys in keys_by_entry for key in keys}
    ambiguous_bare_keys = {key for key, count in bare_counts.items() if count > 1} - exact_only
    ambiguous_pairs = unresolved & ambiguous_bare_keys
    uncreditable_pairs = _uncreditable_pairs(unresolved - ambiguous_pairs, route_counts)
    unmatched_pairs = unresolved - ambiguous_pairs - uncreditable_pairs

    return FiringCoverage(
        fired=sorted(fired_entries, key=lambda e: e.qualified),
        unused=sorted(unused_entries, key=lambda e: e.qualified),
        unmatched_record_names=_render_pairs(unmatched_pairs),
        ambiguous_record_names=_render_pairs(ambiguous_pairs),
        uncreditable_record_names=_render_pairs(uncreditable_pairs),
        skill_routes=_skill_route_rows(keys_by_entry, route_counts),
    )


# ---------------------------------------------------------------------------
# Git operations (spec-021 T4.2, PRD F4 AC3/AC5, SDD/Application Data Models
# kind = git, ADR-9).
#
# A `kind: git` record holds names only (CON-13): `subcommand` (a git command
# name or `?`), `action` (a closed sub-verb list, or ""), `flags`, `overrides`
# and `override_first` (space-separated names), plus the caller. The writer's
# markers -- `(executor)` and `(oversize)` in `flags`, `truncated: true` on
# the record -- are passed through, never interpreted. Only the fields named
# in `_GIT_TEXT_FIELDS` ever reach the output, so a record carrying anything
# else (a `command` written by a drifted producer) cannot leak it. A field of
# the wrong type, or a missing subcommand or caller, drops the record -- the
# same posture `_named_event` takes for a malformed firing.
# ---------------------------------------------------------------------------

_GIT_TEXT_FIELDS = (
    "subcommand", "action", "flags", "overrides", "override_first",
    "caller", "caller_agent_type", "caller_agent_id",
)


class GitOperation(NamedTuple):
    """One `kind: git` record, reduced to the documented name fields.
    `caller` is `main` or `<caller_agent_type> <caller_agent_id>`."""

    session: str
    caller: str
    subcommand: str
    action: str
    flags: str
    overrides: str
    override_first: str
    truncated: bool


def _git_text_fields(record: dict) -> dict[str, str] | None:
    """Every documented text field, absent read as ""; None if any is not a string."""
    fields = {name: record.get(name, "") for name in _GIT_TEXT_FIELDS}
    if all(isinstance(value, str) for value in fields.values()):
        return fields
    return None


def _git_caller(fields: dict[str, str]) -> str | None:
    if fields["caller"] == "main":
        return "main"
    if fields["caller"] != "subagent":
        return None
    agent_type = fields["caller_agent_type"] or "(unknown type)"
    agent_id = fields["caller_agent_id"] or "(unknown id)"
    return f"{agent_type} {agent_id}"


def git_operation(record: object) -> GitOperation | None:
    """The record as a `GitOperation`, or None when it is not a well-formed git record."""
    if not isinstance(record, dict) or record.get("kind") != "git":
        return None
    fields = _git_text_fields(record)
    if fields is None:
        return None
    caller = _git_caller(fields)
    if caller is None or not fields["subcommand"]:
        return None
    return GitOperation(
        _session_of(record), caller, fields["subcommand"], fields["action"], fields["flags"],
        fields["overrides"], fields["override_first"], record.get("truncated") is True,
    )


def git_operations(records: Iterable[object]) -> list[GitOperation]:
    """Every well-formed git record, in record order."""
    operations = (git_operation(record) for record in records)
    return [operation for operation in operations if operation is not None]


# ---------------------------------------------------------------------------
# Background check-ins: `kind: bg_checkin` records from the check-in Stop hook
# and the subagent background guard (spec 030 F6, ADR-7).
# ---------------------------------------------------------------------------

# The guard's own allow-list for `caller_type`; anything else renders as `unknown`.
# Keep in sync with plugins/tcs-helper/scripts/subagent_bg_guard.sh (class and 64
# limit); test_caller_allow_list_matches_the_subagent_guard fails on drift.
_CHECKIN_CALLER_RE = re.compile(r"[A-Za-z0-9_:.-]{1,64}")

# A check-in number longer than this is a producer bug (see `_checkin_number`).
_CHECKIN_NUMBER_MAX_DIGITS = 9


class BackgroundCheckins(NamedTuple):
    """The counts behind the "Background check-ins" section.

    `arms`, `window_ends` and `refusals` count records; `arms_by_step` and
    `window_minutes` hold only the values that parsed, so a bad number drops
    from its statistic, never the record from its count."""

    arms: int
    arms_by_step: Counter
    cap_hits: int
    window_ends: int
    window_minutes: list[int]
    refusals_by_caller: Counter


def _checkin_number(value: object) -> int | None:
    """A decimal-string field as `int`, or None -- the int guard of `_parse_bytes`,
    stricter: every value is written as a string of ASCII digits, so a sign,
    a blank, a fraction or a non-string is a producer bug, never a number.

    More than `_CHECKIN_NUMBER_MAX_DIGITS` digits is one too: no step count or
    window length gets near it, and the cap keeps `int()` clear of Python's
    int-string limit (4300 digits, ValueError) instead of catching it."""
    if not isinstance(value, str) or not value.isascii() or not value.isdigit():
        return None
    if len(value) > _CHECKIN_NUMBER_MAX_DIGITS:
        return None
    return int(value)


def _checkin_caller(value: object) -> str:
    if isinstance(value, str) and _CHECKIN_CALLER_RE.fullmatch(value):
        return value
    return "unknown"


def background_checkins(records: Iterable[object]) -> BackgroundCheckins:
    """Count `kind: bg_checkin` records by event. Cap hits come from `capped`
    records only, so a `window_end capped=yes` is not counted twice (AC-6.3);
    a window end without a matching `armed` record still counts (AC-6.5)."""
    arms = cap_hits = window_ends = 0
    arms_by_step: Counter = Counter()
    window_minutes: list[int] = []
    refusals_by_caller: Counter = Counter()
    for record in records:
        if not isinstance(record, dict) or record.get("kind") != "bg_checkin":
            continue
        event = record.get("event")
        if event == "armed":
            arms += 1
            step = _checkin_number(record.get("step"))
            if step is not None:
                arms_by_step[step] += 1
        elif event == "capped":
            cap_hits += 1
        elif event == "window_end":
            window_ends += 1
            minutes = _checkin_number(record.get("window_min"))
            if minutes is not None:
                window_minutes.append(minutes)
        elif event == "guard_refused":
            refusals_by_caller[_checkin_caller(record.get("caller_type"))] += 1
    return BackgroundCheckins(arms, arms_by_step, cap_hits, window_ends, window_minutes, refusals_by_caller)


# ---------------------------------------------------------------------------
# Hook durations: wrapper-sourced, single-invocation-scoped (T3.4, SDD-AC-17).
# ---------------------------------------------------------------------------
#
# `timed-wrapper.sh` (T3.5) is the only producer of a `kind: hook` record,
# and it always writes `scope_note: single` -- it times exactly one
# invocation of one wrapped hook command (see its own header comment,
# HAZARD 2). `batch` remains in the record shape's enum only as a label for
# the HARNESS's own aggregate "Slow PreToolUse hooks" warning, never written
# by this design (solution.md, Integration Points). ADR-7's whole point is
# that a batch figure -- several hooks sharing one event collapsed into one
# measurement group, T1.4's finding -- must never be presented as if it were
# one hook's own duration. So a record with `scope_note: batch`, or with no
# `scope_note` at all, is excluded from every per-hook duration below rather
# than defaulted to `single`: defaulting would make a fabricated attribution
# permanently indistinguishable from a real one downstream, the same T2.1
# precedent `reason`/`bytes` follow elsewhere in this file. Neither is
# silently dropped either -- both are counted so a reader can see they
# existed at all (`batch_count`/`unscoped_count`).


def _parse_ms(value: object) -> float | None:
    """Cast a `kind: hook` record's `ms` field to `float`, or `None`.

    Same posture as `_parse_bytes`: `timed-wrapper.sh`'s generic writer
    quotes every value uniformly, so a real record carries `"ms": "504"`
    (integer MILLISECONDS as of the wrapper's own %3R-seconds-to-ms fix --
    see `timed-wrapper.sh`'s `_timed_wrapper_secs_to_ms`; a record carrying
    fractional seconds under this field name was the 1000x unit bug this
    fix corrects), never a bare JSON number (confirmed against a real
    record produced by the shipped wrapper). This function still casts to
    `float`, not `int`: it is the generic numeric parse for whatever
    string actually arrives, and must not reject a value merely because it
    has a fractional part (a hand-built test fixture, or a future producer,
    may legitimately carry one) -- `_render_hook_durations` is what decides
    how to display a whole-number result. A value that cannot be cast --
    absent, or present but not numeric (a producer bug) -- is unmeasurable,
    never a fabricated `0.0`; callers must exclude a `None` from any total
    rather than adding it in. `bool` is checked and rejected before the
    `float()` cast for the same reason `_parse_bytes` rejects it before
    `int()`: `bool` is a subtype of `int` (and coerces cleanly to `float`),
    so `float(True) == 1.0` and `float(False) == 0.0` would both succeed
    silently on a mis-serialized `"ms": false` -- a "present but not a
    valid number" producer bug, not a measurement.
    """
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_exit(value: object) -> int | None:
    """Cast a `kind: hook` record's `exit` field to `int`, or `None`.

    `exit` legitimately takes the value `"0"` (a clean exit) -- a plain
    truthiness check on the parsed result (`if exit_code:`) would treat that
    as "no exit code recorded" and is exactly the inversion this phase
    already shipped once, for `enabled="0"` in `_state_enabled`. Every use
    of this value elsewhere in this module is therefore an explicit
    comparison (`is None`, `== 0`), never bare truthiness. `bool` is
    rejected before the `int()` cast for the same reason `_parse_bytes`
    rejects it: `int(True)`/`int(False)` succeed silently and would turn a
    mis-serialized `"exit": false` into a measured (wrong) `0`.
    """
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class HookInvocation(NamedTuple):
    """One `kind: hook` record's own, single-invocation-scoped measurement.

    `ms` and `exit` are already cast (`_parse_ms`/`_parse_exit`) and either
    may be `None` when the record's own value was absent or non-numeric --
    an unmeasurable reading, rendered as such, never as a fabricated `0`.
    """

    ms: float | None
    exit: int | None


class HookDurationEntry(NamedTuple):
    """Every `scope_note: single` invocation observed for one
    `(hook_event, matcher)` pair -- the two operator-supplied labels that
    identify which hook a duration belongs to, so each one is traceable to
    the one hook invocation that produced it (SDD-AC-17's own wording).
    """

    hook_event: str
    matcher: str
    invocations: list[HookInvocation]


class HookDurationReport(NamedTuple):
    """`hook_duration_stats`'s result: per-hook durations, plus the
    batch-scoped and unscoped records ADR-7 says must never be rendered as
    one hook's own duration.

    `installed` is False ONLY when the log carries no `kind: hook` record at
    all -- distinct from zero MEASURED single-scope durations, which can
    happen even with the wrapper installed (every record present turns out
    to be batch-scoped or unscoped, say; `entries` is then empty but
    `installed` is still True). Rendered as "hook timing is not installed",
    never as "0 hooks": `timed-wrapper.sh` is installed only for the
    duration of a deliberate investigation (T3.5's own docstring), so its
    total absence is the normal, unremarkable state and says nothing about
    whether any hook took time -- exactly T3.2's honesty rule for an empty
    record, applied to this section.
    """

    installed: bool
    entries: list[HookDurationEntry]
    batch_count: int
    unscoped_count: int


def hook_duration_stats(records: Iterable[dict]) -> HookDurationReport:
    """Group `kind: hook` records by `(hook_event, matcher)`, keeping only
    `scope_note: single` records as one hook invocation's own duration.

    A `scope_note: batch` record, or one with no `scope_note` at all (or any
    other value -- defensively, never assumed to mean `single`), is counted
    in `batch_count`/`unscoped_count` but never added to `entries`. See the
    module comment above this section for why: folding either into a
    per-hook duration is precisely the misreading ADR-7 exists to prevent,
    and dropping either silently instead would hide that a batch-scoped or
    malformed record existed at all.
    """
    grouped: dict[tuple[str, str], list[HookInvocation]] = {}
    batch_count = 0
    unscoped_count = 0
    installed = False

    for rec in records:
        if rec.get("kind") != "hook":
            continue
        installed = True
        scope_note = rec.get("scope_note")
        if scope_note == "batch":
            batch_count += 1
            continue
        if scope_note != "single":
            unscoped_count += 1
            continue
        hook_event = rec.get("hook_event")
        matcher = rec.get("matcher")
        # An empty-string matcher is NOT unknown -- it is the correct,
        # documented value for `SubagentStart` and `InstructionsLoaded`
        # (observability README: "an empty string here means 'every load,
        # regardless of reason'"). Calling a known, legitimate value
        # "unknown" tells the reader data is missing when it is not, so a
        # genuine empty string gets its own label, distinct from the
        # missing/malformed case (matcher absent entirely, or present but
        # not even a string) that "(unknown matcher)" still describes.
        if isinstance(matcher, str):
            matcher_label = matcher if matcher else "(no matcher)"
        else:
            matcher_label = "(unknown matcher)"
        key = (
            hook_event if isinstance(hook_event, str) and hook_event else "(unknown event)",
            matcher_label,
        )
        invocation = HookInvocation(ms=_parse_ms(rec.get("ms")), exit=_parse_exit(rec.get("exit")))
        grouped.setdefault(key, []).append(invocation)

    entries = [
        HookDurationEntry(hook_event=event, matcher=matcher, invocations=invocations)
        for (event, matcher), invocations in sorted(grouped.items())
    ]

    return HookDurationReport(
        installed=installed,
        entries=entries,
        batch_count=batch_count,
        unscoped_count=unscoped_count,
    )


# ---------------------------------------------------------------------------
# Assembling the text report (SDD-AC-13 / PRD F4).
# ---------------------------------------------------------------------------


def _render_recording_status(recording: RecordingStatus) -> list[str]:
    """The honesty-rule headline (SDD-AC-15): leads the report, always.

    Four distinguishable verdicts, per the T3.2 task text -- never
    collapsed into "0 files loaded" or a bare presence/absence check:
      - no `kind: state` record at all           -> unknown
      - a `kind: state` record says `enabled=0`  -> not recording
      - `enabled=1`, and the log is stale         -> was recording, but stale
      - `enabled=1`, and the log is current       -> recording
    """
    if not recording.state_known:
        line = (
            "Recording state: UNKNOWN -- no `kind: state` record (selfcheck's probe) "
            "was found in this log. This does not mean recording is off; it means "
            "nothing has confirmed either way. Run selfcheck.sh to check."
        )
    elif recording.enabled is False:
        line = "Recording state: NOT RECORDING (last `kind: state` record reported enabled=0)."
    elif recording.stale:
        line = (
            "Recording state: STALE -- the newest entry in this log "
            f"({recording.newest_ts}) is older than the "
            f"{STALE_THRESHOLD_SECONDS // 3600}-hour threshold this report uses for "
            "\"the current session,\" so the figures below describe a previous "
            "session, not this one."
        )
    else:
        line = "Recording state: recording (confirmed by the last selfcheck round-trip)."
        if recording.newest_ts:
            line += f" Newest entry: {recording.newest_ts}."
    return [line, ""]


def _render_home_statuses(home_statuses: Sequence[tuple["sources.HomeStatus", str | None]]) -> list[str]:
    """Per-home sub-lines beneath the recording-state headline (spec-019 T3.3
    ruling (a), completing the data T3.2's `HomeStatus`/`Source.verdict`
    already computed but nothing rendered).

    Only called for a source with more than one home (`_build_source_report`
    decides that, never this function) -- a lone home's state already IS the
    headline verbatim, so a sub-line would only restate it. With two or more
    homes the headline collapses to "recording if ANY home is"
    (`sources.Source.verdict`), and this is what renders around that collapse:
    a home whose own state disagrees with the headline must stay visible,
    never absorbed into it -- the exact case ruling (a) rejected a bare
    verdict over ("a source whose second home died months ago would look
    identical to a healthy one").

    Each home is identified by its own path: `HomeStatus.home` carries no
    other label, and the ruling's illustrative "container home"/"host home"
    wording is not data the config expresses -- inventing a category the
    config never chose would be less honest than the path itself. The
    timestamp shown for a `recording` home is THAT home's own newest record
    (passed in by the caller, computed from that home's own stream before the
    homes concatenate) -- never the source's merged `newest_ts`, so a stale or
    absent second home can never borrow a healthy sibling's timestamp.
    """
    lines = []
    for home_status, home_newest_ts in home_statuses:
        if home_status.state == sources.RECORDING:
            detail = f"recording (newest {home_newest_ts})" if home_newest_ts else "recording"
        elif home_status.state == sources.NOT_YET_RECORDING:
            detail = "not yet recording (no record file found yet)"
        else:
            detail = "missing (path no longer exists)"
        lines.append(f"  {home_status.home}: {detail}")
    lines.append("")
    return lines


def _render_byte_accounting(byte_stats: ByteAccounting) -> list[str]:
    """The always-loaded layer's measured byte cost, separate from
    conditional loads (SDD-AC-14), and how many records were unmeasurable.
    """
    lines = [
        "Byte cost -- always-loaded layer: "
        f"{byte_stats.always_loaded_bytes} byte(s); conditional loads: "
        f"{byte_stats.conditional_bytes} byte(s).",
    ]
    if byte_stats.unknown_reason_bytes:
        lines.append(
            f"  {byte_stats.unknown_reason_bytes} byte(s) recorded under an unknown "
            "load reason, counted separately (not folded into either total above)."
        )
    if byte_stats.unmeasurable_count:
        lines.append(
            f"  {byte_stats.unmeasurable_count} record(s) were unmeasurable (no usable "
            "`bytes` -- the file could not be stat'ed, or its size was not a valid "
            "number) and are excluded from every total above -- never counted as zero."
        )
    lines.append("")
    return lines


def _render_unreachable_skills(unreachable: Sequence[str]) -> list[str]:
    """Nested `SKILL.md` files the harness cannot discover at all (SDD/The
    two inventories, third amendment, 2026-09-07, T3.3).

    Deliberately a DIFFERENT section from "Never fired -- unused, not
    missing" above: unused means discoverable, real, and simply never
    invoked -- more usage would fix it. Unreachable means the harness never
    had a chance to find it in the first place, so no amount of usage would
    change anything; the fix is moving or flattening the file. Collapsing
    the two would be the same category error the `scope_note: batch` /
    `single` distinction exists to prevent for hook durations elsewhere in
    this design.

    Omitted entirely when empty -- a "(0):" header with nothing under it
    would be an awkward, information-free section, unlike "Never fired"
    above where zero is itself a meaningful finding worth stating.
    """
    if not unreachable:
        return []
    lines = [
        "Unreachable skill files -- found on disk but the harness cannot discover them at "
        "all (not exactly one level deep under a plugin's skills/ directory -- nested deeper, "
        "or a SKILL.md placed directly at skills/SKILL.md with no name directory), so they can "
        "NEVER fire. This is NOT the same finding as \"never fired\" above: do not try to fix "
        "these by using them more -- the fix is moving or flattening the file. NOT counted in "
        f"the coverage fraction above ({len(unreachable)}):",
    ]
    for path in unreachable:
        lines.append(f"  {path}")
    lines.append("")
    return lines


def _render_firing_coverage(inventory: SkillAgentInventory, coverage: FiringCoverage) -> list[str]:
    """The skill/agent inventory join: coverage as a fraction, and the
    entries that never fired -- named as UNUSED, never as missing or absent
    (SDD-AC-18, PRD F8).
    """
    lines = [
        f"Skill and agent inventory (glob at report time): {len(inventory.entries)} entries found "
        f"({inventory.skill_count} skill(s), {inventory.agent_count} agent(s)).",
        "Matching rule: a record fires an entry when it names either that entry's qualified "
        "name (<plugin>:<path under skills/ or agents/>) or its bare name (a skill's directory "
        "name, or an agent's frontmatter `name:`) -- but a bare name is only ever used to credit "
        "an entry when that bare name is unique across the whole inventory; two entries sharing "
        "one bare name are never both marked fired by an ambiguous bare-name record. A record may "
        "carry either form; this join accepts both under that uniqueness rule. A typed skill "
        "record (a slash command) credits an entry only by its exact qualified name: a project or "
        "personal command such as `/test` arrives as a bare name and never counts (listed as not "
        "in the inventory). An agent is credited by a dispatch's "
        "`subagent_type`; a SubagentStart record naming that dispatch's spawn name adds nothing.",
        f"Coverage: {coverage.numerator}/{coverage.denominator} fired.",
        "",
    ]
    lines.extend(_render_skill_routes(coverage.skill_routes))
    lines.append(f"Never fired -- unused, not missing ({len(coverage.unused)}):")
    for entry in coverage.unused:
        lines.append(f"  {entry.qualified} [{entry.kind}]")
    if coverage.ambiguous_record_names:
        lines.append("")
        lines.append(
            f"{len(coverage.ambiguous_record_names)} record(s) named a bare skill/agent shared by "
            "two or more inventory entries and could not be attributed to one of them:"
        )
        for name in coverage.ambiguous_record_names:
            lines.append(f"  {name}")
    if coverage.unmatched_record_names:
        lines.append("")
        lines.append(
            f"{len(coverage.unmatched_record_names)} record(s) named a skill/agent not found in "
            "this inventory at all (a built-in agent, or one this glob does not cover):"
        )
        for name in coverage.unmatched_record_names:
            lines.append(f"  {name}")
    lines.extend(_render_uncreditable_agents(coverage.uncreditable_record_names))
    lines.append("")
    lines.extend(_render_unreachable_skills(inventory.unreachable))
    return lines


def _render_skill_routes(skill_routes: Sequence[tuple[str, tuple[tuple[str, int], ...]]]) -> list[str]:
    """Per fired skill, its record counts by route (PRD F4 AC1): `tool` is a
    Skill tool call, `typed` a slash command. Both routes count toward the
    one skill; the split only shows how it was reached."""
    if not skill_routes:
        return []
    lines = ["Fired skills by route (record counts; tool = Skill tool call, typed = slash command):"]
    for qualified, counts in skill_routes:
        rendered = ", ".join(f"{route}={count}" for route, count in counts)
        lines.append(f"  {qualified} [skill]: {rendered}")
    lines.append("")
    return lines


def _render_uncreditable_agents(names: Sequence[str]) -> list[str]:
    """PRD F4 AC4: agent records that name neither an inventory entry, a
    built-in agent type nor a dispatched type -- not counted anywhere."""
    if not names:
        return []
    lines = [
        "",
        f"{len(names)} agent record(s) named neither an inventory entry, a built-in agent type nor "
        "a dispatched type -- uncreditable (may be a spawn name); not counted:",
    ]
    lines.extend(f"  {name}" for name in names)
    return lines


def _render_git_overrides(operation: GitOperation) -> str:
    """The clause's overrides, the first-position one marked. `override_first`
    belongs to the whole command, so it can name an override set on another
    clause; it is then listed after this clause's own."""
    names = operation.overrides.split()
    first = operation.override_first
    rendered = [f"{name} (first position)" if name == first else name for name in names]
    if first and first not in names:
        rendered.append(f"{first} (first position, on another clause)")
    return ", ".join(rendered)


def _render_git_operation(operation: GitOperation, count: int) -> str:
    line = " ".join(part for part in (operation.subcommand, operation.action) if part)
    details = []
    if operation.flags:
        details.append(f"flags: {operation.flags}")
    overrides = _render_git_overrides(operation)
    if overrides:
        details.append(f"overrides: {overrides}")
    if details:
        line += " -- " + "; ".join(details)
    if operation.truncated:
        line += " [truncated]"
    if count > 1:
        line += f" ({count} records)"
    return line


def _group_git_operations(operations: Sequence[GitOperation]) -> dict[str, dict[str, Counter]]:
    """session -> caller -> operation counts, each level in first-seen order."""
    groups: dict[str, dict[str, Counter]] = {}
    for operation in operations:
        by_caller = groups.setdefault(operation.session, {})
        by_caller.setdefault(operation.caller, Counter())[operation] += 1
    return groups


def _render_git_operations(operations: Sequence[GitOperation]) -> list[str]:
    """PRD F4 AC3/AC5: git records by session, then caller -- or, with none,
    that none were recorded, which is not evidence that git was not used."""
    if not operations:
        return [
            "Git operations: no git activity was recorded. That is not proof none happened -- "
            "read-only git commands are never recorded, some invocations are not recognised "
            "(git behind xargs, find -exec or a script file), and a session whose PreToolUse "
            "registration does not cover Bash records none.",
            "",
        ]
    lines = [f"Git operations ({len(operations)} record(s), grouped by session, then caller):"]
    for session, by_caller in _group_git_operations(operations).items():
        lines.append(f"  session {session or '(none recorded)'}:")
        for caller, counts in by_caller.items():
            lines.append(f"    {caller}:")
            lines.extend(f"      {_render_git_operation(op, count)}" for op, count in counts.items())
    lines.append("")
    return lines


def _format_minutes(value: float | int) -> str:
    """A median is a half minute when the count is even; a whole value prints without `.0`."""
    return str(int(value)) if value == int(value) else f"{value:.1f}"


def _render_background_checkins(checkins: BackgroundCheckins) -> list[str]:
    """PRD F6: arms per step, cap hits, window ends with median and longest
    length, refusals per caller -- or, with none, that none were recorded."""
    refusals = sum(checkins.refusals_by_caller.values())
    if not (checkins.arms or checkins.cap_hits or checkins.window_ends or refusals):
        return [
            "Background check-ins: none recorded. That is not proof none happened -- "
            "recording may be off or check-ins did not arm.",
            "",
        ]
    lines = [
        f"Background check-ins: {checkins.arms} arm(s), {checkins.cap_hits} cap hit(s), "
        f"{checkins.window_ends} window end(s), {refusals} guard refusal(s)"
    ]
    if checkins.arms_by_step:
        steps = ", ".join(f"{step}: {count}" for step, count in sorted(checkins.arms_by_step.items()))
        lines.append(f"  arms by step: {steps}")
    if checkins.window_minutes:
        lines.append(
            "  window length (minutes to the first stop with nothing running): "
            f"median {_format_minutes(statistics.median(checkins.window_minutes))}, "
            f"longest {max(checkins.window_minutes)}"
        )
    if refusals:
        by_caller = sorted(checkins.refusals_by_caller.items(), key=lambda item: (-item[1], item[0]))
        lines.append("  guard refusals by caller: " + ", ".join(f"{caller}: {count}" for caller, count in by_caller))
    lines.append("  (a window length is the time to the first stop with nothing running, not the end of the work)")
    lines.append("  (refusals are not recorded while CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1 is set)")
    lines.append("")
    return lines


def _format_ms(value: float) -> str:
    """Render one hook duration's `ms` value for display.

    A real record now always carries a whole number of milliseconds
    (`timed-wrapper.sh`'s `_timed_wrapper_secs_to_ms` converts %3R seconds
    to integer ms before writing), and `f"{value} ms"` on a `float` like
    `502.0` would print "502.0 ms" -- correct, but noisier than it needs to
    be. `504 ms` reads better than `504.0 ms`, matching how `_parse_bytes`
    results render elsewhere in this file (as plain integers, never with a
    trailing `.0`). A genuinely fractional value -- only ever seen from a
    hand-built test fixture, since no real record produces one any more --
    still prints in full rather than losing precision by truncating it.
    """
    if value == int(value):
        return str(int(value))
    return str(value)


def _render_hook_durations(hooks: HookDurationReport) -> list[str]:
    """Wrapper-sourced hook durations, single-invocation-scoped (SDD-AC-17).

    Leads with the honesty case (no `kind: hook` record at all -> "not
    installed", never "0 hooks" -- same posture as `_render_recording_status`
    for an empty record). Otherwise lists each `(hook_event, matcher)` pair's
    own `scope_note: single` durations -- traceable to the one hook
    invocation that produced each one -- and states, rather than hides, how
    many records were excluded as batch-scoped or unscoped.
    """
    if not hooks.installed:
        return [
            "Hook timing: NOT INSTALLED -- no `kind: hook` record was found in this log. "
            "This does not mean no hook took time; timed-wrapper.sh is installed only for "
            "the duration of a deliberate investigation, so its absence is the normal state.",
            "",
        ]

    lines = ["Hook durations (timed-wrapper.sh, scope_note: single only):"]
    if not hooks.entries:
        lines.append(
            "  none -- every `kind: hook` record present was batch-scoped or carried no "
            "scope_note (see below); none is a single hook's own duration."
        )
    for entry in hooks.entries:
        lines.append(f"  {entry.hook_event} / {entry.matcher} ({len(entry.invocations)} invocation(s)):")
        for invocation in entry.invocations:
            ms_text = f"{_format_ms(invocation.ms)} ms" if invocation.ms is not None else "unmeasurable"
            exit_text = str(invocation.exit) if invocation.exit is not None else "unmeasurable"
            lines.append(f"    {ms_text} (exit {exit_text})")
    if hooks.batch_count:
        lines.append(
            f"  {hooks.batch_count} record(s) carried scope_note: batch and are EXCLUDED above -- "
            "a batch figure covers several hooks collapsed into one measurement group (ADR-7) and "
            "must never be shown as any single hook's own duration."
        )
    if hooks.unscoped_count:
        lines.append(
            f"  {hooks.unscoped_count} record(s) carried no usable scope_note at all and are "
            "EXCLUDED above for the same reason -- never assumed to mean a single invocation."
        )
    lines.append("")
    return lines


def build_load_report(
    stats: dict[str, InstructionFileStats],
    inventory: Sequence[str],
    unparseable: int = 0,
    git_filtered: bool = True,
    # `None` defaults keep T3.1's pre-existing callers/tests working unchanged
    # (see docstring), but this wiring is load-bearing: `main()` is the only
    # real caller, a future caller that forgets `recording=` silently loses
    # the one section this task guarantees, and the CLI test asserting on
    # actual stdout (test_cli_end_to_end_prints_report_for_fixture_events)
    # is what pins that it stays wired.
    byte_stats: ByteAccounting | None = None,
    recording: RecordingStatus | None = None,
    # spec-019 T3.3 ruling (a): same optional-parameter posture again -- `None`
    # by default so every pre-existing caller/test keeps working unchanged.
    # Per-home sub-lines beneath the recording-state headline; see
    # `_render_home_statuses` for why the caller (`_build_source_report`)
    # decides whether to pass anything at all.
    home_statuses: Sequence[tuple["sources.HomeStatus", str | None]] | None = None,
    # T3.3: same optional-pair posture as byte_stats/recording above -- both
    # `None` by default so every pre-existing caller/test keeps working
    # unchanged, both required together to render the section at all.
    skill_agent_inventory: SkillAgentInventory | None = None,
    firing: FiringCoverage | None = None,
    # T3.4: same optional-parameter posture as byte_stats/recording/
    # skill_agent_inventory above -- `None` by default so every pre-existing
    # caller/test keeps working unchanged; `main()` is the only real caller,
    # pinned by the CLI end-to-end test asserting on actual stdout.
    hooks: HookDurationReport | None = None,
    # spec-019 T3.3 ruling (h): same optional-parameter posture again -- one
    # more `None`-default keyword, never a branch on how many sources exist.
    # This function still renders exactly ONE source's content; the loop
    # over several sources lives in `build_multi_source_report`, not here.
    section_title: str | None = None,
    # spec-021 T4.2: same optional-parameter posture -- `None` omits the git
    # section, so every pre-existing caller/test keeps working unchanged.
    git_ops: Sequence[GitOperation] | None = None,
    # spec-030 T2.1 (ADR-7): same posture -- `None` omits the check-in section.
    checkins: BackgroundCheckins | None = None,
) -> str:
    """Render the load report: per-file counts and reasons, and what never loaded.

    States which inventory was used, how many entries it found, and whether
    gitignore filtering was applied to the walk, so a surprising coverage
    figure can be traced to the denominator rather than assumed to be about
    usage (SDD/The two inventories, last line, and the second amendment,
    2026-09-07). `git_filtered=False` means the walk is unfiltered because
    git was unavailable or `repo_root` was not a repository.

    `byte_stats` and `recording` are optional (T3.2, added after this
    function's original contract) so every pre-existing caller and test
    keeps working unchanged when it does not pass them. When `recording` IS
    given, its verdict is rendered FIRST, ahead of the inventory line and
    everything else -- the honesty rule (SDD-AC-15) is that an empty or
    stale record must lead with the recording state, never with a load
    figure presented as if it were a finding.

    `home_statuses` is optional (spec-019 T3.3 ruling (a), same posture):
    when given, one sub-line per `(HomeStatus, newest_ts)` pair renders
    directly beneath the recording-state headline, naming that home's own
    state -- see `_render_home_statuses`. `_build_source_report` passes this
    only for a source with more than one home; a single-home source's
    headline already IS that home's state, so no sub-line would add anything.

    `skill_agent_inventory` and `firing` are optional (T3.3, same posture):
    when both are given, a final section states the skill/agent inventory
    size, coverage as a fraction, and every entry that never fired --
    reported as UNUSED, never as missing (SDD-AC-18, PRD F8). When
    `skill_agent_inventory.unreachable` is non-empty, that same section also
    names each nested `SKILL.md` the harness cannot discover at all --
    reported as UNREACHABLE, never as unused or never-fired, and never
    folded into the coverage fraction (third amendment, 2026-09-07, T3.3).

    `hooks` is optional (T3.4, same posture): when given, a final section
    states each wrapper-sourced `scope_note: single` hook duration against
    its `hook_event`/`matcher` (SDD-AC-17), or -- when the log carries no
    `kind: hook` record at all -- that hook timing is not installed, never
    "0 hooks". A `scope_note: batch` or unscoped record is counted but never
    shown as a single hook's own duration (ADR-7).

    `section_title` is optional (spec-019 T3.3, same posture): when given,
    a header line leads the whole report, ahead of even the recording-state
    line. Set by `_build_source_report` to a source's own `label`
    (never its `repo_root.name` -- ruling (f): the label is what a human
    chose to tell sources apart, the basename is only how the data itself is
    keyed). This function still renders exactly one source's content and
    never branches on how many sources exist -- looping is the caller's job.

    `git_ops` is optional (spec-021 T4.2, same posture): when given, a section
    lists this source's git records by session, then caller, or says none
    were recorded and that this is not proof none happened (PRD F4 AC3/AC5).

    `checkins` is optional (spec-030 T2.1, same posture): when given, a section
    after the git section counts this source's background check-in records, or
    says none were recorded and that this is not proof none happened (PRD F6).
    """
    lines: list[str] = []

    if section_title is not None:
        lines.append(f"=== {section_title} ===")
        lines.append("")

    if recording is not None:
        lines.extend(_render_recording_status(recording))

    if home_statuses is not None:
        lines.extend(_render_home_statuses(home_statuses))

    mode = (
        "gitignore-filtered" if git_filtered
        else "unfiltered -- git unavailable or repo_root is not a git repository"
    )
    lines.append(
        f"Instruction inventory (filesystem walk, {mode}): "
        f"{len(inventory)} configured file(s) found."
    )
    if unparseable:
        lines.append(f"{unparseable} log line(s) could not be parsed and were skipped.")
    lines.append("")

    if byte_stats is not None:
        lines.extend(_render_byte_accounting(byte_stats))

    lines.append(f"Loaded instruction files ({len(stats)}):")
    for path in sorted(stats):
        entry = stats[path]
        if len(entry.scope_stats) > 1:
            for scope in sorted(entry.scope_stats):
                label = f"{path} [{scope or 'unknown scope'}]"
                lines.append(_render_instruction_line(label, entry.scope_stats[scope]))
        else:
            lines.append(_render_instruction_line(path, entry))

    missing = never_loaded(inventory, stats)
    lines.append("")
    lines.append(f"Configured but never loaded ({len(missing)}):")
    for path in missing:
        lines.append(f"  {path}")

    if skill_agent_inventory is not None and firing is not None:
        lines.append("")
        lines.extend(_render_firing_coverage(skill_agent_inventory, firing))

    if git_ops is not None:
        lines.append("")
        lines.extend(_render_git_operations(git_ops))

    if checkins is not None:
        lines.append("")
        lines.extend(_render_background_checkins(checkins))

    if hooks is not None:
        lines.append("")
        lines.extend(_render_hook_durations(hooks))

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Per-source rendering (spec-019 T3.3, ADR-7): several sources read without
# ever pretending they are one repository -- see the module docstring above
# and phase-3.md's T3.3 rulings (f)-(k), plus T3.2's ruling (a) (the per-home
# sub-lines), which T3.2 could only deliver the data for.
# ---------------------------------------------------------------------------


def _home_identity(home: Path) -> object:
    """The physical directory behind `home`: device and inode when it exists,
    so a bind mount and its mount point compare equal; else its resolved path."""
    try:
        st = home.stat()
    except OSError:
        return home.resolve()
    return (st.st_dev, st.st_ino)


def _distinct_homes(source: sources.Source) -> list[Path]:
    """The source's homes, one per physical directory (#245), in config order."""
    seen: set[object] = set()
    homes: list[Path] = []
    for home_status in source.homes:
        key = _home_identity(home_status.home)
        if key not in seen:
            seen.add(key)
            homes.append(home_status.home)
    return homes


def _denials_lines(source: sources.Source, period: denials.Period) -> list[str]:
    """spec-024 F1: a disabled source's transcripts are never touched -- only the
    opt-in line renders. An enabled one is read from its configured `repo_root`
    (the main checkout, so worktree sessions count too) over its distinct homes."""
    if not source.denials:
        return denials.render_not_enabled(source.label)
    return denials.build_section(source.repo_root, _distinct_homes(source), period)


def _build_source_report(
    source: sources.Source, now: datetime, period: denials.Period | None = None
) -> tuple[str, list[dict]]:
    """One source's section: its own records, own inventory, own honesty
    verdicts -- never pooled with any other source's.

    Returns `(text, records)` (spec-019 T3.4 ruling (o)): this is the only
    place a source's homes are ever read, so the firing-coverage union
    (ADR-8), built in `main()` after `build_multi_source_report`'s loop, must
    thread these records back rather than re-reading every source's homes a
    second time -- which would duplicate I/O and invite the two paths to
    drift.

    Ruling (j): each home's stream is read with `read_events`, which is safe
    on a path that does not exist yet (`rotation_chain` returns `[]`), so a
    *missing* or *not yet recording* home needs no special case here. The
    homes' streams CONCATENATE for this one source -- it is one repository,
    and `newest_ts`/`recording_status` taking the max across the
    concatenation is exactly why that is honest (the same rotated-chain
    merge `read_events` already performs one level up). Concatenating two
    DIFFERENT sources' streams is the ADR-7 collapse and never happens here
    -- each call to this function sees exactly one source.

    Ruling (i): each home's own `walk_instruction_inventory(repo_root, home)`
    is combined via `_combine_inventories` (union `entries`, AND
    `git_filtered`), walked from the one shared `repo_root` (SDD-AC-25,
    CON-6) -- never one home's walk standing in for the whole source.

    Ruling (f): `instruction_stats_by_repo`'s outer key is the record's own
    `repo` field, which `logwrite.sh` freezes to `repo_root`'s basename --
    not `source.label`, which is free text a human chose. Looked up by
    `source.repo_root.name`, rendered under `source.label`.

    Ruling (k) (T3.3) fixed `skill_agent_inventory`, `firing` and `hooks` all
    to `None` here, as T3.3's clean insertion point for T3.4. Ruling (q)
    (T3.4) completes the `hooks` stub: hook timing is NOT a union -- ADR-7
    says per repository, same as recording status and byte accounting -- so
    it is computed here, from this one source's own concatenated stream, and
    `skill_agent_inventory`/`firing` stay `None`: the firing-coverage union
    (ADR-8) is the one figure that DOES union, and it is built in `main()`
    after `build_multi_source_report`'s loop, never inside it (ruling (n)).

    Ruling (a) (spec-019 T3.2, completed here): `source.homes` carries each
    home's classified `state`, computed and tested since T3.2 but never
    rendered until now. With more than one home, `home_statuses` is passed
    through to `build_load_report` so `_render_home_statuses` can list every
    home beneath the headline; a single-home source passes `None` -- that one
    home's state already IS the headline, verbatim.

    spec-024 T3.1: the section ends with the denials lines for `period`
    (default: the 28 days ending `now`) -- never pooled across sources (PRD
    F3 AC4), and for a source without `denials = true` only the opt-in line,
    its transcripts never read (F1). The text ends with one newline, so
    sections joined by a newline are one blank line apart.
    """
    records: list[dict] = []
    unparseable_total = 0
    home_inventories: list[InstructionInventory] = []
    # Ruling (a): each home's OWN newest_ts, from that home's own stream
    # before the homes concatenate below -- never the source's merged value,
    # so a stale or missing second home can never borrow a healthy sibling's
    # timestamp in the sub-line `_render_home_statuses` renders for it.
    home_statuses: list[tuple[sources.HomeStatus, str | None]] = []
    # #245: two configured homes can be one directory (in a dev container `~`
    # is the bind-mounted `claude-docker-home`). Each physical record is read
    # once; every configured home still gets its own sub-line.
    seen_homes: set[object] = set()

    for home_status in source.homes:
        events_path = _resolve_events_path(None, source.repo_root, home_status.home)
        home_records, home_unparseable = read_events(events_path)
        home_key = _home_identity(home_status.home)
        if home_key not in seen_homes:
            seen_homes.add(home_key)
            records.extend(home_records)
            unparseable_total += home_unparseable
        home_inventories.append(walk_instruction_inventory(source.repo_root, home_status.home))
        home_statuses.append((home_status, newest_ts(home_records)))

    inventory = _combine_inventories(home_inventories)
    stats = instruction_stats_by_repo(records).get(source.repo_root.name, {})
    byte_stats = byte_accounting(records)
    recording = recording_status(records, now)
    # Ruling (q): hook timing is per source, never unioned -- ADR-7 -- so
    # it is computed here, over this one source's own concatenated stream.
    hooks = hook_duration_stats(records)

    text = build_load_report(
        stats,
        inventory.entries,
        unparseable_total,
        inventory.git_filtered,
        byte_stats=byte_stats,
        recording=recording,
        # Ruling (a): a lone home's state already IS the headline verbatim --
        # a sub-line would only restate it, so only a multi-home source gets
        # one.
        home_statuses=home_statuses if len(home_statuses) > 1 else None,
        skill_agent_inventory=None,
        firing=None,
        hooks=hooks,
        section_title=source.label,
        # Per source like hook timing, never unioned (019 ADR-7).
        git_ops=git_operations(records),
        checkins=background_checkins(records),
    )
    if period is None:
        period = denials.period_from_args(None, None, now)
    return "\n".join([text, *_denials_lines(source, period)]), records


def build_multi_source_report(
    config_sources: Sequence[sources.Source], now: datetime, period: denials.Period | None = None
) -> tuple[str, list[tuple[sources.Source, list[dict]]]]:
    """The config-driven report: one section per configured source, joined.

    `now` is an explicit parameter -- never `datetime.now()` read inside
    this function -- matching `recording_status`'s own purity contract
    above; `main()` is the only caller that ever supplies a real wall-clock
    value.

    Every honesty verdict (recording status, byte accounting, never-loaded)
    is computed and rendered per source by `_build_source_report`, never
    pooled -- ADR-7: merging is not uniformly safe, and one live source
    would otherwise report the whole set as fresh, hiding a source that
    stopped recording months ago (the exact inversion of SDD-AC-15, one
    level up).

    Returns `(text, source_records)` (spec-019 T3.4 ruling (o)):
    `source_records` pairs each source with the records `_build_source_report`
    already read for it, so `main()` can build the firing-coverage union
    (ADR-8) without re-reading every source's homes a second time.

    `period` is the denials reporting window (spec-024 ADR-7), parsed once in
    `main()` and handed to every source unchanged. Each section ends with a
    newline, so a newline between them leaves exactly one blank line.
    """
    built = [_build_source_report(source, now, period) for source in config_sources]
    sections = [text for text, _ in built]
    source_records = [(source, records) for source, (_, records) in zip(config_sources, built)]
    return "\n".join(sections), source_records


# ---------------------------------------------------------------------------
# The one union: firing coverage across sources (spec-019 T3.4, ADR-8).
#
# ADR-7 says every OTHER per-source analysis above must stay split, never
# merged -- but firing coverage is the one figure ADR-8 says gains from
# merging, because it needs no repository identity: a skill either shipped
# in the inventory or it did not, and whether it fired in one source or
# several is exactly the question this union answers. The denominator is
# NEVER globbed across sources (ADR-8's whole point): it is walked once, from
# the shipping repository (`args.repo_root` in `main()`), never from any
# `Source.repo_root`, which are targets -- ruling (l). Both the union figure
# and the per-source detail beside it render in `main()`, after the joined
# per-source sections, never inside `_build_source_report` (ruling (n)).
# ---------------------------------------------------------------------------


def union_fired_names(fired_by_source: Iterable[set[tuple[str, str]]]) -> set[tuple[str, str]]:
    """The union numerator across every source (ADR-8, ruling (m)).

    Safe to build from already-pooled `fired_names` or from a plain union of
    per-source sets -- measured identical, because `fired_names` carries no
    cross-record state -- but every caller in this module supplies one set
    per source, so the union is built here rather than by pooling records
    first, keeping this function's contract explicit rather than relying on
    that equivalence silently.
    """
    union: set[tuple[str, str]] = set()
    for fired in fired_by_source:
        union |= fired
    return union


def _firing_divergence(
    fired_entries_by_label: dict[str, list[InventoryEntry]], label: str
) -> list[InventoryEntry]:
    """Entries that fired in at least one OTHER source but not in `label`'s
    own (ruling (p)) -- the PRD's actual question, "fired in both places it
    should", not merely "fired somewhere". Sorted by `qualified` for stable
    rendering, the same convention `firing_coverage` uses for `fired`/`unused`.
    """
    this_source = set(fired_entries_by_label[label])
    other_sources: set[InventoryEntry] = set()
    for other_label, entries in fired_entries_by_label.items():
        if other_label != label:
            other_sources.update(entries)
    return sorted(other_sources - this_source, key=lambda e: e.qualified)


def _render_firing_coverage_union(
    inventory: SkillAgentInventory, union_coverage: FiringCoverage
) -> list[str]:
    """The union figure (ruling (n)): reuses `_render_firing_coverage` --
    same rendering `_print_single_record_report` already uses for a single
    source -- under a header that says plainly this is a union, not any one
    source's own count.
    """
    lines = ["=== Firing coverage: union across all sources (ADR-8) ===", ""]
    lines.extend(_render_firing_coverage(inventory, union_coverage))
    return lines


def _render_per_source_firing_detail(
    inventory: SkillAgentInventory,
    fired_by_source: Sequence[tuple[str, set[tuple[str, str]]]],
    route_counts_by_source: dict[str, RouteCounts] | None = None,
) -> list[str]:
    """Per-source coverage detail beside the union figure (ruling (p)): for
    each source, how many of the shipped inventory fired there, and which
    entries no record there names -- the divergence the union figure alone
    cannot show. Unmatched/ambiguous record names are deliberately NOT
    repeated here: ruling (p) pools those on the union figure only, since no
    acceptance criterion asks for per-source attribution of a name that
    matched no entry at all.

    A gap is an absence of RECORDS and never evidence that the entry did not
    run. `SubagentStart`'s `agent_type` is the agent's NAME -- the hooks
    documentation defines it as "Agent name (for example, `Explore` or
    `security-reviewer`)" -- so a subagent dispatched with a `name:` records
    that name and cannot be credited to its inventory entry at all. Measured
    2026-09-22: this section listed two reviewer agents as absent from the
    shipping repository while the transcripts showed 23 and 15 runs there.
    The counts were right; the sentence around them was not, so the sentence
    is what changed. Since spec-021 a `dispatch` record credits the type, so
    that blindness is scoped to records written before dispatch recording.

    `route_counts_by_source` (per label, from `firing_route_counts`; spec-021
    T4.1) applies the same typed exact-match rule per source as the union
    does; without it a source keeps the pre-h2 join.
    """
    denominator = len(inventory.entries)
    route_counts_by_source = route_counts_by_source or {}
    fired_entries_by_label = {
        label: firing_coverage(inventory.entries, fired, route_counts_by_source.get(label)).fired
        for label, fired in fired_by_source
    }
    lines = [
        "Per-source firing detail:",
        "  An entry listed below is absent from this source's RECORDS -- it is not shown to be",
        "  absent from this source. In records written before dispatch recording, a subagent",
        "  dispatched with a `name:` records only that name in `agent_type` (the payload carries",
        "  the agent's name, not its type), so it leaves no trace under its own entry;",
        "  a `dispatch` record credits its `subagent_type`.",
    ]
    for label, _ in fired_by_source:
        fired_here = fired_entries_by_label[label]
        lines.append(f"  {label}: {len(fired_here)}/{denominator} of the shipped inventory fired here.")
        gap = _firing_divergence(fired_entries_by_label, label)
        if gap:
            lines.append(f"    fired in another source, no record here names it ({len(gap)}):")
            for entry in gap:
                lines.append(f"      {entry.qualified} [{entry.kind}]")
    lines.append("")
    return lines


# ---------------------------------------------------------------------------
# CLI entry point.
# ---------------------------------------------------------------------------


def _resolve_events_path(data_dir_override: str | None, repo_root: Path, home_dir: Path) -> Path:
    """Mirror `_observability_data_dir` (logwrite.sh, ADR-1) for the CLI only.

    Not used by any of the pure per-file/per-repo analysis functions above
    -- those take records directly, which is the point: they never need this
    resolution. `main()`'s single-record path uses it with `data_dir_override`
    honoured; `_build_source_report` (spec-019 T3.3) also calls it, once per
    home, but always with `data_dir_override=None` -- `--data-dir` is a
    single-record CLI convenience with no meaning once several sources are in
    play (ruling (h): "no argument reads the config").
    """
    if data_dir_override:
        data_dir = Path(data_dir_override)
    else:
        data_dir = home_dir / ".claude" / "plugins" / "data" / f"observability-{repo_root.name}"
    return data_dir / "observability" / "events.jsonl"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--events", type=Path, default=None,
        help="Path to events.jsonl (default: resolved the same way logwrite.sh does)",
    )
    parser.add_argument(
        "--repo-root", type=Path, default=Path.cwd(),
        help="Repo root for path redaction and the instruction inventory walk",
    )
    parser.add_argument(
        "--home", type=Path, default=Path.home(),
        help="Home directory for the instruction inventory walk",
    )
    parser.add_argument(
        "--data-dir", default=None,
        help="Override for $CLAUDE_OBSERVABILITY_DATA-style data directory",
    )
    period_options = parser.add_mutually_exclusive_group()
    period_options.add_argument(
        "--denials-weeks", type=int, default=None, metavar="N",
        help="Denials period: the last N calendar weeks, Monday-based, the current one partial",
    )
    period_options.add_argument(
        "--denials-since", default=None, metavar="YYYY-MM-DD",
        help="Denials period: from this date (00:00 UTC) to now (default: the last 28 days)",
    )
    args = parser.parse_args(argv)
    # datetime.now() is the one place this module reads the wall clock --
    # every pure function below takes `now` as an explicit parameter instead
    # (see RecordingStatus / recording_status, and build_multi_source_report),
    # so only this CLI wrapper is untestable-by-construction, exactly like
    # `Path.cwd()`/`Path.home()` above. spec-024 ADR-7: the denials period is
    # parsed here, once, so a bad or combined option exits before any source
    # is read.
    now = datetime.now(timezone.utc)
    try:
        period = denials.period_from_args(args.denials_weeks, args.denials_since, now)
    except ValueError as exc:
        parser.error(str(exc))

    # spec-019 T3.3 ruling (h): `--events` continues to mean "this one
    # record" -- when given, the config is never consulted at all, and this
    # is today's rendering path, completely unchanged (SDD-AC-24's golden
    # fixture pins this branch byte-for-byte).
    if args.events is not None:
        return _print_single_record_report(args.events, args)

    # No `--events`: load the locations config and loop. An absent config
    # file and a config with zero `[[source]]` entries both come back as an
    # empty list from `sources.load_sources` and fall back to the single-
    # record path identically -- there is no third case (ruling (h)).
    config_path = args.repo_root / ".claude" / sources.CONFIG_FILENAME
    config_sources = sources.load_sources(config_path, default_home=args.home)
    if not config_sources:
        events_path = _resolve_events_path(args.data_dir, args.repo_root, args.home)
        return _print_single_record_report(events_path, args)

    joined_text, source_records = build_multi_source_report(config_sources, now, period)
    print(joined_text)

    # spec-019 T3.4 (ruling (n)): the firing-coverage union (ADR-8) and the
    # per-source detail beside it render HERE, after the per-source loop
    # above -- never inside `_build_source_report` (ruling (k)). The
    # denominator is walked ONCE, from `args.repo_root` -- the shipping
    # repository -- never from any `Source.repo_root`, which are targets
    # (ruling (l)): a target's own local agents must never enter it.
    inventory = walk_skill_agent_inventory(args.repo_root)
    events_by_source = [(source.label, firing_events(records)) for source, records in source_records]
    fired_by_source = [(label, _fired_pairs(events)) for label, events in events_by_source]
    union_coverage = firing_coverage(
        inventory.entries,
        union_fired_names(fired for _, fired in fired_by_source),
        firing_route_counts(event for _, events in events_by_source for event in events),
    )
    route_counts_by_source = {label: firing_route_counts(events) for label, events in events_by_source}
    # The joined sections end with a newline, so print() already left one blank line here.
    print("\n".join(_render_firing_coverage_union(inventory, union_coverage)))
    print("\n".join(_render_per_source_firing_detail(inventory, fired_by_source, route_counts_by_source)))
    return 0


def _print_single_record_report(events_path: Path, args: argparse.Namespace) -> int:
    """Today's `--events` rendering path (pre-spec-019-T3.3), extracted from
    `main()` unchanged so both the `--events` branch and the config-absent/
    empty fallback (ruling (h)) render identically without duplicating the
    body. `main()`'s `--events` branch is the ONLY caller SDD-AC-24's golden
    fixture exercises; the fallback branch reaches this same code by
    resolving `events_path` itself first.
    """
    if not rotation_chain(events_path):
        print(f"No record found at {events_path} (or any of its rotated generations).")
        return 0

    records, unparseable = read_events(events_path)
    stats = instruction_stats(records)
    inventory = walk_instruction_inventory(args.repo_root, args.home)
    byte_stats = byte_accounting(records)
    recording = recording_status(records, datetime.now(timezone.utc))
    skill_agent_inventory = walk_skill_agent_inventory(args.repo_root)
    events = firing_events(records)
    firing = firing_coverage(skill_agent_inventory.entries, _fired_pairs(events), firing_route_counts(events))
    hooks = hook_duration_stats(records)
    print(
        build_load_report(
            stats,
            inventory.entries,
            unparseable,
            inventory.git_filtered,
            byte_stats=byte_stats,
            recording=recording,
            skill_agent_inventory=skill_agent_inventory,
            firing=firing,
            hooks=hooks,
            git_ops=git_operations(records),
            checkins=background_checkins(records),
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

---
title: "Phase 1: Checkpoint Core"
status: completed
version: "1.0"
phase: 1
---

# Phase 1: Checkpoint Core

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Building Block View/Components; lines: 253-272]`
- `[ref: SDD/Internal API Changes; lines: 319-339]` function table for `lib/checkpoint.py`
- `[ref: SDD/Application Data Models; lines: 341-378]` frontmatter keys and outcome event
- `[ref: SDD/Complex Logic; lines: 543-559]` switch precedence algorithm
- `[ref: SDD/Error Handling; lines: 529-541]`
- `[ref: SDD/Implementation Gotchas; lines: 723-733]`

**Key Decisions**:
- ADR-2: bool-only `[tcs] compaction_checkpoint`, repo key over global key, any fault = off; never raises.
- ADR-3: `writer` absent ⇒ `skill`; unknown keys ignored.
- ADR-4: root = `git -C <cwd> rev-parse --show-toplevel`, fallback `cwd`.
- ADR-5/6: temp file `.session-checkpoint.tmp-<pid>` + `os.replace`; body ≤ 9,000 characters.
- ADR-7: `git check-ignore -q`, 5 s timeout, error ⇒ not ignored.
- ADR-8: JSONL append to `${CLAUDE_PLUGIN_DATA}/compaction-checkpoint.jsonl`; unset ⇒ no-op.

**Dependencies**:
- None. This phase is the foundation for Phase 2.

**Test conventions (all phases)**:
- Tests live in `tests/tcs-helper/`. Import in-process with `from lib.checkpoint import …`: `tests/tcs-helper/conftest.py` already puts `scripts/` on `sys.path`, and only tcs-helper's `lib` is a package (as `test_reflect_utils.py` does).
- Every git fixture uses `git -C <tmp>` with `GIT_CONFIG_GLOBAL=/dev/null` and checks `git init` succeeded, so a failure cannot fall back to the parent repository.
- Point `HOME` at a temp dir in tests that read `~/.claude/startup.toml`; set `CLAUDE_PLUGIN_DATA` explicitly (it is unset outside hooks).
- Python 3.8-compatible stdlib only: no `tomllib`, no `str.removeprefix`; start the module with `from __future__ import annotations` or use `typing.Optional` (the SDD's `str | None` is descriptive); replace a trailing `Z` before `datetime.fromisoformat`.
- Compare paths with `os.path.realpath` on both sides (macOS returns `/private/var/…` from git for `/var/…` temp dirs).

---

## Tasks

Establishes `plugins/tcs-helper/scripts/lib/checkpoint.py`: every rule the three hooks share, unit-tested without subprocessing the hooks.

- [x] **T1.1 Switch, root and git helpers** `[activity: backend-io]`

  1. Prime: ADR-2, ADR-4, ADR-7; switch algorithm `[ref: SDD/Complex Logic; lines: 543-559]` `[ref: SDD/ADR-2, ADR-4, ADR-7; lines: 614-643]`
  2. Test: no files ⇒ off; global `true`, repo absent ⇒ on; global `true`, repo `false` ⇒ off; repo `true`, global absent ⇒ on; key in another section ⇒ ignored; comments/whitespace tolerated; `"true"` string, `1`, `yes` ⇒ off; undecodable bytes or unreadable file ⇒ off and no exception; `repo_root` returns the top-level from a subdirectory, `cwd` outside git, `None` for a missing dir; `in_git_repo` False outside git; `is_ignored` True for a path under an ignoring `.gitignore` rule, False otherwise, False when git is not on PATH (monkeypatched `PATH`); `current_branch` returns the branch name, `None` on detached HEAD and outside git
  3. Implement: `enabled(root)`, `repo_root(cwd)`, `in_git_repo(cwd)`, `checkpoint_path(root)`, `current_branch(root)`, `is_ignored(root, path)` in `plugins/tcs-helper/scripts/lib/checkpoint.py`; every subprocess with `timeout=5`; nothing at import time
  4. Validate: `pytest -q tests/tcs-helper/test_compaction_checkpoint_lib.py`; module docstring notes the second `[tcs]` reader (`prompt_eval.py`) as known debt
  5. Success: switch semantics `[ref: PRD/AC-1.1, AC-1.2, AC-1.3, AC-1.4]`; ignore and repo checks `[ref: PRD/AC-5.1, AC-5.3]` `[ref: SDD/Acceptance Criteria F1, F5; lines: 663-691]`

- [x] **T1.2 Checkpoint file model, extraction, size cap and atomic write** `[activity: domain-modeling]`

  1. Prime: ADR-3, ADR-5, ADR-6, ADR-9; data model; save-decision example; spike summary shape (`<analysis>`/`<summary>` tags) `[ref: SDD/Application Data Models; lines: 341-378]` `[ref: SDD/Example: Save decision; lines: 444-469]` `[ref: SDD/ADR-3, ADR-5, ADR-6, ADR-9; lines: 619-653]`
  2. Test: `read_checkpoint` parses the skill's existing frontmatter (fixture copied from `context-bridge/SKILL.md`) and returns `None` for a missing file, and for a file without frontmatter (`'# body\n'`) returns empty meta with the whole file as body; `writer_of` ⇒ `hook` only for `writer: hook`, `skill` for absent/other; `age_seconds` from `created` (`Z` and `+00:00` forms, through the same parse path used in production so the 3.8–3.10 `Z` trap is covered), `None` when missing/garbage; `extract_section` takes the **last** `## Session checkpoint` heading to the end, drops a trailing `</summary>` and anything after, returns `None` when absent; `render` emits `created` (UTC, `Z`), `branch`, `writer: hook`, `trigger`, `section_found`, `truncated`, the `# Session Checkpoint (automatic)` heading, the fallback note when `section_found` is false, and cuts a 12,000-char section text to 9,000 (heading and notes not counted) plus the truncation note with `truncated: true`; `write_atomic` leaves either the old or the new file byte-for-byte (inject `os.replace` failure ⇒ old file intact, temp removed, returns False); `rename_aside` produces `.consumed-<ts>.md` / `.expired-<ts>.md` and swallows errors; `INSTRUCTIONS` names all six items, says empty items are stated as empty, is worded as additional to other instructions, does not start with `{`, and is under 10,000 characters
  3. Implement: `read_checkpoint`, `writer_of`, `age_seconds`, `extract_section`, `render`, `write_atomic`, `rename_aside`, `INSTRUCTIONS` in `lib/checkpoint.py`
  4. Validate: `pytest -q tests/tcs-helper/test_compaction_checkpoint_lib.py`
  5. Success: format and fallback `[ref: PRD/AC-3.1, AC-3.2, AC-3.3, AC-3.5]`; legacy file counts as skill `[ref: PRD/AC-4.2]`; no partial file `[ref: PRD/AC-7.2]`; instruction content `[ref: PRD/AC-2.1, AC-2.3, AC-2.4]` `[ref: SDD/Acceptance Criteria F2-F4, F7; lines: 669-705]`

- [x] **T1.3 Outcome log** `[activity: observability]`

  1. Prime: ADR-8 and the outcome event model `[ref: SDD/ADR-8; lines: 644-648]` `[ref: SDD/Application Data Models; lines: 360-378]`
  2. Test: with `CLAUDE_PLUGIN_DATA` set, one call appends exactly one valid JSON line carrying `ts`, `event`, `repo`, `outcome` and the passed fields, and writes exactly one stderr line, which contains `note` when given; without the variable, no file is written, the stderr line still is, and no exception; an unwritable directory is ignored; no field contains summary text (pass a long `compact_summary`-like string in a disallowed key ⇒ dropped)
  3. Implement: `log_outcome(event: dict, note=None)` with an allow-list of keys from the data model
  4. Validate: `pytest -q tests/tcs-helper/test_compaction_checkpoint_lib.py`
  5. Success: tracking events available for the KPIs `[ref: PRD/Tracking Requirements]`; log holds no conversation text `[ref: SDD/System-Wide Patterns; lines: 597-602]`

- [x] **T1.4 Phase Validation** `[activity: validate]` `[ref: SDD/Internal API Changes; lines: 319-340]`

  - Run `pytest -q tests/tcs-helper/test_compaction_checkpoint_lib.py` and the full `pytest -q -rs`. Confirm every function in the SDD Internal API table exists with the stated return sentinels and never raises on bad input. Confirm no I/O happens at import.

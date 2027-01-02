---
title: "Phase 1: The rules script"
status: completed
version: "1.0"
phase: 1
---

# Phase 1: The rules script

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Constraints; lines: 74-80]` — CON-3 dirty = tracked changes only
- `[ref: SDD/Data Storage Changes; lines: 380-396]` — the self-ignoring state folder and its files
- `[ref: SDD/Internal API Changes; lines: 400-495]` — C3 CLI: commands, output lines, exit codes
- `[ref: SDD/Application Data Models; lines: 577-607]` — ReviewState, Round, PassResult, Finding, Rejection
- `[ref: SDD/Implementation Examples; lines: 630-726]` — path rule and default list with walkthrough, verdict combination, summary block, tests
- `[ref: SDD/Deployment View; lines: 806-813]` — config semantics (repo array replaces global per key)
- `[ref: SDD/Error Handling; lines: 778-786]`
- `[ref: SDD/Implementation Gotchas; lines: 989-1001]`
- `[ref: research.md/§2, §6]`
- Mirrored code (read-only): `~/Kouzou/pr-reviewer/job/verdict.js`, `job/secondpass.js`, `job/glob.js`, `job/pregates.js` (L5, L46, L135, L223), `runner/runner.js` (L53-98)
- Repo patterns: `plugins/tcs-git-helpers/templates/githooks/lib-harness.sh` (L205-262), `plugins/tcs-helper/scripts/lib/checkpoint.py` (L41-53), `plugins/tcs-workflow/skills/xdd-meta/spec.py`, `tests/test_spec_tier.py`

**Key Decisions**:
- ADR-3: verdict by script; invalid replies never become an approval.
- ADR-5 (revised): state in `<worktree root>/.tcs-pre-pr-review/` with its own `.gitignore` (`*`), keyed by branch and base.
- ADR-6: rejections need a reason; candidates = same path and line missing or within 20; `carry` confirms.
- ADR-7: glob.js dialect; `tomllib`; keys `pre_pr_review_paths_add` / `pre_pr_review_paths_remove`.
- ADR-8: round limit 3, beyond only with `--extend`.
- Package name `pre_pr_review_lib` (tcs-helper tests import a top-level `lib`).

**Dependencies**: none.

---

## Tasks

Delivers `plugins/tcs-workflow/skills/pre-pr-review/pre_pr_review.py` with `pre_pr_review_lib/`: every rule the model must not decide, testable without a model.

- [x] **T1.1 Glob matcher in the PR reviewer's dialect** `[activity: domain-modeling]` `[parallel: true]`

  1. Prime: `job/glob.js` header and tests; SDD Implementation Examples (path rule).
  2. Test: `tests/test_pre_pr_review_globs.py`: `*` and `?` stay within a segment; `**` only as a whole segment (a pattern with `**` inside a segment is refused); a pattern without `/` matches at any depth; a pattern with `/` anchors at the root; a pattern covers everything below a matched directory; case-insensitive; NFC-normalised; paths with `..` or control characters refused; every pattern of the SDD default list matches its example and not its near miss (`README.md` vs `CLAUDE.md`, `plugins/x/CHANGELOG.md`).
  3. Implement: `pre_pr_review_lib/globs.py` with `compile_glob(pattern)` (raises on an invalid pattern) and `glob_matches(pattern, path)`.
  4. Validate: tests pass; standard library only; tests load the package without clashing with tcs-helper's `lib` (run together with `tests/tcs-helper/`).
  5. Success: the default list means the same as the reviewer's `executablePaths` where they overlap `[ref: SDD/ADR-7]`

- [x] **T1.2 Verdict validation and round combination** `[activity: domain-modeling]` `[parallel: true]`

  1. Prime: `job/verdict.js` in full; SDD Verdict combination example; Gotchas (bool `line`, UTF-16 length).
  2. Test: `tests/test_pre_pr_review_verdict.py`: one bare object accepted; exactly one ```json fence with only whitespace around accepted; prose around, two objects, two fences, an array → invalid; duplicate key at any depth → invalid; unknown or missing key at top level and in a finding → invalid; enum violations; `summary` > 600, `title` > 120, `detail` > 600 in UTF-16 units → invalid; `line: true`, `line: 0`, `line: "3"` → invalid; empty `path` → invalid; `approve` with a `low` finding → `changes`, `downgraded`; `approve` with only `info` stays `approve`; error strings carry no model text. Combination: pass 2 required but missing → `unreviewed`; one pass invalid → `unreviewed`; an open non-info finding → `changes`; all non-info findings rejected or carried → `approve`; an unreviewable round's R<n>-LIMIT finding keeps it at `changes` until rejected with a reason.
  3. Implement: `pre_pr_review_lib/verdict.py` with `parse_reply(text) -> PassResult` and `round_verdict(round, rejections) -> str`.
  4. Validate: tests pass; each verdict.js rule has a named test.
  5. Success: `[ref: PRD/F1 AC4, AC5, AC8]`; an approval can only come from valid passes with nothing open `[ref: SDD/ADR-3]`

- [x] **T1.3 Changed paths, pre-gates, the pass-2 rule and the config** `[activity: backend-api]`

  1. Prime: `lib-harness.sh` L205-262 (diff-tree records), `secondpass.js`, `pregates.js` (L46, L135, L223), `checkpoint.py` L41-53 (bytes, surrogateescape, timeout); SDD default list and walkthrough table; Deployment View config semantics.
  2. Test: `tests/test_pre_pr_review_paths.py` with temp git repos (`git -C`, `GIT_CONFIG_GLOBAL=/dev/null`, `XDG_CONFIG_HOME` to a missing dir): every row of the SDD walkthrough table; a rename checked under both names; a new file with mode 100755 outside the list → pass 2; a mode field that is not six octal digits → executable; a mode change on an existing file only → by path; a path with a newline or non-UTF-8 byte parsed and escaped on output; pre-gates: 1501 diff lines (additions + deletions), 51 files, a 200 001-byte file, a binary file, a NUL byte in an added line → unreviewable with the right `<which>`; config: repo file adds a pattern, global file removes one, the repo array replaces the global one per key, a key missing in the repo falls back to global; TOML error, unreadable file, non-list value, `tomllib` missing (monkeypatched ImportError) → default list and `config=ignored:<reason>`; a removed pattern that is not in the default is ignored.
  3. Implement: `pre_pr_review_lib/paths.py` with `changed_entries(root, base, head)`, `DEFAULT_PATTERNS`, `load_config(root, base, home=None)`, `effective_patterns(config)`, `pass2_paths(entries, patterns)`, `needs_pass2(entries, patterns)`, `unreviewable(root, base, head, entries)`.
  4. Validate: tests pass; git runs with `LC_ALL=C`, `GIT_NO_LAZY_FETCH=1`, list argv, a timeout and stdin closed.
  5. Success: `[ref: PRD/F2 AC1-AC6]`; `[ref: SDD/Implementation Examples; lines: 632-672]`

- [x] **T1.4 State and the command-line interface** `[activity: backend-api]`

  1. Prime: SDD C3 CLI, data models, summary block example, test examples, Error Handling; `tests/test_dispatch_detection.py` L321-335 and `tests/test_agents_md_tree.py` L62-69 (skill count and names).
  2. Test: `tests/test_pre_pr_review_cli.py` runs the script as a subprocess against temp repos with an `origin` remote:
     - `init`: resolves default branch and base; refuses a tracked-dirty tree, an unresolvable base and an empty diff with exit 2 and `reason=`; an untracked file (e.g. `docs/ai/memory/yolo-review.md`) does not count as dirty; creates the folder with a `.gitignore` holding `*` and `git status --porcelain` stays empty; keeps state (`state=kept`) on the same branch and base, resets it otherwise.
     - `round`: writes an input file with the delimiter lines around title, body, file list and diff; the delimiter is absent from the data; five forced collisions → exit 3 `reason=delimiter`; prints `round=`, `head=`, `pass2=`, `pass2_paths=`, `unreviewable=`, `input=`, `delimiter=`, `passes=`; records `--tests`; refuses a dirty tree; replaces a round that has no valid record (same N); a fourth round exits 2 `reason=limit`, with `--extend` it runs and is recorded.
     - `record`: refuses when HEAD moved (exit 2 `reason=head_moved`); exits 3 on an invalid reply; prints `downgraded=`; assigns ids `R<n>-P<p>-<k>`; prints `candidate=` for earlier rejections on the same path with line missing or within 20, and none beyond 20.
     - `reject` / `carry`: empty reason → exit 2 `reason=empty_reason`; carry to an id without a reason → exit 2 `reason=no_reason`; unknown id → 64.
     - `verdict`: the combination; exit 3 when unreviewed; R<n>-LIMIT counted in `open=`; re-running without a new round at the same HEAD returns the stored verdict.
     - `summary`: lists rounds, pass 2, rejected findings with reasons and open findings, says the PR reviewer still decides, never contains "approved" or "approval"; `--yolo` marks open findings "open, not fixed"; an unreviewed last round prints "did not complete"; `skipped-note` prints the did-not-run block.
     - `yolo-log` appends one memory-add entry per open finding; `clear` removes the folder; usage errors and missing state exit 64; state survives between processes.
  3. Implement: `pre_pr_review_lib/state.py` and `pre_pr_review.py` (shebang, mode 755, plugin root from `__file__`), commands and exit codes as in the SDD. In the same task, name the new skill in `AGENTS.md` and raise the skill count 23 → 24 in `AGENTS.md`, `docs/reference/skills.md` and `docs/reference/plugins.md` (as an internal skill called by three routes), so the suite gate holds.
  4. Validate: tests pass; `./scripts/dev/test.sh` shows no regression against the baseline.
  5. Success: `[ref: PRD/F1 AC6, AC8; F3 AC3-AC6; F4 AC7; F5 AC1-AC3; F6 AC3]`; `[ref: SDD/Internal API Changes; lines: 400-495]`

- [x] **T1.5 Phase Validation** `[activity: validate]`

  - Run all Phase 1 tests and the suite gate. Check the script against the SDD CLI, data models and error handling; every refusal has a test; nothing outside the standard library.

---
title: "Phase 2: Hooks and Registration"
status: pending
version: "1.0"
phase: 2
---

# Phase 2: Hooks and Registration

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/External Interfaces; lines: 158-218]` hook stdin fields
- `[ref: SDD/Example: Restore decision matrix; lines: 392-429]` with traced walkthrough
- `[ref: SDD/Example: Save decision; lines: 431-455]`
- `[ref: SDD/Runtime View; lines: 475-527]` primary flow, restore preamble, error handling
- `[ref: SDD/Acceptance Criteria; lines: 647-697]`

**Key Decisions**:
- ADR-1: hooks import `lib.checkpoint` after inserting `scripts/` on `sys.path` (as `check_learnings.py` does).
- ADR-3/ADR-9: hook files are never restored on `source: compact`; expiry by `created`, 259,200 s.
- CON-3: outer `try/except Exception` + `sys.exit(0)` in every hook; PreCompact prints only as its last statement.

**Dependencies**:
- Phase 1 complete. T2.1, T2.2 and T2.3 are independent of each other; T2.4 needs T2.1 and T2.2.

**Test conventions**: as Phase 1. Hook tests run each script by `subprocess.run([sys.executable, SCRIPT], input=json.dumps(...), env=...)` with inline stdin JSON, like `tests/tcs-helper/test_session_start_context_bridge.py`.

---

## Tasks

Delivers the three hook scripts and their registration, so compaction steers, saves and restores checkpoints end to end inside Claude Code.

- [ ] **T2.1 Summary Steering (`pre_compact_checkpoint.py`)** `[activity: backend-hook]` `[parallel: true]`

  1. Prime: F2 criteria, ADR-9, error handling `[ref: SDD/Acceptance Criteria F2; lines: 655-659]` `[ref: SDD/ADR-9; lines: 635-639]`
  2. Test: switch on + `trigger: manual` ⇒ stdout equals `INSTRUCTIONS`, exit 0; `trigger: auto` ⇒ same; `custom_instructions: "focus on X"` ⇒ same text (additive wording), exit 0; switch off ⇒ empty stdout; malformed stdin, missing `cwd`, unreadable config ⇒ exit 0 and empty stdout; stdout never starts with `{`
  3. Implement: `plugins/tcs-helper/scripts/pre_compact_checkpoint.py`
  4. Validate: `pytest -q tests/tcs-helper/test_pre_compact_checkpoint.py`
  5. Success: `[ref: PRD/AC-1.1, AC-2.1, AC-2.2, AC-2.3, AC-7.1]`

- [ ] **T2.2 Checkpoint Capture (`post_compact_checkpoint.py`)** `[activity: backend-hook]` `[parallel: true]`

  1. Prime: save-decision order (first match wins), F3–F5 and F7 criteria `[ref: SDD/Example: Save decision; lines: 431-455]` `[ref: SDD/Acceptance Criteria F3-F5, F7; lines: 661-691]`
  2. Test (temp git repo with `.claude/*` ignored unless stated): summary with section ⇒ file holds only the section + metadata, `section_found: true`, outcome `written`; without section ⇒ full summary + note, `written-fallback`; 12,000-char section ⇒ capped, `truncated: true`; existing hook file ⇒ replaced; existing skill file (no writer) of any age ⇒ untouched, `skipped-skill-precedence`; skill file renamed `.consumed-…` earlier ⇒ hook file written; repo without ignore rule ⇒ no file, one stderr line naming `.claude/.session-checkpoint*`, `.gitignore` bytes unchanged, `skipped-not-ignored`; `cwd` outside git ⇒ `skipped-no-repo`; empty `compact_summary` ⇒ `skipped-empty`; switch off ⇒ no file, `skipped-off`; read-only `.claude/` ⇒ exit 0, previous file intact, `failed`; malformed stdin ⇒ exit 0
  3. Implement: `plugins/tcs-helper/scripts/post_compact_checkpoint.py`, checks in the SDD order, precedence re-checked immediately before `write_atomic`
  4. Validate: `pytest -q tests/tcs-helper/test_post_compact_checkpoint.py`
  5. Success: `[ref: PRD/AC-1.1, AC-3.1, AC-3.2, AC-3.3, AC-3.4, AC-3.5, AC-4.1, AC-4.2, AC-4.3, AC-5.1, AC-5.2, AC-5.3, AC-7.2]`

- [ ] **T2.3 Checkpoint Restore matrix (`session_start_context_bridge.py`)** `[activity: backend-hook]` `[parallel: true]`

  1. Prime: decision function and the seven-row walkthrough; restore preambles; existing tests in `tests/tcs-helper/test_session_start_context_bridge.py` `[ref: SDD/Example: Restore decision matrix; lines: 392-429]` `[ref: SDD/Runtime View; lines: 513]`
  2. Test: one test per walkthrough row 1–7 (hook file on compact stays; hook ≤3 days on clear and on startup restored with the automatic preamble and renamed `.consumed-…`; hook >3 days or missing `created` ⇒ no stdout, renamed `.expired-…`; skill file on clear/compact restored with today's preamble; skill file on startup untouched; resume/fork ⇒ nothing); session started in a subdirectory finds the checkpoint at the git root; existing tests keep passing unchanged; malformed stdin ⇒ exit 0, empty stdout; outcome events logged
  3. Implement: refactor `session_start_context_bridge.py` onto `lib.checkpoint` (`repo_root`, `read_checkpoint`, `writer_of`, `age_seconds`, `rename_aside`, `log_outcome`) with a pure `decide(source, cp, now)`
  4. Validate: `pytest -q tests/tcs-helper/test_session_start_context_bridge.py`
  5. Success: `[ref: PRD/AC-6.1, AC-6.2, AC-6.3, AC-6.4, AC-6.5, AC-6.6, AC-7.3]` `[ref: SDD/ADR-4; lines: 610-614]`

- [ ] **T2.4 Hook registration** `[activity: config]`

  1. Prime: `plugins/tcs-helper/hooks/hooks.json`; `tests/test_hooks_plugin_root_quoting.py` `[ref: SDD/Directory Map; lines: 266-286]`
  2. Test: `tests/test_hooks_plugin_root_quoting.py` covers the two new commands (quoted, runnable from a plugin path containing a space); a new assertion that no hook entry in tcs-helper sets `onFailure`
  3. Implement: append `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/pre_compact_checkpoint.py"` to the existing `PreCompact` group; add a `PostCompact` event with matcher `""` running `post_compact_checkpoint.py`
  4. Validate: `pytest -q tests/test_hooks_plugin_root_quoting.py`; `claude plugin validate plugins/tcs-helper`
  5. Success: `[ref: PRD/AC-7.4]`; `check_learnings.py` registration unchanged `[ref: SDD/Implementation Boundaries; lines: 152-156]`

- [ ] **T2.5 Phase Validation** `[activity: validate]`

  - Run the focus command from the plan README and the full `pytest -q -rs`. Walk the SDD primary flow by hand with the three scripts and a temp repo: PreCompact output → PostCompact with a spike-shaped summary → SessionStart `compact` (nothing) → SessionStart `clear` (restored). Confirm every path exits 0.

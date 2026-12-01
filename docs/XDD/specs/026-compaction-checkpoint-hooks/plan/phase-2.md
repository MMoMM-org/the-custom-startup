---
title: "Phase 2: Hooks and Registration"
status: completed
version: "1.0"
phase: 2
---

# Phase 2: Hooks and Registration

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/External Interfaces; lines: 166-226]` hook stdin fields
- `[ref: SDD/Example: Restore decision matrix; lines: 403-442]` with traced walkthrough
- `[ref: SDD/Example: Save decision; lines: 444-469]`
- `[ref: SDD/Runtime View; lines: 489-541]` primary flow, restore preamble, error handling
- `[ref: SDD/Acceptance Criteria; lines: 661-711]`

**Key Decisions**:
- ADR-1: hooks insert `scripts/` on `sys.path` and import `lib.checkpoint` **inside** `main()`'s outer `try` (not at module level as `check_learnings.py` does), so a broken lib still exits 0.
- Restore matrix: hook files are never restored on `source: compact`; expiry by `created`, 259,200 s (ADR-9) `[ref: SDD/Example: Restore decision matrix; lines: 403-442]`.
- CON-3: outer `try/except Exception` + `sys.exit(0)` in every hook; PreCompact prints only as its last statement.

**Dependencies**:
- Phase 1 complete. T2.1, T2.2 and T2.3 are independent of each other; T2.4 needs T2.1 and T2.2.

**Test conventions**: as Phase 1. Hook tests run each script by `subprocess.run([sys.executable, SCRIPT], input=json.dumps(...), env=...)` with inline stdin JSON, like `tests/tcs-helper/test_session_start_context_bridge.py`.

---

## Tasks

Delivers the three hook scripts and their registration, so compaction steers, saves and restores checkpoints end to end inside Claude Code.

- [x] **T2.1 Summary Steering (`pre_compact_checkpoint.py`)** `[activity: backend-hook]` `[parallel: true]`

  1. Prime: F2 criteria, ADR-9, error handling `[ref: SDD/Acceptance Criteria F2; lines: 669-673]` `[ref: SDD/ADR-9; lines: 649-653]`
  2. Test: switch on + `trigger: manual` ⇒ stdout equals `INSTRUCTIONS`, exit 0; `trigger: auto` ⇒ same; `custom_instructions: "focus on X"` ⇒ `INSTRUCTIONS` (additive wording), exit 0 (if T3.3 shows hook stdout replaces the user's text, this expectation changes to the echoed text first); switch off ⇒ empty stdout; malformed stdin, missing `cwd`, unreadable config ⇒ exit 0, empty stdout and empty stderr; stdout never starts with `{`
  3. Implement: `plugins/tcs-helper/scripts/pre_compact_checkpoint.py`
  4. Validate: `pytest -q tests/tcs-helper/test_pre_compact_checkpoint.py`
  5. Success: `[ref: PRD/AC-1.1, AC-2.1, AC-2.2, AC-2.3, AC-7.1]`

- [x] **T2.2 Checkpoint Capture (`post_compact_checkpoint.py`)** `[activity: backend-hook]` `[parallel: true]`

  1. Prime: save-decision order (first match wins), F3–F5 and F7 criteria `[ref: SDD/Example: Save decision; lines: 444-469]` `[ref: SDD/Acceptance Criteria F3-F5, F7; lines: 675-705]`
  2. Test (temp git repo with `.claude/*` ignored unless stated): summary with section ⇒ file holds only the section + metadata including `branch:` equal to the fixture branch, `section_found: true`, outcome `written`; without section ⇒ full summary + note, `written-fallback`; 12,000-char section ⇒ capped, `truncated: true`; existing hook file ⇒ replaced; existing skill file (no writer) of any age ⇒ untouched, `skipped-skill-precedence`; skill file renamed `.consumed-…` earlier ⇒ hook file written; repo without ignore rule ⇒ no file, exactly one stderr line naming `.claude/.session-checkpoint*`, `.gitignore` bytes unchanged, `skipped-not-ignored`; `cwd` outside git ⇒ `skipped-no-repo`; empty `compact_summary` ⇒ `skipped-empty`; switch off ⇒ no file, `skipped-off`; read-only `.claude/` ⇒ exit 0, previous file intact, `failed`; malformed stdin ⇒ exit 0
  3. Implement: `plugins/tcs-helper/scripts/post_compact_checkpoint.py`, checks in the SDD order, precedence re-checked immediately before `write_atomic`
  4. Validate: `pytest -q tests/tcs-helper/test_post_compact_checkpoint.py`
  5. Success: `[ref: PRD/AC-1.1, AC-3.1, AC-3.2, AC-3.3, AC-3.4, AC-3.5, AC-4.1, AC-4.2, AC-4.3, AC-5.1, AC-5.2, AC-5.3, AC-7.2]`

- [x] **T2.3 Checkpoint Restore matrix (`session_start_context_bridge.py`)** `[activity: backend-hook]` `[parallel: true]`

  1. Prime: decision function and the seven-row walkthrough; restore preambles; existing tests in `tests/tcs-helper/test_session_start_context_bridge.py` `[ref: SDD/Example: Restore decision matrix; lines: 403-442]` `[ref: SDD/Runtime View; lines: 527]`
  2. Test: one test per walkthrough row 1–7 (hook file on compact stays; hook ≤3 days on clear and on startup restored with the automatic preamble and renamed `.consumed-…`; hook >3 days or missing `created` ⇒ no stdout, renamed `.expired-…`; skill file on clear/compact restored with today's preamble; skill file on startup untouched; resume/fork ⇒ nothing); session started in a subdirectory finds the checkpoint at the git root; existing tests keep passing unchanged (they write files without frontmatter: these count as skill files); malformed stdin or unknown/missing `source` ⇒ exit 0, empty stdout, and no git or file I/O (return before root resolution); `none` (no file) is not logged; outcome events logged otherwise
  3. Implement: refactor `session_start_context_bridge.py` onto `lib.checkpoint` (`repo_root`, `read_checkpoint`, `writer_of`, `age_seconds`, `rename_aside`, `log_outcome`) with a pure `decide(source, cp, now)`
  4. Validate: `pytest -q tests/tcs-helper/test_session_start_context_bridge.py`
  5. Success: `[ref: PRD/AC-6.1, AC-6.2, AC-6.3, AC-6.4, AC-6.5, AC-6.6, AC-7.3]` `[ref: SDD/ADR-4; lines: 624-628]`

- [x] **T2.4 Hook registration** `[activity: config]`

  1. Prime: `plugins/tcs-helper/hooks/hooks.json`; `tests/test_hooks_plugin_root_quoting.py` (picks up new commands automatically, but accepts any exit except 126/127) `[ref: SDD/Directory Map; lines: 274-296]`
  2. Test: new `tests/tcs-helper/test_compaction_checkpoint_registration.py`: no tcs-helper hook entry sets `onFailure`; the PreCompact group still runs `check_learnings.py`; a `PostCompact` event exists; each new hook exits 0 on `{}` and when run from a copy of `scripts/` whose `lib/checkpoint.py` raises on import. The existing quoting test passes unchanged
  3. Implement: append `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/pre_compact_checkpoint.py"` to the existing `PreCompact` group; add a `PostCompact` event with matcher `""` running `post_compact_checkpoint.py`
  4. Validate: `pytest -q tests/tcs-helper/test_compaction_checkpoint_registration.py tests/test_hooks_plugin_root_quoting.py`; `claude plugin validate plugins/tcs-helper` (smoke check)
  5. Success: `[ref: PRD/AC-7.4]`; `check_learnings.py` registration unchanged `[ref: SDD/Implementation Boundaries; lines: 160-164]`

- [x] **T2.5 Phase Validation** `[activity: validate]` `[ref: SDD/Runtime View; lines: 489-541]`

  - Run the focus command from the plan README and the full `pytest -q -rs`. Walk the SDD primary flow by hand with the three scripts and a temp repo: PreCompact output → PostCompact with a spike-shaped summary → SessionStart `compact` (nothing) → SessionStart `clear` (restored). Confirm every path exits 0.

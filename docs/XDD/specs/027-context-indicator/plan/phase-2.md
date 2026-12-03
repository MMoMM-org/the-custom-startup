---
title: "Phase 2: Surfaces — hook, skill, statusline, implement"
status: completed
version: "1.0"
phase: 2
---

# Phase 2: Surfaces — hook, skill, statusline, implement

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Runtime View; lines: 539-603]`
- `[ref: SDD/Integration Points; lines: 427-448]`
- `[ref: SDD/Data Storage Changes; lines: 355-374]`
- `[ref: SDD/User Interface & UX; lines: 636-652]`
- `[ref: SDD/Architecture Decisions ADR-2, ADR-3, ADR-7, ADR-10]`
- `[ref: SDD/Implementation Gotchas; lines: 776-782]`
- `plugins/tcs-helper/hooks/hooks.json`, `plugins/tcs-helper/scripts/session_start_context_bridge.py` (import pattern)
- `scripts/the-custom-startup-statusline-*.sh`, `scripts/the-custom-startup-configure-statusline.sh`, `tests/test_statusline.py`
- `plugins/tcs-workflow/skills/implement-incremental/SKILL.md` (phase loop and step 5 question)

**Key Decisions**:
- ADR-2: statusline calls the installed copy; fallback to `used_percentage` on empty output, missing file or missing `python3`.
- ADR-3: skill body runs the provider via `!` with quoted `"${CLAUDE_PLUGIN_ROOT}"`; matching `allowed-tools` rule; relay the line verbatim.
- ADR-7: hook silent when `agent_id` present, config unset/invalid, `CLAUDE_PLUGIN_DATA` unset, or status unknown; re-arm below threshold.
- ADR-10: options Continue to next phase | Checkpoint + /compact | Pause | Review / address issues, at both question sites.

**Dependencies**:
- Phase 1 complete (T1.1 for the nudge config, T1.2 for the statusline, T1.3 for skill and hook).

---

## Tasks

Delivers the context status to every surface: the nudge, the on-request skill, the statusline variants, and the `/implement` phase boundary.

- [x] **T2.1 Nudge hook** `[activity: backend-api]` `[parallel: true]` `[component: tcs-helper]`

  1. Prime: SDD Secondary flow "nudge", ADR-7, nudge state schema `[ref: SDD/Runtime View; lines: 572-577]` `[ref: SDD/Data Storage Changes; lines: 359-364]`
  2. Test: unset / `0` / invalid `context_nudge` → no output (AC-4.1); first crossing → one `hookSpecificOutput.additionalContext` sentence with the correct `hookEventName` for UserPromptSubmit and PostToolBatch, state written, `nudge` event logged (AC-4.2); stays above → nothing (AC-4.3); below then above again → nudges again (AC-4.4); unknown status, malformed stdin, unwritable state dir, exception → nothing, exit 0 (AC-4.5); `agent_id` present → nothing (AC-4.6); `CLAUDE_PLUGIN_DATA` unset → nothing; state files older than 7 days removed; registration test asserts both events in `hooks.json` point at `context_nudge.py`
  3. Implement: create `plugins/tcs-helper/scripts/context_nudge.py` (import pattern of `session_start_context_bridge.py`, `lib.tcs_config.read_tcs_int`, `lib.context_status.status_from_transcript`); register it in `plugins/tcs-helper/hooks/hooks.json` under `UserPromptSubmit` (append to the existing hooks list) and a new `PostToolBatch` entry
  4. Validate: `pytest -q tests/tcs-helper/test_context_nudge.py tests/tcs-helper/test_context_status_registration.py`; existing hook registration tests and `tests/test_hooks_plugin_root_quoting.py` green; the existing `UserPromptSubmit` commands keep their order
  5. Success: AC-4.1–4.6 green `[ref: PRD/AC-4.1–4.6]`; fail-open per ADR-10 of decisions.md `[ref: SDD/Constraints CON-3]`

- [x] **T2.2 `context-status` skill** `[activity: backend-api]` `[parallel: true]` `[component: tcs-helper]`

  1. Prime: SDD Internal API Changes (skill body and `allowed-tools` rule), ADR-3; skills docs on `${CLAUDE_SESSION_ID}`/`${CLAUDE_PLUGIN_ROOT}` substitution `[ref: SDD/Internal API Changes; lines: 395-397]`
  2. Test: frontmatter test — name `context-status`, description with trigger phrases, `allowed-tools` contains exactly the provider Bash rule; body contains the `!` line with quoted `"${CLAUDE_PLUGIN_ROOT}"` and `"${CLAUDE_SESSION_ID}"`, `--format line --log skill`; body tells Claude to relay the line verbatim and to relay any output not starting with `Context:` (the placeholder `[shell command execution disabled by policy]`, empty output) as `Context: unknown (status not available)`
  3. Implement: create `plugins/tcs-helper/skills/context-status/SKILL.md`; add `context-status/` to the skill tree in `AGENTS.md` (`tests/test_agents_md_tree.py` fails otherwise); run the `tcs-helper:skill-author` audit before committing (repo rule) and fix its findings
  4. Validate: skill tests green; skill-author audit clean; README skill table updated in T3.1
  5. Success: `/context-status` yields one line with tokens, compaction point, percent and source `[ref: PRD/AC-5.1]`; same line is the data source for T2.4 `[ref: PRD/AC-3.1]`

- [x] **T2.3 Statusline against the compaction point** `[activity: frontend-ui]` `[parallel: true]` `[component: statusline]`

  1. Prime: SDD Secondary flow "statusline render", ADR-2, CON-2 (bash 3.2) `[ref: SDD/Runtime View; lines: 567-570]` `[ref: SDD/Directory Map; lines: 304-313]`
  2. Test: in `tests/test_statusline.py` — add a render helper that copies the variant, the lib and the provider into `tmp_path` and takes the variant as a parameter (today `_render` runs enhanced only); with the provider copy next to the lib, each variant (standard, enhanced, starship) shows 98–100% for a native-1M default payload at 367,000 tokens (AC-2.1); warn and danger colours when the percent is `>=` 70/90 of the compaction point (AC-2.2); copy missing, `python3` missing (a shim bin directory holding only `bash` and `jq` links as `PATH`), or provider printing nothing → `used_percentage` with no stderr output (AC-2.3); standard no longer adds 45,000 (AC-2.4); configure script copies the provider as `the-custom-startup-context-status.py` from `$SCRIPT_DIR/../plugins/tcs-helper/scripts/lib/context_status.py` in local mode and from `${SOURCE_URL%/scripts}/plugins/tcs-helper/scripts/lib/context_status.py` in remote mode (both tested); lint tests over all statusline scripts stay green
  3. Implement: add `tcs_context_status` to `scripts/the-custom-startup-statusline-lib.sh` (locates the copy next to the lib; returns percent or empty); use it in the three variants; remove the `+ 45000` in `format_context`; add a provider fetch to `scripts/the-custom-startup-configure-statusline.sh`; update the `[thresholds.context]` comment in `scripts/statusline.toml` (now % of the auto-compact point)
  4. Validate: `pytest -q tests/test_statusline.py`; `shellcheck` clean; scripts run under `/bin/bash` 3.2 syntax rules
  5. Success: AC-2.1–2.4 green `[ref: PRD/AC-2.1–2.4]`; one provider, no bash re-implementation `[ref: SDD/ADR-2]`

- [x] **T2.4 `/implement` phase boundary** `[activity: backend-api]` `[component: tcs-workflow]`

  1. Prime: SDD Primary flow, UX wireframe, ADR-10 `[ref: SDD/Runtime View; lines: 543-565]` `[ref: SDD/User Interface & UX; lines: 636-652]`; `implement-incremental/SKILL.md` step 3 (phase loop) and step 5 (phase summary question)
  2. Test: a skill-content test asserts — before the phase-boundary AskUserQuestion the skill invokes `Skill(tcs-helper:context-status)` and puts its line in the question text (AC-3.1); the four options are exactly Continue to next phase | Checkpoint + /compact | Pause | Review / address issues at both sites (AC-3.2, ADR-10); the "Checkpoint + /compact" branch invokes `Skill(tcs-helper:context-bridge)` and stops with "run /compact, then /implement" (AC-3.3); a stated fallback when tcs-helper is unavailable: no checkpoint, "run /compact, then /implement — it resumes from the plan's phase status" (AC-3.4); "context: unknown" when the status skill is unavailable or returns unknown (AC-3.5)
  3. Implement: edit `plugins/tcs-workflow/skills/implement-incremental/SKILL.md` — phase-loop `match` block and the step 5 question become one definition referenced from both places (no duplicate option lists); add the Checkpoint branch and the fallback; keep "Pause" semantics (break loop, plan resumable); keep the `### 1. Initialize` and `### 5. Validate Phase` headings with their `suite-gate.md` citations; the body must stay under the 17,000-byte budget (`tests/test_skill_body_size.py`, 15,416 bytes today) — move detail to `reference/` if the additions exceed about 1.5 KB
  4. Validate: skill-content test green; `tcs-helper:skill-author` audit of the edited skill; existing implement tests green
  5. Success: AC-3.1–3.5 green `[ref: PRD/AC-3.1–3.5]`; tcs-workflow still works without tcs-helper `[ref: SDD/Constraints CON-7]`

- [x] **T2.5 Phase Validation** `[activity: validate]`

  - Run `pytest -q -rs` and `bats plugins/tcs-helper/tests/bats` against the Phase 1 baseline. Verify no hook can exit non-zero, `hooks.json` parses, every statusline script passes shellcheck, and the implement skill's option lists are defined once.

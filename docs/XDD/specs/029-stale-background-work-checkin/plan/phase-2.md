---
title: "Phase 2: Registration, docs and validation"
status: in_progress
version: "1.1"
phase: 2
---

# Phase 2: Registration, docs and validation

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Directory Map]`: files to modify
- `[ref: SDD/Deployment View]`: release via auto-bump, plugin CHANGELOGs carry the target version heading (decided 2026-12-26)
- `[ref: SDD/Quality Requirements]`
- `[ref: PRD/Success Metrics]`

**Key Decisions**:
- ADR-1: tcs-helper owns both hooks.
- ADR-3: no UserPromptSubmit entry; T1.1 found no owner-prompt field.
- ADR-4: config key and override names, as documented for users.
- ADR-8: Feature 8 becomes its own issue.

**Dependencies**: phase 1 complete (T1.1–T1.5).

---

## Tasks

Makes the hooks live in every session with tcs-helper installed, documents them, and proves the whole flow.

- [ ] **T2.1 Register the hooks** `[activity: backend]`

  1. Prime:
     - `plugins/tcs-helper/hooks/hooks.json`
     - `tests/tcs-helper/test_context_status_registration.py`, which asserts the exact UserPromptSubmit list at :28
     - `tests/test_hooks_plugin_root_quoting.py`, which runs every command with `{}` on stdin
  2. Test: new `tests/tcs-helper/test_bg_checkin_registration.py`:
     - a `Stop` entry runs `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bg_checkin.py"`;
     - a `PreToolUse` entry with matcher `Bash` runs `"${CLAUDE_PLUGIN_ROOT}/scripts/subagent_bg_guard.sh"`;
     - no `UserPromptSubmit` entry is added (T1.1 found no owner-prompt field), so `test_context_status_registration.py:28` stays unchanged;
     - none of the new entries has `onFailure: "block"` (CON-2);
     - both scripts exist and the guard is executable.
  3. Implement: the entries in `hooks.json`.
  4. Validate:
     - the new and all existing tcs-helper registration tests are green;
     - `tests/test_hooks_plugin_root_quoting.py` is green;
     - `jq . hooks.json` parses.
  5. Success: both hooks run in every session with tcs-helper, and no existing hook changed order `[ref: SDD/Implementation Boundaries]`.

- [ ] **T2.2 Documentation** `[activity: docs]` `[parallel: true]`

  1. Prime:
     - `plugins/tcs-helper/README.md`
     - `plugins/tcs-helper/CHANGELOG.md`
     - `plugins/tcs-workflow/CHANGELOG.md`
     - root `CHANGELOG.md` (Unreleased)
     - the tcs-helper hook list at `AGENTS.md:53`, which already lacks PostToolBatch and PostCompact
     - `scripts/ci/check-docs-sync.sh` (rule A) and `scripts/ci/check-changelog-version-sync.sh`
  2. Test: the docs-sync check is the gate; tcs-helper has no README docs test.
  3. Implement:
     - **README:**
       - what the check-in does, and the interval key `bg_checkin_minutes` (0 = off, 1..240);
       - the guard, and `CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1` (owner-set only);
       - the limits: session-only; not in separate teammate sessions; a duplicate with an active `/goal` is possible; the automatic move to the background after about 180 s is covered only by the brief rule; a check-in the machine sleeps through is not recovered until the next turn; Windows (PowerShell) is not guarded.
     - **CHANGELOG entries** with #366 in the tcs-helper, tcs-workflow and root CHANGELOGs. Plugin CHANGELOGs get the target version heading (tcs-helper `## [4.9.0] - <date>`, tcs-workflow `## [4.4.29] - <date>`; decided 2026-12-26), the root CHANGELOG an Unreleased section; never edit `plugin.json`.
     - **AGENTS.md:53:** add Stop and PreToolUse, and fix the missing PostToolBatch and PostCompact.
     - **Feature 8 issue:** create it via `/tcs-issues:issue` (owner's board) and put its number in the README and in SDD ADR-8.
  4. Validate: `scripts/ci/check-docs-sync.sh` and `scripts/ci/check-changelog-version-sync.sh` pass for the branch.
  5. Success: an owner learns what happens, how to tune it and how to switch each part off, without reading code `[ref: PRD/Feature 6]`.

- [ ] **T2.3 Final validation** `[activity: validate]`

  1. **Suite.** Run `./scripts/dev/test.sh` and compare failure sets against the baseline (known container failure: `test_degraded_mode_when_gh_missing`).
  2. **bash 3.2 gate (hard).** The `macos` check on the PR must be green, or the owner's `.test-logs/latest/env.txt` must show `bash 3.2` with `subagent-bg-guard.bats` passing. T2.3 is not done without one of them.
  3. **Live observation** in a real interactive session. Announce it to the owner first. Copy the scripts into the plugin cache as CLAUDE.md describes, then `/reload-plugins`, with `bg_checkin_minutes = 1` in the repo `.claude/startup.toml`.
     1. Start `sleep 300` in the background and end the turn. The turn is held once with a `CronCreate` call. After the call the turn ends, and `CronList` shows one `[tcs-bg-checkin]` job.
     2. Wait for the check-in to fire. Record its report: the classes used, and a one-line report at the second check-in if nothing changed (PRD F2 verification).
     3. Ask a subagent to run `sleep 5` in the background. It is refused with the deny reason.
     4. Cleanup: `CronDelete` any remaining marker job, remove the `bg_checkin_minutes` line, and restore the plugin cache with `/plugin` update or a reinstall.
     5. Record the outcome (date, observed behaviour) in the spec README Decisions Log.
  4. **Issue.** Confirm the Feature 8 issue exists and is linked.
  5. **Mapping.** Verify every AC in the plan/README.md mapping table.
  6. Do not start a timing run unannounced.

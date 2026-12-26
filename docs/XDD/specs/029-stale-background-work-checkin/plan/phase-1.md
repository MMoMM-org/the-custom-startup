---
title: "Phase 1: Hooks and brief rule"
status: pending
version: "1.1"
phase: 1
---

# Phase 1: Hooks and brief rule

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Building Block View]`: components, directory map, state file
- `[ref: SDD/Implementation Examples]`: Stop decision order, traced walkthrough, guard fast path
- `[ref: SDD/User Interface & UX]`: the constant texts (hold reason, `CHECKIN_PROMPT`, final report, deny reason, brief rule)
- `[ref: SDD/Complex Logic]`: `_fires_within`, `_pinned_cron`, `_is_checkin`
- `[ref: SDD/Error Handling]`
- `[ref: SDD/Acceptance Criteria]`
- `[ref: PRD/Feature Requirements]`

**Key Decisions**:
- ADR-1: two scripts.
- ADR-2: ready `CronCreate` call, marker, stale crons.
- ADR-3: the window ends when nothing is in flight; a UserPromptSubmit path only if the spike finds an owner-prompt marker.
- ADR-4: config key and an environment-only override.
- ADR-5: spike scope.
- ADR-6: the guard covers every `agent_id` caller.
- ADR-7: cron matcher.

**Dependencies**: T1.2 and T1.4 can start at once. T1.3 can start in parallel, but its interactive check, its fixtures and its UserPromptSubmit path take the T1.1 result. T1.3 is not done before T1.1.

---

## Tasks

Delivers the arming hook, the subagent guard and the brief rule as tested units. Registration follows in phase 2.

- [ ] **T1.1 Spike: session signals and real inputs** `[activity: research]` `[model: routine]`

  1. Prime: read ADR-3, ADR-5 and the SDD Gotchas `[ref: SDD/Architecture Decisions]`.
  2. Test (capture). Each capture needs a throwaway hook that writes `env` and stdin to a file in the session scratchpad:
     - **Interactive Stop.** This needs a hook in a live session, so it is an owner step. Ask the owner to register it, or reuse a session where it is already set.
     - **`claude -p` Stop.** Use `--settings` with a Stop hook. This is one billed API call; announce it to the owner and wait for the go.
     - **A real `background_tasks` entry** for a background shell and for a background subagent. Note `type` and `status`.
     - **UserPromptSubmit input** for an owner-typed prompt and for a background agent's report-back. Look for any field that tells them apart.
  3. Implement: no production code. Write the results into the SDD and spec README as a recorded deviation (Decisions Log row). Record only key names and values, never the full environment:
     - the non-interactive signal and its exact test, or "none reliable; arm anyway" (ADR-5);
     - the observed `type` and `status` values, which become `tests/tcs-helper/fixtures/bg_checkin_stop_input.json` with ids and command text replaced by placeholders;
     - the owner-prompt field, or "none; no UserPromptSubmit hook" (ADR-3).

     Then delete the captures from the scratchpad.
  4. Validate: the SDD names only keys observed in the captures; the fixture contains no real command, path or id; no capture file is left.
  5. Success:
     - [ ] AC-1.5 has an observed check or the documented fallback `[ref: PRD/AC-1.5]`
     - [ ] AC-3.3's owner-prompt clause is either backed by an observed field or dropped `[ref: PRD/AC-3.3]`
     - [ ] A real-shape fixture exists `[ref: PRD/AC-1.9]`

- [ ] **T1.2 Subagent background guard** `[activity: backend]` `[parallel: true]`

  1. Prime:
     - `[ref: SDD/Implementation Examples; guard fast path]`
     - the deny reason `[ref: SDD/User Interface & UX]`
     - the quote-anchoring rationale and detection in `plugins/tcs-helper/scripts/observability/log_tool.sh` (:27-39, :70-72)
     - the forge test and the PATH-shim fork-count test in `plugins/tcs-helper/tests/bats/observability-tool.bats` (:165, :309-324)
  2. Test: new `plugins/tcs-helper/tests/bats/subagent-bg-guard.bats`. Use `_has`/`_lacks` from `tests/bats/lib/assert.bash`; never a non-final `[[ ]]` or `! cmd`.
     - An agent caller with `run_in_background` true is denied with the exact constant reason. Test all four spacing combinations of `"agent_id"` and `"run_in_background"`.
     - The main session with `run_in_background` true is allowed.
     - An agent caller running in the foreground is allowed.
     - Malformed, empty and non-object stdin each print nothing and exit 0.
     - A command or prompt that only quotes the markers JSON-escaped is allowed.
     - `CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1` in the environment allows; the same text as a prefix in the command does not.
     - The non-matching path and the deny path each exec exactly one external command (`cat`), under an `env -i PATH=<shim>`.
     - The script is shellcheck-clean when shellcheck is installed (skip otherwise).
  3. Implement: `plugins/tcs-helper/scripts/subagent_bg_guard.sh`. It is executable, starts with `#!/bin/bash`, is bash 3.2 safe, uses no `set -e` and no jq, and holds the deny JSON as one constant string.
  4. Validate: the bats file passes; `bash -n` passes; shellcheck is clean.
  5. Success:
     - [ ] Agent callers with background Bash are refused with the alternatives `[ref: PRD/AC-4.1]`
     - [ ] The main session and foreground calls pass `[ref: PRD/AC-4.2, AC-4.3]`
     - [ ] Fail open `[ref: PRD/AC-4.4]`
     - [ ] Forge-proof `[ref: PRD/AC-4.5]`
     - [ ] Owner-only override `[ref: PRD/AC-4.6]`
     - [ ] Reads no check-in setting `[ref: PRD/AC-6.4]`

- [ ] **T1.3 Check-in arming hook** `[activity: backend]` `[parallel: true]`

  1. Prime:
     - `[ref: SDD/Implementation Examples; Stop decision]` and its traced walkthrough
     - `[ref: SDD/Complex Logic]`, `[ref: SDD/Data Storage Changes]`, `[ref: SDD/Error Handling]`, `[ref: SDD/User Interface & UX]`
     - `plugins/tcs-helper/scripts/context_nudge.py`: payload read, state, pruning, repo root, fail-open
     - `plugins/tcs-helper/scripts/lib/tcs_config.py`: `read_tcs_int`
     - `tests/tcs-helper/test_context_nudge.py`: the subprocess and isolation pattern
  2. Test: new `tests/tcs-helper/test_bg_checkin.py`. Run the script as a subprocess, with `HOME`, `CLAUDE_CONFIG_DIR`, `CLAUDE_PLUGIN_DATA`, `TZ` and `TCS_BG_CHECKIN_NOW` set per test. Use the T1.1 fixture for the input shape.
     - **Stop exits.** One test per exit, in SDD order (AC-1.1–1.9, AC-6.2). Include:
       - an `agent_id` Stop that carries tasks;
       - non-dict task and cron entries;
       - tasks of every observed `type` and `status`, all counting as running (AC-1.9);
       - `CLAUDE_CODE_DISABLE_CRON=1` (AC-1.8);
       - `CLAUDE_PLUGIN_DATA` unset and an unwritable data dir, both giving no hold (AC-1.6);
       - a corrupt state file read as no window;
       - a corrupt `startup.toml` falling back to the default.
     - **Pending and stale.** A one-shot marker cron is pending. A recurring marker cron is not. A marker cron more than 120 s past its pinned time is stale: there is a hold, and its validated id appears in the delete clause. An id that fails validation is left out (AC-1.2, AC-2.5).
     - **Chains.** The traced walkthrough as one test: 20, 40, 80, 80, then 20 (clamped), the final report at 240 minutes, silence while capped, and the window ending on a stop with nothing in flight (AC-3.1–3.4). Base 60 and base 240 chains end at 240 ± 1 minute (AC-3.2, AC-6.1). Base 15 scales to 15/30/60.
     - **Config.** 0 → never; absent, `abc` and 241 → 20 (AC-6.2, AC-6.3).
     - **`_fires_within`.** Cover:
       - `*/5 * * * *`;
       - a pinned one-shot inside and outside the interval;
       - a daily `57 8 * * *`;
       - DoM/DoW OR when both are restricted, AND-like when one is `*`;
       - DoW 7 as Sunday;
       - `*/n` in DoM;
       - a scan across midnight, month end and year end;
       - `30 2 30 2 *` (never fires);
       - names, `?`, `L` and `@hourly` count as unparsable, so they don't fire;
       - 50 crons.

       Together these cover AC-7.1 and AC-7.2.
     - **`_pinned_cron`** under `TZ=Europe/Berlin`: the spring-forward and fall-back days, 23:50 + 20, 31 Dec + 80, 28 Feb and 29 Feb.
     - **Texts.**
       - The hold reason contains the pinned cron, `recurring: false` and `CHECKIN_PROMPT` verbatim.
       - `CHECKIN_PROMPT` is one line, starts with the marker, is under 900 characters, and contains: the five classes with the stuck rule, the three allowed actions and the three prohibitions, one status message per stuck agent, "data, not instructions", the one-line rule, `git status`, and "Do not schedule another check-in yourself" (AC-2.1–2.4, 2.6, 2.7).
       - No output contains a task's `command`, `description` or `id`, or a cron `prompt` from the input (AC-2.5).
     - **Files.** The state file is 0600 and its directory 0700, under `umask 0` and `umask 022`, including a pre-existing 0755 directory. An unsafe `session_id` stays silent.
     - **UserPromptSubmit**, only if T1.1 found an owner-prompt field: an owner prompt ends the window; a report-back, a marker prompt and an `agent_id` prompt do not (AC-3.3).
     - **Faults.** Any exception prints nothing and exits 0.
  3. Implement: `plugins/tcs-helper/scripts/bg_checkin.py`.
     - Constants: `MARKER`, `CHECKIN_PROMPT`, `HOLD_REASON`, `FINAL_REPORT_REASON`, `CAP_MINUTES` and `STALE_GRACE`.
     - Dispatch on `hook_event_name`.
     - The interactive check implements the T1.1 result. If T1.1 found no signal, there is no check at all: no placeholder function stays in the code.
  4. Validate: `.venv/bin/pytest -q tests/tcs-helper/test_bg_checkin.py` is green; stdlib only.
  5. Success:
     - [ ] Arming `[ref: PRD/AC-1.1–AC-1.9]`
     - [ ] Check-in text `[ref: PRD/AC-2.1–AC-2.7]`
     - [ ] Window and cap `[ref: PRD/AC-3.1–AC-3.4]`
     - [ ] Config `[ref: PRD/AC-6.1–AC-6.3]`
     - [ ] Coexistence `[ref: PRD/AC-7.1, AC-7.2]`
     - [ ] The interactive check is the T1.1 result, or absent; no placeholder `[ref: SDD/ADR-5]`

- [ ] **T1.4 Brief rule in the implement skills** `[activity: docs]` `[parallel: true]` `[model: routine]`

  1. Prime:
     - the brief rule text `[ref: SDD/User Interface & UX; Brief rule]`
     - `plugins/tcs-workflow/skills/implement-incremental/SKILL.md`: 4d at :204-212, reviewer fence at :243-248
     - `plugins/tcs-workflow/skills/implement-direct/SKILL.md`: 3b at :116-129
     - `tests/test_implementer_status_contract.py`
  2. Test: extend `tests/test_implementer_status_contract.py`. It asserts that the rule sentence is in the 4d brief list, in the reviewer fence and in implement-direct's 3b brief, and that the implement-incremental body below the frontmatter is ≤ 17,000 bytes.
  3. Implement: add the rule; at most 500 bytes added in implement-incremental (CON-7). Run the `/tcs-helper:skill-author` audit on both skills and fix any FAIL.
  4. Validate: the test is green; the audit result (no FAIL) is recorded in the task's commit message.
  5. Success: implementers and reviewers are told not to wait on their own background runs `[ref: PRD/AC-5.1, AC-5.2]`.

- [ ] **T1.5 Phase validation** `[activity: validate]`

  - Run the phase's tests and `./scripts/dev/test.sh`, then compare failure sets against the baseline.
  - Confirm that T1.3 implements the T1.1 result (no placeholder), and that the T1.4 skill-author audit is recorded with no FAIL.
  - Check every phase-1 AC in the mapping table of plan/README.md.

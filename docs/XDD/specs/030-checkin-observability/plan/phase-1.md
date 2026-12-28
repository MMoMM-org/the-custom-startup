---
title: "Phase 1: Live check and emitters"
status: in_progress
version: "1.1"
phase: 1
---

# Phase 1: Live check and emitters

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Constraints]` CON-1 to CON-6
- `[ref: SDD/Building Block View; Components, Data Storage Changes, Internal API Changes, Integration Points]`
- `[ref: SDD/Implementation Examples]` Stop hook decide-then-record, window end after save (traced), guard deny path
- `[ref: SDD/Runtime View; Error Handling]`
- `[ref: SDD/Architecture Decisions]` ADR-2 to ADR-6
- `[ref: PRD/Features 1-5]`

**Key Decisions**:
- ADR-2: only the process environment is read; T1.1 must show that plugin hooks see the switch before the emitters are built.
- ADR-3: one `bash -c` writer call from Python, only when enabled, all streams on DEVNULL, `timeout=2`, writer relative to `__file__`, `_observability_toplevel=<ctx.root>`.
- ADR-4: `stop_decision` returns `(reason, event)`; print and flush before recording; `window_end` only after `save()` returned True.
- ADR-5: the guard records after the deny `printf`, only when enabled; no external command before the deny; recording off keeps one external command.
- ADR-6: the guard hygiene test checks that the guard reads no check-in setting instead of banning the word "checkin".

**Dependencies**:
- None before T1.1. T1.2 and T1.3 start after T1.1 passed; they touch different files and can run in parallel.

---

## Tasks

Establishes the four records in the two hooks, after proving that the hooks see the recording switch.

- [x] **T1.1 Live check: plugin hooks see the recording switch** `[activity: validate]` `[ref: SDD/Architecture Decisions; ADR-2]` `[ref: PRD/AC-5.5]`

  1. Prime: Claude Code docs on settings `env` and hook environment `[ref: SDD/Implementation Context; Documentation Context]`; how spec 029 ran its spike (029 solution.md, spike results) and the CLAUDE.md rule for testing an unpushed change (cache + marketplace copy, `/reload-plugins`). Announce the check to the owner first: it needs the owner to edit settings and start a session.
  2. Test: a throwaway capture script (in the session scratchpad, never committed) registered as a plugin `Stop` and `PreToolUse` (Bash) hook in the installed tcs-helper copy writes only whether `CLAUDE_OBSERVABILITY_ENABLED` is `1`, plus `CLAUDE_OBSERVABILITY_DATA` set or unset, to a scratch file. Expected red state: before the owner sets the switch, both report "unset".
  3. Implement: the owner sets `CLAUDE_OBSERVABILITY_ENABLED=1` in the repo's `.claude/settings.local.json` `env` block (as observability-setup does), starts a new interactive session, ends one turn and runs one Bash command.
  4. Validate: both captures report `1`. Clean up in this order: remove the hook registrations and the switch, owner runs `/reload-plugins` or starts a new session, then delete the capture script and scratch files.
  5. Success:
     - [x] A plugin-registered Stop hook and a plugin-registered PreToolUse hook each saw `CLAUDE_OBSERVABILITY_ENABLED=1` from the settings `env` block `[ref: PRD/AC-5.5]`
     - [x] The result is recorded in solution.md (spike result under ADR-2) and the spec README Decisions Log; if either hook did not see it, stop and return to the SDD for a fallback before T1.2 `[ref: SDD/ADR-2]`

- [ ] **T1.2 Stop hook records armed, capped and window_end** `[activity: backend]` `[parallel: true]` `[ref: SDD/Implementation Examples; Stop hook, window end]` `[ref: SDD/Internal API Changes]`

  1. Prime: `plugins/tcs-helper/scripts/bg_checkin.py` (main L366-375, _on_stop L348-352, stop_decision L307-310, _armable_crons L271-285, _arm L288-304, _base_minutes L324-329, Context L71); `plugins/tcs-helper/scripts/lib/checkpoint.py` (repo_root L66, _toplevel above it, _git L41-54); `logwrite.sh` `_observability_write` and `_observability_toplevel` `[ref: SDD/Integration Points]`; `tests/tcs-helper/test_bg_checkin.py` Env harness (L75-76 strips CLAUDE_*, L101-108).
  2. Test (red), all through the subprocess harness with `CLAUDE_OBSERVABILITY_ENABLED=1`, `CLAUDE_OBSERVABILITY_DATA=<tmp>` and an isolated `HOME`:
     - a held stop writes one `armed` record with step 1, interval 20 and the task counts by type, including a non-dict entry that is skipped and an unknown type counted as other `[ref: PRD/AC-1.1]`; the second hold of a window has step 2; a clamped final interval records the clamped value `[ref: PRD/AC-1.2]`
     - no `armed` record for each not-held case: pending check-in, `CLAUDE_CODE_ENTRYPOINT=sdk-cli`, `bg_checkin_minutes = 0`, `CLAUDE_CODE_DISABLE_CRON=1`, another cron due within the interval, unwritable state `[ref: PRD/AC-1.3]`
     - the cap writes one `capped` record with `tasks_running` and `window_min`; later stops of that window write none `[ref: PRD/AC-2.1, AC-2.2]`
     - closing an open window writes one `window_end` with `last_step`, `capped` and `window_min`, also under `sdk-cli` and cron disabled; none when the save fails, when no window is open, and `window_min` omitted when `window_start` is null `[ref: PRD/AC-3.1-3.5]`
     - with recording off nothing is written; hook stdout is byte-identical with recording on, off, with the writer missing (script copied without `observability/`), with an unwritable data dir and with a writer that hangs past 2 s (a shim `logwrite.sh` that sleeps); exit 0 and empty stderr in every case `[ref: PRD/AC-5.1, AC-5.4]`
     - an invalid session id still yields no output and no record (`_on_stop` returns a 2-tuple) `[ref: SDD/Internal API Changes]`
     - a payload whose task `command`, `description` and cron `prompt` hold distinctive text and a path yields records that contain none of them and no task or cron id `[ref: PRD/AC-5.3]`
     - run from a subdirectory of a git repo, the record's `repo` is the repo's basename and it lands under that repo's data dir; outside a repo no toplevel is passed and the writer's fallback applies `[ref: PRD/AC-5.2]`
  3. Implement: `Context.root` = the git toplevel (`checkpoint._toplevel`) or None, one git call shared with `_base_minutes` (which reads the config from `root or cwd`); `_armable_crons` and `_arm` return `(value, event)` with events as dicts of strings; `stop_decision` and `_on_stop` return `(reason, event)` (always a 2-tuple); `main` keeps `_read_payload` and `HANDLERS`, prints with the trailing newline and flushes, then calls `_record_event` only when the switch is `1`; `_record_event` runs the one `subprocess.run` per ADR-3 inside `try/except Exception`. The state save result gates `window_end`.
  4. Validate: `test_bg_checkin.py` and `test_bg_checkin_registration.py` pass; existing check-in behaviour tests unchanged; no new dependency (stdlib only).
  5. Success:
     - [ ] Each Stop-side event writes exactly the fields of the SDD data table `[ref: SDD/Data Storage Changes]`
     - [ ] Recording never changes the hook's output `[ref: PRD/AC-5.4]`

- [ ] **T1.3 Guard records guard_refused** `[activity: backend]` `[parallel: true]` `[ref: SDD/Implementation Examples; guard deny path]` `[ref: SDD/ADR-5, ADR-6]`

  1. Prime: `plugins/tcs-helper/scripts/subagent_bg_guard.sh` (L26-41); `plugins/tcs-helper/scripts/observability/log_tool.sh` L61-63 (fork-free sourcing); `plugins/tcs-helper/tests/bats/subagent-bg-guard.bats` (_payload L32-34, AGENT fixtures L55-83, _count_execs L186-208, hygiene L214-245); `plugins/tcs-helper/tests/bats/observability-writer.bats` L528-556 (git counter shim); docs/ai/memory/active.md bash 3.2 rules.
  2. Test (red), bats with `CLAUDE_OBSERVABILITY_ENABLED=1`, `CLAUDE_OBSERVABILITY_DATA=$BATS_TEST_TMPDIR/obs`, isolated `HOME` and `XDG_CONFIG_HOME`:
     - a refused subagent call writes one `guard_refused` record with `caller_type` = the fixture's `agent_type`, compact and spaced JSON forms `[ref: PRD/AC-4.1]`
     - no `agent_type` (teammate fixture), an over-long value, a value with a space or other character outside `[A-Za-z0-9_:.-]` → `caller_type=unknown`; a plugin agent name with `:` is kept `[ref: PRD/AC-4.2]`
     - override `CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1` → no record `[ref: PRD/AC-4.3]`
     - a command whose text contains `"agent_type":"evil"` or `"session_id":"evil"` (JSON-escaped in the payload) sets neither `caller_type` nor `session` `[ref: PRD/AC-4.4]`
     - a non-ASCII `agent_type` (for example `é`) under `LC_ALL=en_US.UTF-8` becomes `unknown` `[ref: PRD/AC-4.2]`, `[ref: SDD/Implementation Examples; guard deny path]`
     - recording off: no record and still exactly one external command on allow and deny paths (existing `_count_execs`); recording on (with `CLAUDE_OBSERVABILITY_DATA` set and a small log, shims for `git`, `date`, `stat`, `mkdir`): the deny JSON is printed before any external command runs (count execs before the first output, or assert the output when every external command but `cat` fails) `[ref: PRD/AC-5.1]`, `[ref: SDD/Quality Requirements]`
     - recording on with the writer missing or the data dir unwritable: stdout byte-identical to the deny JSON, empty stderr, exit 0 `[ref: PRD/AC-5.4]`
     - the record holds no command text, no `agent_id` and no path `[ref: PRD/AC-5.3]`
     - hygiene: no `set -e`, no `jq`; the guard reads no check-in setting (`bg_checkin_minutes`, `startup.toml`) — replaces the "checkin" word ban `[ref: SDD/ADR-6]`
  3. Implement: after `printf '%s\n' "$DENY_JSON"`, only when the switch is `1`: set `LC_ALL=C`, extract `agent_type` and `session_id` by quote-anchored `case` and parameter expansion, allow-list with `case` globs and `${#}`, source `${BASH_SOURCE[0]%/*}/observability/logwrite.sh` and call `_observability_write kind=bg_checkin ... event=guard_refused caller_type=...`, both redirected to `/dev/null`. No `[[ =~ ]]`.
  4. Validate: `subagent-bg-guard.bats` passes (shellcheck test included where shellcheck exists); bash 3.2 is proven in T2.4.
  5. Success:
     - [ ] Every refusal writes one record with an allow-listed caller kind `[ref: PRD/AC-4.1, AC-4.2]`
     - [ ] The guard with recording off is unchanged in cost and output `[ref: PRD/AC-5.1]`

- [ ] **T1.4 Phase Validation** `[activity: validate]`

  - Run the suite gate against the baseline set; run `test_bg_checkin.py` and `subagent-bg-guard.bats`; drift check against SDD ADR-2 to ADR-6 and the data table; confirm T1.1's result is in solution.md and the Decisions Log.

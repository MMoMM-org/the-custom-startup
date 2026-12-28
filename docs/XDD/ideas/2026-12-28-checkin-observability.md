# Background check-in observability (spec 030, #369)

Brainstorm result, approved by the owner on 2026-12-27/28. Input for the spec 030 PRD.

## Purpose

Spec 029 ships background check-ins (Stop hook `bg_checkin.py`) and the subagent background guard (`subagent_bg_guard.sh`). Its success metrics (does arming happen, how often work outlives the 240-minute window, how often subagents try to background commands) can today be measured only by the owner's observation (spec 029 ADR-8). This feature records the events when the owner has switched tcs-helper observability recording on, so the observability report can show them.

## Decisions

- **Recording only when on.** `CLAUDE_OBSERVABILITY_ENABLED=1`; off writes nothing. Whether plugin-registered hooks see the variable from the settings `env` block is unproven: an early, explicit check in a real run comes before the emitters are built, with a fallback decided in the SDD if they do not (gap review, point 2). Without it every test could pass while production records nothing.
- **Writer: the existing one (approach A).** Both hooks write through `logwrite.sh` into the existing `events.jsonl` (one file, one format, one privacy and rotation rule). Rejected: B, a separate file written by Python (second format and source); C, the writer contract re-implemented in Python (two copies of one contract).
- **One kind `bg_checkin`, field `event`:**

  | event | when | fields |
  |---|---|---|
  | `armed` | a stop is held and a check-in scheduled | `step`, `interval_min` (after the clamp), `tasks_shell`, `tasks_subagent`, `tasks_other` |
  | `capped` | the 240-minute cap is reached (the one final report) | `tasks_running`, `window_min` |
  | `window_end` | a stop with nothing in flight closes an open window, and the state save succeeded | `last_step`, `window_min` (omitted when the start is unknown), `capped` yes/no |
  | `guard_refused` | the guard refuses a subagent's background Bash call | `caller_type`: the `agent_type`, allow-listed to `[A-Za-z0-9_:.-]{1,64}`; `unknown` both when the field is missing (for example a teammate) and when it fails the allow-list |

  Plus the writer's fixed fields `ts`, `kind`, `session`, `repo` (basename).
- **Never recorded:** command, description, prompt or cron text; task and cron ids; `agent_id`; paths.
- **When each event is (not) written:**
  - `armed` only when a stop is actually held. Not when a check-in is pending, under an `sdk-` entrypoint, with `bg_checkin_minutes = 0` or with cron disabled.
  - `capped` only for a window that was armed, once per window. With `bg_checkin_minutes = 0` no window is armed, so there is none.
  - `window_end` whenever a stored open window is closed and saved, in every session, also `sdk-` and cron-disabled ones: the window did end (owner choice). With `bg_checkin_minutes = 0` from the start no window opens, so there is none.
  - `guard_refused` on every refusal; not when the override `CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1` lets a call through.
  - Nothing at all while recording is off.
- **Failure never changes a hook decision.** Hold, final report and deny JSON stay byte-identical, exit 0, no extra output; the record is written after the decision is fixed; a missing writer records nothing.
- **Cost.** Guard with recording off keeps exactly one fork (`cat`). With recording on, the deny path sources the writer (rare). The Stop hook calls the writer once, only when an event occurs.
- **Report (`report.py`):** a small section "Background check-ins": arms per step, cap hits, window ends with median and max duration, guard refusals per `caller_type`; "none recorded" when empty. Notes in the text: the window duration is the time to the first idle stop, not to the end of the work; refusals undercount when the override is set; a `capped=yes` window end is not a second cap hit.
- **Denials (`denials.py`):** a row that names the guard's deny text "subagent background guard" instead of counting it as unattributed; one test shares the text with the guard.

## Parking lot (not in this spec)

- A "check-in fired" event: inferred from the step sequence instead (owner choice). Assumption: the harness honours the hold; an ignored hold also yields the next step.
- Recording override use: spec 029 left it unaudited on purpose (owner choice).

## Design notes for the SDD (from the gap review)

- Pass the repo root the Stop hook already resolves to the writer, so records land under the same repo name as the others; decide the guard's toplevel source (writer's git fallback or the payload `cwd`).
- Python calls bash with stdin, stdout and stderr on DEVNULL, a timeout, inside `try`; the writer path relative to `__file__`.
- `stop_decision` returns the event instead of writing it, so "record after the decision" stays testable; thread the task counts to it.
- `bg_checkin` records count toward the report's "last activity"; decide whether that may mask a silent recorder. Rotation can leave a `window_end` without its `armed`.
- Number fields (`step`, `interval_min`, `window_min`, `tasks_*`) are written as decimal strings (the writer writes every value as a string) that `report.py` parses with its `int()` guard; `capped` is `yes`/`no`. None of the new field names is on the writer's detail-only drop list, so all survive the default reduced mode; the kind needs no registration.
- Tracked SDD decisions: the guard's toplevel source; whether `bg_checkin` counts toward "last activity"; how an orphan `window_end` after rotation is counted.
- Tests: records per event; no text, id or path even with command and description in the payload; nothing when off; guard fork count unchanged when off; a fork test and a byte-identical deny test when on; an `agent_type` forging twin of the `agent_id` test; bash 3.2.

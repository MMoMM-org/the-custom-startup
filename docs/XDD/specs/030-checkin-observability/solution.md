---
title: "Background check-in observability"
status: complete
version: "1.1"
---

# Solution Design Document

## Validation Checklist

### CRITICAL GATES (Must Pass)

- [x] All required sections are complete
- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Architecture pattern is clearly stated with rationale
- [x] **All architecture decisions confirmed by user**
- [x] Every interface has specification

### QUALITY CHECKS (Should Pass)

- [x] All context sources are listed with relevance ratings
- [x] Project commands are discovered from actual project files
- [x] Constraints → Strategy → Design → Implementation path is logical
- [x] Every component in diagram has directory mapping
- [x] Error handling covers all error types
- [x] Quality requirements are specific and measurable
- [x] Component names consistent across diagrams
- [x] A developer could implement from this design
- [x] Implementation examples use actual schema column names (not pseudocode), verified against migration files
- [x] Complex queries include traced walkthroughs with example data showing how the logic evaluates

---

## Output Schema

### SDD Status Report

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| specId | string | Yes | Spec identifier (NNN-name format) |
| architecture | ArchitectureSummary | Yes | Architecture overview |
| sections | SectionStatus[] | Yes | Status of each SDD section |
| adrs | ADRStatus[] | Yes | Architecture decision statuses |
| validationPassed | number | Yes | Validation items passed |
| validationPending | number | Yes | Validation items pending |
| nextSteps | string[] | Yes | Recommended next actions |

### ArchitectureSummary

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| pattern | string | Yes | Selected architecture pattern |
| keyComponents | string[] | Yes | Main system components |
| externalIntegrations | string[] | No | External services integrated |

### SectionStatus

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| name | string | Yes | Section name |
| status | enum: `COMPLETE`, `NEEDS_DECISION`, `IN_PROGRESS` | Yes | Current state |
| detail | string | No | What decision is needed or what's in progress |

### ADRStatus

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| id | string | Yes | ADR identifier (e.g., ADR-1) |
| name | string | Yes | Decision name |
| status | enum: `CONFIRMED`, `PENDING` | Yes | Confirmation state |

---

## Constraints

- CON-1 Recording is opt-in through `CLAUDE_OBSERVABILITY_ENABLED=1`; with it off nothing is written (PRD AC-5.1).
- CON-2 The guard runs on every Bash call; with recording off it keeps exactly one external command (`cat`) on every path, pinned by `subagent-bg-guard.bats` `_count_execs` (spec 029 CON-6).
- CON-3 One writer contract: records go through `plugins/tcs-helper/scripts/observability/logwrite.sh` (`_observability_write`), its field order, 256-byte cap, drop list, rotation and fail-open rule (spec 018, 021).
- CON-4 Records carry counts, minutes, steps, `yes`/`no` and an allow-listed caller kind only; never command, description, prompt or cron text, task/cron/agent ids or paths (PRD AC-5.3).
- CON-5 A recording failure never changes a hook's stdout, stderr or exit status (PRD AC-5.4).
- CON-6 bash 3.2 (macOS); no `[[ =~ ]]` with PCRE classes; Python stdlib only.

## Implementation Context

### Required Context Sources

#### Documentation Context

```yaml
- doc: docs/XDD/specs/030-checkin-observability/requirements.md
  relevance: HIGH
  why: "The 26 ACs this design satisfies"
- doc: docs/XDD/ideas/2026-12-28-checkin-observability.md
  relevance: HIGH
  why: "Approved brainstorm design and gap-review notes"
- doc: docs/XDD/specs/029-stale-background-work-checkin/solution.md
  relevance: HIGH
  why: "bg_checkin.py and the guard: CON-6 budget, ADR-1, ADR-6, ADR-8"
- doc: plugins/tcs-helper/scripts/observability/README.md
  relevance: HIGH
  why: "Record kinds (L145-163), how to read the git section (L230ff), Denials part (L474-518)"
- url: https://code.claude.com/docs/en/settings-reference.md#env
  relevance: MEDIUM
  why: "settings env reaches every subprocess Claude Code starts, hooks included (ADR-2)"
- url: https://code.claude.com/docs/en/hooks.md
  relevance: MEDIUM
  why: "A hook process inherits the parent environment; cwd follows the session"
```

#### Code Context

```yaml
- file: plugins/tcs-helper/scripts/bg_checkin.py
  relevance: HIGH
  why: "Stop hook: main L366-375, _on_stop L348-352, stop_decision L307-310, _armable_crons L271-285, _arm L288-304, _base_minutes L324-329 (repo root), Context L71"
- file: plugins/tcs-helper/scripts/subagent_bg_guard.sh
  relevance: HIGH
  why: "Guard: DENY_JSON L26, cat L28, agent_id case L30-33, background case L34-37, override L38, printf L40"
- file: plugins/tcs-helper/scripts/observability/logwrite.sh
  relevance: HIGH
  why: "_observability_write L633-809; enabled check L634; _observability_toplevel L608-660; drop list L578; export LC_ALL=C L48"
- file: plugins/tcs-helper/scripts/observability/log_tool.sh
  relevance: MEDIUM
  why: "Fork-free writer sourcing via BASH_SOURCE (L61-63); writes redirected >/dev/null 2>&1 (L116)"
- file: plugins/tcs-helper/scripts/lib/checkpoint.py
  relevance: MEDIUM
  why: "repo_root L66; _git subprocess pattern with DEVNULL and timeout L41-54"
- file: scripts/observability/report.py
  relevance: HIGH
  why: "read_events L146-166; git section template git_operation L1396-1415, _render_git_operations L1846-1864; build_load_report L1930-2075; callers _build_source_report L2204-2221, _print_single_record_report L2479-2514; _parse_bytes int guard L269-291; newest_ts L398-416"
- file: scripts/observability/denials.py
  relevance: HIGH
  why: "Row/_row L112-125; TABLE L134-161 (hook rows first); classify L186-200"
- file: tests/test_observability_denials.py
  relevance: MEDIUM
  why: "HOOK_SOURCES sync test L390-453"
- file: tests/test_observability_denials_docs.py
  relevance: MEDIUM
  why: "README Denials part must name every row.hook (L39)"
- file: plugins/tcs-helper/tests/bats/subagent-bg-guard.bats
  relevance: HIGH
  why: "_payload L32-34, AGENT fixtures L55-83, _count_execs L186-208, hygiene L214-244"
- file: tests/tcs-helper/test_bg_checkin.py
  relevance: HIGH
  why: "Env.run subprocess harness L101-108; Env.env strips CLAUDE_* L75-76"
```

#### External APIs (if applicable)

None. Claude Code's hook payloads are the only external input (spec 029 solution.md L184-187).

### Implementation Boundaries

- **Must Preserve:** every hook decision and its exact stdout (hold JSON, final report JSON, deny JSON); exit status 0; the guard's one-fork path with recording off; the writer's contract; existing report sections.
- **Can Modify:** `bg_checkin.py` internals (Context, return values of `_armable_crons`/`_arm`/`stop_decision`); the guard after its `printf`; the guard hygiene test's wording check (ADR-6); `report.py` (new section, new keyword); `denials.py` TABLE; the T30 golden file; READMEs and CHANGELOGs.
- **Must Not Touch:** `logwrite.sh` behaviour; other observability adapters; the check-in prompt and back-off rules of spec 029.

### External Interfaces

#### System Context Diagram

```mermaid
graph LR
    CC[Claude Code harness] -->|Stop payload| BG[bg_checkin.py]
    CC -->|PreToolUse Bash payload| GU[subagent_bg_guard.sh]
    BG -->|bash -c, only when enabled| LW[logwrite.sh]
    GU -->|source, deny path, only when enabled| LW
    LW -->|append| EV[(events.jsonl)]
    EV --> RP[report.py: Background check-ins]
    TR[(session transcripts)] --> DN[denials.py]
    GU -. deny text in transcript .-> TR
```

#### Interface Specifications

```yaml
inbound:
  - name: "Stop hook payload"
    type: JSON on stdin
    data_flow: "background_tasks[] {type}, session_crons[], session_id, cwd, agent_id, stop_hook_active"
  - name: "PreToolUse Bash payload (subagent)"
    type: JSON on stdin
    data_flow: "agent_id, agent_type (may be absent), tool_input.run_in_background, session_id"

outbound:
  - name: "_observability_write"
    type: bash function (logwrite.sh)
    format: "kind=bg_checkin session=<id> [_observability_toplevel=<root>] event=<e> key=value..."
    criticality: LOW (fail-open)

data:
  - name: "events.jsonl"
    type: JSONL, all values strings
    location: "$CLAUDE_OBSERVABILITY_DATA or $HOME/.claude/plugins/data/observability-<repo>/observability/events.jsonl"
```

### Cross-Component Boundaries (if applicable)

None: all units ship in one repository; the report scripts (`scripts/observability/`) read what the plugin writes.

### Project Commands

```bash
./scripts/dev/test.sh            # pytest + bats, logs in .test-logs/
./scripts/dev/test.sh pytest     # python suites
./scripts/dev/test.sh bats       # bats suites
python3 scripts/observability/report.py --events <events.jsonl>   # single-file report (T30 golden path)
```

## Solution Strategy

- **Architecture pattern:** emitters in the two existing hooks, one shared writer, one reader section. Each hook decides as today, then, only when recording is on, hands one event to the existing bash writer; the report adds one section keyed on the new kind.
- **Integration approach:** reuse `logwrite.sh` from bash (source) and Python (one `bash -c` call). No new file, switch or format.
- **Justification:** one writer contract (CON-3) keeps privacy, rotation and fail-open rules in one place; the opt-in check runs before any extra work, so the default path costs nothing (CON-1, CON-2).
- **Key decisions:** ADR-1 to ADR-8.

## Building Block View

### Components

```mermaid
graph TD
    D[bg_checkin decision: stop_decision] -->|reason, event| M[bg_checkin main: print, then record]
    M -->|_record_event| W[logwrite.sh]
    G[guard: deny printf] -->|_guard_record| W
    W --> E[(events.jsonl)]
    E --> X[report: checkin_events extractor] --> R[report: _render_checkin_events]
    T[(transcripts)] --> C[denials: TABLE row subagent_bg_guard]
```

| Component | Responsibility | PRD |
|---|---|---|
| bg_checkin decision (`stop_decision`, `_armable_crons`, `_arm`) | Decides as today and returns the event that decision implies | F1, F2, F3 (AC-1.1-1.3, 2.1-2.2, 3.1-3.5) |
| bg_checkin recorder (`_record_event` in `bg_checkin.py`) | Turns an event into one writer call when recording is on; never affects output | F5 (AC-5.1, 5.2, 5.4) for the Stop hook |
| guard recorder (deny path of `subagent_bg_guard.sh`) | Extracts and allow-lists the caller kind, writes `guard_refused` | F4 (AC-4.1-4.4), F5 for the guard |
| writer (`logwrite.sh`, unchanged) | Field order, caps, drop list, rotation, location | AC-5.2, AC-5.3 |
| report section (`report.py`) | Summarises `bg_checkin` records | F6 (AC-6.1-6.5) |
| denials row (`denials.py`) | Names the guard's refusal | F7 (AC-7.1-7.2) |
| live check (owner run, plan task) | Proves plugin hooks see the switch | AC-5.5 |

### Directory Map

```
plugins/tcs-helper/
├── scripts/bg_checkin.py                      # MODIFY: Context.root, (reason, event), _record_event
├── scripts/subagent_bg_guard.sh               # MODIFY: deny path records guard_refused
├── scripts/observability/logwrite.sh          # unchanged
├── scripts/observability/README.md            # MODIFY: kind bg_checkin, fields, reading section, Denials owner
├── tests/bats/subagent-bg-guard.bats          # MODIFY: recording tests, hygiene wording (ADR-6)
├── README.md                                  # MODIFY: check-ins section mentions the records
└── CHANGELOG.md                               # MODIFY
scripts/observability/
├── report.py                                  # MODIFY: checkin section
└── denials.py                                 # MODIFY: TABLE row
tests/
├── tcs-helper/test_bg_checkin.py              # MODIFY: event records via CLAUDE_OBSERVABILITY_DATA
├── test_observability_report.py               # MODIFY: section tests
├── fixtures/observability/t30_golden/golden_report.txt   # MODIFY: regenerate (none-recorded line)
├── test_observability_denials.py              # MODIFY: dedicated sync test reading DENY_JSON
└── test_observability_denials_docs.py         # unchanged (checks the README owner)
CHANGELOG.md                                   # MODIFY
```

### Interface Specifications

#### Interface Documentation References

```yaml
- name: "Writer contract"
  location: plugins/tcs-helper/scripts/observability/logwrite.sh L98-107, L633-809
- name: "Record kinds and fields"
  location: plugins/tcs-helper/scripts/observability/README.md L145-163
```

#### Data Storage Changes

No schema change: `events.jsonl` has no per-kind schema and no kind allow-list. One new kind:

| field | events | value |
|---|---|---|
| `ts`, `kind`, `session`, `repo` | all | writer's fixed fields; `kind` = `bg_checkin` |
| `event` | all | `armed` \| `capped` \| `window_end` \| `guard_refused` |
| `step` | armed | decimal string, 1-based |
| `interval_min` | armed | decimal string, after the cap clamp |
| `tasks_shell`, `tasks_subagent`, `tasks_other` | armed | decimal strings; dict entries by `type` (`shell`, `subagent`, anything else) |
| `tasks_running` | capped | decimal string, dict entries |
| `window_min` | capped, window_end | decimal string, `(now - window_start) // 60`; always present on `capped` (the cap is computed from a known start); on `window_end` omitted when `window_start` is null |
| `last_step` | window_end | decimal string |
| `capped` | window_end | `yes` \| `no` |
| `caller_type` | guard_refused | `agent_type` if it matches the allow-list, else `unknown` |

None of these names is on the writer's drop list (`logwrite.sh` L578), so all survive reduced mode.

#### Internal API Changes

```yaml
bg_checkin.py:
  Context: "namedtuple gains `root`: the git toplevel of the payload cwd (checkpoint._toplevel), or None when git fails. _base_minutes reads the config from `root or cwd`, so one git call serves both (today repo_root falls back to cwd, which would hide a failed lookup)"
  _armable_crons(payload, ctx, state) -> (crons_or_None, event_or_None)
  _arm(crons, ctx, state, tasks) -> (reason_or_None, event_or_None)
  stop_decision(payload, ctx, state) -> (reason_or_None, event_or_None)
  _on_stop(payload) -> (reason_or_None, event_or_None)   # always a 2-tuple, also for an invalid session
  main(): "a handler result is always unpacked as (reason, event)"
  _record_event(event) -> None   # event carries _session and _root; never raises, never prints
  event: "dict of str -> str, always with key 'event'"
```

#### Application Data Models

```pseudocode
EVENT armed:        {event: "armed", step, interval_min, tasks_shell, tasks_subagent, tasks_other}
EVENT capped:       {event: "capped", tasks_running, window_min}
EVENT window_end:   {event: "window_end", last_step, window_min?, capped: yes|no}
EVENT guard_refused (bash only): caller_type
```

#### Integration Points

```yaml
- from: bg_checkin.py
  to: logwrite.sh
  protocol: "subprocess.run(['bash', '-c', '. \"$1\" && shift && _observability_write \"$@\"', '_', <writer>, 'kind=bg_checkin', 'session=<sid>', '_observability_toplevel=<root>', 'event=...', ...], stdin/stdout/stderr=DEVNULL, timeout=2)"
- from: subagent_bg_guard.sh
  to: logwrite.sh
  protocol: ". \"${BASH_SOURCE[0]%/*}/observability/logwrite.sh\" >/dev/null 2>&1 && _observability_write kind=bg_checkin session=<sid> event=guard_refused caller_type=<k> >/dev/null 2>&1"
```

### Implementation Examples

#### Example: Stop hook, decide then record

**Why this example:** the order (print, flush, then record) is what keeps CON-5 true. Illustrative; it keeps the existing `_read_payload` and `HANDLERS` dispatch, the session check before `_context`, and the trailing newline of today's output (bg_checkin.py L346-375).

```python
def _on_stop(payload):
    session_id = payload.get('session_id')
    if not isinstance(session_id, str) or not _SAFE_SESSION.fullmatch(session_id):
        return None, None
    ctx = _context(payload)
    reason, event = stop_decision(payload, ctx, CheckinState(_state_path(session_id)))
    if event is not None:
        event = dict(event, _session=session_id, _root=ctx.root)
    return reason, event


def main():
    try:
        payload = _read_payload()
        handler = HANDLERS.get(payload.get('hook_event_name')) if payload else None
        reason, event = handler(payload) if handler else (None, None)
        if reason:
            sys.stdout.write(json.dumps({'decision': 'block', 'reason': reason}) + '\n')  # json-ascii: machine-read
            sys.stdout.flush()
        if event and os.environ.get('CLAUDE_OBSERVABILITY_ENABLED') == '1':
            _record_event(event)
    except Exception:
        pass
```

`_record_event` takes `_session` and `_root` out of the event, builds `key=value` strings from the rest (values already decimal strings or fixed words), resolves the writer as `Path(__file__).parent / 'observability' / 'logwrite.sh'`, returns if it is missing, and runs the one `subprocess.run` above inside `try/except Exception`. `_observability_toplevel=` is passed only when `_root` is a git toplevel; otherwise the writer's own git fallback applies.

#### Example: window end only after a successful save (traced)

```python
if not any(isinstance(t, dict) for t in tasks):
    if state.is_open():
        last, start, capped = state.step, state.window_start, state.capped
        state.end_window()
        if state.save(ctx.now):
            ev = {'event': 'window_end', 'last_step': str(last), 'capped': 'yes' if capped else 'no'}
            if start is not None:
                ev['window_min'] = str((ctx.now - start) // 60)
            return None, ev
    return None, None
```

Trace: state `{window_start: 1000, step: 3, capped: False}`, `now = 1000 + 95*60`, no tasks → save ok → `{'event': 'window_end', 'last_step': '3', 'capped': 'no', 'window_min': '95'}`. Same state, save fails → `(None, None)`, state stays open on disk, the next idle stop tries again (PRD AC-3.3). No state open → `(None, None)` (AC-3.5).

#### Example: guard deny path

```bash
printf '%s\n' "$DENY_JSON"
if [ "${CLAUDE_OBSERVABILITY_ENABLED:-}" = 1 ]; then
  LC_ALL=C                                        # byte ranges and byte length for the allow-list
  caller=unknown
  case "$payload" in
    *'"agent_type":"'*) rest=${payload#*\"agent_type\":\"} ;;
    *'"agent_type": "'*) rest=${payload#*\"agent_type\": \"} ;;
    *) rest= ;;
  esac
  if [ -n "$rest" ]; then
    kind=${rest%%\"*}
    case "$kind" in
      ''|*[!A-Za-z0-9_:.-]*) ;;
      *) [ "${#kind}" -le 64 ] && caller=$kind ;;
    esac
  fi
  case "$payload" in
    *'"session_id":"'*) sid=${payload#*\"session_id\":\"} ;;
    *'"session_id": "'*) sid=${payload#*\"session_id\": \"} ;;
    *) sid= ;;
  esac
  sid=${sid%%\"*}                                 # the writer caps and sanitises it
  . "${BASH_SOURCE[0]%/*}/observability/logwrite.sh" >/dev/null 2>&1 &&
    _observability_write kind=bg_checkin "session=$sid" event=guard_refused "caller_type=$caller" >/dev/null 2>&1
fi
exit 0
```

`LC_ALL=C` comes first: in a UTF-8 locale bash 3.2 ranges like `A-Z` follow the locale's collation and `${#}` counts characters, so a non-ASCII name could pass. `agent_type` is quote-anchored like the existing `agent_id` gate: inside a JSON string a quote is escaped, so `"agent_type":"` cannot come from free text. The first occurrence is the harness's top-level field because the Bash `tool_input` has no `agent_type` key. `${BASH_SOURCE%/*}`, parameter expansion and `case` fork nothing; the writer forks `date` and, without a toplevel, `git rev-parse` (ADR-5).

#### Test Examples as Interface Documentation

```python
def test_armed_record_has_counts_and_no_text(tmp_path):
    env = Env(tmp_path, extra={'CLAUDE_OBSERVABILITY_ENABLED': '1',
                               'CLAUDE_OBSERVABILITY_DATA': str(tmp_path / 'obs')})
    out = env.run(env.payload(tasks=[shell_task(command='curl secret'), subagent_task()]))
    assert hold_reason(out)
    rec = only_record(tmp_path / 'obs')
    assert rec['kind'] == 'bg_checkin' and rec['event'] == 'armed'
    assert (rec['step'], rec['tasks_shell'], rec['tasks_subagent'], rec['tasks_other']) == ('1', '1', '1', '0')
    assert 'secret' not in json.dumps(rec)
```

## Runtime View

### Primary Flow

#### Primary Flow: background work from first hold to window end

1. Stop with one shell task running, no window → `_arm` opens the window, step 1 → reason HOLD + event `armed` → `main` prints the hold, then records.
2. Check-in fires, work runs on, Stop → step 2 → `armed` (interval 40).
3. Work finishes, Stop with no task → window closed and saved → no reason + event `window_end` → nothing printed, one record.

```mermaid
sequenceDiagram
    participant CC as Claude Code
    participant BG as bg_checkin.py
    participant LW as logwrite.sh
    CC->>BG: Stop payload
    BG->>BG: stop_decision -> (HOLD, armed)
    BG-->>CC: {"decision":"block",...} (flushed)
    BG->>LW: bash -c _observability_write ... (enabled only)
    LW->>LW: append events.jsonl
    BG-->>CC: exit 0
```

### Error Handling

| Error | Handling | AC |
|---|---|---|
| Recording off | no event processing beyond the decision; guard does nothing after printf | AC-5.1 |
| Writer file missing (copy without `observability/`) | `_record_event` returns; guard's `.` fails, `&&` skips the write | AC-5.4 |
| Data dir unwritable, disk full | writer returns 0 silently (fail-open) | AC-5.4 |
| Writer slow | Stop hook: `timeout=2`, `TimeoutExpired` caught, output already flushed. Guard: the deny JSON is printed before the writer runs, so a slow write delays only the hook's exit; the harness hook timeout bounds it | AC-5.4 |
| Any exception in `_record_event` | caught; exit 0; nothing printed | AC-5.4 |
| State save fails at window end | no event (AC-3.3); at arm/cap: no hold, no event, as today | AC-3.3, AC-1.3 |
| `agent_type` missing or invalid | `caller_type=unknown` | AC-4.2 |

### Complex Logic (if applicable)

Task counts in `_arm`: iterate `tasks`; skip non-dicts; `t.get('type')` `== 'shell'` → shell, `== 'subagent'` → subagent, otherwise other. Cap: `tasks_running` = number of dict entries.

## Deployment View

### Single Application Deployment

Ships in tcs-helper (plugin hooks unchanged in `hooks.json`) and the repo's `scripts/observability/`. Release by merge plus auto-bump (minor: new records). No migration; recording stays off until the owner switches it on.

### Multi-Component Coordination (if applicable)

None: old report versions ignore the new kind; new reports with no `bg_checkin` records print the none-recorded line.

## Cross-Cutting Concepts

### Pattern Documentation

```yaml
- pattern: "fork-free writer sourcing via BASH_SOURCE"
  relevance: HIGH
  why: "log_tool.sh L61-63; the guard copies it"
- pattern: "subprocess with DEVNULL + timeout + except Exception"
  relevance: HIGH
  why: "checkpoint._git L41-54; used once for the writer call"
- pattern: "report section = extractor + renderer + optional keyword"
  relevance: HIGH
  why: "git section (spec 021)"
- pattern: "denials hook row + HOOK_SOURCES sync test"
  relevance: HIGH
  why: "tests/test_observability_denials.py L390-453"
```

### User Interface & UX (if applicable)

Report section (plain text, after "Git operations", before "Hook durations"):

```
Background check-ins: 14 arm(s), 2 cap hit(s), 9 window end(s), 3 guard refusal(s)
  arms by step: 1: 9, 2: 4, 3: 1
  window length (minutes to the first stop with nothing running): median 35, longest 260
  guard refusals by caller: general-purpose: 2, unknown: 1
  (a window length is the time to the first stop with nothing running, not the end of the work)
  (refusals are not recorded while CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1 is set)
```

With no records: `Background check-ins: none recorded. That is not proof none happened -- recording may be off or check-ins did not arm.`

Counting rules (enforced by tests, not stated as a note; the design note's third note is dropped for that reason): cap hits = `capped` records only (a `window_end capped=yes` is not counted again, AC-6.3); window ends without a matching `armed` (rotation) count (AC-6.5); non-numeric or missing number fields drop the value from that statistic, not the record (int guard like `_parse_bytes`).

### System-Wide Patterns

- Security: allow-listed caller kind, no free text, writer drop list as a second line.
- Error handling: fail-open everywhere; output before recording.
- Performance: opt-in check first; guard records only on the deny path.

## Architecture Decisions

- [x] ADR-1 Writer: the existing `logwrite.sh`, records into `events.jsonl` as kind `bg_checkin`.
  - Rationale: one contract for privacy, caps, rotation and location; the report reads one source.
  - Trade-offs: Python pays one `bash` process per event when recording is on.
  - User confirmed: yes (brainstorm, approach A, 2026-12-27; again 2026-12-28)
- [x] ADR-2 Switch: the hooks read `CLAUDE_OBSERVABILITY_ENABLED` from the process environment only.
  - Rationale: the docs state settings `env` reaches every subprocess and hooks inherit the environment; the writer uses the same rule; no file read per Bash call.
  - Trade-offs: an untrusted workspace's project `env` is not applied; a live check (AC-5.5) is the proof.
  - User confirmed: yes (2026-12-28)
  - Live check (T1.1, 2026-12-28): a throwaway capture script registered as a plugin `Stop` hook and a plugin `PreToolUse` (Bash) hook in the installed tcs-helper 4.8.1 copy, recording switched on in the repo's `.claude/settings.local.json` `env` block, after `/reload-plugins`: both hooks saw `CLAUDE_OBSERVABILITY_ENABLED=1` (PreToolUse 12:31:40, Stop 12:31:43); `CLAUDE_OBSERVABILITY_DATA` unset as expected. No fallback needed.
- [x] ADR-3 Python to bash: one `subprocess.run(['bash', '-c', ...])` per event, only when enabled, DEVNULL on all streams, `timeout=2`, inside `try`; writer path relative to `__file__`; `_observability_toplevel=<ctx.root>` passed.
  - Rationale: no Python copy of the writer; passing the root keeps the repo name equal to the other records from a subdirectory or worktree.
  - Trade-offs: about one process start per arm or window end, when recording is on.
  - User confirmed: yes (2026-12-28)
- [x] ADR-4 Decision returns the event: `stop_decision` returns `(reason, event)`; `main` prints and flushes first, then records; `window_end` only after `save()` returned True.
  - Rationale: the decision stays pure and testable; output cannot be affected by recording.
  - Trade-offs: three internal signatures change; no test calls them directly (all run the script).
  - User confirmed: yes (2026-12-28)
- [x] ADR-5 Guard records after its deny `printf`, only when enabled; `agent_type` and `session_id` by quote-anchored `case` and parameter expansion (compact and spaced form), allow-list by `case` glob plus `${#}` length; writer sourced via `${BASH_SOURCE[0]%/*}`; toplevel from the writer's git fallback.
  - Rationale: zero forks before the write; `_observability_field` misses the spaced form and costs a subshell; the git fallback gives the right repo name on a rare path.
  - Trade-offs: with recording on, a refusal costs `git` and `date` forks.
  - User confirmed: yes (2026-12-28)
- [x] ADR-6 Guard hygiene test checks that the guard reads no check-in setting (`bg_checkin_minutes`, `startup.toml`) instead of banning the word "checkin".
  - Rationale: that was the test's intent; the kind name `bg_checkin` stays consistent across both hooks.
  - Trade-offs: a slightly narrower test.
  - User confirmed: yes (2026-12-28)
- [x] ADR-7 Report: a "Background check-ins" section after the git section (extractor plus renderer plus an optional `build_load_report` keyword passed by both callers); median via `statistics.median`; `bg_checkin` records count toward "last activity" like every kind; orphan window ends count; T30 golden file regenerated.
  - Rationale: same pattern as the git section; staleness and "off" already come from the `state` record.
  - Trade-offs: the golden diff is exactly the none-recorded line, even without records.
  - User confirmed: yes (2026-12-28)
- [x] ADR-8 Denials: a hook row `^Background commands are refused inside subagents` → `tcs-helper/subagent_bg_guard`, high confidence, among the hook rows; a sync test with its own extractor that reads `permissionDecisionReason` from `DENY_JSON`; the owner listed in the README's Denials part.
  - Rationale: the guard's text changes fail the sync test (AC-7.2); the docs test already requires the owner entry.
  - Trade-offs: `HOOK_SOURCES` reads `^\s*REASON=` lines and has no extractor slot, so the guard gets its own sync test that reads `readonly DENY_JSON='...'`, parses it and takes `hookSpecificOutput.permissionDecisionReason`.
  - User confirmed: yes (2026-12-28)

## Quality Requirements

- Performance: guard with recording off: exactly 1 external command on allow and deny paths (existing `_count_execs`); with recording on, deny path: no external command before the deny is printed. Stop hook with recording off: no extra process. No millisecond target gates anything (owner rule).
- Security: no record field outside the table above; a payload with command, description, cron prompt and paths yields records without any of them; `caller_type` matches `^[A-Za-z0-9_:.-]{1,64}$` or is `unknown`.
- Reliability: hook stdout, stderr and exit status identical with recording on, off and broken (writer missing, data dir unwritable).
- Compatibility: bash 3.2 for the guard path; macOS CI where a runner is assigned, else the owner's local run.

## Acceptance Criteria

**Arm, cap, window end (PRD F1-F3)**
- [ ] WHERE recording is on, WHEN a stop is held, THE SYSTEM SHALL write one `armed` record with `step`, `interval_min` (clamped) and `tasks_shell`/`tasks_subagent`/`tasks_other` (AC-1.1, 1.2).
- [ ] IF a stop is not held for any reason, THEN THE SYSTEM SHALL write no `armed` record (AC-1.3).
- [ ] WHERE recording is on, WHEN the cap is reached, THE SYSTEM SHALL write one `capped` record with `tasks_running` and `window_min`, and none for later stops of that window (AC-2.1, 2.2).
- [ ] WHERE recording is on, WHEN a stop with no dict task closes an open window and the save succeeds, THE SYSTEM SHALL write one `window_end` record with `last_step`, `capped` and, if the start is known, `window_min`, in any session (AC-3.1, 3.2, 3.4).
- [ ] IF the save fails or no window is open, THEN THE SYSTEM SHALL write no `window_end` record (AC-3.3, 3.5).

**Guard (PRD F4)**
- [ ] WHERE recording is on, WHEN the guard refuses, THE SYSTEM SHALL write one `guard_refused` record whose `caller_type` is the allow-listed `agent_type` or `unknown` (AC-4.1, 4.2).
- [ ] WHILE the override is set, THE SYSTEM SHALL write nothing (AC-4.3).
- [ ] IF `agent_type`-shaped text appears only inside a JSON string, THEN THE SYSTEM SHALL ignore it (AC-4.4).

**Opt-in, safe, private (PRD F5)**
- [ ] WHILE recording is off, THE SYSTEM SHALL write nothing and the guard SHALL exec exactly one external command (AC-5.1).
- [ ] THE SYSTEM SHALL write records through `_observability_write` with the repository's toplevel, so they land beside that repository's other records (AC-5.2).
- [ ] THE SYSTEM SHALL write only the fields in the data table (AC-5.3).
- [ ] IF recording fails in any way, THEN THE SYSTEM SHALL produce the same stdout, stderr and exit status as with recording off (AC-5.4).
- [ ] WHEN the owner runs a real interactive session with recording on, THE SYSTEM SHALL produce `armed`, `window_end` and `guard_refused` records (AC-5.5, plan task; `capped` is covered by tests only, it needs 240 minutes).

**Report and denials (PRD F6, F7)**
- [ ] WHEN the report runs, THE SYSTEM SHALL render the "Background check-ins" section with arms per step, cap hits from `capped` only, window ends with median and longest length, refusals per caller, the two notes, or the none-recorded line (AC-6.1-6.5).
- [ ] WHEN a transcript holds the guard's refusal, THE SYSTEM SHALL classify it as hook deny `tcs-helper/subagent_bg_guard`, and a test SHALL fail when the guard text and the row diverge (AC-7.1, 7.2).

## Risks and Technical Debt

### Known Technical Issues

- `/reload-plugins` refreshing the hook environment is undocumented; after switching recording on, a new session is the safe path (README note).

### Technical Debt

- The denials sync test gains a bespoke `DENY_JSON` extractor.
- `window_min` measures to the first idle stop; documented, not corrected.

### Implementation Gotchas

- `Env.env` in `test_bg_checkin.py` strips all `CLAUDE_*`; recording tests must add `CLAUDE_OBSERVABILITY_ENABLED` and `CLAUDE_OBSERVABILITY_DATA` explicitly, and isolate `HOME`.
- The writer writes every value as a string; tests compare `'1'`, not `1`.
- Sourcing `logwrite.sh` exports `LC_ALL=C` in the guard's shell; harmless, the guard exits right after.
- The T30 golden file changes; regenerate with its `regenerate.py`.
- The guard hygiene test (L239-245) must change in the same commit as the guard (ADR-6).
- bash 3.2: no `[[ =~ ]]` for the allow-list; use `case` globs (docs/ai/memory/active.md).
- The fork test runs under `env -i`; a recording-on variant must pass `CLAUDE_OBSERVABILITY_ENABLED=1` and `CLAUDE_OBSERVABILITY_DATA` (so `basename` is not needed) and shim `git`, `date`, `stat`, `mkdir`; the log stays small, so the rotation's `mv`/`rm` never run.
- Session id in the guard: extracted like `agent_type`, quote-anchored; the writer sanitises and caps it; a test shows that `"session_id":"evil"` inside the command does not set it.

## Glossary

### Domain Terms

| Term | Definition | Context |
|------|------------|---------|
| Window | Time from a check-in's first hold to the first stop with nothing running | spec 029 |
| Step | Number of the check-in within a window, 1-based | back-off 20/40/80/80 |
| Cap | 240 minutes after the window started; one final report | spec 029 |

### Technical Terms

| Term | Definition | Context |
|------|------------|---------|
| Recording | tcs-helper observability recording, `CLAUDE_OBSERVABILITY_ENABLED=1` | spec 018/021 |
| Kind | The `kind` field of a record; here `bg_checkin` | events.jsonl |

### API/Interface Terms

| Term | Definition | Context |
|------|------------|---------|
| `_observability_write` | The bash writer function | logwrite.sh |
| `_observability_toplevel` | Reserved writer argument that skips its git lookup | logwrite.sh L608-660 |

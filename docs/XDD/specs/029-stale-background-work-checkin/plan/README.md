---
title: "Check-ins for stale background work (#366)"
status: approved
version: "1.2"
---

# Implementation Plan

## Validation Checklist

### CRITICAL GATES (Must Pass)

- [x] All `[NEEDS CLARIFICATION: ...]` markers have been addressed
- [x] All specification file paths are correct and exist
- [x] Each phase follows TDD: Prime → Test → Implement → Validate
- [x] Every task has verifiable success criteria
- [x] A developer could follow this plan independently

### QUALITY CHECKS (Should Pass)

- [x] Context priming section is complete
- [x] All implementation phases are defined with linked phase files
- [x] Dependencies between phases are clear (no circular dependencies)
- [x] Parallel work is properly tagged with `[parallel: true]`
- [x] Activity hints provided for specialist selection `[activity: type]`
- [x] Every phase references relevant SDD sections
- [x] Every test references PRD acceptance criteria
- [x] Integration & E2E tests defined in final phase
- [x] Project commands match actual project setup

---

## Output Schema

The status report is given in the conversation by the xdd-plan skill.

---

## Specification Compliance Guidelines

### How to Ensure Specification Adherence

1. **Before Each Phase**: Complete the Pre-Implementation Specification Gate
2. **During Implementation**: Reference specific SDD sections in each task
3. **After Each Task**: Run Specification Compliance checks
4. **Phase Completion**: Verify all specification requirements are met

### Deviation Protocol

When implementation requires changes from the specification:
1. Document the deviation with clear rationale
2. Obtain approval before proceeding
3. Update SDD when the deviation improves the design
4. Record all deviations in this plan for traceability

## Metadata Reference

- `[parallel: true]` - Tasks that can run concurrently
- `[component: component-name]` - For multi-component features
- `[ref: document/section; lines: 1, 2-3]` - Links to specifications, patterns, or interfaces and (if applicable) line(s)
- `[activity: type]` - Activity hint for specialist agent selection
- `[model: routine|hard|frontier]` - Overrides the spec's model tier for this task

### Success Criteria

**Validate** = Process verification ("did we follow TDD?")
**Success** = Outcome verification ("does it work correctly?")

---

## Context Priming

*GATE: Read all files in this section before starting any implementation.*

**Specification**:

- `docs/XDD/specs/029-stale-background-work-checkin/requirements.md` - Product Requirements (F1–F7, 34 ACs)
- `docs/XDD/specs/029-stale-background-work-checkin/solution.md` - Solution Design (ADR-1..8, 21 EARS criteria)
- https://code.claude.com/docs/en/hooks#stop-input - `background_tasks` / `session_crons`

**Key Design Decisions** (SDD 1.4, PRD 1.3):

- **ADR-1**: Two scripts in tcs-helper. `scripts/bg_checkin.py` (Stop, Python stdlib) and `scripts/subagent_bg_guard.sh` (PreToolUse Bash, one-`cat` fast path, constant deny JSON, no jq).
- **ADR-2**: The Stop hold hands Claude a ready `CronCreate` call: a pinned one-shot cron in local time and the constant `CHECKIN_PROMPT`, which starts with `[tcs-bg-checkin]`. A check-in is pending only for a one-shot marker cron (`recurring` false, prompt starting with the marker) not more than 120 s past its pinned time. Recurring or stale marker crons are not pending; stale ones are deleted through the CronDelete clause of the next hold.
- **ADR-3**: Window state per session in `$CLAUDE_PLUGIN_DATA/bg-checkin/<session_id>.json` (`window_start`, `step`, `capped`). The window ends when a stop finds nothing in flight. There is no UserPromptSubmit path: the T1.1 spike found no field marking owner prompts. Unwritable state means no hold. The cap is exact: intervals are clamped to 240 minutes after the window started.
- **ADR-4**: `[tcs] bg_checkin_minutes` (default 20, 0 = off, range 0..240). The guard override is only `CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1` in the environment.
- **ADR-5**: The T1.1 spike captured real `background_tasks` entries and UserPromptSubmit inputs. `-p` and the Agent SDK are recognised by `CLAUDE_CODE_ENTRYPOINT` starting with `sdk-`; any other value arms.

**Implementation Context**:

```bash
# Full suite (provisions .venv): pytest + bats; writes .test-logs/latest/
./scripts/dev/test.sh
./scripts/dev/test.sh pytest
./scripts/dev/test.sh bats

# Single files
.venv/bin/pytest -q tests/tcs-helper/test_bg_checkin.py
LC_ALL=C.UTF-8 PATH="$PWD/.venv/bin:$PATH" .venv/bin/bats plugins/tcs-helper/tests/bats/subagent-bg-guard.bats
```

---

## Implementation Phases

Each phase is defined in a separate file. Tasks follow red-green-refactor: **Prime** (understand context), **Test** (red), **Implement** (green), **Validate** (refactor + verify).

> **Tracking Principle**: Track logical units that produce verifiable outcomes. The TDD cycle is the method, not separate tracked items.

- [ ] [Phase 1: Hooks and brief rule](phase-1.md)
- [ ] [Phase 2: Registration, docs and validation](phase-2.md)

---

## Acceptance Criteria Mapping

| PRD AC | Task |
|---|---|
| AC-1.1–1.4, 1.6–1.9 | T1.3 |
| AC-1.5 | T1.1 (signal) + T1.3 (check) |
| AC-2.1–2.7 | T1.3 (constant `CHECKIN_PROMPT` and no-echo tests) + T2.3 (live observation) |
| AC-3.1, 3.2, 3.4 | T1.3 |
| AC-3.3 | T1.3 (window ends when nothing is in flight); owner-prompt clause dropped (T1.1 found no field) |
| AC-4.1–4.6 | T1.2 |
| AC-5.1, 5.2 | T1.4 |
| AC-6.1–6.3 | T1.3 |
| AC-6.4 | T1.2 + T1.3 (neither reads the other's setting) |
| AC-7.1, 7.2 | T1.3 |
| All, end to end | T2.3 |

---

## Plan Verification

| Criterion | Status |
|-----------|--------|
| A developer can follow this plan without additional clarification | ✅ |
| Every task produces a verifiable deliverable | ✅ |
| All PRD acceptance criteria map to specific tasks | ✅ |
| All SDD components have implementation tasks | ✅ |
| Dependencies are explicit with no circular references | ✅ |
| Parallel opportunities are marked with `[parallel: true]` | ✅ |
| Each task has specification references `[ref: ...]` | ✅ |
| Project commands in Context Priming are accurate | ✅ |
| All phase files exist and are linked from this manifest as `[Phase N: Title](phase-N.md)` | ✅ |

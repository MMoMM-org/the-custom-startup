---
title: "Wait on a pull request until something needs the session"
status: draft
version: "1.0"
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

### PLAN Status Report

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| specId | string | Yes | Spec identifier (NNN-name format) |
| title | string | Yes | Feature title |
| status | enum: `DRAFT`, `IN_REVIEW`, `COMPLETE` | Yes | Document readiness |
| phases | PhaseStatus[] | Yes | Status of each implementation phase |
| totalTasks | number | Yes | Total tasks across all phases |
| parallelTasks | number | Yes | Tasks marked `[parallel: true]` |
| specReferences | number | Yes | Count of `[ref: ...]` specification links |
| clarificationsRemaining | number | Yes | Count of `[NEEDS CLARIFICATION]` markers |

### PhaseStatus

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| phase | number | Yes | Phase number |
| name | string | Yes | Phase name |
| status | enum: `COMPLETE`, `NEEDS_CLARIFICATION`, `IN_PROGRESS` | Yes | Current state |
| tasks | number | Yes | Task count in this phase |
| file | string | Yes | Path to phase file (phase-N.md) |
| detail | string | No | What needs clarification or what's in progress |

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

- `docs/XDD/specs/032-pr-wait-review-state/requirements.md` - Product Requirements (F1-F5)
- `docs/XDD/specs/032-pr-wait-review-state/solution.md` - Solution Design (ADR-1..6, Acceptance Criteria)
- `docs/XDD/specs/032-pr-wait-review-state/research.md` - GraphQL query, field→outcome table, security rules
- `docs/ai/memory/active.md` - bash 3.2 regex limits, `_has`/`_lacks`, scratch file paths

**Key Design Decisions**:

- **ADR-1/2**: `scripts/pr_wait.py`, python3 stdlib, one `gh api graphql` read per poll (only GraphQL has `isRequired` and each review's commit).
- **ADR-3**: the advice is a new rule in `nudge-hook.sh`; every nudge moves from stderr to additionalContext JSON; `gh pr merge` with `--auto` gives the wait advice, without it the cleanup advice.
- **ADR-4**: one `OUTCOME=… pr=… head=… waiting_on=… failed_required=… failed_other=… polls=… reason=…` line; exit 0 outcome, 2 timeout, 3 unknown, 64 usage.
- **ADR-5**: 30 s interval, 45 min timeout, 3 retries with backoff; auth, no_gh, not_found, no_pr stop at once.
- **ADR-6**: any reviewer's change request on the head counts; only required checks end the wait.

**Implementation Context**:

```bash
# Testing
.venv/bin/python -m pytest plugins/tcs-git-helpers/tests/python -q
PATH="$PWD/.venv/bin:$PATH" .venv/bin/bats plugins/tcs-git-helpers/tests/bats

# Quality
.venv/bin/python -m pytest tests/test_bats_blind_assertions.py tests/test_skill_body_size.py tests/test_skill_dollar_substitution.py -q

# Full validation (long; run in the background; perf tests never gate)
./scripts/dev/test.sh
```

---

## Implementation Phases

Each phase is defined in a separate file. Tasks follow red-green-refactor: **Prime** (understand context), **Test** (red), **Implement** (green), **Validate** (refactor + verify).

> **Tracking Principle**: Track logical units that produce verifiable outcomes. The TDD cycle is the method, not separate tracked items.

Phase 1 and Phase 2 are independent (the advice names the script by its fixed path and contract) and may run in parallel; Phase 3 needs both.

- [x] [Phase 1: The wait script](phase-1.md)
- [x] [Phase 2: Visible nudges and the wait advice](phase-2.md)
- [ ] [Phase 3: Guidance and end-to-end validation](phase-3.md)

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

### Traceability (PRD → task)

| PRD | Task |
|---|---|
| F1 outcome criteria (change request on head / stale, required vs other checks, merged, closed, conflict, auto-merge off, checks not started) | T1.1 |
| F1 unreadable PR → unknown with reason | T1.2 |
| F1 timeout, output grammar (no PR text), read-only | T1.3 |
| F2 advice on arming / checks watch, fixed text, suppression, dedup, never blocks | T2.2 |
| F3 existing advice visible, triggers unchanged | T2.1 |
| F4 git skill form, subagent note | T3.1 |
| F5 standard sentence, container CLAUDE.md proposal | T3.2 |
| End to end, suite gate | T3.3 |

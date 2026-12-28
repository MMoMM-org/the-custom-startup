---
title: "Background check-in observability"
status: complete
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

```markdown
# Single-line format
- Success: [Criterion] `[ref: PRD/AC-X.Y]`

# Multi-line format
- Success:
  - [ ] [Criterion 1] `[ref: PRD/AC-X.Y]`
  - [ ] [Criterion 2] `[ref: SDD/Section]`
```

---

## Context Priming

*GATE: Read all files in this section before starting any implementation.*

**Specification**:

- `docs/XDD/specs/030-checkin-observability/requirements.md` - Product Requirements (7 features, 26 ACs)
- `docs/XDD/specs/030-checkin-observability/solution.md` - Solution Design (ADR-1 to ADR-8)
- `docs/XDD/ideas/2026-12-28-checkin-observability.md` - Approved brainstorm design and gap-review notes
- `docs/XDD/specs/029-stale-background-work-checkin/solution.md` - The hooks this spec extends (CON-6 fork budget, ADR-1, ADR-6)

**Key Design Decisions**:

- **ADR-1**: Records go through the existing `logwrite.sh` into `events.jsonl` as kind `bg_checkin`; no new file or format.
- **ADR-2**: Hooks read `CLAUDE_OBSERVABILITY_ENABLED` from the process environment only; T1.1 proves plugin hooks see it.
- **ADR-4**: `stop_decision` returns `(reason, event)`; `main` prints and flushes first, then records; a window end is recorded only after a successful save.
- **ADR-5**: The guard records after its deny `printf`, only when enabled, with fork-free `agent_type` extraction and a `case`-glob allow-list; with recording off it keeps exactly one external command.
- **ADR-7/8**: A "Background check-ins" report section (git-section pattern, golden regenerated) and a denials hook row pinned to the guard's `DENY_JSON` by a sync test.

**Implementation Context**:

```bash
# Testing
./scripts/dev/test.sh            # pytest + bats, logs in .test-logs/<stamp>-*/ (latest symlink)
./scripts/dev/test.sh pytest     # python suites only
./scripts/dev/test.sh bats       # bats suites only
.venv/bin/pytest -q tests/tcs-helper/test_bg_checkin.py
.venv/bin/bats plugins/tcs-helper/tests/bats/subagent-bg-guard.bats

# Quality and release checks
bash scripts/ci/check-changelog-version-sync.sh --allow-ahead 1
bash scripts/ci/check-docs-sync.sh --changed-files <file> [--pr-body <file>]

# Report
python3 scripts/observability/report.py --events <events.jsonl>
```

Suite gate: compare the *set* of failing tests with the baseline (known container failure: bats `test_degraded_mode_when_gh_missing`).

---

## Implementation Phases

Each phase is defined in a separate file. Tasks follow red-green-refactor: **Prime** (understand context), **Test** (red), **Implement** (green), **Validate** (refactor + verify).

> **Tracking Principle**: Track logical units that produce verifiable outcomes. The TDD cycle is the method, not separate tracked items.

- [x] [Phase 1: Live check and emitters](phase-1.md)
- [x] [Phase 2: Report, denials, docs and validation](phase-2.md)

### PRD acceptance criteria → tasks

| AC | Task |
|----|------|
| AC-1.1, 1.2, 1.3 | T1.2 |
| AC-2.1, 2.2 | T1.2 |
| AC-3.1, 3.2, 3.3, 3.4, 3.5 | T1.2 |
| AC-4.1, 4.2, 4.3, 4.4 | T1.3 |
| AC-5.1, 5.2, 5.3, 5.4 | T1.2 (Stop hook), T1.3 (guard) |
| AC-5.5 | T1.1 (switch reaches plugin hooks), T2.4 (records in a real session) |
| AC-6.1, 6.2, 6.3, 6.4, 6.5 | T2.1 |
| AC-7.1, 7.2 | T2.2 |

---

## Plan Verification

Before this plan is ready for implementation, verify:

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

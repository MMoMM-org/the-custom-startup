---
title: "Warn when a pull changes agent harness files"
status: in_progress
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

- `docs/XDD/specs/028-post-merge-harness-warning/requirements.md` - Product Requirements (AC numbering: AC-<feature>.<n> in document order, e.g. AC-1.3 = third criterion of Feature 1)
- `docs/XDD/specs/028-post-merge-harness-warning/solution.md` - Solution Design (ADR-1..15, ADR-9 superseded by ADR-11..15 for F9; EARS criteria, traced examples)
- `docs/XDD/specs/011-tcs-git-helpers/solution.md` - ADR-2, ADR-3, ADR-6, ADR-7, ADR-11 of the existing bundle
- `docs/ai/memory/active.md` - bash 3.2 and bats gotchas

**Key Design Decisions**:

- **ADR-1**: Shared `lib-harness.sh` + new `post-checkout`; per hook: inline integrity gate → source libs → harness check (subshell) → stale-branch (subshell).
- **ADR-2**: Range rules verified per git operation; no operation fires both hooks; post-checkout uses `merge-base($1,$2)..$2`.
- **ADR-3/ADR-4**: Plumbing diff (`-z --no-renames --raw`), lower-cased `case` table, any depth, symlinks via mode 120000.
- **ADR-6**: Manifest under `git rev-parse --git-common-dir`, `git hash-object --no-filters`, gate runs before any lib is sourced.
- **ADR-7**: `TCS_ENABLE_HARNESS_CHECK=0|1` + `.githooks/harness-paths`, both read from the before tree; exclusions never touch critical.

**Implementation Context**:

```bash
# Testing
./scripts/dev/test.sh bats                                     # all bats suites (provisions .venv on first run)
.venv/bin/bats plugins/tcs-git-helpers/tests/bats/<file>.bats  # one suite
./scripts/dev/test.sh pytest                                   # python suites incl. tests/test_bats_blind_assertions.py

# Quality
shellcheck plugins/tcs-git-helpers/templates/githooks/*         # run when available: NOT in CI, not installed in the container
plugins/tcs-git-helpers/scripts/ci/check-hook-bundle-version.sh # bundle marker gate

# Full validation
./scripts/dev/test.sh                                           # pytest + bats
```

---

## Implementation Phases

Each phase is defined in a separate file. Tasks follow red-green-refactor: **Prime** (understand context), **Test** (red), **Implement** (green), **Validate** (refactor + verify).

> **Tracking Principle**: Track logical units that produce verifiable outcomes. The TDD cycle is the method, not separate tracked items.

- [x] [Phase 1: Harness library core](phase-1.md)
- [x] [Phase 2: Hook integration and installation](phase-2.md)
- [x] [Phase 3: Attack corpus, documentation and final validation](phase-3.md)
- [ ] [Phase 4: Audit trail of harness warnings (F9, #345)](phase-4.md)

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

### PRD acceptance criteria → tasks

| PRD criteria | Task |
|---|---|
| AC-1.4, 1.5, 1.7, AC-4.5, AC-6.3, 6.4, AC-8.1 | T1.1 |
| AC-1.1, 1.2, 1.3, 1.6 | T1.2 (collect) + T2.2 (hook wiring) |
| AC-2.1–2.4, AC-7.4 | T1.3 (rules) + T2.3 (post-checkout wiring) |
| AC-6.1, 6.2, 6.5, 6.6 | T1.4 |
| AC-3.1–3.4, AC-8.2 | T1.5 |
| AC-1.8, AC-4.1–4.4, 4.6, 4.7 | T1.6 |
| AC-5.2, 5.3, 5.4 | T2.1 (manifest) + T2.2 (gate) |
| AC-5.1 | T1.6 (ordering) |
| AC-7.1, 7.2, 7.3 | T2.2 |
| AC-7.5 | T3.3 |
| PRD edge cases (no-op pull, detached HEAD, shallow, deleted, binary) | T1.3, T1.6, T2.2, T2.3 |
| AC-5.5 | T3.2 |
| AC-9.2 (gate side), AC-9.3 (stored status) | T4.1 + T4.3 |
| AC-9.4 (no critical path), AC-9.5 (order, 20-cap) | T4.2 |
| AC-9.4 (dedup) | T4.3 |
| AC-9.5 (byte cap), AC-9.6 (escaping), AC-9.7, AC-9.8 (rotation) | T4.3 |
| AC-9.1, AC-9.7 (end to end) | T4.4 |
| AC-9.3 (listing), AC-9.6 (display), AC-9.8 (reading), AC-9.9, AC-9.10 | T4.5 |
| AC-9.2, AC-9.6 through a real pull | T4.7 |

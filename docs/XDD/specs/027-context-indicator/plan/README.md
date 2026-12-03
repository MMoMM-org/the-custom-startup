---
title: "Context indicator that survives AskUserQuestion and the 400K auto-compact default"
status: approved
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

- `docs/XDD/specs/027-context-indicator/requirements.md` - Product Requirements (5 features, 27 ACs)
- `docs/XDD/specs/027-context-indicator/solution.md` - Solution Design (10 ADRs)
- `docs/XDD/specs/026-compaction-checkpoint-hooks/solution.md` - lib + thin-hook pattern this spec extends
- `docs/ai/memory/active.md` - bash 3.2, fail-open and fixture gotchas

**Key Design Decisions**:

- **ADR-1**: Single provider file `plugins/tcs-helper/scripts/lib/context_status.py` — stdlib, Python 3.8, importable and executable, imports no other lib module (it is copied alone).
- **ADR-2**: Statusline uses an installed copy `the-custom-startup-context-status.py`; missing copy or `python3` → `used_percentage`.
- **ADR-3**: `/implement` reaches the provider through the new skill `tcs-helper:context-status` (`!` command with `${CLAUDE_SESSION_ID}` and `${CLAUDE_PLUGIN_ROOT}`).
- **ADR-4/5**: Documented window precedence; compaction point = window − 33,000; percent relative to it.
- **ADR-7/10**: Opt-in nudge on UserPromptSubmit + PostToolBatch; phase-boundary options Continue | Checkpoint + /compact | Pause | Review / address issues.

**Implementation Context**:

```bash
# Testing
pytest -q -rs                                   # full Python suite (CI: .github/workflows/tests.yml)
pytest -q tests/tcs-helper                      # tcs-helper unit tests
pytest -q tests/test_statusline.py              # statusline tests
bats plugins/tcs-helper/tests/bats              # bats suites

# Quality
shellcheck scripts/the-custom-startup-statusline-*.sh scripts/the-custom-startup-configure-statusline.sh

# Full validation
pytest -q -rs && bats plugins/tcs-helper/tests/bats
```

---

## Implementation Phases

Each phase is defined in a separate file. Tasks follow red-green-refactor: **Prime** (understand context), **Test** (red), **Implement** (green), **Validate** (refactor + verify).

> **Tracking Principle**: Track logical units that produce verifiable outcomes. The TDD cycle is the method, not separate tracked items.

- [x] [Phase 1: Context status provider](phase-1.md)
- [x] [Phase 2: Surfaces — hook, skill, statusline, implement](phase-2.md)
- [x] [Phase 3: Docs, live check and final validation](phase-3.md)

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

### AC traceability

| PRD AC | Task(s) |
|--------|---------|
| 1.1–1.6, 1.10 | T1.2 |
| 1.7–1.9 | T1.3 |
| 2.1–2.4 | T2.3 |
| 3.1–3.5 | T2.4 (3.1, 3.5 data via T2.2) |
| 3.6 | T3.2 (live re-verification of existing resume) |
| 4.1–4.6 | T2.1 (config read via T1.1) |
| 5.1 | T2.2 |
| KPI quality (≥98% at a real compaction) | T3.2 |

---
title: "Compaction checkpoint hooks for context-bridge"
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

- `docs/XDD/specs/026-compaction-checkpoint-hooks/requirements.md` - Product Requirements (9 features, 32 ACs; AC-n.m = Feature n, m-th criterion)
- `docs/XDD/specs/026-compaction-checkpoint-hooks/solution.md` - Solution Design (5 components, ADR-1..9, EARS criteria per AC)
- Issue #319 comments - analysis and spike evidence

**Key Design Decisions**:

- **ADR-1**: Shared `scripts/lib/checkpoint.py` owns every rule; the three hooks are thin I/O shells.
- **ADR-3**: Frontmatter `writer: hook|skill`; a missing writer means skill. This makes precedence and restore order-independent.
- **ADR-5/6**: Temp file + `os.replace`, precedence re-checked right before; body capped at 9,000 characters.
- **ADR-7**: Write only when `git check-ignore -q` confirms the path; never edit ignore files.
- **ADR-9 + CON-3**: Plain-text PreCompact output; every hook exits 0 on every path.

**Implementation Context**:

```bash
# Testing (pytest.ini excludes perf tests by default)
pytest -q -rs                                   # full suite, as CI runs it
pytest -q tests/tcs-helper/test_compaction_checkpoint_lib.py \
          tests/tcs-helper/test_pre_compact_checkpoint.py \
          tests/tcs-helper/test_post_compact_checkpoint.py \
          tests/tcs-helper/test_session_start_context_bridge.py \
          tests/tcs-helper/test_compaction_checkpoint_registration.py \
          tests/test_hooks_plugin_root_quoting.py   # feature focus

# Plugin manifest/hooks smoke check (local only; not in CI; does not check SKILL.md content)
claude plugin validate plugins/tcs-helper
```

---

## Implementation Phases

Each phase is defined in a separate file. Tasks follow red-green-refactor: **Prime** (understand context), **Test** (red), **Implement** (green), **Validate** (refactor + verify).

> **Tracking Principle**: Track logical units that produce verifiable outcomes. The TDD cycle is the method, not separate tracked items.

- [x] [Phase 1: Checkpoint Core](phase-1.md)
- [ ] [Phase 2: Hooks and Registration](phase-2.md)
- [ ] [Phase 3: Skill, Docs and End-to-End Validation](phase-3.md)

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

### AC → Task traceability

| PRD ACs | Task(s) |
|---------|---------|
| AC-1.1–1.4 | T1.1 (switch), T2.1/T2.2 (hook behaviour when off) |
| AC-2.1–2.4 | T2.1 (instructions text from T1.2) |
| AC-3.1–3.5 | T1.2 (render, cap, extraction), T2.2 (orchestration) |
| AC-4.1–4.3 | T1.2 (`writer_of`), T2.2 (applies precedence) |
| AC-5.1–5.3 | T1.1 (`is_ignored`, `in_git_repo`), T2.2 |
| AC-6.1–6.6 | T2.3 |
| AC-7.1–7.4 | T1.2 (`write_atomic`), T2.1, T2.2, T2.3, T2.4 (no `onFailure`, exit 0 with a broken lib) |
| AC-8.1–8.2, AC-9.1 | T3.1 |
| Tracking events | T1.3, emitted in T2.2/T2.3 |
| End-to-end + AC-2.3 gotcha | T3.3 |

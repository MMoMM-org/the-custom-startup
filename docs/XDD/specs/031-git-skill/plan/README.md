---
title: "Git skill: hook-compliant git commands on the first try"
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
- [x] Parallel work is properly tagged with `[parallel: true]` — N/A: no task runs in parallel (each phase builds on the previous one's text)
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

- `docs/XDD/specs/031-git-skill/requirements.md` - Product Requirements (F1-F4)
- `docs/XDD/specs/031-git-skill/solution.md` - Solution Design (C1-C4, ADR-1..5, AC-1.1..4.1)
- `docs/XDD/specs/031-git-skill/research.md` - Refusal counts and rule interactions

**Key Design Decisions**:

- **ADR-1**: Rule IDs are derived from the guard scripts' call sites at test time (four grep forms, verified: 18 IDs); no registry file.
- **ADR-2/3**: One skill `skills/git/SKILL.md` (`/tcs-git-helpers:git`), ≤ 150 lines, links to `references/` for depth.
- **ADR-4**: Heredoc false positives (#385) and override-vs-sandbox clash (#386) are out of scope; no guard decision changes.
- **ADR-5**: The skill pointer goes on the refusal's first line so the 15-line cap cannot cut it.

**Implementation Context**:

```bash
# Testing (from .github/workflows/tests.yml)
bats --recursive plugins/tcs-git-helpers/tests/bats          # this plugin
bats plugins/tcs-git-helpers/tests/bats/<file>.bats          # one file
bats --formatter tap --recursive --print-output-on-failure plugins/*/tests/bats   # what CI runs

# Quality
shellcheck -x -s bash --severity=warning plugins/tcs-git-helpers/scripts/*.sh

# Bats assertions: use _has / _lacks from tests/bats/lib/ (bare [[ ]] is rejected by test_bats_blind_assertions.py)
# Files whose text contains git verbs: write them with the Write tool, not a heredoc (#385)
```

---

## Implementation Phases

Each phase is defined in a separate file. Tasks follow red-green-refactor: **Prime** (understand context), **Test** (red), **Implement** (green), **Validate** (refactor + verify).

> **Tracking Principle**: Track logical units that produce verifiable outcomes. The TDD cycle is the method, not separate tracked items.

- [x] [Phase 1: Rule-specific refusal messages](phase-1.md)
- [ ] [Phase 2: Git skill and drift guard](phase-2.md)
- [ ] [Phase 3: Release docs and end-to-end validation](phase-3.md)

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
| Parallel opportunities are marked with `[parallel: true]` | N/A — none |
| Each task has specification references `[ref: ...]` | ✅ |
| Project commands in Context Priming are accurate | ✅ |
| All phase files exist and are linked from this manifest as `[Phase N: Title](phase-N.md)` | ✅ |

### Traceability

| PRD criterion | SDD criterion | Task |
|---|---|---|
| F1 description names actions | AC-1.1 | T2.1 |
| F1 action → rule → accepted form | AC-1.2 | T2.1 |
| F1 every rule and git-side refusal | AC-1.3 | T2.1 (content), T2.2 (enforced) |
| F1 override position / not overridable | AC-1.4 | T2.1 |
| F1 fresh-shell forms | AC-1.5 | T2.1 |
| F1 links, not restatement | AC-1.6 | T2.1 |
| F1 skill not loaded → refusal leads to it | AC-2.1 | T1.2 |
| F1 README and changelog | AC-1.7 | T3.1 |
| F2 every refusal (git, worktree, edit guards) names the skill | AC-2.1 | T1.2 |
| F2 SANDBOX_CHAINED_GIT advice | AC-2.2 | T1.1 |
| F2 misplaced override position | AC-2.3 | T1.1 |
| F2 several rules, no contradiction | AC-2.4 | T1.1 |
| F2 decisions unchanged | AC-2.5 | T1.4, T3.3 |
| F3 missing rule fails | AC-3.1 | T2.2 |
| F3 unknown rule (skill table, references) / override fails | AC-3.2 | T2.2 |
| F3 agreement passes | AC-3.3 | T2.2 |
| F3 reference drift corrected | AC-3.4 | T2.2 |
| F4 rule's own reference | AC-4.1 | T1.3 |
| F4 fallback when none mapped | AC-4.2 | T1.3 |

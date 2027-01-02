---
title: "Review the whole change before a pull request is opened"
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

---

## Context Priming

*GATE: Read all files in this section before starting any implementation.*

**Specification**:

- `docs/XDD/specs/033-pre-pr-review/requirements.md` - Product Requirements (F1-F7)
- `docs/XDD/specs/033-pre-pr-review/solution.md` - Solution Design (C1-C7, ADR-1..10)
- `docs/XDD/specs/033-pre-pr-review/research.md` - Reviewer findings and SHAs (§1), PR reviewer rules (§2), design facts (§6)
- `~/Kouzou/pr-reviewer/runner/prompts/{review,second}.md`, `job/{verdict,secondpass,glob}.js` (read-only mount) - the rules being mirrored

**Key Design Decisions**:

- **ADR-1**: Skill owns the loop, agent owns one pass's judgement, script owns every rule.
- **ADR-3**: The script computes the verdict (verdict.js rules, downgrade, combination, rejections).
- **ADR-4**: The script runs only from the plugin cache, never from the checkout under review.
- **ADR-5** (revised): State and reviewer input in the self-ignoring folder `<worktree root>/.tcs-pre-pr-review/` (`.git/` prompts on every write).
- **ADR-7**: Globs in the PR reviewer's dialect; `[tcs] pre_pr_review_paths_add` / `_remove` via `tomllib`.

**Implementation Context**:

```bash
# Testing
./scripts/dev/test.sh                 # pytest + bats (suite gate)
./scripts/dev/test.sh pytest          # pytest only
.venv/bin/pytest -q tests/test_pre_pr_review_cli.py   # one file

# Quality
scripts/ci/check-docs-sync.sh         # CHANGELOG / docs-map rules
.venv/bin/pytest -q tests/test_skill_body_size.py tests/test_agents_md_tree.py

# Evals (by hand, with the owner's go; never gating)
claude plugin eval plugins/tcs-workflow --case 'pre-pr-*' --runs 3 -j 4 --trust-plugin --no-publish --output-dir <scratch> --max-cost-usd 50
```

---

## Implementation Phases

Each phase is defined in a separate file. Tasks follow red-green-refactor: **Prime** (understand context), **Test** (red), **Implement** (green), **Validate** (refactor + verify).

> **Tracking Principle**: Track logical units that produce verifiable outcomes. The TDD cycle is the method, not separate tracked items.

- [x] [Phase 1: The rules script](phase-1.md)
- [x] [Phase 2: Agent, skill and routes](phase-2.md)
- [ ] [Phase 3: Evals, docs and end-to-end](phase-3.md)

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

### PRD → task trace

| PRD criterion | Task |
|---|---|
| F1 AC1 (input, fresh context) | T1.4 (input file), T2.2 (brief) |
| F1 AC2, AC3 (pass questions) | T2.1 |
| F1 AC4, AC5 (shape, downgrade) | T1.2 |
| F1 AC6 (unreadable part, unreviewable diff) | T2.1 (agent rule), T1.3 (pre-gates), T1.4 (R<n>-LIMIT) |
| F1 AC7 (injection) | T2.1 |
| F1 AC8 (no usable result) | T1.2, T1.4 (`unreviewed`), T2.2 |
| F2 AC1-AC5 | T1.1, T1.3 |
| F2 AC6 (config ignored, said so) | T1.3, T2.2 |
| F3 AC1, AC2 (test first, class) | T2.2 (reference/loop.md) |
| F3 AC3 (reject with reason) | T1.4 |
| F3 AC4 (whole diff again) | T1.4 (`round` at new HEAD) |
| F3 AC5 (limit, ask) | T1.4, T2.2 |
| F3 AC6 (YOLO) | T1.4 (`summary --yolo`, `yolo-log`), T2.2 |
| F4 AC1-AC6 | T2.3 |
| F4 AC7 (empty diff) | T1.4, T2.2 |
| F5 AC1-AC3 | T1.4 (`summary`, `skipped-note`), T2.2, T2.3 (skipped sentence) |
| ADR-9 (PR opened when the script is missing) | T2.2 |
| F6 AC1, AC2, AC4 | T3.1 |
| F6 AC3 | T1.4 |
| F7 AC1, AC2 | T2.4 |

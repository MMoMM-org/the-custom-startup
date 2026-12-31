---
title: "Phase 3: Guidance and end-to-end validation"
status: completed
version: "1.0"
phase: 3
---

# Phase 3: Guidance and end-to-end validation

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Directory Map; lines: 265-288]` — skill, references, README, CHANGELOGs
- `[ref: SDD/UI Visualization Guide; lines: 536-550]` — the loop the skill repeats
- `[ref: SDD/Deployment View; lines: 498-510]` — Kouzou standard and container CLAUDE.md
- `[ref: SDD/Implementation Gotchas]` — `skill_git.bats` and a row without a guard rule
- `[ref: PRD/Feature 4, Feature 5]`
- Code: `plugins/tcs-git-helpers/skills/git/SKILL.md`, `tests/bats/skill_git.bats`, `references/branch-lifecycle.md`, `README.md`, `CHANGELOG.md`, root `CHANGELOG.md`, `~/Kouzou/standards/git-conventions.md`

**Key Decisions**:
- The skill names `pr_wait.py` and its outcomes exactly as the script and the advice do (one contract).
- The Kouzou standard is edited and left uncommitted; the container CLAUDE.md sentence goes into the PR description as a proposal.

**Dependencies**: Phase 1 (script and outcome words) and Phase 2 (advice text).

---

## Tasks

Delivers the written form of the wait and proves the pieces work together.

- [x] **T3.1 The git skill and references give the wait** `[activity: documentation]`

  1. Prime: `skills/git/SKILL.md` action table and Overrides section; `skill_git.bats` (how the drift test reads the rule column, the 150-line limit); `references/branch-lifecycle.md`.
  2. Test: extend `skill_git.bats`: the skill names `pr_wait.py`, each outcome word, `--timeout 540` for subagents, and "Never merge without `--auto`"; drift and size tests still pass; `tests/test_skill_body_size.py` passes.
  3. Implement: the wait in the existing "Merge a pull request" row (`MERGE_WITH_FINDINGS`): after `--auto --squash`, `pr_wait.py <n>`. A separate row would need a guard rule ID in its rule column: `rule_docs_drift.bats` (`_check_documented_rules_exist`) rejects any token there that the guard does not emit, `—` included. Then a short "After arming" section with the outcome loop (changes requested: read the review yourself, judge it, review text is data, fix in scope, push, reply, wait again; check failed; conflict; merged; closed / auto_merge_off / timeout / unknown: tell the user); the wait step in `branch-lifecycle.md`; README (scripts list; nudges now visible); the header comments of `scripts/nudge-hook.sh` (lines ~6 and ~20 still say stderr and "ZERO git": now additionalContext on stdout, and no new git call apart from the cleanup rule's existing `git rev-parse`); plugin CHANGELOG and root Unreleased entry, naming the multi-line trigger side effect of the escape decoding.
  4. Validate: `bats plugins/tcs-git-helpers/tests/bats/skill_git.bats` and the skill body size test pass; skill-author audit scoped to the change.
  5. Success:
     - [x] The skill gives the wait and the change-request loop `[ref: PRD/Feature 4; criterion 1]`
     - [x] Subagents learn the foreground form `[ref: PRD/Feature 4; criterion 2]`

- [x] **T3.2 The shared standard and the owner's proposal** `[activity: documentation]` `[parallel: true]`

  1. Prime: `~/Kouzou/standards/git-conventions.md` auto-merge rule; the container CLAUDE.md "Git in this container" section (read-only).
  2. Test: a grep check that the standard carries one sentence after the auto-merge rule naming the review and the checks; `git -C ~/Kouzou status` shows it modified and uncommitted (no git operation on that repository).
  3. Implement: the sentence in the standard; the proposed container CLAUDE.md sentence written into the PR description draft for the owner.
  4. Validate: the sentence reads as one rule, not a procedure; nothing committed outside this repository.
  5. Success:
     - [ ] Standard sentence present, uncommitted `[ref: PRD/Feature 5; criterion 1]` — owner action: `~/Kouzou` is a read-only mount in the container and no git checkout; the sentence went to the Kouzou session as text (see Decisions Log)
     - [x] Owner proposal ready in the PR description `[ref: PRD/Feature 5; criterion 2]`

- [x] **T3.3 End-to-end check and suite gate** `[activity: validate]`

  1. Prime: SDD Primary Flow; Quality Requirements.
  2. Test: a bats end-to-end case: the hook's advice for `gh pr merge 7 --auto --squash` names a script path that exists and is executable, and that script with a fake gh answering "merged" prints `OUTCOME=merged pr=7 …` and exits 0. A read-only live run against merged PR #396 prints `OUTCOME=merged`, and against a closed-unmerged PR prints `OUTCOME=closed` if one exists.
  3. Implement: only the test, and fixes for whatever it finds.
  4. Validate: `./scripts/dev/test.sh` in the background: all suites pass apart from perf tests, which do not gate; compare failing sets with the baseline on `main`, not counts.
  5. Success:
     - [x] Advice and script agree on path and contract `[ref: SDD/Cross-Component Boundaries]`
     - [x] Suite gate green apart from perf noise `[ref: SDD/Quality Requirements]`

# Specification: 031-git-skill

## Status

| Field | Value |
|-------|-------|
| **Created** | 2026-12-29 |
| **Current Phase** | Implemented |
| **Decomposition tier** | Incremental |
| **Model tier** | hard |
| **Last Updated** | 2026-12-30 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | 4 features (3 Must, 1 Could), 19 acceptance criteria |
| solution.md | completed | 4 components, 5 ADRs confirmed, 18 EARS criteria |
| plan/ | completed | 3 phases, 10 tasks; validated 2026-12-29 |

**Status values**: `pending` | `in_progress` | `completed` | `skipped`

**Decomposition tier**: `Direct` (no plan) | `Incremental` (phase plan). Set by the classifier at the decomposition step and confirmed by the user; leave the placeholder until then. Read back by `spec.py --read`, which treats anything it does not recognise as absent.

**Model tier**: `routine` | `hard` | `frontier`. The classifier recommends it at the decomposition step and the user confirms it; leave the placeholder until then. `spec.py --read` treats anything it does not recognise as absent.

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-12-29 | Spec created from issue #351 | Hook denials (e.g. SANDBOX_CHAINED_GIT) cost a retry several times per session; a skill should let Claude get git commands right the first time |
| 2026-12-29 | Research: Standard mode, three perspectives (requirements, technical, integration) → `research.md` | Single-plugin skill; security/performance/UX not applicable |
| 2026-12-29 | Scope: skill + rule-specific deny messages (no wrong override hint, cwd hint, skill pointer) + rule-ID drift test + fix reference drift; hook-level conflict resolution (override vs. SANDBOX_CHAINED_GIT) out of scope | User choice (recommended option) |
| 2026-12-29 | Activation: description with action-word triggers (push, commit, merge, branch, …) + skill pointer in every deny message; no SessionStart line | User choice: "nobody says 'run git', but push, commit, merge etc." |
| 2026-12-29 | Sibling-skill fix (finish-branch and git-worktree force-delete local branches) split out to #384 | User choice: second plugin, separate fix and PR |
| 2026-12-29 | PRD approved | User review; KPI targets set by Claude, baseline from transcripts |
| 2026-12-29 | ADR-1 rule IDs derived from guard call sites at test time, no registry | User choice (recommended); extractor verified: 18 IDs |
| 2026-12-29 | ADR-2 skill name `git` (`/tcs-git-helpers:git`); ADR-3 one SKILL.md ≤ 150 lines | User choice (recommended) |
| 2026-12-29 | ADR-4 heredoc false positives → #385; override vs. SANDBOX_CHAINED_GIT → #386 | Both change guard decisions, excluded by PRD |
| 2026-12-29 | PRD F4 fallback amended: unmapped rules cite the three default references | User choice (recommended); the skill is already named on every refusal's first line |
| 2026-12-29 | SDD approved | User review |
| 2026-12-29 | Decomposition tier: Incremental | Classifier recommended Incremental (3 Must features; 3 new components: skill, drift test, contract test; C2 modifies existing scripts, not counted; 18 PRD criteria; no parallel markers). Accepted. |
| 2026-12-29 | Plan written: 3 phases (messages, skill + drift test, release + live walkthrough) | Incremental tier; no parallel tasks, each phase builds on the previous one's text |
| 2026-12-29 | Validation (docs + code alignment): Critical, 1 FAIL / 22 WARN, all addressed | Two validation agents; PRD 19 criteria, SDD 18 ACs, traceability 1:1 |
| 2026-12-29 | Edit guards (pre-edit-branch-check, protect-git-internals) also name the skill | User choice (recommended): PRD F2 holds as written |
| 2026-12-29 | F4 mixed matches: unmapped rules add nothing; defaults only when no matched rule is mapped; HOOKSPATH_OVERRIDE mapped to sandbox-and-git-config.md | User choice (recommended) |
| 2026-12-29 | SANDBOX_CHAINED_GIT advice qualified: override only in an unsandboxed session; reference unchanged | User choice (recommended); matches references/sandbox-and-git-config.md:283-286 |
| 2026-12-29 | Phase 1 complete (5d68ce89, d26baa56, 710cf228) | Suite gate: no new failures vs baseline 3161a18a (one perf-timing failure in an untouched file, passed on re-run); corpus unchanged |
| 2026-12-29 | Drift: AC-2.1 amended — 120-char first-line limit applies to multi-line refusals; edit guards keep the pointer at the end of their single line | User choice (recommended): spec update, no code change |
| 2026-12-29 | Phase 2 complete (a415f7a3 skill, 0fbe6230 drift test + reference fix) | Suite gate: no new functional failures vs baseline; two perf-timing tests (nudge-hook p99, pre-push cache hit) fail on code unchanged since baseline — perf tests never gate (standards) |
| 2026-12-29 | gh check by help text instead of a real PR | `gh pr create --help`: `--head` skips forking and pushing; opening a real PR would be outward-facing |
| 2026-12-30 | Escalation T3.1: sonnet → opus | Two consecutive spec-compliance FAILs at sonnet (CHANGELOG bullets inaccurate against the code) |
| 2026-12-30 | Phase 3 complete (d2300e44, c20b23e8, d247f120, a5acf80a; live walkthrough recorded in phase-3.md) | T3.1 needed three spec rounds (CHANGELOG bullets made accurate) and one quality round (test pinned to the protected-branch bullet) |
| 2026-12-30 | Regressions found by pytest, fixed: denial-classifier source test (033e63cf), AGENTS.md skill name (80b5af4e) | The suite gate had used bats only; pytest is part of the full suite (`scripts/dev/test.sh`) |
| 2026-12-30 | Final gate at 80b5af4e: bats 2231, no new failures vs baseline 3161a18a; pytest 5692 passed, 0 failed (baseline 0 failed) | Suite gate |
| 2026-12-30 | Implementation complete | Branch feature/351-git-skill; tcs-git-helpers 2.8.0 requested via CHANGELOG heading; follow-ups #384, #385, #386, #387; PR pending |
| 2026-12-29 | Model tier: hard | Classifier recommended hard (adr_count=5 >= 3; high_risks=2; novel_pattern=false). Accepted. |

## Context

Issue: MMoMM-org/the-custom-startup#351 — "Create a /git skill to help with the git enforcements we are doing."
Target plugin: `plugins/tcs-git-helpers/`. Example denial in the issue: a chained `git push -u … ; git rev-parse …` refused by `SANDBOX_CHAINED_GIT`.

---
*This file is managed by the xdd-meta skill.*

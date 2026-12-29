# Specification: 031-git-skill

## Status

| Field | Value |
|-------|-------|
| **Created** | 2026-12-29 |
| **Current Phase** | SDD |
| **Decomposition tier** | {{DECOMPOSITION_TIER}} |
| **Model tier** | {{MODEL_TIER}} |
| **Last Updated** | 2026-12-29 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | 4 features (3 Must, 1 Could), 18 acceptance criteria |
| solution.md | pending | |
| plan/ | pending | |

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

## Context

Issue: MMoMM-org/the-custom-startup#351 — "Create a /git skill to help with the git enforcements we are doing."
Target plugin: `plugins/tcs-git-helpers/`. Example denial in the issue: a chained `git push -u … ; git rev-parse …` refused by `SANDBOX_CHAINED_GIT`.

---
*This file is managed by the xdd-meta skill.*

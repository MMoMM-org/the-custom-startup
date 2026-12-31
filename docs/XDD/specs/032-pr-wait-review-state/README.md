# Specification: 032-pr-wait-review-state

## Status

| Field | Value |
|-------|-------|
| **Created** | 2026-12-31 |
| **Current Phase** | SDD |
| **Decomposition tier** | {{DECOMPOSITION_TIER}} |
| **Model tier** | {{MODEL_TIER}} |
| **Last Updated** | 2026-12-31 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | approved 2026-12-31; 25 acceptance criteria |
| solution.md | in_progress | |
| plan/ | pending | |

**Status values**: `pending` | `in_progress` | `completed` | `skipped`

**Decomposition tier**: `Direct` (no plan) | `Incremental` (phase plan). Set by the classifier at the decomposition step and confirmed by the user; leave the placeholder until then. Read back by `spec.py --read`, which treats anything it does not recognise as absent.

**Model tier**: `routine` | `hard` | `frontier`. The classifier recommends it at the decomposition step and the user confirms it; leave the placeholder until then. `spec.py --read` treats anything it does not recognise as absent.

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-12-31 | Spec created for #395 | After arming auto-merge, sessions wait on CI and PR state only; a CHANGES_REQUESTED review never fires auto-merge, so they wait for a merge that never happens (miyo-tomo-hashi#242, #252; the-custom-startup#394 in this session). The user chose /xdd over a direct PR. |
| 2026-12-31 | Research: Standard mode, four perspectives | Requirements (transcripts), technical, integration (GitHub API), security; findings in research.md. |
| 2026-12-31 | A change request from any reviewer on the current head counts | Works without configuration, also for repos without mmomm-reviewer and for human reviewers. |
| 2026-12-31 | Only required checks end the wait as check_failed | A non-required failure does not stop the merge (#252); it is reported as a count only. |
| 2026-12-31 | Fix nudge-hook's invisible stderr output in this spec | The new advice goes through the same hook; both move to additionalContext, so the existing merge-cleanup nudge reaches Claude too. |
| 2026-12-31 | Background check-in and an external wake-up are non-goals | A wait script run in the background already counts as a task for the check-in; a GitHub App trigger is out of scope. |
| 2026-12-31 | PRD approved | Five features (wait, advice, visible nudges, git skill, standard sentence); won't-haves: check-in, external wake-up, automatic actions, relaying review text, guard changes, other repos. |

## Context

- Issue: #395. Examples: MMoMM-org/miyo-tomo-hashi#252 (CHANGES_REQUESTED at 12:36, the session kept waiting until told), #242 (two change requests).
- Cause found: every instruction stops at "arm auto-merge" (Kouzou `standards/git-conventions.md`, the container CLAUDE.md, `/tcs-git-helpers:git`). Waiting then means `gh pr checks --watch` and PR state, neither of which shows a review. The only review-state reader is the MERGE_WITH_FINDINGS guard on `gh pr merge`, which has already run.
- Proposal from the issue discussion: a PR wait script in tcs-git-helpers (returns on merged / closed / changes requested on head / failed check / timeout); a PostToolUse hook on `gh pr merge --auto` and `gh pr checks --watch`; a git-skill row; one sentence in the Kouzou standard (left uncommitted for the Kouzou session); the container CLAUDE.md is read-only here and goes to the owner.

---
*This file is managed by the xdd-meta skill.*

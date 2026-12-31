# Specification: 032-pr-wait-review-state

## Status

| Field | Value |
|-------|-------|
| **Created** | 2026-12-31 |
| **Current Phase** | Implemented |
| **Decomposition tier** | Incremental |
| **Model tier** | frontier |
| **Last Updated** | 2026-12-31 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | approved 2026-12-31; 25 acceptance criteria |
| solution.md | completed | approved 2026-12-31; ADR-1..6 |
| plan/ | completed | 3 phases, 9 tasks + 3 phase validations |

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
| 2026-12-31 | ADR-1..6 confirmed | Python wait script with one GraphQL read per poll; advice from nudge-hook, all nudges via additionalContext; OUTCOME line + exit codes 0/2/3/64; 30 s / 45 min / 3 retries; any reviewer, required checks only. |
| 2026-12-31 | SDD approved | One new component (pr_wait.py), nudge-hook extended, skill and docs; 22 acceptance criteria. |
| 2026-12-31 | Decomposition tier: Incremental | Classifier recommended Incremental (feature_count=4, ac_count=25, component_count=1, no parallel markers). Accepted. |
| 2026-12-31 | Model tier: frontier | Classifier recommended frontier (novel_pattern=true: closed-vocabulary CLI output; high_risks=2). Accepted; the session had suggested hard. |
| 2026-12-31 | PLAN written: 3 phases, 9 tasks | Phase 1 wait script (T1.1-T1.3), Phase 2 visible nudges + wait advice (T2.1-T2.2), Phase 3 guidance + end-to-end (T3.1-T3.3); phases 1 and 2 independent. SDD adjusted: the wait goes into the existing merge row because rule_docs_drift.bats rejects a rule column without a guard rule ID. |
| 2026-12-31 | Deviation accepted: query isRequired on StatusContext too; query reduced to read fields | T1.2 spec review flagged it as not in the SDD; the schema has the field, and only required checks may end the wait (ADR-6). SDD Integration Points and research.md amended. |
| 2026-12-31 | T1.3 choices accepted | 3 consecutive read failures end the wait (backoff 5 s, 10 s; SDD wording corrected); usage errors print pr=0 head=none polls=0; polls counts failed reads; a deadline hit while reads fail reports unknown, not timeout; a killed run (SIGTERM, Ctrl-C) prints no line (known limit). |
| 2026-12-31 | Phase 1 drift resolved | Spec updated: draft ends as auto_merge_off once required checks are done (PRD Rule 3, SDD classify); the time limit is the grace period for checks that never start; Error Handling lists the repository and detached-HEAD markers, other-commit rollups and the catch-all. Code fix: unknown keeps failed_other of the last good read. Suite gate on ecbd3508: all suites passed. |
| 2026-12-31 | Phase 2 drift resolved | Accepted: nudge-hook decodes the command's JSON escapes before matching, so a trigger in a heredoc body no longer fires and a trigger on its own line of a multi-line command now does (a deviation from "triggers unchanged", needed for heredoc suppression); the number extraction skips value-taking options and falls back to <n>. SDD CON-1 and the F2 criterion now allow the existing cleanup rule's git rev-parse; the hook header comments are fixed in T3.1. |
| 2026-12-31 | T3.2: Kouzou standard handed over as text | `~/Kouzou` is a read-only mount in the container and no git checkout, so the sentence could not be left uncommitted there. The user passed it to the Kouzou session as text; the same sentence and the container CLAUDE.md proposal go into the PR description. PRD F5 criterion 2 and the SDD Directory Map amended. |
| 2026-12-31 | T3.3: TDD guardian BLOCK overridden by the user | The end-to-end test checks code built in Phases 1-2, so it cannot start red. Proof that it can fail instead: mutations in a `git archive` copy (wrong script path, open-PR fixture, `chmod -x`, `--pr 7` argument form, closed test given merged.json) all went red. A closed-PR case was added with a fake gh, since no closed-unmerged PR exists among the last 30. |
| 2026-12-31 | Phase 3 drift resolved | Live read-only run: `pr_wait.py 396` printed OUTCOME=merged, exit 0. Suite gate on 88a69e62: all suites passed. Accepted: README scripts section is new; CHANGELOG heading 2.9.0 requests the minor bump; the cache-directory git call outside the harness predates the spec (#126), SDD CON-1 criterion amended. Fixed: the advice quotes the script path (a plugin root with a space broke the pasted command); the merge row says the direct merge is only for a PR without auto-merge armed. |
| 2026-12-31 | Implementation complete | Branch feature/395-pr-wait-review-state: scripts/pr_wait.py (new), nudge-hook.sh (additionalContext, escape decoding, wait advice with quoted path), git skill merge row + After arming, branch-lifecycle Wait step, README Scripts, tcs-git-helpers CHANGELOG 2.9.0 (minor bump via auto-bump). Final validation Good (33 covered, 6 accepted deviations, 3 partial closed by SDD amendment and PR description). Suite gate on 3bd0107b: all suites passed. Known limit: with several required approvers, one approval on the head counts as approved (safe: ends as auto_merge_off or waits to timeout). |

## Context

- Issue: #395. Examples: MMoMM-org/miyo-tomo-hashi#252 (CHANGES_REQUESTED at 12:36, the session kept waiting until told), #242 (two change requests).
- Cause found: every instruction stops at "arm auto-merge" (Kouzou `standards/git-conventions.md`, the container CLAUDE.md, `/tcs-git-helpers:git`). Waiting then means `gh pr checks --watch` and PR state, neither of which shows a review. The only review-state reader is the MERGE_WITH_FINDINGS guard on `gh pr merge`, which has already run.
- Proposal from the issue discussion: a PR wait script in tcs-git-helpers (returns on merged / closed / changes requested on head / failed check / timeout); a PostToolUse hook on `gh pr merge --auto` and `gh pr checks --watch`; a git-skill row; one sentence in the Kouzou standard (left uncommitted for the Kouzou session); the container CLAUDE.md is read-only here and goes to the owner.

---
*This file is managed by the xdd-meta skill.*

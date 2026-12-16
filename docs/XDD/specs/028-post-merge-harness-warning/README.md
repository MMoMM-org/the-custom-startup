# Specification: 028-post-merge-harness-warning

## Status

| Field | Value |
|-------|-------|
| **Created** | 2026-12-16 |
| **Current Phase** | PLAN |
| **Decomposition tier** | {{DECOMPOSITION_TIER}} |
| **Model tier** | {{MODEL_TIER}} |
| **Last Updated** | 2026-12-16 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | 9 features, 43 acceptance criteria |
| solution.md | completed | 10 ADRs confirmed, 33 EARS criteria |
| plan/ | pending | |

**Status values**: `pending` | `in_progress` | `completed` | `skipped`

**Decomposition tier**: `Direct` (no plan) | `Incremental` (phase plan). Set by the classifier at the decomposition step and confirmed by the user; leave the placeholder until then. Read back by `spec.py --read`, which treats anything it does not recognise as absent.

**Model tier**: `routine` | `hard` | `frontier`. The classifier recommends it at the decomposition step and the user confirms it; leave the placeholder until then. `spec.py --read` treats anything it does not recognise as absent.

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-12-16 | Spec created for #343 | AI-Hulud plants SessionStart hooks via disguised commits; a content-based warning after `git pull` is the repo-side layer (blocking launcher check is MMoMM-org/miyo-kouzou#59) |
| 2026-12-16 | Start with PRD; research mode Agent Team (3 researchers: technical, security, requirements) | User choice |
| 2026-12-16 | Coverage: post-merge (incl. squash via index) + post-checkout (rebase pulls with local commits, switch to fetched branch); `reset --hard`, submodules, clone documented as gaps | Security research: post-merge does not fire on rebase pulls with local commits; user chose recommended option |
| 2026-12-16 | Tamper handling: `.githooks/**` changes always reported first as critical + hook self-check against install-time hash in `.git/config`; residual risk documented, blocking stays with miyo-kouzou#59 | Verified: git runs the post-update hook from the working tree, so a pull can replace the checker; moving hooks out of the tree would reopen spec 011 architecture |
| 2026-12-16 | Watched paths: agent harness files at any depth, case-insensitive, plus symlinks into them, files referenced by commands, `.githooks/**`; `package.json` scripts and `.envrc` out of scope | User chose recommended option; keeps scope to agent harness |
| 2026-12-16 | Config read from pre-pull tree (`ORIG_HEAD`), changes to the config itself always reported; exclusions can never silence the critical tier; `TCS_HARNESS_CHECK=off` as explicit off switch | A pull can edit tracked config together with the attack |
| 2026-12-16 | PRD approved, continue to SDD | User approved the PRD draft without changes; brainstorm step skipped because research plus four decisions covered it |
| 2026-12-16 | SDD ADR-1..10 confirmed; F9 (audit trail) deferred to a separate issue; worktree tamper notice accepted; config shape A | User confirmed all recommended options after two follow-up research rounds (git mechanics, integration) |
| 2026-12-16 | PRD AC-3.4 amended: invalid JSON needs no notice; SDD approved | Reference detection is textual (ADR-5) and cannot fail on invalid JSON; user chose to amend the PRD |

## Context

Issue: https://github.com/MMoMM-org/the-custom-startup/issues/343

Extend the tcs-git-helpers `post-merge` hook to warn (never block) when a pull or merge changes files that make a coding agent execute code or follow instructions (`.claude/`, `.mcp.json`, `.gemini/`, `.cursor/`, `.vscode/tasks.json`, `CLAUDE.md`, `AGENTS.md`, …), plus newly referenced hook scripts. Content-based (`ORIG_HEAD..HEAD`), so forged commit message/date do not hide it.

Related: #342 / PR #344 (headless `claude -p` isolation, merged).

---
*This file is managed by the xdd-meta skill.*

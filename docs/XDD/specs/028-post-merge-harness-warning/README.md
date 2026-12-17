# Specification: 028-post-merge-harness-warning

## Status

| Field | Value |
|-------|-------|
| **Created** | 2026-12-16 |
| **Current Phase** | Implemented |
| **Decomposition tier** | Incremental |
| **Model tier** | hard |
| **Last Updated** | 2026-12-17 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | 9 features, 43 acceptance criteria |
| solution.md | completed | 10 ADRs confirmed, 33 EARS criteria |
| plan/ | completed | 3 phases, 14 tasks |

**Status values**: `pending` | `in_progress` | `completed` | `skipped`

**Decomposition tier**: `Direct` (no plan) | `Incremental` (phase plan). Set by the classifier at the decomposition step and confirmed by the user; leave the placeholder until then. Read back by `spec.py --read`, which treats anything it does not recognise as absent.

**Model tier**: `routine` | `hard` | `frontier`. The classifier recommends it at the decomposition step and the user confirms it; leave the placeholder until then. `spec.py --read` treats anything it does not recognise as absent.

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-12-16 | Spec created for #343 | AI-Hulud plants SessionStart hooks via disguised commits; a content-based warning after `git pull` is the repo-side layer (blocking launcher check is MMoMM-org/miyo-kouzou#59) |
| 2026-12-16 | Start with PRD; research mode Agent Team (3 researchers: technical, security, requirements) | User choice |
| 2026-12-16 | Coverage: post-merge (incl. squash via index) + post-checkout (rebase pulls with local commits, switch to fetched branch); `reset --hard`, submodules, clone documented as gaps | Security research: post-merge does not fire on rebase pulls with local commits; user chose recommended option |
| 2026-12-16 | Tamper handling: `.githooks/**` changes always reported first as critical + hook self-check against install-time hash in `.git/config`; residual risk documented, blocking stays with miyo-kouzou#59 | Verified: git runs the hook file from the updated working tree, so a pull can replace the checker; moving hooks out of the tree would reopen spec 011 architecture |
| 2026-12-16 | Watched paths: agent harness files at any depth, case-insensitive, plus symlinks into them, files referenced by commands, `.githooks/**`; `package.json` scripts and `.envrc` out of scope | User chose recommended option; keeps scope to agent harness |
| 2026-12-16 | Config read from pre-pull tree (`ORIG_HEAD`), changes to the config itself always reported; exclusions can never silence the critical tier; `TCS_HARNESS_CHECK=off` as explicit off switch | A pull can edit tracked config together with the attack |
| 2026-12-16 | PRD approved, continue to SDD | User approved the PRD draft without changes; brainstorm step skipped because research plus four decisions covered it |
| 2026-12-16 | SDD ADR-1..10 confirmed; F9 (audit trail) deferred to a separate issue; worktree tamper notice accepted; config shape A | User confirmed all recommended options after two follow-up research rounds (git mechanics, integration) |
| 2026-12-16 | PRD AC-3.4 amended: invalid JSON needs no notice; SDD approved | Reference detection is textual (ADR-5) and cannot fail on invalid JSON; user chose to amend the PRD |
| 2026-12-16 | Decomposition tier: Incremental | Classifier recommended Incremental (feature_count=7 Must-Have, component_count=2 new units: post-checkout, lib-harness.sh; 43 ACs; no parallel markers). Accepted. |
| 2026-12-16 | Model tier: hard (override) | Classifier recommended frontier (novel_pattern=true, high_risks=2, adr_count=10). User chose hard (no reason given; assistant noted the difficulty is bash 3.2 and security detail rather than novel logic). |
| 2026-12-16 | Superseded wording above: the integrity reference is a manifest file under the git common dir (ADR-6, not `.git/config`); the off switch is `TCS_ENABLE_HARNESS_CHECK=0` (ADR-7, not `TCS_HARNESS_CHECK=off`); ranges follow ADR-2 (validated ORIG_HEAD / `HEAD@{1}` / index / merge-base, not only `ORIG_HEAD..HEAD`) | Clarifies history rows; validation finding |
| 2026-12-16 | Plan written: 3 phases, 14 tasks; F9 deferred to #345 | Incremental tier |
| 2026-12-16 | Spec validation (3 validators): 4 FAIL, 19 WARN resolved in PRD/SDD/plan; ambiguity 0.8 % | Paths and shellcheck-in-CI claim corrected; reference matching normalised with defined Set C incl. `.claude/hooks/**`; unknown `.githooks/` executables flagged; paths single-quoted; deleted marker; detached HEAD reported; no-op pull silent; shallow/partial/submodule handling; gaps list extended; `_guard_jq` change dropped (YAGNI) |
| 2026-12-16 | PRD AC-4.3 and AC-4.6 amended: critical list capped at 50 with total (`.githooks/` and settings always in full); `all changes` range command when a list is cut or a name escaped; detached HEAD reported | User chose the recommended options after validation |
| 2026-12-16 | Implementation deviations (Phase 1, T1.1–T1.4) | Records carry a 6th `flags` field; symlinks/gitlinks replacing a whole harness directory are critical (review finding); sanitiser fast path uses an explicit printable list (locale-independent); collector emits `U` (unmerged) records and warns on unknown statuses (fail closed); unreadable symlink target → sentinel `/` (critical); config read with `git cat-file blob` instead of `git show` (no textconv); config blobs capped at 64 KiB and lines at 320 chars (hostile-file hang found in review); mirror `scripts/lib/config_parser.sh` kept identical to the template |
| 2026-12-16 | Follow-up issue #346 | Pre-existing O(n²) trim in the shared config parser (affects pre-commit/commit-msg); the harness loader guards itself by pre-filtering long lines |
| 2026-12-16 | ADR-5 amended: up to 4 removal passes instead of one grep pass; Set C caps 1 MiB/8 MiB/1000; case-insensitive reference matching; size flag `size(<KiB>)` rendered by T1.6; T1.6 drops an `instructions` record when the same path is emitted as critical/ref | T1.5 implementer showed single-pass `grep -o` hides overlapped needles (evasion); user confirmed the multi-pass option |
| 2026-12-16 | Warning layout amended (T1.6): header first, trailing lines after the list; undo per operation (`git checkout <prev>` after a switch instead of `reset --hard <merge-base>`, which would discard the new branch's commits); header wording per operation | T1.6 implementer found the SDD's undo unsafe for post-checkout ranges and the header position ambiguous |
| 2026-12-16 | Phase 1 drift check: SDD updated to match approved implementation (API incl. HARNESS_OP/HARNESS_PREV, render arguments and id validation, check SKIP mode; `U` status, `size` flag; `cat-file` instead of `git show`; multi-pass wording; 50-cap counting; rm instead of trap; quoted test examples); ADR-6 format of reference diagnostics acknowledged, aligned in Phase 2 | User chose: code fix for inspect copy-paste and diagnostic ordering (AC-4.3, AC-5.1), spec update for the rest |
| 2026-12-16 | Phase 1 suite gate: 8 timing tests red under load; the same timing tests fail at the baseline commit d4e3681a under the same conditions → load noise, not a regression (perf tests never gate) | Quiet re-run approved by the user |
| 2026-12-16 | T2.2/T2.3 deviations accepted: post-merge without git's argument skips gate and harness check, post-checkout without arguments does nothing (git always passes `$1`; keeps the 14 legacy tests unchanged); each stage sources its own libs inside its subshell (lib-bundle.sh only in the stale-branch stage); unknown-executable line worded `executable file not installed by setup: .githooks/<name>`; gate adds one notice for unreadable manifest lines and rejects names starting with `-` | Spec-compliance review: all within ADR-1/ADR-6; code-quality review asked for coverage, unreadable-line notice approved by the orchestrator as a hardening nit |
| 2026-12-16 | Phase 2 drift check: 8 LOW findings, no contradiction; SDD updated (ADR-1 per-stage lib sourcing, manifest line grammar, unreadable-line and lib-missing notices, exact message texts, no-argument runs, missing manifest file counts as tamper, dotfiles not scanned). Suite gate: only the baseline pre_push failure and 5 timing tests (load noise); real-pull E2E in a scratch repo confirmed warning, tamper notice and checkout warning | User chose: update spec |
| 2026-12-17 | T3.2: full gap list (ADR-10 plus new gap: references inside a symlinked hook's target are not resolved, found by T3.1) lives only in `references/harness-check.md`; README and CHANGELOG carry a summary and a link | Code-quality review: three copies of the list would drift (DRY); the reference is linked from README |
| 2026-12-17 | T3.3 history replay (189 first-parent commits of main, 3 months): critical fired on 6 commits, all hook-bundle refreshes changing `.githooks/` (intended: a hook update should be reviewed); instruction tier fired on 13 commits with exactly one line each (mostly AGENTS.md). KPI 'critical on 0 commits' read as 'no false critical outside hook updates' | Owner informed; the 6 firings are the designed behaviour |
| 2026-12-17 | T3.3 timing (owner approved, measured in the container, load ~1.0-1.5): post-merge median over 11 runs, 5-commit range without harness changes: old 6-9 ms (early return), new 207-274 ms → added 201-265 ms vs the <200 ms p50 target; harness_check alone 110-200 ms, gate hashing ~5 ms. Not a gate (CON-6) | Reported to the owner; host measurement pending |
| 2026-12-17 | T3.3 suite gate: one new failure (git-setup SKILL.md body 17143 > 17000 bytes) fixed in a68b3b12; remaining failures are the baseline pre_push test and timing tests. AC→test matrix complete except AC-7.5 (macOS CI run) and deferred F9 (#345). shellcheck not in CI: step proposed to the owner (workflows permission) | Phase 3 drift: docs verified against code by the T3.2 spec reviews; no SDD change in phase 3 |
| 2026-12-17 | Implementation complete | PR #347 (branch docs/spec-post-merge-harness-warning); tcs-git-helpers 2.7.0, bundle h14; lib-harness.sh, post-checkout, integrity gate + hooks manifest, attack corpus suite, references/harness-check.md |
| 2026-12-17 | AC-7.5 verified on the owner's Mac (bash 3.2): GitHub assigned no macOS runner twice, so the owner ran bats locally; 3 macOS-only failures fixed in 62c0ec57 (host git ignore leak in fixtures, NUL truncation by bash 3.2 `read` in lib-harness config reading, /var vs /private/var in a test helper) and 3 pre-existing pre-commit fixture failures (same ignore leak) in fe5e6a22; final run green except 2 timing tests | Owner ran the suite and confirmed |

## Context

Issue: https://github.com/MMoMM-org/the-custom-startup/issues/343

Extend the tcs-git-helpers `post-merge` hook to warn (never block) when a pull or merge changes files that make a coding agent execute code or follow instructions (`.claude/`, `.mcp.json`, `.gemini/`, `.cursor/`, `.vscode/tasks.json`, `CLAUDE.md`, `AGENTS.md`, …), plus newly referenced hook scripts. Content-based (`ORIG_HEAD..HEAD`), so forged commit message/date do not hide it.

Related: #342 / PR #344 (headless `claude -p` isolation, merged).

---
*This file is managed by the xdd-meta skill.*

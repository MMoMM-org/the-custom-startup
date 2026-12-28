# Specification: 030-checkin-observability

## Status

| Field | Value |
|-------|-------|
| **Created** | 2026-12-27 |
| **Current Phase** | Implemented |
| **Decomposition tier** | Incremental |
| **Model tier** | hard |
| **Last Updated** | 2026-12-28 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | 7 features, 26 ACs; design note docs/XDD/ideas/2026-12-28-checkin-observability.md |
| solution.md | completed | ADR-1 to ADR-8 confirmed |
| plan/ | completed | 2 phases, 8 tasks; all 26 ACs mapped |

**Status values**: `pending` | `in_progress` | `completed` | `skipped`

**Decomposition tier**: `Direct` (no plan) | `Incremental` (phase plan). Set by the classifier at the decomposition step and confirmed by the user; leave the placeholder until then. Read back by `spec.py --read`, which treats anything it does not recognise as absent.

**Model tier**: `routine` | `hard` | `frontier`. The classifier recommends it at the decomposition step and the user confirms it; leave the placeholder until then. `spec.py --read` treats anything it does not recognise as absent.

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-12-27 | Spec created from #369 | Feature 8 of spec 029 (ADR-8), deferred there to keep its scope small. Record background check-in events when tcs-helper observability recording is on. |
| 2026-12-27 | Start with PRD, Standard mode | Owner choice. Research: three parallel agents (requirements from spec 029, recorder infrastructure, security and performance). |
| 2026-12-27 | Scope includes a small report.py section for the new events | report.py filters each section on one kind, so a new kind is silently ignored; without a section the spec 029 metrics need a hand count of events.jsonl. Owner choice. |
| 2026-12-27 | Scope includes a denials.py row for the subagent guard refusal | The guard's deny text matches no row, so the refusal counts as an unattributed hook deny. Owner choice. |
| 2026-12-27 | No "check-in fired" event; no record of override use | Firing is inferred from the step sequence of `armed` records (assumes the harness honours a hold); spec 029 leaves the override unaudited on purpose. Owner choices (brainstorm). |
| 2026-12-27 | Record a window's end | Without it only the outliers past 240 minutes are visible; the end shows typical durations. Owner choice. |
| 2026-12-27 | Approach A: write through the existing logwrite.sh into events.jsonl | One file, one format, one privacy and rotation rule. Rejected: B (separate file from Python), C (writer contract re-implemented in Python). Owner choice. |
| 2026-12-28 | Window end recorded in every session, also sdk- and cron-disabled | The window did end; simplest rule. Owner choice after the gap review. |
| 2026-12-28 | PRD approved | 7 features (5 Must, 2 Should), 26 ACs. Gap review folded in: save-before-record for window ends, caller-kind allow-list, real-run check that plugin hooks see the switch (AC-5.5). |
| 2026-12-28 | ADR-1 to ADR-8 confirmed; SDD approved | Research: Claude Code docs (settings env reaches every subprocess, hooks inherit it), report/denials integration points, emitter mechanics. Owner choices: process env only (ADR-2), narrow the guard hygiene test instead of renaming the kind (ADR-6), bg_checkin counts toward last activity (ADR-7); ADR-1, 3, 4, 5, 8 as proposed. |
| 2026-12-28 | Decomposition tier: Incremental | Classifier recommended Incremental (rule 1: 5 Must-Have features; 26 ACs; no new components, only existing units modified; no parallel markers). Accepted. |
| 2026-12-28 | Model tier: hard | Classifier recommended hard (rule 3: adr_count=8; high_risks=2; novel_pattern=false). Accepted. |
| 2026-12-28 | Plan written: 2 phases, 8 tasks | Phase 1: live check that plugin hooks see the switch (T1.1, before any emitter), Stop hook records (T1.2), guard record (T1.3); Phase 2: report section, denials row, docs, final validation with bash 3.2 gate and live observation. |
| 2026-12-28 | Spec validation: 0 FAIL, 18 WARN (4 MEDIUM); all folded in (owner choice) | Completeness/coverage, consistency, alignment with code. Fixes: SDD main example keeps HANDLERS, the session check and the trailing newline, `_on_stop` always returns a 2-tuple; guard sets `LC_ALL=C` before the allow-list (UTF-8 collation); slow-writer test and the guard's bound (harness hook timeout); `Context.root` is the git toplevel or None; `window_min` required on `capped`; a dedicated denials sync test (HOOK_SOURCES has no extractor slot); session-id forging test; wording and line refs. PRD 1.1, SDD 1.1, plan phases 1.1. |
| 2026-12-28 | Implementation started (/implement 030, Standard mode, same branch, PR at the end) | Suite baseline on 1d2dae87: pytest 5846 passed; bats failure set {test_degraded_mode_when_gh_missing} (known container failure). |
| 2026-12-28 | T1.1 live check passed: plugin hooks see the recording switch | Capture script as plugin Stop and PreToolUse (Bash) hook in the installed tcs-helper 4.8.1, switch in the repo's settings.local.json env block, after /reload-plugins: both saw CLAUDE_OBSERVABILITY_ENABLED=1. ADR-2 holds; no settings fallback. Capture hook removed afterwards. |
| 2026-12-28 | Phase 1 complete: T1.2 (c5ca00df), T1.3 (2b5985c2) | Both implementers on opus (hard tier, served model confirmed); spec compliance and code quality PASS for each; drift check PASS for both hooks (only harmless extras). Suite gate: pytest 5882 passed, bats 2186 ok, no failures. Advisory items kept for later: guard repo-name test from a subdirectory, `=~` hygiene check, an empty-session test, a capped save-failure test, renaming the guard's `kind` variable. |
| 2026-12-28 | Phase 1 advisory items done (3d7635ed) | Owner choice before Phase 2: guard repo-name test from a subdirectory (AC-5.2), `=~` hygiene check, `kind` renamed `agent_kind`, empty or missing session pinned as `session=""`, a capped save-failure test, a comment on the privacy '/' needle. Code quality PASS. Then paused by the owner; Phase 2 is next. |
| 2026-12-28 | T2.1-T2.3 done: report section (09f24027, fix c1c142e9), denials row (8c19a981), docs and release notes (08512855, polish f5935662) | All implementers on opus (served model confirmed) except the polish on haiku. T2.1 code review failed once: an all-digit string over 4300 digits made int() raise and crash the report; fixed with a 9-digit cap and a test, then PASS. T2.2 and T2.3 PASS first time. tcs-helper heading 4.10.0. Golden regenerated by calling regenerate.py's functions after a hook refused its `--force` flag (a false positive: not a git flag); diff checked by hand. |
| 2026-12-28 | T2.4 suite and live observation passed | Suite on 50ed9bc9: pytest 5905 passed, bats failure set {test_degraded_mode_when_gh_missing} (known container failure, as in the baseline). Live, in this interactive session with recording on, bg_checkin_minutes = 1 and the branch scripts copied into the installed tcs-helper 4.9.1: armed step 1 (interval 1, 1 shell task), armed step 2 (interval 2), window_end (last_step 2, capped no, window_min 2) after the work ended, guard_refused (caller_type general-purpose) for a haiku subagent's background `sleep 5`, and an armed record with tasks_subagent 1 while that agent ran. Records hold counts, steps, minutes, yes/no and the caller kind only. Report section and denials report (`tcs-helper/subagent_bg_guard`, subagent 1) correct. Finding on the way: after a plugin update the session keeps the hooks it loaded until /reload-plugins (the first two attempts ran with 4.8.1's hook set, which has no Stop hook). Cleanup: marker cron deleted, installed scripts and startup.toml restored, scratch removed. capped not observed live (needs 240 minutes; covered by tests). bash 3.2 gate still open. |
| 2026-12-28 | T2.4 bash 3.2 gate passed; Phase 2 complete | The PR's macOS check stayed neutral (no runner assigned), so the owner's local run decided: commit 369e2400, Darwin arm64, bats bash 3.2.57(1), shellcheck 0.12.0. pytest 5905 passed; bats 2188 of 2188 ok, including every subagent-bg-guard test, its two guard_refused record tests and "the guard is shellcheck-clean". |
| 2026-12-28 | Final validation (comparison) | Excellent: all 26 ACs traced to code and at least one test; no missing, contradicting or extra behaviour; records carry no command text, task text, ids or paths. Advisory: an AC-4.4 case with forged text plus a real agent_type would cover the positive half directly (the quote anchor already handles it). |
| 2026-12-28 | Implementation complete | PR #381 (branch docs/spec-checkin-observability), tcs-helper 4.10.0 (CHANGELOG; plugin.json bumped by the auto-bump after merge). Closes #369. |

## Context

Issue #369: when tcs-helper observability recording is on, write one record when a background check-in is armed (interval step, in-flight task counts by type), when the 240-minute cap is reached (number still running), and when the subagent guard refuses a background Bash call (caller agent type). Records carry no command text, task text, ids or paths. Purpose: measure the spec 029 success metrics (compliance with the hold, how often work outlives the window, how often subagents try to background commands). Source: docs/XDD/specs/029-stale-background-work-checkin (requirements.md Feature 8, solution.md ADR-8).

---
*This file is managed by the xdd-meta skill.*

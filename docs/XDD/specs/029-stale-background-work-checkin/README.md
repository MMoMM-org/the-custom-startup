# Specification: 029-stale-background-work-checkin

## Status

| Field | Value |
|-------|-------|
| **Created** | 2026-12-24 |
| **Current Phase** | Implemented |
| **Decomposition tier** | Incremental |
| **Model tier** | hard |
| **Last Updated** | 2026-12-26 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | 7 features (5 Must, 2 Should) + 2 Could, 34 ACs; v1.3 (spike results, drift alignment 2026-12-26); approved 2026-12-25 |
| solution.md | completed | ADR-1..8 confirmed (ADR-2/3/5 revised 2026-12-26), 21 EARS criteria; v1.4; approved 2026-12-25 |
| plan/ | completed | 2 phases, 8 tasks (T1.1 spike, T1.2 guard, T1.3 arming hook, T1.4 brief rule, T1.5, T2.1 registration, T2.2 docs, T2.3 final validation) |

**Status values**: `pending` | `in_progress` | `completed` | `skipped`

**Decomposition tier**: `Direct` (no plan) | `Incremental` (phase plan). Set by the classifier at the decomposition step and confirmed by the user; leave the placeholder until then. Read back by `spec.py --read`, which treats anything it does not recognise as absent.

**Model tier**: `routine` | `hard` | `frontier`. The classifier recommends it at the decomposition step and the user confirms it; leave the placeholder until then. `spec.py --read` treats anything it does not recognise as absent.

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-12-24 | Spec created for #366 | Design from the #366 comment of 2026-12-24: a PostToolUse hook has Claude arm a one-shot CronCreate check-in after main-session background work; a PreToolUse hook refuses background Bash inside subagents. `/goal` cannot be automated (built-in command), so the idle check-in is rebuilt with the cron tools |
| 2026-12-25 | Research mode: Agent Team, approximated by three parallel researchers (requirements, technical/integration, security/performance) | No team tool in this environment; same approach as spec 028 |
| 2026-12-25 | Correction to the #366 comment: the Stop and SubagentStop hook inputs carry `background_tasks[]` and `session_crons[]` (verified on code.claude.com/docs/en/hooks#stop-input) | The running-task list *is* readable by a hook; the comment said it was not |
| 2026-12-25 | Arming: Stop hook (blocks the stop while background work runs and no check-in cron is pending) instead of a PostToolUse hint | Deterministic (the back-off later needed a small state file, ADR-3), re-arming follows from the one-shot cron being consumed. User chose the recommended option |
| 2026-12-25 | Owner plugin: tcs-helper | Existing session hooks and a main-session-only nudge (`context_nudge.py`); tcs-workflow only gets the brief rule. User chose the recommended option |
| 2026-12-25 | Subagents: brief rule in implement-incremental/implement-direct + PreToolUse guard refusing `run_in_background` inside subagents; SDD to evaluate SubagentStop for the 180 s auto-background gap | User chose the recommended option |
| 2026-12-25 | Re-arm cap: back-off 20, 40, 80 min, then every 80 min, up to about 4 h; then one report and no re-arm until the next user prompt; interval configurable, 0 = off | User chose the recommended option |
| 2026-12-25 | PRD approved | 7 features, 32 ACs. Open for the SDD: how a `-p` session is recognised at end of turn (spike); whether in-process teammates count as subagents for the guard |
| 2026-12-25 | SDD ADRs confirmed: ADR-1 two scripts in tcs-helper (bg_checkin.py, subagent_bg_guard.sh); ADR-2 hook hands Claude a ready CronCreate call, marker `[tcs-bg-checkin]`; ADR-3 per-session back-off state reset by the owner's prompt; ADR-4 `[tcs] bg_checkin_minutes`, guard override env-only `CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1`; ADR-5 `-p` signal by spike, arm anyway without one; ADR-6 guard covers all agent_id callers incl. in-process teammates; ADR-7 other crons count if they fire within the interval; ADR-8 Feature 9 dropped (task list has no owner field), Feature 8 deferred | User chose the recommended option for each |
| 2026-12-25 | SDD approved | 20 EARS criteria, all 32 PRD ACs traced |
| 2026-12-25 | Decomposition tier: Incremental (accepted) | Classifier recommended Incremental: change_type=feature, component_count=4 (bg_checkin.py, subagent_bg_guard.sh, brief text, hooks.json), ac_count=32 |
| 2026-12-25 | Model tier: hard (accepted) | Classifier recommended hard: novel_pattern=true (Stop hold handing Claude a ready tool call), high_risks=1, adr_count=8 |
| 2026-12-26 | Spec validation (3 validators: consistency, code alignment, coverage): 7 FAIL (deduplicated), ~30 WARN, ambiguity ~22 %, all resolved in PRD 1.1 / SDD 1.1 / plan 1.1 | Fixes: (1) the cap is exact: intervals are clamped to 240 min after the window start (it overshot to 5-16 h); (2) unwritable state means no hold (otherwise unbounded); (3) the window ends when a stop finds nothing in flight, because UserPromptSubmit also fires for agent report-backs, cross-session messages and loop prompts, so an owner-prompt reset happens only if the T1.1 spike finds a marking field; (4) pinned crons are computed from a timestamp (DST-safe), and a one-shot marker cron >120 s past its time is stale (not pending, deleted at the next hold); (5) AC-1.5 is conditional on a signal (ADR-5); (6) AC-2.x are reworded as check-in text requirements plus one live observation, and the "twice in total" nudge limit is dropped; (7) T1.3 depends on T1.1 (no placeholder), and T2.1 updates the exact UserPromptSubmit list test. WARNs folded in: every in-flight entry counts (status values are undocumented, AC-1.9), `CLAUDE_CODE_DISABLE_CRON=1` gives no hold (AC-1.8), the guard matches both spacings of `agent_id` with a `#!/bin/bash` shebang, recurring marker crons don't count, file modes independent of umask, a full cron-matcher and TZ test list, the bash 3.2 gate is hard, the live check has cleanup and a record, the spike deletes its captures, CON-7 ≤ 500 bytes, config range 1..240, AC-7.1 covers any non-check-in cron, CHANGELOG entries without versions, the Feature 8 issue via /tcs-issues:issue, line references corrected | User chose: reset when idle + spike; text + live observation; clamp to the time left; fix all |
| 2026-12-26 | Feature 8 issue created: #369 (observability events for check-ins, cap and guard refusals) | Deferred per ADR-8; no project board visible to the token, so not placed on a board (like #366) |
| 2026-12-26 | T1.1 spike results (recorded deviation): non-interactive signal `CLAUDE_CODE_ENTRYPOINT` (`cli` interactive, `sdk-cli` under `-p`); `background_tasks` entries observed with `type` `shell` or `subagent` and `status` `running`; no owner-prompt field in UserPromptSubmit, so no UserPromptSubmit hook | `bg_checkin.py` does not hold when `CLAUDE_CODE_ENTRYPOINT` starts with `sdk-` (owner's choice; covers `-p` and the Agent SDK); any other value or a missing variable arms, so a rename costs at most one extra turn. `CLAUDE_CODE_SESSION_ATTENDED` (`1`/`0`) is recorded, not used. Owner and report-back prompts have identical keys, so AC-3.3 loses its owner-prompt clause (ADR-3); `test_context_status_registration.py` stays unchanged. Fixture: `tests/tcs-helper/fixtures/bg_checkin_stop_input.json`. SDD 1.2, PRD 1.2 |
| 2026-12-26 | session_crons entry observed; next_fire_at not used; idle stop writes no state; `*/n` counts as restricted | A real one-shot entry has `recurring` as bool, a pinned `M H DoM Mon *` schedule and an extra `next_fire_at` (epoch ms). `bg_checkin.py` keeps deriving the time from `schedule` (tested incl. DST and year end); `next_fire_at` is a possible later simplification, not part of spec 029. A stop with nothing in flight saves only when a window was open, so idle stops create no state file. In the cron matcher only a literal `*` is unrestricted, so `*/n` can skip one hold (Vixie cron differs); accepted. SDD 1.3 |
| 2026-12-26 | Phase 1 drift check: 0 FAIL, 8 WARN; fixed 1-6, left the brief-rule test as is (code-quality review), bash 3.2 proof stays in T2.3 | Fixes: (1) AC-6.4 behaviour tests in both directions; (2) DST rows for the cron matcher and a pending check-in across both DST days, which found a fall-back bug: a check-in pinned in the repeated hour read as stale, so `_pinned_time` now reads both folds; (3) a teammate-shaped guard payload (`agent_id` without `agent_type`, ADR-6); (4) AC-4.6 matches the constant deny text; (5) the SDD Stop example matches the shipped `stop_decision(payload, ctx, state)`; (6) plan key decisions and counts refreshed (34 ACs, 21 EARS criteria). PRD 1.3, SDD 1.4, plan 1.2 |
| 2026-12-26 | Plugin CHANGELOGs carry version headings: tcs-helper 4.9.0, tcs-workflow 4.4.29 (deviation from plan T2.2) | auto-bump-versions.sh reads the top version heading: a next-minor heading requests the minor bump, "Unreleased" only gets a patch and stays on top. Repo convention, e.g. #333. Owner choice. |
| 2026-12-26 | T2.3 live observation passed (interactive session, bg_checkin_minutes = 1, branch hooks copied into the installed tcs-helper) | Stop held once with a ready CronCreate (pinned cron, recurring false, constant prompt); no second hold while it was pending; back-off 1/2/4 min; three check-ins fired on their own (2nd: one-line "nothing changed", 3rd: the sleep reported done); the stop with nothing in flight did not hold and the state reset (window_start null, step 0); a subagent background `sleep 5` was refused with the exact deny text. Finding: the stuck rule (no new output) flags silent commands such as sleep; documented as a limit in the tcs-helper README. Cleanup: no marker cron left, startup.toml and plugin cache restored, /reload-plugins. |
| 2026-12-26 | T2.3 bash 3.2 gate met by the owner's local run (the PR macOS check was neutral: no runner assigned) | `.test-logs/20261226-183341-all-9543` on macOS, `/bin/bash` 3.2.57, commit 8357cee3: all 25 `subagent-bg-guard.bats` tests ok, shellcheck included (skipped in the container). Other failures there are outside this spec: `test_perf_p99_under_50ms` (timing noise), two deep-nesting JSON tests under Python 3.14, and a terminal hang in a statusline test (#371, fixed in #372). Final comparison validation: 34/34 ACs PASS. |
| 2026-12-26 | Implementation complete | PR #370 (branch docs/spec-stale-background-work); tcs-helper 4.9.0 (bg_checkin.py Stop hook, subagent_bg_guard.sh PreToolUse guard), tcs-workflow 4.4.29 (brief rule in implement-incremental and implement-direct); Feature 8 deferred to #369 |

## Context

Issue #366: background agents and background tasks stall, error out or finish unnoticed, and the main session only looks at them again when the user nudges it. Findings and docs links: https://github.com/MMoMM-org/the-custom-startup/issues/366#issuecomment-8035594692

---
*This file is managed by the xdd-meta skill.*

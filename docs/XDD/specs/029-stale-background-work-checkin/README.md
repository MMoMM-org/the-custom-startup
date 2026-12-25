# Specification: 029-stale-background-work-checkin

## Status

| Field | Value |
|-------|-------|
| **Created** | 2026-12-24 |
| **Current Phase** | PLAN |
| **Decomposition tier** | {{DECOMPOSITION_TIER}} |
| **Model tier** | {{MODEL_TIER}} |
| **Last Updated** | 2026-12-25 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | 7 features (5 Must, 2 Should) + 2 Could, 32 ACs; approved 2026-12-25 |
| solution.md | completed | ADR-1..8 confirmed, 20 EARS criteria; approved 2026-12-25 |
| plan/ | pending | |

**Status values**: `pending` | `in_progress` | `completed` | `skipped`

**Decomposition tier**: `Direct` (no plan) | `Incremental` (phase plan). Set by the classifier at the decomposition step and confirmed by the user; leave the placeholder until then. Read back by `spec.py --read`, which treats anything it does not recognise as absent.

**Model tier**: `routine` | `hard` | `frontier`. The classifier recommends it at the decomposition step and the user confirms it; leave the placeholder until then. `spec.py --read` treats anything it does not recognise as absent.

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-12-24 | Spec created for #366 | Design from the #366 comment of 2026-12-24: a PostToolUse hook has Claude arm a one-shot CronCreate check-in after main-session background work; a PreToolUse hook refuses background Bash inside subagents. `/goal` cannot be automated (built-in command), so the idle check-in is rebuilt with the cron tools |
| 2026-12-25 | Research mode: Agent Team, approximated by three parallel researchers (requirements, technical/integration, security/performance) | No team tool in this environment; same approach as spec 028 |
| 2026-12-25 | Correction to the #366 comment: the Stop and SubagentStop hook inputs carry `background_tasks[]` and `session_crons[]` (verified on code.claude.com/docs/en/hooks#stop-input) | The running-task list *is* readable by a hook; the comment said it was not |
| 2026-12-25 | Arming: Stop hook (blocks the stop while background work runs and no check-in cron is pending) instead of a PostToolUse hint | Deterministic, no state file, re-arming follows from the one-shot cron being consumed. User chose the recommended option |
| 2026-12-25 | Owner plugin: tcs-helper | Existing session hooks and a main-session-only nudge (`context_nudge.py`); tcs-workflow only gets the brief rule. User chose the recommended option |
| 2026-12-25 | Subagents: brief rule in implement-incremental/implement-direct + PreToolUse guard refusing `run_in_background` inside subagents; SDD to evaluate SubagentStop for the 180 s auto-background gap | User chose the recommended option |
| 2026-12-25 | Re-arm cap: back-off 20, 40, 80 min, then every 80 min, up to about 4 h; then one report and no re-arm until the next user prompt; interval configurable, 0 = off | User chose the recommended option |
| 2026-12-25 | PRD approved | 7 features, 32 ACs. Open for the SDD: how a `-p` session is recognised at end of turn (spike); whether in-process teammates count as subagents for the guard |
| 2026-12-25 | SDD ADRs confirmed: ADR-1 two scripts in tcs-helper (bg_checkin.py, subagent_bg_guard.sh); ADR-2 hook hands Claude a ready CronCreate call, marker `[tcs-bg-checkin]`; ADR-3 per-session back-off state reset by the owner's prompt; ADR-4 `[tcs] bg_checkin_minutes`, guard override env-only `CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1`; ADR-5 `-p` signal by spike, arm anyway without one; ADR-6 guard covers all agent_id callers incl. in-process teammates; ADR-7 other crons count if they fire within the interval; ADR-8 Feature 9 dropped (task list has no owner field), Feature 8 deferred | User chose the recommended option for each |

## Context

Issue #366: background agents and background tasks stall, error out or finish unnoticed, and the main session only looks at them again when the user nudges it. Findings and docs links: https://github.com/MMoMM-org/the-custom-startup/issues/366#issuecomment-8035594692

---
*This file is managed by the xdd-meta skill.*

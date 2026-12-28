# Specification: 030-checkin-observability

## Status

| Field | Value |
|-------|-------|
| **Created** | 2026-12-27 |
| **Current Phase** | PLAN |
| **Decomposition tier** | {{DECOMPOSITION_TIER}} |
| **Model tier** | {{MODEL_TIER}} |
| **Last Updated** | 2026-12-28 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | 7 features, 26 ACs; design note docs/XDD/ideas/2026-12-28-checkin-observability.md |
| solution.md | completed | ADR-1 to ADR-8 confirmed |
| plan/ | pending | |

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

## Context

Issue #369: when tcs-helper observability recording is on, write one record when a background check-in is armed (interval step, in-flight task counts by type), when the 240-minute cap is reached (number still running), and when the subagent guard refuses a background Bash call (caller agent type). Records carry no command text, task text, ids or paths. Purpose: measure the spec 029 success metrics (compliance with the hold, how often work outlives the window, how often subagents try to background commands). Source: docs/XDD/specs/029-stale-background-work-checkin (requirements.md Feature 8, solution.md ADR-8).

---
*This file is managed by the xdd-meta skill.*

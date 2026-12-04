# Context — the-custom-startup
<!-- Current sprint focus, active work, known blockers. Updated: 2026-12-04 -->
<!-- This file is short-lived — prune entries older than 2 weeks via /memory-cleanup -->

<!-- 2026-11-12 -->
- **Next: #153 (observability: log what loads and fires) is due for analysis ~2026-11-13** — its comments show specs 018/019/021 cover most of it. → Map the remaining gap from the comments before proposing a spec.

<!-- 2026-12-01 -->
- **Pending: live check of #319 compaction hooks (PR #328 merged)** — `/context-bridge` ran live 2026-12-03 (skill checkpoint written); the hook save never ran: `compaction_checkpoint` is off here (log: skipped-off). → Opt in via `[tcs] compaction_checkpoint = true` and check after the next compaction.

<!-- 2026-12-04 -->
- **Pending: spec 027 live item (c) (#332, PR #333 merged)** — the /implement phase-boundary question (status line, Checkpoint + /compact, resume) never ran live. → Check at the next real `/implement`; Docker statusline port is a Kouzou issue.

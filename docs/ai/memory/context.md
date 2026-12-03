# Context — the-custom-startup
<!-- Current sprint focus, active work, known blockers. Updated: 2026-12-01 -->
<!-- This file is short-lived — prune entries older than 2 weeks via /memory-cleanup -->

<!-- 2026-11-12 -->
- **Next: #153 (observability: log what loads and fires) is due for analysis ~2026-11-13** — its comments show specs 018/019/021 cover most of it. → Map the remaining gap from the comments before proposing a spec.

<!-- 2026-12-01 -->
- **Pending: live check of #319 hooks (PR #328 merged)** — the context-bridge skill edit never ran live. → After the 4.7.0 release: `/plugin` update, `/reload-plugins`, try `/context-bridge`; opt in via `[tcs] compaction_checkpoint = true`.

<!-- 2026-12-03 -->
- **Next: implement spec 027 (#332, context indicator) on `feat/332-context-indicator`** — spec Ready (Incremental, hard). → `/tcs-workflow:implement 027`; T3.2 live check needs the user.

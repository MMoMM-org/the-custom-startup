# Context — the-custom-startup
<!-- Current sprint focus, active work, known blockers. Updated: 2026-12-18 -->
<!-- This file is short-lived — prune entries older than 2 weeks via /memory-cleanup -->

<!-- 2026-12-01 -->
- **Pending: live check of the #319 compaction-hook save** — never ran here: `compaction_checkpoint` is off (log: skipped-off). → Opt in via `[tcs] compaction_checkpoint = true`; check after the next compaction.

<!-- 2026-12-04 -->
- **Pending: spec 027 live item (c) (#332, PR #333 merged)** — the /implement phase-boundary question (status line, Checkpoint + /compact, resume) never ran live. → Check at the next real `/implement`; Docker statusline port is a Kouzou issue.

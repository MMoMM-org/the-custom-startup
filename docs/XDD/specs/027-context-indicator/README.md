# Specification: 027-context-indicator

## Status

| Field | Value |
|-------|-------|
| **Created** | 2026-12-03 |
| **Current Phase** | Implemented |
| **Decomposition tier** | Incremental |
| **Model tier** | hard |
| **Last Updated** | 2026-12-03 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | v1.0: 5 features (3 Must, 1 Should, 1 Could), 27 acceptance criteria |
| solution.md | completed | v1.0: 7 components, 10 ADRs (all confirmed), 27 PRD ACs traced 1:1 |
| plan/ | completed | v1.0: 3 phases, 12 tasks (5 parallel); all 27 ACs traced |

**Status values**: `pending` | `in_progress` | `completed` | `skipped`

**Decomposition tier**: `Direct` (no plan) | `Incremental` (phase plan). Set by the classifier at the decomposition step and confirmed by the user; leave the placeholder until then. Read back by `spec.py --read`, which treats anything it does not recognise as absent.

**Model tier**: `routine` | `hard` | `frontier`. The classifier recommends it at the decomposition step and the user confirms it; leave the placeholder until then. `spec.py --read` treats anything it does not recognise as absent.

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-12-03 | Spec created from #332 | Follow-up to #319 / spec 026: autocompact `auto` = 400K on 1M models makes `used_percentage` read ~37% at compaction; AskUserQuestion hides the status line at /implement decision points |
| 2026-12-03 | PRD first, Standard research mode | User choice |
| 2026-12-03 | In-conversation context source: the session transcript (via `CLAUDE_CODE_SESSION_ID`), not a statusline state file | User choice: works without the TCS statusline; accepts the undocumented transcript format |
| 2026-12-03 | One provider supplies tokens, effective window and percent to both the statusline and /implement (and the hook) | User request: "einen task … der die werte für beide zur verfügung stellt"; statusline passes its stdin payload, session callers pass the session id |
| 2026-12-03 | Hook nudge included: opt-in, one line per crossed threshold, silent until the next compaction | User choice; honours declined.md 2026-09-05 (do not fill the context needlessly) |
| 2026-12-03 | All three statusline variants (standard, enhanced, starship) measure against the auto-compact window; standard's +45000 buffer goes | User choice; the Docker copy outside the repo is updated by the user |
| 2026-12-03 | /implement calls `Skill(tcs-helper:context-bridge)` when tcs-helper is installed, otherwise names `/compact` and the phase status as resume point | User choice; first cross-plugin skill call |
| 2026-12-03 | PRD v1.0 drafted in one pass (brainstorm and per-section review skipped) | Same as spec 026: research and six user decisions already covered problem, scope and success criteria; whole PRD presented for one review |
| 2026-12-03 | PRD v1.0 approved | |
| 2026-12-03 | SDD research: no extra specialist agents | Two research agents (repo, Claude Code docs) plus direct doc checks (skill substitutions, PostToolBatch, agent_id) already covered the design questions |
| 2026-12-03 | SDD ADR-1..10 confirmed: single provider file (lib/context_status.py, importable + CLI); statusline gets an installed copy; /implement via new skill tcs-helper:context-status (`!` command, also Feature 5); documented window precedence with id normalisation; compaction point = window − 33K; transcript tail read with compact_boundary staleness; nudge on UserPromptSubmit + PostToolBatch, re-armed below threshold; shared lib/tcs_config.py; statusline and phase choice not logged; Review + Address options merged | See solution.md Architecture Decisions |
| 2026-12-03 | SDD v1.0 approved | |
| 2026-12-03 | Decomposition tier: Incremental | Classifier recommended Incremental (3 Must features; 4 new components: provider, tcs_config, nudge hook, context-status skill; no parallel work flagged). Accepted. |
| 2026-12-03 | Model tier: hard | Classifier recommended hard (novel_pattern=true: skill `!` command with ${CLAUDE_PLUGIN_ROOT} + allowed-tools rule; adr_count=10; high_risks=0). Accepted. |
| 2026-12-03 | Plan v1.0 written; validation found 5 FAIL / 21 WARN, all fixed in spec text | Env value < 100K is raised to 100K, not ignored; native-1M decided by family + version (sonnet ≥ 5, opus ≥ 4.7, haiku ≥ 5.5, fable); unrecognised model → unknown in both modes; AGENTS.md, root CHANGELOG, statusline.toml, plugins.md added; half-up rounding and `>=` thresholds defined; placeholder handling specified; runs past 400K, `--settings`, settings `env` block, Windows listed as known gaps; PRD AC-3.2 names the four options; untracked metrics marked deferred |
| 2026-12-03 | Spec Ready for implementation | `/tcs-workflow:implement 027` |
| 2026-12-03 | T3.2 gains exploratory item (g): does a live change of `autoCompactWindow` in `.claude/settings.local.json` apply without restart? | User request; result decides a follow-up issue for a phase-dependent window (xdd high, implement lower). No AC, not in scope of 027 |
| 2026-12-03 | Implementation started: Standard mode, sequential dispatch | User chose Standard; parallel-tagged tasks run one after another because concurrent implementers would commit in the same worktree |
| 2026-12-03 | Suite baseline at 00055b70 (`./scripts/dev/test.sh`): pytest 0 failing; bats 2 failing — `test_degraded_mode_when_gh_missing`, `C27a lock.sh release removes a lock whose owner PID is dead` | Pre-existing; gates compare failure sets against this |
| 2026-12-03 | SDD Error Handling corrected: parseable settings window < 100K is raised to 100K (ADR-4), T3.2 (f) checks it live | Implementer of T1.2 flagged the stale line |
| 2026-12-03 | Phase 1 complete: tcs_config 0afe375c; resolver 0cef836d; transcript reader + CLI 2b1f9ce8 + a5448674 (review fix); ensure_ascii markers 44485b35. Gate: pytest 5460 passed, 0 failing; bats failures = baseline | T1.3 quality review FAILed once (2 test gaps), fixed and re-reviewed PASS; gate caught a #226 ensure_ascii regression, fixed |
| 2026-12-03 | Phase 1 drift resolved: spec updated (sidechain lines skipped before the compact_boundary check; DISABLE_1M wins over the unrecognised-id rule, cap applied once in `_status`; settings sources render with scope; minor version ≤ 2 digits and repeated suffix stripping). Acknowledged: session-id charset guard, wrong format/mode combinations → unknown, non-int usage values ignored, digits-only `[tcs]` ints | User chose "update spec" |
| 2026-12-03 | Phase 2 complete: nudge hook 206a02ff + 0ec6fa14 (public format_k, cheaper cleanup); /context-status skill dd2c5ffd + abb05ef3; statusline 57797474 + 14d58395 (review fix: guarded lib in starship, stale provider removed); implement phase boundary 75a55d97 + 7c587f9d (review fix: bridge whenever tcs-helper is installed). Gate at 7c587f9d: pytest 5546 passed, 0 failing; bats failures = baseline | T2.3 and T2.4 quality reviews FAILed once each, fixed and re-reviewed PASS |
| 2026-12-03 | Phase 2 drift resolved: spec updated (standard statusline third fallback tier and guarded lib in starship; nudge also silent on foreign events and unsafe session ids; stale nudge state cleaned on the write path only) | User chose "update spec" |
| 2026-12-03 | Eval case for the new context-status skill added to T3.1 | skill-author rule for new plugin skills; T2.2 had no file scope for it |
| 2026-12-03 | shellcheck not available in the container or in CI | Statusline scripts checked with `bash -n` and by review only; noted for the PR |
| 2026-12-03 | T3.2 (a) pass: `/context-status` printed one line (521K of ~967K, 54%, limit 1000K from model setting (user)); the `!` command ran without a permission prompt | Live, after /reload-plugins with the testing copies |
| 2026-12-03 | T3.2 AC-1.8 live: right after a real auto-compaction the skill printed `Context: unknown (after_compaction)`; after the next response it read 103K | Session compacted at ~521K+ on the 1M window |
| 2026-12-03 | T3.2 (g) open: `autoCompactWindow: 800000` added to `.claude/settings.local.json` mid-session; `/autocompact` still reported 1m (from settings). `/autocompact 800k` then applied at once (writes user `modelSettings`) | Either settings.local is not re-read live, or a user per-model value beats a local top-level value (contradicts ADR-4). Restart test with user per-model reset to 1M decides |
| 2026-12-03 | T3.2 (g)/ADR-4 precedence confirmed: after `/autocompact 1M` reset the user per-model value, Claude Code reported "set to 1m tokens, but a higher-priority override is active (800k tokens)" — the local top-level value beats the user per-model value, as the resolver assumes. Same session, no restart | Live reload of settings.local still unclear: the first `/autocompact` may have run before the file was saved. Remaining: one more edit (800000 → 600000) + `/autocompact` without restart |
| 2026-12-03 | T3.2 (g) result: settings files are read at session start only. After a restart `/autocompact` reported 800k (local); changing the local value to 600000 mid-session left `/autocompact` at 800k. Only `/autocompact <value>` changes the window live (persisted per model in user settings). No follow-up issue for a phase-dependent window | Known gap: the provider reads settings on every call, so after a mid-session settings edit it reports the new value until the next restart, while Claude Code keeps the old one. Accepted, not fixed |
| 2026-12-03 | T3.2 deviations (user-approved): (b) nudge + margin and (f) unparseable/low settings window not run live — a second Claude session in the container is not practical (partly read-only environment); covered by unit tests (`test_context_nudge.py`, `test_context_status_lib.py`). (c) phase-boundary question checked at the next real /implement. (d) statusline render checked when the user reinstalls the Docker statusline. (e) 400K margin: documented ~367K kept; historical auto compactions (378K–1M) are mostly idle compactions and say nothing about the margin — this session's own compaction at 530K on a 1M window was one. KPI ≥ 98% not measured live | Live evidence obtained: (a), AC-1.8, ADR-4 precedence, (g) |
| 2026-12-03 | Phase 3 complete: docs f41cc862 + 8f0b2f30; live results 2d247d41. Final gate (`./scripts/dev/test.sh`): pytest 5559 passed, 0 failing; bats 0 failing — the two baseline failures now pass. SDD AC 1.1–5.1 ticked with evidence; 3.6 by unchanged resume logic, live re-check at the next real /implement | Phase 3 drift: one spec update (settings read only at session start → Known Technical Issues), no code change |
| 2026-12-03 | Implementation complete | Branch feat/332-context-indicator (issue #332), PR pending: provider lib/context_status.py, lib/tcs_config.py, context_nudge hook (UserPromptSubmit + PostToolBatch), /context-status skill, statusline variants relative to the auto-compact point, implement phase-boundary question with Checkpoint + /compact; tcs-helper 4.8.0, tcs-workflow 4.4.28 (versions set by the release workflow) |

## Context

Issue #332. Claude Code 2.1.334 changed the per-model `auto` auto-compact window to ~400K on native 1M models (compaction at ~367K); the status line's `context_window.used_percentage` still counts against the full window. AskUserQuestion hides the status line, so the bridge/compact/continue decision at /implement phase boundaries has no context indicator. Idle compaction (2.1.299) compacts ≥200K conversations after ~54 idle minutes regardless of the window. Hooks get `transcript_path` but no context usage; the status line payload has no auto-compact window field. Research notes from the triage session are in the #332 body.

---
*This file is managed by the xdd-meta skill.*

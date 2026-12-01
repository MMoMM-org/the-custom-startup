# Specification: 026-compaction-checkpoint-hooks

## Status

| Field | Value |
|-------|-------|
| **Created** | 2026-11-30 |
| **Current Phase** | Implemented |
| **Decomposition tier** | Incremental |
| **Model tier** | hard |
| **Last Updated** | 2026-11-30 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | v1.0: 9 features (7 Must, 1 Should, 1 Could), 32 acceptance criteria |
| solution.md | completed | v1.0: 5 components, 9 ADRs (all confirmed), 32 PRD ACs traced 1:1 |
| plan/ | completed | 3 phases, 13 tasks (5 parallel); all 32 ACs traced |

**Status values**: `pending` | `in_progress` | `completed` | `skipped`

**Decomposition tier**: `Direct` (no plan) | `Incremental` (phase plan). Set by the classifier at the decomposition step and confirmed by the user; leave the placeholder until then. Read back by `spec.py --read`, which treats anything it does not recognise as absent.

**Model tier**: `routine` | `hard` | `frontier`. The classifier recommends it at the decomposition step and the user confirms it; leave the placeholder until then. `spec.py --read` treats anything it does not recognise as absent.

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-11-30 | Spec created from #319 after the PreCompact spike | Spike showed the summary honors PreCompact instructions exactly; PostCompact receives `compact_summary` |
| 2026-11-30 | Start with PRD, Standard research mode | Small scope: one plugin, two hooks, one restore change |
| 2026-11-30 | Opt-in via `.claude/startup.toml` `[tcs]` key (repo over global) | TCS config already lives there; needs a new fail-open reader since no tcs-helper hook reads startup.toml today |
| 2026-11-30 | PostCompact never overwrites an unconsumed skill-written checkpoint, whatever its age | The skill checkpoint is the user's deliberate one; it is consumed at the next restore anyway |
| 2026-11-30 | Hook-written checkpoint restored on `clear` and on the next `startup`, only if at most 3 days old; never on `compact` | User choice (option 2 with a 3-day limit): covers a terminal closed after an idle compaction; on `compact` the summary is already in context |
| 2026-11-30 | Hook writes only if `git check-ignore` covers the checkpoint path; otherwise skips with a stderr note, never edits .gitignore | Summary can carry conversation content; a tracked file must not be edited silently |
| 2026-11-30 | Checkpoint records its writer (e.g. frontmatter `writer: hook`) | PostCompact vs SessionStart(compact) order is undocumented; a writer marker makes "no double restore" order-independent |
| 2026-11-30 | PRD v1.0 approved; written in one pass (brainstorm and per-section review skipped) | #319 analysis, spike and the four decisions above already covered problem, scope and success criteria |
| 2026-11-30 | SDD ADR-1..9 confirmed: shared lib + thin hooks; bool `[tcs]` switch, repo over global; writer/trigger/section_found/truncated frontmatter; git-root resolution for all hooks and skill; atomic write; 9,000-char body cap; `git check-ignore`; outcome JSONL in CLAUDE_PLUGIN_DATA; plain-text instructions + `created`-based expiry | See solution.md Architecture Decisions |
| 2026-11-30 | SDD v1.0 approved | |
| 2026-11-30 | Decomposition tier: Incremental | Classifier recommended Incremental (3 new components, 7 Must features, 32 ACs; no parallel work flagged). Accepted. |
| 2026-11-30 | Model tier: hard | Classifier recommended hard (novel_pattern=true: writer marker; high_risks=1; adr_count=9). Accepted. |
| 2026-11-30 | Plan v1.0 written; validation found 3 FAIL / 20 WARN, all fixed in spec text | Root CHANGELOG + registration test added to Directory Map; current_branch() and frontmatter-less read added to Core API; imports inside try; Python 3.8 `Z`/annotation constraints; one stderr line per decision; AC-2.3 allows echoing custom_instructions; Business Impact KPI made measurable (>=80% restored) |
| 2026-11-30 | Spec Ready for implementation | `/tcs-workflow:implement 026` |
| 2026-12-01 | Phase 1 complete: lib/checkpoint.py (1e614301, 992ab0ac, e01cf561), 77 tests; suite 5134 passed, 0 failing (baseline 0) | All task reviews PASS |
| 2026-12-01 | Phase 1 drift resolved | Spec updated: log_outcome always writes its stderr line (file write skipped without CLAUDE_PLUGIN_DATA); precedence re-check owned by Capture before write_atomic. Acknowledged: render defaults a missing writer to `hook` (hook-only caller) |
| 2026-12-01 | Phase 2 complete: hooks 0c137585, 782b613f+637d3b28, bf04e5b8+341483a1, registration 03da2423; suite 5222 passed, 0 failing | T2.2 code review FAILed once (pre-write precedence re-check untested), fixed with a mutation-proven test, then PASS |
| 2026-12-01 | Phase 2 drift: none; SDD notes added for empty render (failed) and invalid trigger (stored empty, preamble `unknown`) | Drift check Extras 2 and 3; Extra 1 was a false alarm (`truncated` is in the outcome model) |
| 2026-12-01 | Hook restore preamble reworded to `(written <created>, trigger: <trigger>)` | Template produced "after a auto compaction"; user chose the neutral form |
| 2026-12-01 | Phase 3 complete: skill 45481290+aec8da93, docs a18a0801, preamble 840cf7b5, AC-7.3 tests 499238cc; live end-to-end run passed (T3.3); 32/32 ACs evidenced; suite 5225 passed, 0 failing | T3.2 doc review FAILed once (expiry of undated checkpoints unstated), fixed; T3.4 found AC-7.3 untested, closed with a mutation-proven test |
| 2026-12-01 | Implementation complete | Branch feat/319-compact-checkpoint-hooks; tcs-helper CHANGELOG 4.7.0 (plugin.json bumped by the release workflow on merge); PR pending |

## Context

Issue #319: context-bridge writes a checkpoint only when the user runs the skill, so automatic and idle compactions leave none. Proposed: a `PreCompact` hook steers the summary to end with a `## Session checkpoint` section; a `PostCompact` hook saves that section as the checkpoint. Analysis, benefits, risks and spike results are in the #319 comments.

---
*This file is managed by the xdd-meta skill.*

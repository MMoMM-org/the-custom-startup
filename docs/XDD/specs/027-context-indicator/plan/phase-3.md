---
title: "Phase 3: Docs, live check and final validation"
status: in_progress
version: "1.0"
phase: 3
---

# Phase 3: Docs, live check and final validation

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Deployment View; lines: 605-618]`
- `[ref: SDD/Quality Requirements; lines: 718-723]`
- `[ref: SDD/Acceptance Criteria; lines: 725-762]`
- `[ref: SDD/Risks and Technical Debt; lines: 764-782]`
- `[ref: PRD/Success Metrics]`
- `CLAUDE.md` section "Testing Skills During Development" (cache + marketplace copy, `/reload-plugins`)

**Key Decisions**:
- ADR-5: the 33K margin is an assumption; the live check verifies it at a real compaction.
- ADR-9: tracking via `context-status.jsonl` (skill, nudge) and spec 026's outcome log.
- Release only by merge + auto-bump; local copies are for testing only.

**Dependencies**:
- Phase 2 complete.

---

## Tasks

Documents the feature, proves it end to end in a live Claude Code session, and closes the AC trace.

- [x] **T3.1 User and maintainer docs** `[activity: documentation]` `[parallel: true]`

  1. Prime: SDD Deployment View (config key, statusline reinstall), Known Technical Issues `[ref: SDD/Deployment View; lines: 607-618]` `[ref: SDD/Risks and Technical Debt; lines: 766-775]`
  2. Test: `tests/test_docs_links.py` and `scripts/ci/check-docs-sync.sh` (via its pytest wrapper) pass; docs mention `[tcs] context_nudge`, `/context-status`, the context % now relative to the auto-compact point, the reinstall step, and the `--autocompact` gap
  3. Implement: update `plugins/tcs-helper/README.md` (skill table, hook table, config key), `docs/guides/statusline.md` (context % meaning, reinstall, fallback, known gaps), `docs/reference/plugins.md` (skill row, `UserPromptSubmit`/`PostToolBatch` hook rows), root `CHANGELOG.md` (check-docs-sync rule A), `plugins/tcs-helper/CHANGELOG.md` and `plugins/tcs-workflow/CHANGELOG.md`; add at least one eval case for the new `context-status` skill under `plugins/tcs-helper/evals/` (skill-author rule for new plugin skills: relays the line verbatim; placeholder → `Context: unknown (status not available)`) (plugin.json versions are bumped by the release workflow, not by hand); reference #332
  4. Validate: docs tests green; links resolve
  5. Success: a user can enable the nudge and reinstall the statusline from the docs alone `[ref: PRD/Constraints and Assumptions]`

- [ ] **T3.2 Live end-to-end check** `[activity: validate]` `[model: hard]`

  1. Prime: CLAUDE.md "Testing Skills During Development"; SDD Primary flow and Quality Requirements
  2. Test (live, with the user): copy tcs-helper and tcs-workflow changes into the plugin cache and marketplace, `/reload-plugins`; (a) `/context-status` prints one line whose tokens match `/context` within one response (AC-5.1); (b) start a session with `CLAUDE_CODE_AUTO_COMPACT_WINDOW=100000` (compaction point ~67K), set `[tcs] context_nudge = 75`, work until auto-compaction: the nudge appears once near 75%, the status reads ≥ 98% just before compaction (PRD KPI quality, ADR-5 margin), and reads unknown right after it (AC-1.8); (c) run `/implement` on a two-phase toy plan: the phase question shows the status and the four options, "Checkpoint + /compact" writes a skill checkpoint and stops, `/compact` then `/implement` resumes with phase 2 (AC-3.1–3.3, 3.6); (d) render the reinstalled statusline and compare its percent with the skill's line; (e) in a session on `/autocompact auto` (the 400K default) on a 1M model, record the token count of a real auto-compaction, or the documented ~367K if a full run is not practical, and confirm the margin; (f) put an unparseable `autoCompactWindow` (e.g. `"abc"`) in project settings and confirm Claude Code falls through to the next scope as the resolver assumes; then put `50000` there and confirm `/autocompact` reports 100K (the resolver raises settings values below 100K); (g) exploratory, for a possible follow-up issue (no AC): in a running session, change `autoCompactWindow` in `.claude/settings.local.json` (e.g. 1M → 200K) and check with `/autocompact` (no value) whether the session's window changes without a restart; record the result in the Decisions Log, and if it applies live, open a follow-up issue for a phase-dependent window
  3. Implement: fix any defect found; record results (pass/fail per item, observed compaction token count) in the spec README Decisions Log
  4. Validate: every item passes or has a recorded, user-approved deviation; if the observed compaction point differs from window − 33K by more than 2 percentage points, update `COMPACT_MARGIN` and the SDD
  5. Success: live evidence for AC-1.8, 3.1–3.3, 3.6, 5.1 and the ≥ 98% KPI `[ref: PRD/Success Metrics]`

- [ ] **T3.3 Final validation and AC trace** `[activity: validate]`

  - Run `pytest -q -rs` and `bats plugins/tcs-helper/tests/bats`; compare the failure set with the baseline from Phase 1 start. Walk SDD Acceptance Criteria 1.1–5.1 and tick each with its evidence (test name or live-check item). Confirm `git status` holds no stray fixture commits or files, and that `~/.claude` copies used for testing are not committed.

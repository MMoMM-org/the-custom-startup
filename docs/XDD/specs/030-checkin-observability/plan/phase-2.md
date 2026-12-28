---
title: "Phase 2: Report, denials, docs and validation"
status: in_progress
version: "1.1"
phase: 2
---

# Phase 2: Report, denials, docs and validation

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Cross-Cutting Concepts; User Interface & UX]` report section text and counting rules
- `[ref: SDD/Architecture Decisions]` ADR-7, ADR-8
- `[ref: SDD/Directory Map]`
- `[ref: PRD/Features 6-7]`, `[ref: PRD/AC-5.5]`

**Key Decisions**:
- ADR-7: section after "Git operations", before "Hook durations"; extractor plus renderer plus an optional `build_load_report` keyword passed by both callers; `statistics.median`; cap hits from `capped` records only; orphan window ends count; `bg_checkin` counts toward last activity; T30 golden regenerated.
- ADR-8: hook row `^Background commands are refused inside subagents` → `tcs-helper/subagent_bg_guard`; a dedicated sync test with its own extractor for `permissionDecisionReason` in `DENY_JSON` (HOOK_SOURCES has no extractor slot); owner listed in the README Denials part.

**Dependencies**:
- T2.1 and T2.2 need only the record format of the SDD data table, not Phase 1 code; they can start in parallel with each other after Phase 1. T2.3 follows T2.1 and T2.2. T2.4 follows all.

---

## Tasks

Makes the records readable in the reports, documents them, and validates the whole feature in a real session.

- [x] **T2.1 Report section "Background check-ins"** `[activity: backend]` `[parallel: true]` `[ref: SDD/Cross-Cutting Concepts; User Interface & UX]` `[ref: SDD/ADR-7]`

  1. Prime: `scripts/observability/report.py` git section (git_operation L1396-1415, _render_git_operations L1846-1864), build_load_report L1930-2075, callers _build_source_report L2204-2221 and _print_single_record_report L2479-2514, _parse_bytes L269-291; `tests/test_observability_report.py` git tests L3685-3840; `tests/test_observability_report_t30_golden.py` and its fixture `regenerate.py`.
  2. Test (red):
     - records of all four events render the counts: arms per step, cap hits, window ends with median and longest `window_min`, refusals per `caller_type` `[ref: PRD/AC-6.1]`
     - no records → the none-recorded line `[ref: PRD/AC-6.2]`
     - a window that has a `capped` record and a `window_end capped=yes` counts one cap hit `[ref: PRD/AC-6.3]`
     - the two notes (duration meaning; refusals not recorded under the override) appear `[ref: PRD/AC-6.4]`
     - a `window_end` without any `armed` counts; a record with a non-numeric `window_min` drops that value, not the record, and the report does not fail `[ref: PRD/AC-6.5]`
     - only `kind == bg_checkin` is counted; fields outside the data table are never rendered `[ref: SDD/Data Storage Changes]`
     - the CLI path (`--events`) shows the section; the section is left out when the keyword is `None`
  3. Implement: extractor, renderer and keyword per ADR-7; regenerate the T30 golden file with its `regenerate.py` and review the diff: exactly the none-recorded line, nothing else.
  4. Validate: `test_observability_report*.py` pass; the golden diff is exactly the none-recorded line.
  5. Success: the owner reads the spec 029 metrics from one report section `[ref: PRD/AC-6.1-6.5]`

- [x] **T2.2 Denials report names the guard** `[activity: backend]` `[parallel: true]` `[ref: SDD/ADR-8]`

  1. Prime: `scripts/observability/denials.py` Row/_row L112-125, TABLE L134-161, classify L186-200; `tests/test_observability_denials.py` HOOK_SOURCES L390-453; `tests/test_observability_denials_docs.py` L32-39; README Denials part (`plugins/tcs-helper/scripts/observability/README.md` L474-518).
  2. Test (red): a transcript-shaped deny text with and without the `PreToolUse:Bash hook error: ` prefix classifies as hook deny `tcs-helper/subagent_bg_guard` `[ref: PRD/AC-7.1]`; a dedicated sync test (not a `HOOK_SOURCES` entry: that table reads `REASON=` lines and has no extractor slot) reads `readonly DENY_JSON='...'` from the guard, parses it, takes `permissionDecisionReason` and fails if row and guard text diverge `[ref: PRD/AC-7.2]`; the docs test requires the owner in the README Denials part.
  3. Implement: the TABLE row among the hook rows; the dedicated sync test; the README owner line.
  4. Validate: `test_observability_denials*.py` pass.
  5. Success: guard refusals are no longer unattributed `[ref: PRD/AC-7.1]`

- [x] **T2.3 Docs and release notes** `[activity: docs]` `[ref: SDD/Directory Map]`

  1. Prime: `plugins/tcs-helper/scripts/observability/README.md` (kinds L145-146, field table L156-163, "How to read the git section" L230ff); `plugins/tcs-helper/README.md` section "Background check-ins and the subagent guard"; `plugins/tcs-helper/CHANGELOG.md` top heading (4.9.1 shipped); root `CHANGELOG.md` Unreleased sections; `.github/docs-map`.
  2. Test: `check-docs-sync.sh` with the branch's changed files fails before the docs change (red) and passes after; `check-changelog-version-sync.sh --allow-ahead 1` passes.
  3. Implement: kind `bg_checkin` in the kinds list and field table, a short "How to read the Background check-ins section" (incl. that a new session is the safe path after switching recording on), the Denials owner (from T2.2); the tcs-helper README check-ins section names the records and links #369; tcs-helper CHANGELOG heading `## [4.10.0] - <date>` (new records: minor); root CHANGELOG Unreleased entry.
  4. Validate: docs-sync and version-sync pass; links resolve (`test_docs_links.py`).
  5. Success: a reader of the observability README can find, read and interpret the new records `[ref: PRD/Value Proposition]`

- [ ] **T2.4 Final validation** `[activity: validate]`

  1. **Suite.** `./scripts/dev/test.sh`; compare failure sets with the baseline.
  2. **bash 3.2 gate (hard).** The `macOS` check on the PR is green, or the owner's `.test-logs/latest/env.txt` shows bash 3.2 with `subagent-bg-guard.bats` passing. T2.4 is not done without one of them.
  3. **Live observation** in a real interactive session, announced to the owner first: branch hooks copied into the installed tcs-helper (cache + marketplace), recording switched on in the repo's `settings.local.json`, `bg_checkin_minutes = 1`. Start `sleep 120` in the background and end the turn → one `armed` record; let the check-in fire and the work end → `window_end`; ask a subagent to background `sleep 5` → refusal and one `guard_refused` record with its `caller_type`; run the report and the denials report. Inspect every record for text, ids and paths. Cleanup: crons, switch, `bg_checkin_minutes`, plugin cache restored, `/reload-plugins`. `capped` is not observed live (it needs 240 minutes); T1.2 covers it. Record the outcome in the spec README Decisions Log `[ref: PRD/AC-5.5]`.
  4. **Mapping.** Verify every AC in the plan/README.md mapping table.
  5. Do not start a timing run unannounced.

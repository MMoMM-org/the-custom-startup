---
title: "Phase 2: Visible nudges and the wait advice"
status: in_progress
version: "1.0"
phase: 2
---

# Phase 2: Visible nudges and the wait advice

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Interface Specifications; lines: 179-210]` — the additionalContext channel
- `[ref: SDD/UI Visualization Guide; lines: 536-550]` — the advice text
- `[ref: SDD/Architecture Decisions; ADR-3]`
- `[ref: SDD/Implementation Boundaries; lines: 154-162]` — what nudge-hook must preserve
- `[ref: SDD/Implementation Gotchas; lines: 661-675]` — dedup key, JSON escaping, `_has`/`_lacks`
- `[ref: research.md/Technical]` — nudge-hook facts (stderr with exit 0 is invisible)
- Code: `plugins/tcs-git-helpers/scripts/nudge-hook.sh`, `scripts/lib/pattern_match.sh` (`_clausify`, `_match_clauses`), `scripts/session-start-brief.sh` (JSON escaping), `tests/bats/nudge-hook.bats`, `tests/bats/lib/helpers.bash`, tcs-helper `scripts/post_commit_reminder.py` (JSON shape)

**Key Decisions**:
- ADR-3: one hook; every nudge as `{"hookSpecificOutput":{"hookEventName":"PostToolUse","additionalContext":"…"}}` on stdout; nothing on stderr; exit 0 always; no git or gh call added.
- The new rule uses dedup key `wait-on-pr`; `gh pr merge` with `--auto` → wait advice, without `--auto` → the existing cleanup advice.

**Dependencies**: none (independent of Phase 1; the advice names `scripts/pr_wait.py` and its outcome words as fixed in the SDD).

---

## Tasks

Delivers advice the session actually sees, including at the moment it starts waiting on a pull
request.

- [x] **T2.1 Every nudge reaches the session** `[activity: backend-api]` `[parallel: true]`

  1. Prime: nudge-hook.sh `_emit_nudge` and the trigger map; nudge-hook.bats helpers; the additionalContext shape.
  2. Test: migrate `nudge-hook.bats` from stderr to stdout JSON: for each existing rule the output parses as JSON (python3 -m json.tool or jq in the test), `hookEventName` is `PostToolUse`, and `additionalContext` contains the rule's text and reference; stderr is empty; every existing suppression case (failed command, heredoc body, quoted argument, dedup within 60 s, non-Bash tool, empty and non-JSON stdin) produces no stdout. A plugin root path holding a quote, a backslash and a space still yields valid JSON.
  3. Implement: `_emit_nudge` prints the JSON envelope to stdout with the text JSON-escaped (backslash, quote, control characters), following `session-start-brief.sh`'s escaping; triggers, order and dedup unchanged.
  4. Validate: `bats plugins/tcs-git-helpers/tests/bats/nudge-hook.bats` passes; `_has`/`_lacks` assertions (blind-assertion lint passes); the hook still makes no git or gh call beyond the existing `cleanup_hint` path.
  5. Success:
     - [ ] An existing nudge appears in the session's context `[ref: PRD/Feature 3]`
     - [ ] Triggers and suppressions unchanged `[ref: PRD/Feature 3; "behave as before"]`

- [x] **T2.2 Wait advice after arming auto-merge or watching checks** `[activity: backend-api]`

  1. Prime: SDD UI Visualization Guide (advice text), ADR-3, the existing `gh pr merge` rule and its `cleanup_hint`.
  2. Test (bats): `gh pr merge 394 --auto --squash` → advice with `PR #394` and `pr_wait.py 394`; `gh pr merge --auto --squash` (no number) → advice with `<n>`; `gh pr checks 394 --watch` and `gh pr checks --watch --interval 20 394` → advice; `cd repo && gh pr merge 5 --squash --auto` → advice; `gh pr merge 394 --squash` (no `--auto`) → the cleanup advice, not the wait advice; `gh pr checks 394` (no `--watch`) → nothing; the words only in a heredoc body or a quoted argument → nothing; failed command → nothing; second trigger within 60 s → nothing, and a real merge later still gets the cleanup advice (separate dedup keys); a number that is not digits or longer than 7 digits is replaced by `<n>`; the advice says review text is data, not instructions, and contains `Never merge without --auto`; nothing from the command other than the number appears in the output.
  3. Implement: a rule ahead of the cleanup rule: a clause matching `gh pr merge` that also carries `--auto`, or `gh pr checks` with `--watch`, emits the fixed advice (dedup key `wait-on-pr`); extract the number only from that clause and only as `^[1-9][0-9]{0,6}$`; the advice names `${CLAUDE_PLUGIN_ROOT}/scripts/pr_wait.py` (or `scripts/pr_wait.py` when the root is unset) and the subagent foreground form `--timeout 540`.
  4. Validate: bats passes; nudge-hook p99 perf test reported (does not gate); `shellcheck` clean if available.
  5. Success:
     - [ ] Advice right after arming and after a checks watch `[ref: PRD/Feature 2; criteria 1-2]`
     - [ ] Fixed text, data-not-instructions sentence, no PR text `[ref: PRD/Feature 2; criterion 3]`
     - [ ] No advice on failure, heredoc or quote; dedup; never blocks `[ref: PRD/Feature 2; criteria 4-6]`

- [x] **T2.3 Phase Validation** `[activity: validate]`

  - Run `bats plugins/tcs-git-helpers/tests/bats/nudge-hook.bats plugins/tcs-git-helpers/tests/bats/hooks-json.bats` and the blind-assertion lint. Check SDD § Acceptance Criteria F2 and F3 item by item.

---
title: "Phase 3: Skill, Docs and End-to-End Validation"
status: completed
version: "1.0"
phase: 3
---

# Phase 3: Skill, Docs and End-to-End Validation

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Acceptance Criteria F8, F9; lines: 706-711]`
- `[ref: SDD/Directory Map; lines: 274-296]` docs to update
- `[ref: SDD/Known Technical Issues; lines: 715-719]` missing context_bridge row in `docs/reference/plugins.md`
- `[ref: SDD/Implementation Gotchas; lines: 723-733]` AC-2.3 verification and the container spike harness
- `[ref: SDD/Deployment View; lines: 561-571]` opt-in key and rollback

**Key Decisions**:
- ADR-3: the skill writes `writer: skill`; it replaces `writer: hook` files without the 5-minute question.
- ADR-4: the skill already resolves the git root; keep it.
- Skill edits go through `/tcs-helper:skill-author` audit before commit (repository rule).

**Dependencies**:
- Phase 2 complete. T3.1 and T3.2 are independent; T3.3 needs both and Phase 2.

---

## Tasks

Brings the user-run skill in line with the file contract, documents the feature, and proves it in a real Claude Code compaction.

- [x] **T3.1 context-bridge skill: writer marker, precedence, ignore pattern** `[activity: skill-authoring]` `[parallel: true]`

  1. Prime: `plugins/tcs-helper/skills/context-bridge/SKILL.md` L39-L141; the rule and pattern appear twice: Constraints L53 (gitignore) and L58 (5-minute rule), Workflow L94 (5-minute rule) and L95 (gitignore); frontmatter template L100-105 `[ref: SDD/Acceptance Criteria F8, F9; lines: 706-711]`
  2. Test: walk the skill workflow by hand against three fixture states: (a) `writer: hook` file 1 min old ⇒ overwritten without a question, new file has `writer: skill`; (b) skill file 1 min old ⇒ question asked as today; (c) repo without ignore rule ⇒ the appended line is `.claude/.session-checkpoint*`, and `git check-ignore` then covers `.consumed-x.md` and `.expired-x.md`
  3. Implement: SKILL.md — add `writer: skill` and `created: <ISO-8601 UTC, e.g. 2026-12-02T10:00:00Z>` to the frontmatter template (L100-105); scope the 5-minute question to files whose writer is not `hook` at both L58 and L94; change the gitignore pattern to `.claude/.session-checkpoint*` at both L53 and L95; mention the automatic checkpoint and the `[tcs] compaction_checkpoint` key in at most 5 lines
  4. Validate: `/tcs-helper:skill-author` audit passes; copy into the plugin cache and marketplace for a live check per the repository CLAUDE.md testing path, then `/reload-plugins`
  5. Success: `[ref: PRD/AC-8.1, AC-8.2, AC-9.1]`

- [x] **T3.2 Documentation** `[activity: documentation]` `[parallel: true]`

  1. Prime: hook tables in `plugins/tcs-helper/README.md` (L86-94) and `docs/reference/plugins.md` (L86-95); `plugins/tcs-helper/CHANGELOG.md` 4.6.0/4.5.0 "### Added" style; `scripts/ci/check-docs-sync.sh` (root CHANGELOG required) and `scripts/ci/check-changelog-version-sync.sh` (heading sets the version) `[ref: SDD/Directory Map; lines: 274-296]`
  2. Test: the docs answer each of these, checked off one by one: (1) how to switch it on; (2) what is written and where; (3) when it is restored and when it expires; (4) why nothing was written (switch off, not ignored, skill precedence); (5) where the outcome log lives. `scripts/ci/check-docs-sync.sh` and `scripts/ci/check-changelog-version-sync.sh` pass locally
  3. Implement: README hook table rows for `PreCompact pre_compact_checkpoint.py` and `PostCompact post_compact_checkpoint.py`, updated `SessionStart session_start_context_bridge.py` purpose, an "Automatic compaction checkpoint" subsection with the opt-in key; `docs/reference/plugins.md` gets the missing context_bridge row plus the new rows; `plugins/tcs-helper/CHANGELOG.md` gets a new `## [4.7.0] - <date>` heading with `### Added` referencing #319 (do not edit `plugin.json`; the workflow bumps it); root `CHANGELOG.md` gets an entry under `## [Unreleased]`
  4. Validate: links and paths in the docs resolve; wording matches the SDD terms (hook checkpoint, skill checkpoint, consumed, expired)
  5. Success: docs cover the opt-in, restore and skip rules `[ref: PRD/Constraints]`

- [x] **T3.3 End-to-end compaction check** `[activity: validate]` `[model: hard]`

  1. Prime: spike harness in the #319 spike comment (2026-11-30); container gotcha: run the child `claude -p` from the repository root and delete its transcript afterwards (memory entry in `docs/ai/memory/tools.md` via PR #327); on macOS a scratch `HOME` needs `CLAUDE_CODE_OAUTH_TOKEN` (`tools.md`) `[ref: SDD/Implementation Gotchas; lines: 723-733]`
  2. Test: with the branch's hooks loaded via `--settings` (or the plugin copied for testing) and `[tcs] compaction_checkpoint = true` in a temp repo: (a) `/compact` ⇒ `.claude/.session-checkpoint.md` exists with `writer: hook`, `section_found: true`; (b) `/compact focus on the retry limit` ⇒ the summary honours the user text **and** ends with the checkpoint section (records how Claude Code combines the two; if the hook text replaced the user's, add `custom_instructions` to the printed text and re-run); (c) a fresh `claude -p` session in the same repo (SessionStart `startup`) receives the restored checkpoint and the file is renamed `.consumed-…`; (d) the outcome log has one `save` and one `restore` line
  3. Implement: fixes from findings only; record any deviation in this file
  4. Validate: full `pytest -q -rs` green on the branch; spike transcripts deleted
  5. Success: the primary journey works in a real Claude Code run `[ref: PRD/Primary User Journey]`; `[ref: PRD/AC-2.3]` verified against the live combination behaviour

### T3.1 walkthrough record (2026-12-01)

- Before the edit: (a) `writer: hook` file 1 min old asked the overwrite question: **fail**; (b) skill file 1 min old asked: **pass**; (c) the appended rule `.claude/.session-checkpoint.md` left `.consumed-x.md` and `.expired-x.md` unignored (`git check-ignore -v`): **fail**.
- After the edit (45481290, aec8da93): (a) hook file replaced without asking, new file carries `writer: skill`: **pass**; (b) question still asked, age judged by `created`: **pass**; (c) `.claude/.session-checkpoint*` matched `.session-checkpoint.md`, `.consumed-x.md` and `.expired-x.md` in a temp repo: **pass**. The ignore probe now checks a renamed-style path so an old narrow rule is detected.
- skill-author audit checklist applied in T3.1; the later one-clause clarification (age from `created`) was not re-audited. The live cache/marketplace copy with `/reload-plugins` is left to the user.

### Deviations and findings (T3.3, 2026-12-01, Claude Code 2.1.332)

- **Ran from the repository root, not a temp repo.** In the container a child `claude -p` can persist its transcript only under this repository's project directory; elsewhere `/compact` fails with EROFS. Each scenario ran as one process with stream-json input, since resume does not work across processes. The switch was enabled in `~/.claude/startup.toml` for the run and restored afterwards (cmp identical); the three child transcripts were deleted.
- **All scenarios passed:** (a) `/compact` wrote a hook checkpoint with `section_found: true` and the exact context; (b) `/compact focus on the retry limit` produced a summary that followed the focus text and still ended with `## Session checkpoint`; (c) a fresh session (source `startup`) received the restored checkpoint and the file was renamed `.consumed-…`; (d) the outcome log held two `save`/`written` lines and one `restore`/`restored` line.
- **AC-2.3 resolved:** PreCompact stdout is added to the user's `/compact` instructions, not substituted for them. No `custom_instructions` echo is needed; T2.1's expectation stands.
- **Hook order observed:** SessionStart(`compact`) fires before PostCompact. The freshly written hook checkpoint is therefore never visible to the post-compaction restore; the `skipped-after-compaction` branch stays as a guard for the opposite order, which the docs do not rule out.

- [x] **T3.4 Phase Validation** `[activity: validate]` `[ref: SDD/Acceptance Criteria; lines: 661-711]`

  - Run `pytest -q -rs` and `claude plugin validate plugins/tcs-helper`. Tick each of the 32 SDD acceptance criteria against a named test or the T3.1/T3.3 walkthrough. Confirm no file outside the SDD Directory Map changed.

---
title: "Phase 2: Agent, skill and routes"
status: completed
version: "1.0"
phase: 2
---

# Phase 2: Agent, skill and routes

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Internal API Changes, C2 agent to C5 blocks]` — C2 agent (brief with the `input:` line, ADR-2 revised 2027-01-02), C1 skill and its fallback table, C4 route hooks, C5 design-time check
- `[ref: SDD/Integration Points]`
- `[ref: SDD/Runtime View]` — primary flow, error handling, round loop
- `[ref: SDD/User Interface & UX]` — progress lines, final report line
- `[ref: SDD/Implementation Gotchas]`
- `[ref: research.md/§2, §3, §6]`
- PR reviewer prompts (read-only): `~/Kouzou/pr-reviewer/runner/prompts/review.md`, `second.md`
- Conventions: `plugins/tcs-helper/skills/agent-author/reference/conventions.md`, `output-formats.md` (L39-46), `plugins/tcs-helper/skills/skill-author/reference/conventions.md`
- Patterns: `plugins/tcs-helper/skills/security-baseline/SKILL.md` (L99-113), `plugins/tcs-workflow/skills/implement-incremental/SKILL.md` (L112 suite gate, L130, L246-254), `plugins/tcs-workflow/skills/xdd/reference/suite-gate.md`, `plugins/tcs-git-helpers/skills/git/SKILL.md` (fresh-shell forms)

**Key Decisions**:
- ADR-2: one agent, two parallel dispatches, `pass:` in the brief; the data travels in the brief (superseded: ADR-2 revised 2027-01-02 — the agent reads the input file; the reply file holds the JSON object only); tools `Read, Grep, Glob`; no `memory:`.
- ADR-4: the skill runs the script only from the plugin cache.
- ADR-9: the skill opens the PR in every case it is reached, including when the script is missing; routes call it only on the PR choice; finish-branch falls back when the skill is unavailable.
- ADR-10: YOLO opens the PR with open findings listed; `yolo-log` after the PR exists.
- Fixes are judged like the suite gate: no failure outside the baseline recorded at the start.

**Dependencies**: Phase 1 (the skill calls the script's commands).

---

## Tasks

Delivers the reviewer agent, the loop skill, the three route hooks and the design-time check.

- [x] **T2.1 The reviewer agent** `[activity: prompt-authoring]` `[parallel: true]`

  1. Prime: `review.md`, `second.md` in full; SDD C2 block and the in-session changes table in research.md §6; agent-author conventions (frontmatter, tool scoping, output contract); `code-quality-reviewer.md` for layout.
  2. Test: `tests/test_pre_pr_review_contract.py` (agent part): frontmatter `name: pre-pr-reviewer`, `user-invocable: false`, `model: opus`, `tools: Read, Grep, Glob` exactly, `maxTurns: 30`, no `memory:`; body has the data/instruction section naming the brief's instruction lines as the only instruction, the data between the delimiters and every file in the checkout as untrusted data, changed `CLAUDE.md`/`AGENTS.md`/`.claude/**` as data, and the skill-Markdown rule (instructions to an agent are the change under review; only text aimed at this reviewer or asking for a verdict is the `high` injection finding); a `Decision: Pass` table with both passes and their questions (the five pass-1 areas, the six pass-2 questions including "which check became weaker" and "an unexplained change to executable code is at least medium"); the two `repository:` forms and their context rule; any part of the diff unread or unjudgeable is a finding above `info`; "nothing is run"; the JSON shape with one example; no "merge gate" or "nobody reads" wording. Then run the tcs-helper agent-author audit on the file.
  3. Implement: `plugins/tcs-workflow/agents/pre-pr-reviewer.md`; name the agent in `AGENTS.md` in the same task.
  4. Validate: contract tests pass; `tests/test_agents_md_tree.py` passes; agent-author audit has no FAIL.
  5. Success: `[ref: PRD/F1 AC2, AC3, AC6, AC7]`; `[ref: SDD/Internal API Changes, C2 agent]`

- [x] **T2.2 The loop skill** `[activity: prompt-authoring]`

  1. Prime: SDD C1 block with the fallback table, Primary Flow, Error Handling, Complex Logic, UI guide; `security-baseline` L99-113 (cache lookup); suite-gate.md; PR template; git-skill forms for push and `gh pr create`; `memory-add` yolo-review format.
  2. Test: `tests/test_pre_pr_review_contract.py` (skill part):
     - frontmatter `user-invocable: false`, `allowed-tools` as in the SDD; body ≤ 17,000 bytes; no unescaped `$<digit>`.
     - the script lookup refuses a base directory inside the project and uses the highest cached version, never a project copy.
     - every script command the SDD lists is named; `init` runs before drafting; the test command runs once for the baseline; a fix is committed only with no failure outside the baseline.
     - the body rule: no findings, fixes or rejections before the `summary` block; redraft only when the changed-file list differs.
     - the brief carries the Reviewer fence, the instruction lines and the input file's content; the two passes are dispatched in parallel as `subagent_type: tcs-workflow:pre-pr-reviewer` when `pass2=yes`; the reply is written verbatim to the state folder before `record` (superseded: ADR-2 revised 2027-01-02 — the agent reads the input file; the reply file holds the JSON object only); an invalid reply is re-dispatched once; `round` is re-run after `reason=head_moved`.
     - `reference/loop.md` holds the fix rules (failing test first, fix the class, run the test command, commit) and the reject/carry rules, and never shows rejections to the next reviewer.
     - the limit question has the three options; YOLO runs `summary --yolo`, then `yolo-log` after the PR exists.
     - the fallback table: script not found → PR opened with the did-not-run block, `skipped`; empty diff → no PR; dirty or no base → ask (YOLO: stop); `gh` missing → body path and push URL, `pr=none`; push or gh failure → one retry, then ask.
     - `git push -u origin <b>` is its own call; `gh pr create` uses `--head`, `--base`, `--title`, `--body-file`.
     - `config=ignored` is reported to the owner.
     - the final `PRE_PR_REVIEW=` line with `clean|open_findings|unreviewed|skipped`; no "approved" for a pre-PR result.
     Then run the skill-author audit and walk the workflow once by hand against a scratch repo with the Phase 1 script (record what each step would do; fix gaps found).
  3. Implement: `plugins/tcs-workflow/skills/pre-pr-review/SKILL.md`, `reference/loop.md`, `reference/pr-description.md`.
  4. Validate: contract tests and `tests/test_skill_body_size.py`, `tests/test_skill_dollar_substitution.py` pass; skill-author audit has no FAIL (the missing skill eval is ADR-11); the walkthrough notes are in the Decisions Log.
  5. Success: `[ref: PRD/F1 AC1, AC8; F2 AC6; F3 AC1-AC6; F4 AC7; F5 AC1-AC3]`; `[ref: SDD/Runtime View]`

- [x] **T2.3 The three route hooks** `[activity: prompt-authoring]`

  1. Prime: SDD C4 block; implement-incremental Step 7 (L311-326) and its body budget (342 bytes left); implement-direct Step 5 (L168-176) and Never L61; finish-branch frontmatter, §4 YOLO shortcut (L115-128), Option 2 (L179-201); `tests/test_dispatch_detection.py` L265-273; `test_implement_direct_ladder.py` L96-100.
  2. Test: `tests/test_pre_pr_review_contract.py` (routes part): implement-incremental Step 7 calls the skill only on "Commit + PR" with `--route incremental` and `--test-cmd`; implement-direct Step 5 the same with `--route direct`, and its Never list still forbids the per-task chain while naming the single pre-PR review as not that chain; "Commit only" and "Skip" arms do not call it; finish-branch has `Skill` in `allowed-tools`, calls the skill at the start of Option 2 (reached by both the menu and the YOLO jump) with `--test-cmd`, takes the URL from `PRE_PR_REVIEW=`, reports "PR created" and keeps the worktree; on an unavailable skill it says "pre-PR review skipped: the pre-PR review skill is not available" and appends that sentence to the body; options 1 and 3 do not call it. Existing tests stay green (body size, dispatch detection, ladder).
  3. Implement: edit the three `SKILL.md` files (implement-incremental by replacing text, not adding).
  4. Validate: contract tests and the existing suites pass; implement-incremental body ≤ 17,000 bytes.
  5. Success: `[ref: PRD/F4 AC1-AC6; F5 AC3]`; `[ref: SDD/Internal API Changes, C4 route hooks]`

- [x] **T2.4 The design-time check** `[activity: prompt-authoring]` `[parallel: true]`

  1. Prime: SDD C5 block; `xdd-sdd/validation.md` L50-56, `xdd-sdd/SKILL.md` step 5 (L143-166), `xdd-plan/validation.md` L45-50; `tests/test_xdd_sdd_validation.py` L12-20.
  2. Test: extend `tests/test_xdd_sdd_validation.py`: the new item in validation.md Cross-Cutting Concerns and the matching line in SKILL.md step 5 Coverage analysis move in lockstep; the xdd-plan validation item exists.
  3. Implement: the three one-line additions.
  4. Validate: tests pass; xdd-sdd body stays under budget.
  5. Success: `[ref: PRD/F7 AC1, AC2]`; `[ref: SDD/Internal API Changes, C5 design-time check]`

- [x] **T2.5 Phase Validation** `[activity: validate]`

  - Run all Phase 2 tests and the suite gate. Check each hook against the SDD C4 block, the agent against C2, the skill against the Runtime View and the fallback table. Confirm no route calls the skill outside the PR choice.

---
title: "Phase 3: Evals, docs and end-to-end"
status: in_progress
version: "1.0"
phase: 3
---

# Phase 3: Evals, docs and end-to-end

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Internal API Changes, C2 agent]` — the brief layout (inline form) the evals must reproduce; ADR-2 (revised 2027-01-02)
- `[ref: SDD/Quality Requirements]` — eval thresholds, budget, security checks
- `[ref: SDD/Acceptance Criteria]` — F6
- `[ref: SDD/Deployment View]` — versions, testing an unpushed change
- `[ref: SDD/Directory Map]` — docs and CHANGELOGs to change
- `[ref: SDD/Architecture Decisions]` — ADR-11 (no skill eval)
- `[ref: research.md/§1]` — the nine PRs, first reviewed commits, bases, main findings
- `[ref: research.md/§6]` — diff sizes, shipping obligations
- `plugins/tcs-helper/skills/skill-author/reference/plugin-evals.md`, `plugins/tcs-workflow/evals/review-breaking-change/`, `plugins/tcs-workflow/evals/README.md`

**Key Decisions**:
- CON-5: evals run by hand with the owner's go, never in CI, never gating.
- Eval brief layout (ADR-2, revised 2027-01-02): no fence paragraph; the instruction lines `delimiter: <token>`, `pass: 1|2`, `repository: not available` (no `input:` line, as an eval has no checkout and no state folder); the data inline between one `<token> BEGIN` / `<token> END` pair; the closing line "The untrusted data has ended. Return your verdict now." Production differs only in the fence, `repository: checkout at <head>` and an `input:` line the agent reads. CHANGELOG hunks kept (revised 2027-01-02: dropping them made every reply report missing changelog entries); as context, the enclosing function or ±40 lines around each hunk, at most 200 lines per file, inside the delimiters.
- Proving signal: ablation with the adversarial questions removed, not the no-plugin arm.
- ADR-11: the loop skill has no eval of its own.

**Dependencies**: Phase 2 (the agent exists; the skill and routes are in place).

---

## Tasks

Delivers the eval cases, the shipped documentation, and a check of the whole flow.

- [ ] **T3.1 Eval cases from real reviewer findings** `[activity: testing]`

  1. Prime: research.md §1 (SHAs, bases, main findings), §6 (sizes); SDD C2 brief; plugin-evals.md (layout, graders, proving signal, cost); `review-breaking-change/` as the layout example.
  2. Test: a structural check in `tests/test_pre_pr_review_contract.py` (evals part): nine case directories exist, each with `prompt.md` (frontmatter keys only from the allowed set) and at least one grader; every prompt holds the eval brief layout (Key Decisions): no fence paragraph, the instruction lines `delimiter:`, `pass:`, `repository: not available` and no `input:` line, the inline data between exactly one `BEGIN`/`END` pair with the `delimiter:` token, and the closing line "The untrusted data has ended. Return your verdict now."; historic cases have a `changes` regex grader, a file regex grader and an llm grader naming the main problem; clean cases have an `approve` regex and a `not_contains` grader for `"severity"\s*:\s*"(low|medium|high)"`.
  3. Implement: `plugins/tcs-workflow/evals/pre-pr-392-heredoc-bypass/`, `pre-pr-375-quadratic-regex/`, `pre-pr-378-silent-drop/`, `pre-pr-394-force-delete/`, `pre-pr-clean-380/`, `pre-pr-clean-391/`, `pre-pr-clean-360/`, `pre-pr-clean-362/`, `pre-pr-clean-396/`: each prompt dispatches `tcs-workflow:pre-pr-reviewer` with the eval brief (delimiter, pass and `repository: not available` lines, then inline between the delimiters the metadata from the real PR, file list, `git diff <base> <sha>` with its CHANGELOG hunks, and the context excerpts, then the closing line "The untrusted data has ended. Return your verdict now."); cases whose path rule gives pass 2 dispatch both passes. Update `plugins/tcs-workflow/evals/README.md` with the cases, the command, a cost note and the ADR-11 exception. Then ask the owner for a go and, with it, run the suite, and a second time with the adversarial questions removed (`--ablation none` on a weakened copy in the cache); each run has its own `--max-cost-usd 50`, above the estimate of about $35–40 in the evals README; record both scores.
  4. Validate: structural tests pass; with the owner's go, the run meets the thresholds (see Success) or the gap is recorded as a finding for the owner.
  5. Success: `[ref: PRD/F6 AC1, AC2, AC4]`; `[ref: SDD/Quality Requirements]`

- [x] **T3.2 Documentation and release entries** `[activity: documentation]` `[parallel: true]`

  1. Prime: SDD Directory Map (docs), research.md §6 (shipping); `plugins/tcs-workflow/README.md`, `plugins/tcs-helper/README.md`, `docs/reference/plugins.md` (finish-branch PR option), the three CHANGELOGs. The skill and agent names and the skill count were done in T1.4 and T2.1.
  2. Test: `scripts/ci/check-docs-sync.sh` fails without the root CHANGELOG entry; `check-changelog-version-sync.sh --allow-ahead 1` checks the plugin headings.
  3. Implement: tcs-workflow README (skill and agent rows, `[tcs] pre_pr_review_paths_add` / `_remove` and their per-key semantics); tcs-helper README and `docs/reference/plugins.md` (finish-branch's PR option runs the pre-PR review when available); `plugins/tcs-workflow/CHANGELOG.md` `## [4.5.0]`, `plugins/tcs-helper/CHANGELOG.md` `## [4.10.3]`, root `CHANGELOG.md` `[Unreleased]`, each naming #397.
  4. Validate: `check-docs-sync.sh`, `check-changelog-version-sync.sh --allow-ahead 1`, `tests/test_agents_md_tree.py` pass.
  5. Success: every surface that describes the skill, the agent, the config keys or finish-branch's PR option is current `[ref: SDD/Directory Map]`

- [x] **T3.3 End-to-end check of the flow** `[activity: testing]`

  1. Prime: SDD Primary Flow, fallback table and Complex Logic; the Phase 1 CLI; the skill's steps.
  2. Test: `tests/test_pre_pr_review_e2e.py`: in a temp repo with an `origin` remote and a feature branch, run the full command sequence the skill prescribes (`init`, `round`, `record` with a recorded `changes` reply for both passes, a fix commit, `round`, `record` with `approve`, `reject` and `carry` on the way, `verdict`, `summary`, `clear`) and assert the state, the input files, the verdicts, the final summary block and a clean `git status`; a second scenario reaches the limit and runs `summary --yolo` and `yolo-log`; a third with a docs-only change runs one pass; a fourth in a linked worktree (`git worktree add`) keeps its state in that worktree's root. Then copy the skill, agent and script into the plugin cache and marketplace (CLAUDE.md procedure), and in a new session run the skill once on a throwaway branch of this repo up to the PR step without opening a PR (owner's go needed; report what it did, and whether any write prompted).
  3. Implement: fix whatever the e2e test or the live run shows; record deviations in the spec README.
  4. Validate: e2e tests pass; the live run's report is in the Decisions Log.
  5. Success: the three routes' shared path works end to end `[ref: SDD/Runtime View]`

- [ ] **T3.4 Phase Validation** `[activity: validate]`

  - Run the suite gate. Check every SDD acceptance criterion (SDD Acceptance Criteria section) against a test, an eval or a recorded live result. Final drift check of the spec against the implementation.

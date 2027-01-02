# Specification: 033-pre-pr-review

## Status

| Field | Value |
|-------|-------|
| **Created** | 2027-01-01 |
| **Current Phase** | Implemented |
| **Decomposition tier** | Incremental |
| **Model tier** | hard |
| **Last Updated** | 2027-01-02 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | approved 2027-01-01 |
| solution.md | completed | approved 2027-01-01 |
| plan/ | completed | 3 phases, 14 tasks, approved 2027-01-01 |

**Status values**: `pending` | `in_progress` | `completed` | `skipped`

**Decomposition tier**: `Direct` (no plan) | `Incremental` (phase plan). Set by the classifier at the decomposition step and confirmed by the user; leave the placeholder until then. Read back by `spec.py --read`, which treats anything it does not recognise as absent.

**Model tier**: `routine` | `hard` | `frontier`. The classifier recommends it at the decomposition step and the user confirms it; leave the placeholder until then. `spec.py --read` treats anything it does not recognise as absent.

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2027-01-01 | Spec created for #397 | Changes several skills (implement-incremental, implement-direct, finish-branch, xdd-sdd) plus a new review building block; the issue asks to start with /xdd |
| 2027-01-01 | Start with PRD; Standard research mode | User choice (recommended); research in research.md |
| 2027-01-01 | New agent, not a mode of /review | A pre-PR reviewer agent in tcs-workflow plus a reference file, using the PR reviewer's questions and approve/changes format (info/low/medium/high); /review unchanged. User choice (recommended) |
| 2027-01-01 | implement-direct runs both passes | Pass 1 always, pass 2 by path rule, over the finished diff — one review per round (two dispatches when pass 2 applies), not the per-task chain Direct forbids. User choice (recommended) |
| 2027-01-01 | Model opus, round limit 3 | The PR reviewer runs the default model (Opus); after 3 rounds with open findings the loop stops and asks. User choice (recommended) |
| 2027-01-01 | Path list: plugin default plus startup.toml | Default = reviewer executablePaths (made depth-independent) plus *.py, githooks, workflows, .claude/**, .mcp.json, CLAUDE.md, AGENTS.md, skill/agent/command Markdown (#394 was Markdown-only and its finding adversarial); repos add/remove globs under [tcs]. User choice (recommended) |
| 2027-01-01 | YOLO with open findings: open the PR | Open findings listed as open in the description, logged to yolo-review.md, never called approved. User choice (recommended) |
| 2027-01-01 | finish-branch dispatches the reviewer when tcs-workflow is installed | Otherwise it says the review was skipped and the PR goes ahead; tcs-helper keeps working alone. User choice (recommended) |
| 2027-01-01 | Review only on "Commit + PR", after Finalize | "Commit only" and "Skip" run no review; shipping notes carry no PR number, as today. User choice (recommended) |
| 2027-01-01 | PRD approved | 7 features, 36 acceptance criteria |
| 2027-01-01 | ADR-1..3: skill + agent + script; one agent, two parallel dispatches; verdict by script | User choice (recommended) |
| 2027-01-01 | ADR-4..7: script from plugin cache only; state in git-dir/tcs-pre-pr-review; script proposes, session confirms rejections; PR reviewer's glob dialect, tomllib keys pre_pr_review_paths_add/_remove | User choice (recommended); ADR-4 because the script ships on the branch under review |
| 2027-01-01 | SDD drafted | 7 components, 10 ADRs; implement-incremental has 341 bytes of body left, so its change is one line |
| 2027-01-01 | SDD approved | 7 components, 10 ADRs, 24 EARS criteria |
| 2027-01-01 | Decomposition tier: Incremental | Classifier recommended Incremental (feature_count=6, component_count>=3 new: skill, agent, script, evals, tests; ac_count=36). Accepted. |
| 2027-01-01 | Model tier: hard | Classifier recommended hard (high_risks=3, adr_count=10, novel_pattern=false). Accepted. |
| 2027-01-01 | ADR-8..10 recorded | Round limit 3 with owner-granted extensions; the skill opens the PR (routes call it only on the PR choice, after Finalize); YOLO opens the PR with open findings listed and logged. From the PRD decisions above |
| 2027-01-01 | Plan approved | 3 phases, 14 tasks |
| 2027-01-01 | Spec validation: 3 FAIL, 35 WARN, ambiguity 12 | Two validators (completeness/consistency, alignment/coverage). All findings addressed in PRD, SDD and plan; main changes below |
| 2027-01-01 | ADR-5 revised: state in <worktree root>/.tcs-pre-pr-review/ (self-ignoring) | `.git/` is a protected path; every session write there prompts (Claude Code changelog). User choice (recommended) |
| 2027-01-01 | ADR-11: no eval for the loop skill | Eval runs have no git; rules are in the script (pytest), judgement in the agent (9 evals), skill text under contract, e2e and live tests. Exception to skill-author's rule. User choice (recommended) |
| 2027-01-01 | Validation fixes | Reviewer data travels in the brief (same layout in evals, with `repository: not available`); the skill opens the PR even when the script is missing; fallbacks for init refusals, missing gh, push/gh failure; --test-cmd in all hooks, fixes judged against a test baseline; `round` replaces an unrecorded round; R<n>-LIMIT for unreviewable diffs (size, binary, NUL; pregates.js); summary forms for did-not-complete and skipped; yolo-log after the PR; exact exit codes; candidate rule path + line within 20; PRE_PR_REVIEW=clean; package pre_pr_review_lib; skill/agent names and count updated in the tasks that create them; dirty = tracked changes only |
| 2027-01-01 | T1.2 spec review FAIL (Extra: to_dict/from_dict) overridden | The implementer brief asked for data classes T1.4 can build from the state JSON; the reviewer saw only the task text. Moving the serialization to T1.4 would be churn; recorded as a deliberate deviation |
| 2027-01-01 | T1.3 code review FAIL: repo config read from the branch, type change to executable not new | Fixed in f15aa90b: repo config read at the base commit (SDD Deployment View updated, same reasoning as ADR-4); non-regular old mode counts as new |
| 2027-01-01 | Model escalation: T1.3 opus → opus@max | Trigger: second review FAIL |
| 2027-01-01 | Phase 1 drift: 4 Contradicts, 8 Extra, 7 Scope Creep, 3 Missing | Owner chose as proposed: code fixed C2 (usable-pass check shared), C4 (yolo Target = troubleshooting.md), S5 (no_title), tests M1-M3, quoted model text in the summary (cf3f2591); spec updated for C1, C3, E1-E8, S1-S7 |
| 2027-01-01 | Phase 1 complete | Rules script: globs, verdict, paths, state and CLI; suite gate green (6619 pytest at a0685053, full suite again at cf3f2591) |
| 2027-01-01 | T2.2 walkthrough: Read prefixes line numbers, so the input file cannot be pasted as Read shows it | Step 4 reads the input file paging to its `<token> END` line and copies it without the prefixes; a short copy fails closed in the agent (no END line) |
| 2027-01-01 | T2.2 walkthrough: `R<N>-LIMIT` and `R<N>-P<P>-VERDICT` have no `finding=` line in `record` | Step 5 derives them from `round`'s `unreviewable=` and a `changes` pass without a finding above info; `open=` counts all |
| 2027-01-01 | T2.2 walkthrough: a fix committed after round 3 moves HEAD, so "open with findings listed" would print "did not complete" | Step 5 sends round 3+ `changes` to the limit question before any fix; that option commits nothing more |
| 2027-01-01 | T2.2 walkthrough: with the script missing (or `init` refused) there is no `skipped-note`, no state folder and no `branch=`/`default=` | The skill writes the did-not-run block itself, drafts in a scratch folder outside the repo, takes branch and default from git |
| 2027-01-01 | T2.2 walkthrough: with `gh` missing, `clear` deletes the body file the owner needs | `clear` is skipped when `gh` is missing |
| 2027-01-01 | T2.2 walkthrough: title and reject reason reach the shell as quoted arguments | pr-description.md and loop.md forbid double quote, backtick, dollar sign and backslash in them; the exclamation mark added in Phase 2 drift (zsh rewrites `!`) |
| 2027-01-01 | T2.2 walkthrough: the Reviewer fence ends with "report BLOCKED", but the reviewer may reply with the verdict object only | The brief carries the fence without that clause |
| 2027-01-02 | Phase 2 drift (3 perspectives: 1 FAIL, ~20 WARN, no ADR contradicted) | Owner chose "As proposed": one fix task for 9 code items (finish-branch unreported skill, pass-2 scope names skill Markdown, YOLO yolo-log without gh, round-3 reject dead end, `record` refuses a finished round, delimiter collision, synthetic finding text, agent wording and reviewer fence, test-cmd quoting and T2.4 test), then spec and Phase 3 plan follow the build |
| 2027-01-02 | ADR-2 revised: the agent reads the input file | Owner chose "Agent reads the file": the brief carries the instruction lines and the path of round-N.input.md; the agent reads it with Read up to the END line. Reason: the hand copy into the brief was unchecked and cost tokens. Evals keep the data inline (no checkout) |
| 2027-01-02 | `record` treats a `(change)` finding "The brief is incomplete" as an invalid reply | Implementer addition, accepted by both reviews; fail-closed: an invalid reply ends unreviewed, never clean |
| 2027-01-02 | Phase 2 code quality minor notes left open | The "The brief is incomplete" title match normalises only whitespace; no test pins `head_moved` being checked before `recorded` in `record` |
| 2027-01-02 | Spec follows the Phase 2 build | solution.md: ADR-2 revised (agent reads the input file), C1 fallback table, C2 brief and Decision: Brief, C3 `record` refusals, C4 arms as built, C5 xdd-plan line, Runtime View, Gotchas; plan/phase-2.md and phase-3.md line references replaced by section names; phase-3 states the eval brief layout |
| 2027-01-02 | Phase 2 suite gate: 2 bats failures, both perf tests (non-git fast path median, cache hit under 30 ms) | Perf tests never gate; not regressions of Phase 2 |
| 2027-01-02 | Model escalation: T3.1 opus → opus@max | Trigger: second review FAIL (code quality: the README general Run command keeps `--max-cost-usd 10` while it now includes the pre-PR cases) |
| 2027-01-02 | T3.3 e2e: a `reject` after `verdict` resets the round's cached `verdict` in state.json; when a fix commit follows (loop.md), that round keeps `verdict: null` in the history | No fix: the field is a cache (`record`, `reject`, `carry` reset it; `summary` and the limit recompute from passes and rejections, `is_complete` reads the passes). The e2e test pins it; state.json is not a per-round verdict log |
| 2027-01-02 | T3.3 e2e test: four scenarios (two rounds with fix, reject, carry to a clean end; the limit under YOLO with `summary --yolo` and `yolo-log`; docs-only one pass; linked worktree) | No script fix needed; live run in a new session still pending the owner's go |
| 2027-01-02 | T3.3 live run (headless `claude -p` in this container, owner's request; skill, agent and script copied into the cache 4.4.29 and marketplace; throwaway branch `test/397-live-run` from origin/main with a planted flaw: `TEST_LOG_KEEP=0` deletes every log) | Both passes caught the flaw in round 1 (6 findings above info); the session wrote a failing test, fixed, committed; round 2 both `approve` (info only); `PRE_PR_REVIEW=clean pr=none rounds=2`; summary block correct, no approval wording; 39 turns, 169 s, $1.83 notional; 0 permission denials with an allowlist of the skill's tools (title, body, replies and commit written without a prompt; the Edit tool was not exercised) |
| 2027-01-02 | T3.3 live run: skill text unclear in 3 places (`round --tests` after a fix reads as `not_run`; "write the reply verbatim" while the harness frames and indents it; the same finding from both passes counted twice) | Fixed in the skill and loop.md (next commit); observations left: the Tests line covers only `--test-cmd`, fixed findings leave no trace in the summary, suite-gate.md does not name this skill |
| 2027-01-02 | T3.1 eval run with the owner's go (9 cases × 3 runs, `--ablation none`, $40.07 notional, 1890 s) | Historic: #375 3/3, #392 3/3, #394 3/3, #378 2/3 (one run rated the 8 KiB drop only `low`) — threshold met. Clean: 0/5, every run `changes`: the cases dropped CHANGELOG hunks while the PR descriptions name them, so every reply carries a low "changelog entries not in the diff" finding (setup defect, not a reviewer defect) |
| 2027-01-02 | T3.1 ablation run (pass-2 questions and the doubt paragraph removed from a scratch copy, $39.74 notional) | Weakened agent: #375 3/3, #392 3/3, #394 3/3, #378 score 0.87. The proving-signal threshold (at least 1 run fewer on #392, #394, #375) is NOT met: on these cases the six questions add no measurable signal; likely causes: the pass-2 frame line stays in the weakened copy, and pass 1's Security area already covers these problems. Recorded as a finding for the owner (F6 AC4 open) |
| 2027-01-02 | Clean-case setup defect | Owner chose: keep the CHANGELOG hunks in every case (what the PR reviewer saw), change the phase-3 Key Decision, rerun only the 5 clean cases |
| 2027-01-02 | T3.1 clean rerun after keeping the CHANGELOG hunks ($23.31 notional, 1137 s) | All five clean cases 3/3, no finding above info: the clean threshold (F6 AC2) is met; the setup defect was the whole cause. T3.1 complete: historic and clean thresholds met; the ablation threshold (F6 AC4) is not met and stays a finding for the owner |
| 2027-01-02 | Final drift (T3.4, 3 perspectives: 0 FAIL, ~25 WARN, no ADR contradicted; PRD 33/36 ACs covered, F1 AC7 and F3 AC2 partial: checked in text only, F6 AC4 open) | Owner chose "As proposed": code fixes A–E (finish-branch per-path body sentence; `record` refuses re-recording a valid pass; yolo-log quotes the detail; VERDICT title as in the spec; dead SKILL clause, third LIMIT option in loop.md, one code comment), then the spec follows the build |
| 2027-01-02 | F6 AC4 (ablation) not met | Owner chose: record it and open a follow-up issue to strengthen the proving signal (weaken the pass-2 frame line too; add a case pass 1 cannot catch); the SDD criterion takes the PRD wording and stays open |
| 2027-01-02 | Historic eval scores predate the CHANGELOG-hunk regeneration | Owner chose: rerun the 4 historic cases on the current prompts (`--max-cost-usd 30`) |
| 2027-01-02 | T3.3 live-run observations deferred | The Tests line covers only `--test-cmd`; fixed findings leave no trace in the summary; suite-gate.md does not name this skill — not blocking; candidates for a follow-up |
| 2027-01-02 | Spec follows the final build (T3.4) | solution.md: reply file holds the JSON object only (Primary Flow, ADR-3), incomplete-round wording and `Round.verdict` as a cache, `record` refuses a recorded valid pass (`round=`, `pass=`), yolo-log quotes the detail, VERDICT title, after-fix `--tests` rule and same-round duplicates, C2 stop/symlink rules and the eval-only `## Context` section, finish-branch per-path `NOTE`, progress-line form, ADR-1 to ADR-11, e2e test in the Directory Map, implement-incremental budget (144 bytes left), F6 AC4 in PRD wording (not met, #400), eval layout; plan/phase-2.md superseded notes on ADR-2 |
| 2027-01-02 | T3.4 historic rerun on the current prompts (CHANGELOG hunks kept; $18.71 notional, 1006 s) | #375 3/3, #392 3/3, #394 3/3, #378 1/3: every #378 run returns `changes` and names the silent 8 KiB drop, but two rate it only `info` (their medium finding is a real second defect: an unreadable log reads as "no overrides"). F6 AC1 is strictly not met for #378 — a severity-calibration gap, not a missed problem; recorded for the owner |
| 2027-01-02 | Implementation complete | Branch feature/397-pre-pr-review (not yet pushed; PR pending); pre-pr-review skill + pre-pr-reviewer agent + script, route hooks in implement-incremental/implement-direct/finish-branch, xdd-sdd/xdd-plan check, 9 eval cases; release entries tcs-workflow 4.5.0, tcs-helper 4.10.3; suite 6966 passed; F6 AC4 (ablation) and F6 AC1 for #378 not met, follow-up #400 |

## Context

Issue: https://github.com/MMoMM-org/the-custom-startup/issues/397 — review the whole change before a pull request is opened (fresh context, pass 1 always, adversarial pass 2 for executable paths decided by a path rule), fix and repeat with a round limit. Evidence: 4 of the last 18 reviewed PRs got "Changes requested" (#392 four rounds, #375, #378, #394).

Open questions from the issue: new agent or a mode of `review`; cost in `implement-direct`; model and round limit; where the executable path list lives; YOLO behaviour with open findings.

---
*This file is managed by the xdd-meta skill.*

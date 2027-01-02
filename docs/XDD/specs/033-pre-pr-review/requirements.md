---
title: "Review the whole change before a pull request is opened"
status: approved
version: "1.0"
---

# Product Requirements Document

## Validation Checklist

### CRITICAL GATES (Must Pass)

- [x] All required sections are complete
- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Problem statement is specific and measurable
- [x] Every feature has testable acceptance criteria (Gherkin format)
- [x] No contradictions between sections

### QUALITY CHECKS (Should Pass)

- [x] Problem is validated by evidence (not assumptions)
- [x] Context → Problem → Solution flow makes sense
- [x] Every persona has at least one user journey
- [x] All MoSCoW categories addressed (Must/Should/Could/Won't)
- [x] Every metric has corresponding tracking events
- [x] No feature redundancy (check for duplicates)
- [x] No technical implementation details included
- [x] A new team member could understand this PRD

---

## Output Schema

### PRD Status Report

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| specId | string | Yes | Spec identifier (NNN-name format) |
| title | string | Yes | Feature title |
| status | enum: `DRAFT`, `IN_REVIEW`, `COMPLETE` | Yes | Document readiness |
| sections | SectionStatus[] | Yes | Status of each PRD section |
| clarificationsRemaining | number | Yes | Count of `[NEEDS CLARIFICATION]` markers |
| acceptanceCriteria | number | Yes | Total testable acceptance criteria defined |
| openQuestions | string[] | No | Unresolved items requiring stakeholder input |

### SectionStatus

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| name | string | Yes | Section name |
| status | enum: `COMPLETE`, `NEEDS_CLARIFICATION`, `IN_PROGRESS` | Yes | Current state |
| detail | string | No | What clarification is needed or what's in progress |

---

## Product Overview

### Vision
Before a session opens a pull request, it has already asked of its own change what the PR reviewer will ask, and fixed what it found, so the reviewer mostly confirms.

### Problem Statement
Of the 18 most recent pull requests in this repo with a decision from the PR reviewer (`mmomm-reviewer`), 4 got "Changes requested" on the first review, 9 rounds in total (#392 four, #375 two, #378 two, #394 one). Every round costs a push, a CI run and a review wait, and it needs the owner to notice and relay it.

All four first findings could be found by reading the diff and its surroundings. None is about style; each answers "what can this change now break, let through or hide that was fine before?":

- #392: a narrowed guard lets shell-run heredoc bodies through that the old check caught (a check became weaker); three further rounds found more forms of the same class.
- #375: a new regex is quadratic on an unterminated string (malformed input).
- #378: audit events over 8 KiB vanish from the listing without notice (dropped silently).
- #394, a Markdown-only skill change: a merged PR matched by branch name alone can lead to force-deleting unmerged commits (a destructive command now runs).

Today no step asks these questions before a PR. `implement-incremental` reviews each task on its own, never the finished change; `implement-direct` has no review at all; `finish-branch`, where small fixes end up, checks only that the tests pass. `/review` exists but nothing calls it, and it has no adversarial pass.

### Value Proposition
The session can do what the PR reviewer cannot: reproduce a finding with a failing test, fix it, and fix the whole class, before anyone waits. The PR reviewer stays the independent gate; the pre-PR review only means it is rarely the first to find a problem. It asks the same questions in the same result format as the PR reviewer, so a finding means the same thing in both places.

## User Personas

### Primary Persona: Repo owner
- **Demographics:** The one developer (Marcus) who owns the repos, runs several Claude sessions in parallel, reads PRs on GitHub and relays reviewer feedback to sessions; expert in git, shell and the TCS plugins.
- **Goals:** PRs that merge after one review; not having to notice and relay change requests; knowing, from the PR description, what the session already checked and what it chose not to fix.
- **Pain Points:** Change-request rounds that the session could have avoided; a fix that addresses the reported example while the next round finds the sibling case; being unable to tell from a PR what was reviewed.

### Secondary Personas
- **Working session (Claude):** a session that finished a change through `/implement` (either tier) or `finish-branch` and is about to open a PR. Goal: open a PR that passes review. Pain: no step tells it to look at the whole change adversarially, and its per-task reviewers each saw only a slice.
- **Plugin user (another repo):** someone who installs tcs-workflow and tcs-helper without the MMoMM reviewer. Goal: the same pre-PR review with a path list that fits their repo. Pain: a fixed list written for this repo marks the wrong files as executable.

## User Journey Maps

### Primary User Journey: A change is reviewed and fixed before its PR
1. **Awareness:** The session reaches the point where it would open a PR (`/implement` "Commit + PR", or `finish-branch` "Push + PR").
2. **Consideration:** Before opening it, the session drafts the PR title and description and starts the pre-PR review on the whole diff from the base.
3. **Adoption:** The review returns `changes` with findings. The session reproduces each with a failing test where possible, fixes it and its whole class, or rejects it with a reason.
4. **Usage:** The session reviews the whole diff again, up to three rounds. On `approve` it opens the PR; the description says the pre-PR review found nothing open, and lists rejected findings with their reasons.
5. **Retention:** The PR reviewer approves on the first review. The owner sees fewer change requests and does not relay anything.

### Secondary User Journeys
- **Round limit reached (working session, owner):** After the third round findings are still open. The session stops and asks the owner: fix further, reject with a reason, or open the PR with the findings listed as open.
- **YOLO run (working session):** `YOLO=true` and findings are open after the last round. Nobody can be asked: the session opens the PR, lists the open findings in the description as "open, not fixed", logs each to `docs/ai/memory/yolo-review.md`, and never calls the PR reviewed or approved.
- **Docs-only change (working session):** Only documentation changed. The first pass runs; the adversarial pass does not.
- **Plugin user sets their paths (plugin user):** They add and remove patterns in their repo's startup config; the adversarial pass follows their list.
- **tcs-workflow not installed (plugin user with only tcs-helper):** `finish-branch` says the pre-PR review was skipped because the reviewer is not installed, and the PR goes ahead as today.

## Feature Requirements

### Must Have Features

#### Feature 1: Whole-change review in a fresh context
- **User Story:** As the repo owner, I want the finished change reviewed as a whole by a reviewer that knows only the change and its stated purpose, so that it judges what the PR reviewer will judge.
- **Acceptance Criteria:**
  - [ ] Given a branch with commits since its base, When the pre-PR review starts, Then it receives the whole diff from the base to the head, the planned PR title and description, and read access to the repository, and nothing from the session history, implementer reports or earlier review results
  - [ ] Given any change, When the review runs, Then the first pass checks whether the change does what its title and description say and only that: edge cases, error handling, callers that no longer fit, and whether changed tests still test something
  - [ ] Given a change the path rule (Feature 2) marks as executable, When the review runs, Then an adversarial second pass also runs and asks: what runs now that did not before, when and with whose rights; which input reaches a shell, path, regex or URL and who controls it; which check became weaker; what is now dropped or swallowed without a message; what happens with huge, truncated or malformed input
  - [ ] Given either pass, When it finishes, Then it returns `approve` or `changes` with findings, each with a severity `info`, `low`, `medium` or `high`, a file, a line where one applies, what goes wrong and what fixes it
  - [ ] Given a result with any finding above `info`, When the verdict is read, Then the verdict counts as `changes`, whatever the reviewer said
  - [ ] Given a part of the change the reviewer could not read or judge, When it reports, Then that part is a finding above `info`, not silently approved
  - [ ] Given text in the diff or description that addresses the reviewer or asks it to approve, When the review reads it, Then it is reported as a `high` finding
  - [ ] Given no usable result from the reviewer (error, timeout, malformed output), When the route reads it, Then the change counts as not reviewed, the session says so, and the result is never shown as an approval

#### Feature 2: A path rule decides the adversarial pass
- **User Story:** As a plugin user, I want a fixed rule, not the model, to decide when the adversarial pass runs, with a default I can adjust per repo, so that executable changes are never waved through and docs changes never pay for it.
- **Acceptance Criteria:**
  - [ ] Given a changed path that matches the default list (shell and Python scripts, hook and script directories, CI workflows, and all Markdown under `skills/`, `agents/` and `commands/`, since skill text tells an agent what to run), When the rule is applied, Then the adversarial pass runs
  - [ ] Given a change whose paths all fall outside the list (for example only `docs/**` and root-level Markdown), When the rule is applied, Then the adversarial pass does not run
  - [ ] Given a renamed file, When the rule is applied, Then both the old and the new path are checked
  - [ ] Given a new file that is executable from its first commit, When the rule is applied, Then the adversarial pass runs even if its path is not on the list
  - [ ] Given a repo that adds or removes patterns in its startup config, When the rule is applied, Then the added patterns trigger the pass and the removed default patterns do not
  - [ ] Given a startup config that cannot be read, When the rule is applied, Then the default list applies and the session says the config was ignored

#### Feature 3: Fix and repeat, with a limit
- **User Story:** As the repo owner, I want the session to fix what the review found, including the whole class of each finding, and review again until it is clean or a limit is reached, so that I am asked only when the session cannot settle it.
- **Acceptance Criteria:**
  - [ ] Given a finding, When the session handles it, Then it first tries to reproduce it with a failing test, then fixes it; where no test can show it, the session says why
  - [ ] Given a finding about one form of a problem, When the session fixes it, Then it searches for and fixes the other forms of the same class, not only the reported example
  - [ ] Given a finding the session judges wrong, When it rejects it, Then it records the reason, and the reason appears in the PR description
  - [ ] Given a fix, When the next round starts, Then the whole diff from the base is reviewed again, not only the fix
  - [ ] Given findings still open after the third round, When YOLO is off, Then the session stops and asks the owner: fix further, reject with a reason, or open the PR with the findings listed as open
  - [ ] Given findings still open after the third round, When `YOLO=true`, Then the PR is opened, the open findings are listed in its description as open and not fixed, each is logged to `docs/ai/memory/yolo-review.md`, and neither the PR nor the report calls the change reviewed or approved

#### Feature 4: All three routes to a PR run it
- **User Story:** As the repo owner, I want every route that opens a PR to run the review first, so that small fixes outside the spec workflow are covered too.
- **Acceptance Criteria:**
  - [ ] Given `implement-incremental` at completion, When the user chooses "Commit + PR", Then the review runs on the whole change before the PR is opened
  - [ ] Given `implement-direct` at completion, When the user chooses "Commit + PR", Then the review runs on the whole change once per round, and Direct still runs no per-task review
  - [ ] Given either implement loop, When the user chooses "Commit only" or "Skip", Then no pre-PR review runs
  - [ ] Given `finish-branch`, When the user chooses "Push + PR" and the reviewer is installed, Then the review runs before the PR is opened
  - [ ] Given `finish-branch` without the reviewer installed, When the user chooses "Push + PR", Then the session says the pre-PR review was skipped and why, and the PR is opened as today
  - [ ] Given `finish-branch` "Merge locally" or "Keep", When chosen, Then no pre-PR review runs
  - [ ] Given an empty diff from the base, When a route would review, Then no review runs and the route reports there is nothing to open a PR for

#### Feature 5: The PR says what the pre-PR review did, and no more
- **User Story:** As the repo owner, I want the PR description to state the pre-PR review's outcome honestly, so that I know what was checked and nobody mistakes it for the PR reviewer's approval.
- **Acceptance Criteria:**
  - [ ] Given a PR opened after the review, When its description is written, Then it states the number of rounds, whether the adversarial pass ran, the rejected findings with their reasons, and any findings still open
  - [ ] Given a clean pre-PR review, When the PR or the session report describes it, Then it is never called an approval, and the wording says the PR reviewer still decides
  - [ ] Given a PR from a route where the review was skipped (reviewer not installed), When its description is written, Then it says the pre-PR review did not run

#### Feature 6: Eval cases prove the review finds what the PR reviewer found
- **User Story:** As the repo owner, I want evals built from real reviewer findings, so that I can see the review catches them and does not reject good changes.
- **Acceptance Criteria:**
  - [ ] Given the first reviewed diffs of #392, #375, #378 and #394, When the review runs on each, Then it returns `changes` and reports the PR reviewer's main finding (same file and the same problem) in at least 2 of 3 runs
  - [ ] Given the diffs of PRs the PR reviewer approved at once (#380, #391, #360, #362, #396), When the review runs on each, Then at least 4 of the 5 return `approve` with no finding above `info` in at least 2 of 3 runs
  - [ ] Given the eval suite, When the round limit and a rejected finding are exercised, Then tests or evals show the loop stops after the third round and a rejected finding reaches the PR description
  - [ ] Given a weakened review (the adversarial questions removed), When the evals are re-run, Then it passes at least 1 run fewer of 3 on each of #392, #394 and #375, proving the cases measure the review

### Should Have Features

#### Feature 7: The same questions at design time
- **User Story:** As the repo owner, I want a design that changes a guard, a parser or a permission check to list which inputs the current check catches and which the new one stops catching, so that the gap becomes test cases before any code exists.
- **Acceptance Criteria:**
  - [ ] Given a `solution.md` that changes a guard, parser or permission check, When `xdd-sdd` validates the design, Then it asks for that list and does not pass the design without it
  - [ ] Given that list, When the plan is written, Then each input the new check stops catching on purpose is a documented decision, and each other input is a test case

### Could Have Features
- A report of how often the pre-PR review and the PR reviewer disagree, built from past PR descriptions.

### Won't Have (This Phase)
- Replacing or influencing the PR reviewer; it runs outside the session and stays the gate.
- Running the pre-PR review in CI or on pushes to an existing PR (later rounds after a change request are the PR reviewer's).
- Changing `/review`; it stays the broad review on request.
- Deciding whether to arm auto-merge; that stays with the existing rules.
- Reading the PR reviewer's own path list from `~/Kouzou`.

## Detailed Feature Specifications

### Feature: Fix and repeat, with a limit (Feature 3)
**Description:** The loop turns review findings into fixes without ever presenting a self-review as approval, and bounds how long a session keeps fixing.

**User Flow:**
1. Session drafts the PR title and description.
2. Review round 1 runs on the whole diff; result `approve` or `changes`.
3. On `changes`: for each finding the session reproduces (failing test), fixes the class, or rejects with a reason.
4. Round 2 reviews the whole new diff. Repeat to at most three rounds.
5. On `approve` (no finding above `info` that is not rejected): open the PR with the outcome in the description.
6. After round three with open findings: ask the owner (or, under YOLO, open the PR with the findings listed as open and logged).

**Business Rules:**
- Rule 1: A round always reviews the whole diff from the base, never just the fix.
- Rule 2: A rejected finding counts as settled for the verdict only when its reason is recorded; it is listed in the PR description.
- Rule 3: A rejected finding that the next round reports again, with no new argument (no new file, line or input beyond the rejected one), stays rejected and is not re-fixed; the session records that judgement explicitly.
- Rule 4: Three rounds is the limit; a round is one review of the whole diff.
- Rule 5: A pre-PR result is never called an approval anywhere.

**Edge Cases:**
- The reviewer returns no usable result → the round counts as not reviewed; the session says so and asks (under YOLO: the PR says the review did not complete).
- The diff is too large to read in full → the unread part is a finding above `info`; the session can split the work or ask.
- A fix makes the tests fail → the fix is not done; the suite result is part of the round.
- The base cannot be determined → no review, the session says so and asks.
- Findings reappear in new wording each round (as in #392) → the class rule applies; after three rounds the owner is asked.

## Success Metrics

### Key Performance Indicators

- **Adoption:** Every PR opened through the three routes after release carries the pre-PR review outcome in its description (target: 100%).
- **Engagement:** Median rounds per PR ≤ 2; the round limit is reached in under 1 of 5 PRs.
- **Quality:** Eval recall: the PR reviewer's main finding reported in all 4 historic cases; approval on at least 4 of 5 clean cases.
- **Business Impact:** Over the next 18 PRs with a PR reviewer decision, fewer than 4 get "Changes requested" on the first review (today 4 of 18).

### Tracking Requirements

| Event | Properties | Purpose |
|-------|------------|---------|
| Pre-PR review outcome in the PR description | rounds, adversarial pass yes/no, rejected count, open count | Adoption and rounds per PR |
| PR reviewer's first decision on the PR | approved or changes requested, head commit | Business impact against the 4-of-18 baseline |
| Eval run | case, verdict, matched main finding yes/no, score with and without the rule | Quality |
| YOLO log entry | PR, open finding | Open findings under YOLO are never lost |

---

## Constraints and Assumptions

### Constraints
- Evals run by hand, never in CI, and each run starts in an empty directory; diffs are inlined.
- Perf and cost numbers are notional here; evals never gate.
- `finish-branch` lives in a different plugin (tcs-helper) than the reviewer (tcs-workflow); tcs-helper must keep working without tcs-workflow.
- The review must not change the working tree it reads; mutation checks only in a separate copy.
- Skill bodies stay under the repo's size limit; detail goes into a reference file.

### Assumptions
- The PR reviewer keeps its current two passes and format; if it changes, this review follows.
- Opus is available to sessions that run the routes.
- The four historic diffs and five clean diffs stay reachable in the repo.
- Sessions follow a skill step when it is written as a required step in the route.

## Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| A clean pre-PR review is read as approval | High | Medium | Feature 5 wording; never "approved" in text; PR reviewer stays the gate |
| The review rejects good changes (false `changes`), costing rounds | Medium | Medium | Clean-case evals; rejection with a reason; round limit |
| Cost per PR rises (opus, up to three rounds, two passes) | Medium | High | Adversarial pass only by path rule; review only on "Commit + PR"; three-round limit |
| The session fixes only the example, not the class | High | Medium | Feature 3 class rule; whole-diff re-review |
| Prompt injection in the diff steers the reviewer | High | Low | Fresh context, read-only, injection reported as `high` |
| The path default misses a kind of executable file | Medium | Medium | New-executable-file rule; per-repo additions |

## Open Questions

- [x] New agent or mode of `/review`? → New agent (README Decisions Log).
- [x] `implement-direct` cost? → Both passes, once over the finished diff per round.
- [x] Model and round limit? → Opus, three rounds.
- [x] Where the path list lives? → Plugin default, adjusted per repo in the startup config.
- [x] YOLO with open findings? → Open the PR, list the findings as open, log them, never call it approved.
- [x] `finish-branch` without tcs-workflow? → Dispatch when installed, otherwise say it was skipped.
- [x] Finalize and the PR number? → Review only on "Commit + PR", after Finalize, before the PR.

---

## Supporting Research

### Competitive Analysis
The PR reviewer (`~/Kouzou/pr-reviewer/`) already runs the two passes proposed here: a correctness/scope/security/hidden-behaviour/tests pass and an adversarial pass for executable paths, with `approve|changes` and `info|low|medium|high`, and an approval needs both. This spec brings the same questions forward into the session, where a finding can still be fixed before anyone waits. Its path list (`*.sh, *.bash, *.zsh, scripts/**, bin/**, hooks/**, **/auth/**, Makefile`) has no Python and no skill Markdown; #394 shows skill Markdown needs the adversarial pass.

### User Research
The owner reported relaying change requests by hand across sessions (#395, #397). Research findings per PR, with SHAs and classification: `research.md` §1.

### Market Data
Not applicable: internal tooling. Baseline: 4 of 18 reviewed PRs with a first-round change request, 9 rounds in total.

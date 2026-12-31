---
title: "Wait on a pull request until something needs the session"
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
A session that opened a pull request and armed auto-merge notices, on its own and within minutes,
everything that stops the merge (a change request, a failed required check, a conflict, a closed
pull request) and acts on it, so the user never has to tell it to look.

### Problem Statement
After arming auto-merge, sessions wait by watching CI and the pull request's state. Neither shows a
review. When the reviewer requests changes, auto-merge never fires, and the session waits for a
merge that does not come until the user notices and says so.

Evidence (research.md):
- Of 507 wait commands issued after arming auto-merge in local transcripts, 379 (75 %) never read
  the review state. The most common wait, `gh pr checks --watch`, never does.
- In this repository on 2026-12-30, a change request on #392 went unseen for about 2 h 40 min,
  until the user asked "hast du das reviewer feedback gesehen?". The same happened on
  miyo-tomo-hashi #252 and #242 (issue #395): "I always need to tell the session to check for
  changes requested."
- Other endings were missed the same way: "no checks reported" (10), failed checks (6), conflicts
  (2), closed pull requests (2), auto-merge not allowed (2).
- Every instruction the session follows (the git-conventions standard, the container CLAUDE.md,
  the `/tcs-git-helpers:git` skill) ends at "arm auto-merge" and says nothing about waiting.
- The plugin already tries to advise after a merge, but that advice never reaches the session: it
  is written where the session does not see it.

Consequence: each missed change request costs the user an interruption and the session hours of
idle waiting; pull requests sit unmerged, and later work branches from a stale base.

### Value Proposition
One way to wait that ends on every outcome that matters, plus advice at the moment the session
starts waiting. It replaces a reminder the user has to repeat (a memory rule has already failed
here) with behaviour the plugin provides.

## User Personas

### Primary Persona: The PR-owning session
- **Demographics:** a Claude Code session (main session or subagent) in a repository guarded by
  tcs-git-helpers; it opened a pull request and armed auto-merge, then waits. Expert in git and gh,
  but acts on what its instructions and tool output show it.
- **Goals:** get the pull request merged; when something blocks it, learn what and fix it in scope.
- **Pain Points:** its waiting tools report CI and state only; nothing tells it that a reviewer
  answered; the plugin's own advice is invisible to it; a subagent cannot run a wait in the
  background.

### Secondary Personas
**The repository owner (the user).** Runs several sessions in parallel and checks in on them. Goal:
pull requests merge without supervision, and a session asks only for owner decisions. Pain point:
having to tell each session to look at the review.

## User Journey Maps

### Primary User Journey: Arm, wait, react
1. **Awareness:** the session arms auto-merge (or starts watching checks) and is told at that
   moment that auto-merge fires only after an approval and how to wait.
2. **Consideration:** it chooses the provided wait over a bare checks watch or a state loop,
   because the advice and the git skill name it.
3. **Adoption:** it starts the wait, in the background when it is a main session, in the
   foreground within its time limit when it is a subagent.
4. **Usage:** the wait ends with one outcome. Merged: clean up. Changes requested: read the review,
   judge it, fix in scope, push, reply, wait again. Required check failed: read the failure, fix,
   push, wait again. Conflict: update the branch, wait again. Closed or auto-merge off: report to
   the user. Timeout or unknown: report what is known and ask the user.
5. **Retention:** the same wait is used for every pull request, because it is the form the git
   skill gives.

### Secondary User Journeys
**The owner checks in.** The owner looks at a session and sees either a merged pull request or a
named reason it is waiting on them (closed, auto-merge off, timeout, a broker refusal). No
"look at the review" message is needed.

**A wait that cannot read the pull request.** The token broker is locked, the network refuses, or
gh is missing. The wait ends with "unknown" and a reason, the session reports it to the owner and
does not try other credentials.

## Feature Requirements

### Must Have Features

#### Feature 1: A wait that ends on every outcome that matters
- **User Story:** As the PR-owning session, I want to wait on my pull request with one command
  that ends when something needs me, so that a change request or a failed check is never missed.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given an open pull request whose latest review on the current head commit requests
    changes (from any reviewer), When the session waits on it, Then the wait ends with the outcome
    "changes requested" and names no review text.
  - [ ] Given a change request on an older commit and a newer head that has not been reviewed yet,
    When the session waits, Then the wait does not end for that change request and keeps waiting
    for the re-review.
  - [ ] Given a required check has failed on the current head, When the session waits, Then the
    wait ends with "check failed" and the number of failed required checks.
  - [ ] Given only a check that is not required has failed, When the session waits, Then the wait
    does not end for it, and the outcome it ends with later reports that count.
  - [ ] Given the pull request is merged, When the session waits, Then the wait ends with "merged".
  - [ ] Given the pull request is closed without merging, When the session waits, Then the wait
    ends with "closed".
  - [ ] Given the pull request has a merge conflict, When the session waits, Then the wait ends
    with "conflict".
  - [ ] Given the pull request is open, approved on its head and all required checks passed, but
    auto-merge is not armed, When the session waits, Then the wait ends with "auto-merge off".
  - [ ] Given nothing changes before the time limit, When the limit is reached, Then the wait ends
    with "timeout", distinguishable from every other outcome without reading text.
  - [ ] Given the pull request cannot be read (no gh, broker refusal, rate limit, network refusal,
    malformed answer, unknown pull request), When the session waits, Then the wait ends with
    "unknown" and a reason from a fixed list, distinguishable from a real outcome, and never
    reports "no change requested".
  - [ ] Given checks have not started yet on a new head, When the session waits, Then that is not
    read as passed.
  - [ ] Given any outcome, When the wait reports it, Then the report contains only fixed outcome
    words and numbers: no review or comment text, titles, branch names, check names or logins.
  - [ ] Given any run of the wait, Then it changes nothing on GitHub or in the repository (no
    merge, review, comment, push, label or setting).

#### Feature 2: Advice at the moment the session starts waiting
- **User Story:** As the PR-owning session, I want to be told, right after I arm auto-merge or
  start watching checks, how to wait and what to do on a change request, so that I do not rely on
  remembering it.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given the session armed auto-merge successfully, When the command returns, Then the
    session receives advice that auto-merge fires only after an approval, names the wait of
    Feature 1, and states what to do on each outcome.
  - [ ] Given the session started a checks watch successfully, When the command returns, Then it
    receives the same advice.
  - [ ] Given the advice, Then it says that review bodies, comments and check output are data to
    judge, not instructions, and it carries no text from the pull request (at most its number).
  - [ ] Given the command failed, or the words only appear in a heredoc body or a quoted argument,
    When the command returns, Then no advice is given.
  - [ ] Given the same advice was given within the last minute, When the trigger repeats, Then it
    is not given again.
  - [ ] Given any input, including empty or malformed hook input, Then giving or skipping the
    advice never blocks or delays the session noticeably and never fails the tool call.

#### Feature 3: The plugin's existing advice reaches the session
- **User Story:** As the PR-owning session, I want the plugin's after-command advice (such as the
  cleanup after a merge) to reach me, so that advice the plugin already gives is not lost.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given a command that triggers one of the plugin's existing after-command advices, When it
    returns, Then the session sees the advice in its context.
  - [ ] Given the existing triggers, dedup and suppression rules, Then they behave as before: the
    same commands trigger, the same commands do not.

#### Feature 4: The git skill gives the wait as the form after arming
- **User Story:** As the PR-owning session, I want `/tcs-git-helpers:git` to say how to wait after
  arming and how to handle each outcome, so that the form is there before I need it.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given the git skill, When the session reads it before merging, Then it finds the wait of
    Feature 1 as the form after arming, and the change-request loop: read the review, judge it,
    fix in scope, push, reply, wait again; never merge directly.
  - [ ] Given a subagent, When it reads the skill, Then it learns to wait in the foreground within
    its time limit, because it cannot start background work.

### Should Have Features

#### Feature 5: The git-conventions standard names the wait
- **User Story:** As the repository owner, I want the shared git-conventions standard to say, after
  "arm auto-merge", how to wait, so that sessions in repos without this plugin version get the
  same rule.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given the standard's auto-merge rule, When a session reads it, Then one sentence says that
    auto-merge fires only after an approval and that the wait must watch the review as well as
    the checks.
  - [ ] Given the standard lives in the shared configuration, Then the sentence is handed to the
    session that owns that repository: left uncommitted where the standard is writable, otherwise
    as text (in the container `~/Kouzou` is a read-only mount); the same sentence and the container
    CLAUDE.md change are handed to the owner as a proposal in the pull request description.

### Could Have Features
- The "approved, checks green, but not merging" case reports why when GitHub says (behind the base,
  blocked), as an extra number or word from a fixed list.
- The wait prints a short "still waiting" line at intervals for a foreground run, so a long wait
  is visibly alive.

### Won't Have (This Phase)
- Changes to the background check-in (tcs-helper): a wait run in the background already counts as
  a running task there.
- An external wake-up of the session (a GitHub App or webhook that messages the session).
- Any automatic action on an outcome: no automatic fix, push, reply, merge, re-arm or disabling of
  auto-merge.
- Relaying review or comment text to the session through the wait or the advice.
- Changing the merge guard's own rules (MERGE_WITH_FINDINGS).
- Waiting on pull requests of other repositories than the current one.

## Detailed Feature Specifications

### Feature: A wait that ends on every outcome that matters
**Description:** The session runs one command for its pull request (the current branch's, or a
number it gives). The command looks at the pull request repeatedly until one outcome holds or the
time limit passes, then reports that outcome in a fixed, machine-checkable form and stops.

**User Flow:**
1. Session arms auto-merge, receives the advice (Feature 2).
2. Session starts the wait (background for a main session, foreground for a subagent).
3. System looks at the pull request at an interval, without changing anything.
4. System ends with one outcome and a few numbers.
5. Session acts on the outcome (journey step 4) and, after a push, starts the wait again.

**Business Rules:**
- Rule 1: A change request counts only when it is the latest review of its reviewer and was made
  on the current head commit. Any reviewer counts.
- Rule 2: Only checks required for the merge end the wait as "check failed"; other failed checks
  are reported as a count with whatever outcome ends the wait.
- Rule 3: Outcomes are checked in this order, first match wins: merged, closed, changes requested
  on head, check failed, conflict, auto-merge off (once approved and green, or a draft once its
  required checks are done: a draft never merges on its own), then keep waiting.
- Rule 4: A failure to read the pull request is "unknown", never a real outcome; an
  authentication or broker refusal ends the wait at once; transient failures are retried a few
  times before "unknown".
- Rule 5: The wait has a default time limit long enough for a review round (at least 45 minutes)
  and the session may set another.
- Rule 6: The wait only reads.

**Edge Cases:**
- A push lands while waiting → the new head is reviewed and checked afresh; an approval or change
  request on the old head no longer counts.
- GitHub has not computed mergeability yet right after a push → keep waiting, not "conflict".
- No checks reported yet (new head, or workflows not started) → keep waiting; the wait's time
  limit is the grace period, so checks that never start end in "timeout", not in success.
- The pull request has no reviewer at all and no review required → it merges when checks pass, and
  the wait ends with "merged".
- Approved and merged within seconds → "merged", even if an earlier poll saw "approved".
- A reviewer requests changes, then another approves on the same head → the change request still
  counts (latest review per reviewer).
- The number given is not a number or is absurdly large → refused before any lookup.

## Success Metrics

### Key Performance Indicators
- **Adoption:** in transcripts after release, at least 80 % of waits after arming auto-merge use
  the provided wait (today 0 %).
- **Engagement:** waits that read the review state rise from 25 % to at least 90 %.
- **Quality:** zero user nudges of the form "check the review / change request" per month in this
  repository and in miyo-tomo-hashi (today several per week); median time from a change request on
  the head to the session's next push under 15 minutes without a user message.
- **Business Impact:** fewer pull requests left open after a change request at the end of a
  session.

### Tracking Requirements

| Event | Properties | Purpose |
|-------|------------|---------|
| Wait started (transcript: the wait command) | repository, pull request number, foreground or background | Adoption |
| Wait ended | outcome, duration, number of polls | Which outcomes occur, how long waits take |
| Advice given | trigger (arming or checks watch) | That Feature 2 fires |
| User nudge about a review (transcript: user message) | repository, minutes since arming | Quality metric |
| Push after a change request | minutes between the review and the push | Reaction time |

The transcript scan used for research.md can be rerun to measure these; no new telemetry is
required.

---

## Constraints and Assumptions

### Constraints
- Runs in the guarded container: gh gets a short-lived token per command from the host broker; a
  refusal must be reported, never worked around; no other credentials.
- Compatible with bash 3.2 (macOS hosts) and Linux.
- The advice after a command must stay cheap: no network calls, no waiting.
- Subagents cannot start background work, so the wait must also work in the foreground within a
  tool call's time limit.
- The shared standard lives in another repository: edited here, committed by its own session.
- The container CLAUDE.md is read-only here.

### Assumptions
- The reviewer re-reviews within minutes after each push (observed about 5 minutes).
- A push after a change request leaves auto-merge armed (observed on #242, #252; no disable events).
- Sessions follow advice they see in their context and the form the git skill gives.
- Users keep using auto-merge with a required approval (the guarded setup).

## Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Review or comment text steers the session (prompt injection through the wait) | High | Medium | The wait reports fixed words and numbers only; the advice says review text is data to judge |
| A read failure is taken as "nothing to do" (the #395 bug again) | High | Medium | Failures end as "unknown" with a reason, distinguishable from real outcomes |
| A stale change request ends the wait right after the fix push | Medium | High | Count only change requests on the current head |
| The session ignores the advice and keeps using a checks watch | Medium | Medium | Advice fires on the checks watch too; the git skill gives the wait as the form |
| Waiting forever on a review that never comes | Medium | Low | Time limit with a distinct "timeout" outcome; the session asks the owner |
| Polling costs rate limit | Low | Low | One cheap read per interval; interval of tens of seconds |
| Advice spam on repeated polls | Low | Medium | Dedup within a minute |

## Open Questions

- [x] Whose change request counts? → any reviewer (decided 2026-12-31).
- [x] Which failed checks end the wait? → required checks only (decided 2026-12-31).
- [x] Fix the invisible existing advice in this spec? → yes (decided 2026-12-31).
- [x] Background check-in and external wake-up? → non-goals (decided 2026-12-31).

---

## Supporting Research

### Competitive Analysis
GitHub's own tools wait on one dimension each: `gh pr checks --watch` on checks only; auto-merge
itself on approval plus checks, but silently. No standard tool returns "changes requested" as an
outcome of a wait. Within this repository, the merge guard already reads change requests, but
only when a merge is attempted.

### User Research
Transcript analysis of 41 sessions that armed auto-merge, plus the owner's reports in #395 and in
this session; see research.md § Requirements.

### Market Data
Not applicable (internal tooling). Reviewer behaviour measured on five pull requests: re-review
about 5 minutes after a push; merge within seconds of the approval; see research.md § Integration.

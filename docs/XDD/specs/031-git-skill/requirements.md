---
title: "Git skill: hook-compliant git commands on the first try"
status: complete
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
An agent working in a repository guarded by tcs-git-helpers writes git and `gh` commands that the guards accept on the first try, and when a guard does refuse, the refusal tells it exactly what to do instead.

### Problem Statement
The tcs-git-helpers guards refuse risky git commands and explain why. Agents learn the rules only by being refused: 785 refusals in the recorded session history across all repos; the ten most frequent rules alone produced 406 since 2026-10-30. The top three account for 282 of those 406: SANDBOX_CHAINED_GIT 150, BRANCH_FROM_UNFINISHED 74, FORCE_BRANCH_DELETE 58. A refusal typically costs one or two extra attempts: for SANDBOX_CHAINED_GIT (157 refusals all time, 150 of them since 2026-10-30) the agent first drops the pipe, then the leading `cd`, and only the third call succeeds.

Part of the cost is caused by the refusals themselves:
- Every refusal suggests "prefix the command with `CLAUDE_ALLOW_<RULE>=1`". For SANDBOX_CHAINED_GIT that advice is wrong — a prefix is one of the things the rule forbids. 8 refusals already carried such a prefix and still failed.
- The SANDBOX_CHAINED_GIT refusal says "run it alone" but not that the shell must already be in the repository.
- The "override token present but not applied" hint fired 55 times: agents place the override in the wrong position.
- Rule names drift: a reference document names an override variable that does not exist.

Not solving it means a steady tax of wasted calls, context and attention in every session — and partially executed commands, when an agent tries workarounds.

### Value Proposition
The agent finds the right form of a command before running it, in one short place, with the rule that would otherwise refuse it. Refusals that still happen point to that place and give rule-specific advice that works. A test keeps the guidance and the guards in step, so the guidance cannot quietly go stale the way the reference documents already have.

## User Personas

### Primary Persona: Main-session agent
- **Demographics:** Claude in the user's interactive Claude Code session, in any repository with tcs-git-helpers enabled; expert at git, unaware of this repository's guard rules until refused.
- **Goals:** Branch, commit, push, open and merge pull requests, and clean up branches without interruption.
- **Pain Points:** Learns each rule by being refused; refusal advice is generic and sometimes wrong for the rule that fired; has to guess the correct form and retry.

### Secondary Personas

#### Subagent
- **Demographics:** A subagent dispatched by the main session (implementer, general-purpose); receives the same guards but not the main session's startup context; its shell working directory does not carry over between calls.
- **Goals:** Finish its delegated task, including commits and pushes, without the main session's help.
- **Pain Points:** Cannot `cd` once and rely on it; hits SANDBOX_CHAINED_GIT whenever it prefixes `cd <path> &&`; has no one to ask.

#### Plugin maintainer
- **Demographics:** The human owner of tcs-git-helpers (or an agent working on the plugin), who adds or changes guard rules.
- **Goals:** Change a rule once and have every piece of guidance follow.
- **Pain Points:** Rule names and messages are copied by hand into several documents and drift without anyone noticing.

## User Journey Maps

### Primary User Journey: Agent ships a change
1. **Awareness:** The agent is about to commit, push, branch, merge or delete a branch.
2. **Consideration:** It can write the command from general git knowledge, or check this repository's rules first.
3. **Adoption:** The skill's description matches the action words it is working with (commit, push, branch, merge, pull request, rebase, stash, reset, worktree), so it loads the skill.
4. **Usage:** It looks up the action, sees which rule applies and the compliant form, and runs that form.
5. **Retention:** The next refusal it meets names the skill, so it returns to the skill instead of guessing.

### Secondary User Journeys

#### Recovery after a refusal (main session or subagent)
1. A command is refused.
2. The refusal names the rule, gives advice that is correct for that rule — including where an override may or may not be used, and what working directory is required — and names the skill.
3. The agent issues a compliant command on the next try.

#### Subagent pushes from a fresh shell
1. A subagent needs to push a new branch with upstream tracking.
2. The skill tells it that this command must run alone, from a shell already in the repository, and how to get there when its working directory resets.
3. The push succeeds on the first or second call, never the third.

#### Maintainer changes a rule
1. The maintainer adds, renames or removes a guard rule.
2. The plugin's test suite fails until the skill describes exactly the current set of rules and override names.
3. The guidance ships in step with the rule.

## Feature Requirements

### Must Have Features

#### Feature 1: Git skill with a rule-by-action guide
- **User Story:** As an agent about to run a git or `gh` command, I want one short guide that maps each common action to the rule that guards it and the form that passes, so that my first attempt is accepted.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given the plugin is enabled, When the agent's task involves committing, pushing, branching, merging, opening a pull request, rebasing, stashing, resetting, deleting a branch or leaving a worktree, Then the skill's description names that action in words an agent uses for it
  - [ ] Given the skill is loaded, When the agent looks up an action, Then it finds the guarding rule, the reason in one line, and a command form that the guard accepts
  - [ ] Given the skill is loaded, When the agent reads it, Then every rule the Claude-side guards can emit appears with its compliant alternative, and the git-side refusals (protected-branch commit, commit message format, push to a closed pull request, mixed hook commit, secret-shaped files) appear with theirs
  - [ ] Given an action needs an override, When the agent reads its entry, Then the entry states where the override token must go and whether the action can be overridden at all in the same call
  - [ ] Given the agent works in a fresh shell (a subagent), When it reads the entry for a command that must run alone, Then the entry says how to reach the repository's directory without chaining
  - [ ] Given a topic is covered in depth by an existing reference document, When the skill covers it, Then it links to that document instead of repeating it
  - [ ] Given the agent did not load the skill before a refused command, When it reads the refusal, Then the refusal leads it to the skill (see Feature 2)
  - [ ] Given the skill is added, When the plugin's README and changelog are read, Then both list it

#### Feature 2: Rule-specific refusal messages
- **User Story:** As an agent whose command was refused, I want the refusal to give advice that is correct for the rule that fired and to point me to the skill, so that my next attempt passes.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given any Claude-side guard refuses a tool call (a git or `gh` command, an edit on the default branch, an edit to git internals, leaving a worktree), When the agent reads the refusal, Then it names the skill
  - [ ] Given SANDBOX_CHAINED_GIT refuses a command, When the agent reads the refusal, Then it says a prefix keeps the command sandboxed, limits the override to sessions that run unsandboxed, and says the command must run alone from a shell already in the repository
  - [ ] Given a refused command carries an override token in a position that is not honoured, When the agent reads the refusal, Then it states the position that is honoured
  - [ ] Given a refusal matches several rules, When the agent reads it, Then the advice for each rule is still correct for that rule (no generic advice contradicting a rule-specific one)
  - [ ] Given a refusal message is changed, When the existing guard tests run, Then the decision (refuse, ask, allow) for every command in the test corpus is unchanged

#### Feature 3: Drift guard between guards and guidance
- **User Story:** As the plugin maintainer, I want the test suite to fail when the skill or the reference documents disagree with the rules the guards actually emit, so that guidance never silently goes stale.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given a guard emits a rule that the skill does not describe, When the plugin tests run, Then a test fails and names the missing rule
  - [ ] Given the skill or a reference document names a rule or an override variable that no guard emits or honours, When the plugin tests run, Then a test fails and names it
  - [ ] Given skill and guards agree, When the plugin tests run, Then the drift test passes
  - [ ] Given this spec ships, When the drift test first runs, Then the existing drift (the wrong override name in the stale-branch-cleanup reference) is already corrected

### Should Have Features

None this phase. The sibling-skill fix (finish-branch, git-worktree) moved to its own issue, #384.

### Could Have Features

#### Feature 4: Refusals cite the rule's own reference
- **User Story:** As an agent reading a refusal, I want it to cite the reference document for the rule that fired rather than a fixed set of three documents, so that I read the relevant one.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given a rule has a reference document, When that rule refuses a command, Then the refusal cites that document
  - [ ] Given none of the rules that refused a command has a reference document, When the refusal is shown, Then it cites the three default references (the skill is already named on its first line)

### Won't Have (This Phase)
- Changing what the guards decide: no rule is added, removed, loosened or tightened.
- Resolving the clash between the override prefix and SANDBOX_CHAINED_GIT in the guard logic (making these commands overridable in one call). Follow-up issue.
- A startup-context line announcing the skill (user decision: costs context every session and does not reach subagents).
- Changing the git-side hook messages (`.githooks/`), which ship as a versioned bundle to other repositories.
- A trigger evaluation that measures how often the description fires.
- A permanent log of refusals.
- Aligning finish-branch and git-worktree (tcs-helper) with the guards: separate fix, #384.

## Detailed Feature Specifications

### Feature: Rule-specific refusal messages (Feature 2)
**Description:** Today every refusal ends with the same generic override advice and three fixed reference links, whatever rule fired. After this change each refusal keeps its decision but gives advice that is true for the rule that fired, and always names the skill as the place to look before the next attempt.

**User Flow:**
1. Agent issues a git or `gh` command.
2. A guard refuses it and returns the rule name, the reason, the rule-specific advice, and the skill's name.
3. Agent issues the compliant form.

**Business Rules:**
- Rule 1: A refusal never suggests a remedy that the same refusal's rule forbids.
- Rule 2: When the rule cannot be overridden in the same call, the refusal says so and gives the sequence that works (for example: meet the precondition, then run the command alone).
- Rule 3: Every Claude-side refusal names the skill exactly once.
- Rule 4: The message may grow, but the existing cap on refusal length still holds; the skill pointer survives truncation.
- Rule 5: A message change never changes a decision.

**Edge Cases:**
- Several rules match one command → Expected: each rule's advice is shown; the generic override line appears only for rules where it is correct.
- An override token is present but misplaced → Expected: the refusal states where it must go.
- The command is refused while the guard skips during a rebase or merge → Expected: not applicable, the guard does not refuse then; no change.
- The skill is not installed (old plugin version mixed with new guard) → Expected: not possible, both ship in the same plugin.

## Success Metrics

### Key Performance Indicators

Baseline: refusals per rule from session transcripts for the 60 days before release (since 2026-10-30: 406 for the ten most frequent rules).

- **Adoption:** The skill is loaded in at least half of the sessions that make a refusal-guarded git call (pushes, branch creation, merges, branch deletion) within 30 days of release.
- **Engagement:** After a refusal, the agent's next call is compliant in at least 80% of cases (today two retries are typical for SANDBOX_CHAINED_GIT).
- **Quality:** Refusals per 30 days for the top three rules (SANDBOX_CHAINED_GIT, BRANCH_FROM_UNFINISHED, FORCE_BRANCH_DELETE) drop by at least 50% against the baseline rate; refusals carrying a prefix override under SANDBOX_CHAINED_GIT drop to zero; the drift test fails zero times on main.
- **Business Impact:** Fewer wasted tool calls and less context spent on retries in every TCS-guarded repository; no partially executed git commands from workaround attempts.

### Tracking Requirements

| Event | Properties | Purpose |
|-------|------------|---------|
| Guard refusal (from session transcripts) | rule name(s), date, repository, main session or subagent, command | Refusal rate per rule against baseline |
| Next call after a refusal | compliant yes/no, attempts until success | Engagement KPI |
| Skill load (observability log, kind skill) | session, date, repository | Adoption KPI |
| Drift test result (CI) | pass/fail, names of missing or unknown rules | Quality KPI |

---

## Constraints and Assumptions

### Constraints
- The skill must stay short: the repository declined always-loaded material in main and agent contexts (`docs/ai/memory/declined.md`, 2026-09-05). It loads on demand only.
- The guards stay the enforcement; the skill only prevents refusals (deny-with-reason is the accepted model, `declined.md` 2026-10-28).
- Versions are set by the release workflow, not by hand.
- No change to `.githooks/` templates (versioned bundle in other repositories).

### Assumptions
- Agents load a skill when its description names the action they are about to take; this is expected to under-trigger, which the refusal pointer compensates for.
- Subagents can load plugin skills by description even though they do not receive the main session's startup context.
- Session transcripts remain available for measuring refusals before and after release.

## Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Description does not trigger before the command | Medium | High | Refusal names the skill (second try); action words in the description; measure adoption |
| Skill and guards drift apart | High | Medium | Drift test (Feature 3) fails the build |
| Skill grows into a copy of the reference documents | Medium | Medium | Link to references instead of restating; size budget checked at skill audit |
| Message change alters a guard decision | High | Low | Existing decision corpus must pass unchanged (Feature 2, last criterion) |
| Longer messages get truncated and lose the advice | Medium | Low | Skill pointer and rule advice survive the existing length cap (Business Rule 4) |

## Open Questions

- [x] Scope: skill plus rule-specific messages, drift test and reference fix — decided 2026-12-29.
- [x] Activation: description with action words plus pointer in every refusal; no startup line — decided 2026-12-29.
- [x] Sibling skills finish-branch and git-worktree (second plugin): separate issue #384 — decided 2026-12-29.

---

## Supporting Research

### Competitive Analysis
Not applicable: an internal plugin. The comparable mechanism inside the repository is the reference documents the guards already cite; they explain failures in depth but are read only after a refusal, and one has drifted from the code.

### User Research
Session transcripts across all repositories (see `research.md`): 785 unique refusals; top rules and typical retry sequences; 55 misplaced overrides; 8 prefix overrides refused by SANDBOX_CHAINED_GIT; 7 calls hit both BRANCH_FROM_UNFINISHED and SANDBOX_CHAINED_GIT; 100 of 157 SANDBOX_CHAINED_GIT refusals began with `cd <path> &&`.

### Market Data
Not applicable.

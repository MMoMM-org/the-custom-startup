---
title: "Compaction checkpoint hooks for context-bridge"
status: draft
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
Every compaction in an opted-in repository leaves a short, structured session checkpoint behind, so that a later `/clear` or a new session picks up where the work stopped, without the user having to run `/context-bridge` first.

### Problem Statement
The context-bridge skill writes a checkpoint (`.claude/.session-checkpoint.md`) only when the user runs it before `/clear` or `/compact`. Compaction also happens without the user:

- **Auto-compaction** when the conversation reaches the auto-compact window.
- **Idle compaction**, on by default: after about an hour without a request, once the context holds 200,000 tokens or more.

Neither writes a checkpoint today. The compaction summary keeps the state inside the running conversation, but it is gone after a `/clear` or a new session. The user then has to rebuild where they were from git, the issue tracker and memory files: the "where did we leave off" question at the start of a session. A checkpoint covers 0 of the compactions the user did not trigger. Issue #319 asked for an automatic checkpoint; a skill cannot start `/compact` or `/clear` itself, so the checkpoint has to come from the compaction events.

### Value Proposition
- **Coverage without discipline.** Automatic, idle and manual compactions all leave a checkpoint, including the ones while the user is away.
- **No model cost and no guessing.** The checkpoint is a section Claude already writes as part of the compaction summary; nothing re-reads the transcript.
- **Small and private by default.** Only the checkpoint section is kept, not the whole summary, and only in a path git ignores.
- **The deliberate checkpoint still wins.** A checkpoint the user wrote with `/context-bridge` is never replaced by an automatic one.

## User Personas

### Primary Persona: TCS developer in long Claude Code sessions
- **Demographics:** Software developer or plugin author, 25-60, expert with Claude Code and git; runs several sessions across repositories, often for hours, and steps away mid-session.
- **Goals:** Resume work after a break, a `/clear` or a terminal restart without re-deriving the branch, the spec in flight, open todos, decisions and the next step.
- **Pain Points:** Forgets to run `/context-bridge` before an automatic or idle compaction; after a `/clear` or a new session, the state the summary held is lost; recovering it costs several tool calls and sometimes a wrong guess.

### Secondary Personas
None. The repository owner who opts a repository in is the same developer; no other user type touches these checkpoints.

## User Journey Maps

### Primary User Journey: Resume after an unattended compaction
1. **Awareness:** The developer returns to a session or opens a new one and needs to know where the work stopped.
2. **Consideration:** Today they would scroll back, read git and issues, or ask Claude to reconstruct the state.
3. **Adoption:** They switch the checkpoint on once per repository (or globally) in the TCS configuration.
4. **Usage:** While they are away, an idle or automatic compaction runs; the summary ends with a session checkpoint, which is saved. Later they run `/clear`, or close the terminal and start a new session within three days; the checkpoint is restored into the fresh context.
5. **Retention:** Every compaction keeps doing this without any action from them.

### Secondary User Journeys
- **Deliberate checkpoint, then compaction.** The developer runs `/context-bridge`, then `/compact`. The skill's checkpoint is the one restored; the automatic one does not replace it.
- **Repository not set up for it.** The repository's ignore rules do not cover the checkpoint path. No checkpoint is written, and the developer can find out why.
- **Stale checkpoint.** The developer returns after more than three days. The old automatic checkpoint is not restored, so outdated state is not presented as current.

## Feature Requirements

### Must Have Features

#### Feature 1: Per-repository opt-in
- **User Story:** As a TCS developer, I want to switch automatic compaction checkpoints on per repository (or for all repositories), so that the summaries of repositories I did not opt in stay unchanged.
- **Acceptance Criteria:**
  - [ ] Given no TCS configuration enables the checkpoint, When a compaction runs, Then the summary gets no checkpoint instructions And no checkpoint file is written
  - [ ] Given the global TCS configuration enables it And the repository configuration does not mention it, When a compaction runs, Then the checkpoint behaviour is on
  - [ ] Given the global configuration enables it And the repository configuration disables it, When a compaction runs, Then the checkpoint behaviour is off
  - [ ] Given a TCS configuration file that cannot be read or parsed, When a compaction runs, Then the checkpoint behaviour is off And compaction proceeds normally

#### Feature 2: Checkpoint section in the compaction summary
- **User Story:** As a TCS developer, I want every compaction summary in an opted-in repository to end with a session checkpoint section, so that the state I need to resume is always captured in a fixed shape.
- **Acceptance Criteria:**
  - [ ] Given the checkpoint is on, When a manual `/compact` runs, Then the summary ends with a section headed `## Session checkpoint` listing branch, spec and phase in flight, open todos verbatim, decisions with their reasons, active files, and the single next step
  - [ ] Given the checkpoint is on, When an automatic or idle compaction runs, Then the summary ends with the same section
  - [ ] Given the checkpoint is on And the user passes their own instructions to `/compact`, When the compaction runs, Then the user's instructions stay in effect And the summary also ends with the checkpoint section
  - [ ] Given an item has no content (no spec in flight, no open todos), When the section is written, Then that item says so explicitly instead of being left out

#### Feature 3: Checkpoint saved after compaction
- **User Story:** As a TCS developer, I want the checkpoint section saved to the context-bridge checkpoint file after each compaction, so that it survives a `/clear` or the end of the session.
- **Acceptance Criteria:**
  - [ ] Given the checkpoint is on And the summary contains the checkpoint section, When the compaction completes, Then the checkpoint file holds that section, a creation time, the current branch, and a marker that it was written automatically
  - [ ] Given the checkpoint is on And the summary lacks the checkpoint section, When the compaction completes, Then the checkpoint file holds the full summary with the same metadata And notes that the section was missing
  - [ ] Given the content to save is longer than what a restore can show in full, When the checkpoint is written, Then it is shortened to fit And says that it was shortened
  - [ ] Given an earlier automatic checkpoint exists, When a later compaction completes, Then the newer checkpoint replaces it
  - [ ] Given the checkpoint is on, When the compaction completes, Then no part of the summary outside the checkpoint section is written to disk (except in the missing-section fallback above)

#### Feature 4: The deliberate checkpoint takes precedence
- **User Story:** As a TCS developer, I want a checkpoint I wrote with `/context-bridge` to be kept until it is restored, so that an automatic checkpoint never replaces my deliberate one.
- **Acceptance Criteria:**
  - [ ] Given a checkpoint written by `/context-bridge` that has not been restored yet, When a compaction completes, Then that checkpoint is left unchanged, whatever its age, And no automatic checkpoint is written
  - [ ] Given a checkpoint file without a writer marker (written by an earlier version), When a compaction completes, Then it is treated as written by `/context-bridge`
  - [ ] Given the `/context-bridge` checkpoint was restored earlier, When a later compaction completes, Then an automatic checkpoint is written

#### Feature 5: Write only where git ignores the checkpoint
- **User Story:** As a TCS developer, I want automatic checkpoints written only where git ignores them, so that conversation content cannot end up in a commit.
- **Acceptance Criteria:**
  - [ ] Given the repository's ignore rules cover the checkpoint path, When a compaction completes, Then the checkpoint is written
  - [ ] Given the ignore rules do not cover the checkpoint path, When a compaction completes, Then no checkpoint is written And a one-line note says why And the ignore rules are not changed
  - [ ] Given the working directory is not inside a git repository, When a compaction completes, Then no checkpoint is written

#### Feature 6: Restore rules for automatic checkpoints
- **User Story:** As a TCS developer, I want an automatic checkpoint restored after `/clear` and in my next new session, but not right after the compaction that wrote it, so that I get the state once, when it is missing, and never outdated.
- **Acceptance Criteria:**
  - [ ] Given an automatic checkpoint at most 3 days old, When the user runs `/clear`, Then it is restored into the new context And marked as used
  - [ ] Given an automatic checkpoint at most 3 days old, When a new session starts in the repository, Then it is restored And marked as used
  - [ ] Given an automatic checkpoint, When the session continues after a compaction, Then it is not restored (the summary already holds it) And it stays available for a later `/clear` or new session
  - [ ] Given an automatic checkpoint older than 3 days, When a `/clear` or a new session happens, Then it is not restored And it is moved aside so it is not offered again
  - [ ] Given an automatic checkpoint, When a session is resumed or forked, Then it is not restored
  - [ ] Given a `/context-bridge` checkpoint, When `/clear` or a compaction happens, Then it is restored exactly as today

#### Feature 7: Never in the way
- **User Story:** As a TCS developer, I want the checkpoint behaviour never to block or break a compaction or a session start, so that a fault in it costs me at most a missing checkpoint.
- **Acceptance Criteria:**
  - [ ] Given any fault while preparing instructions (bad input, unreadable configuration, missing git), When a compaction runs, Then the compaction proceeds And no error is shown to the user
  - [ ] Given any fault while saving the checkpoint, When a compaction completes, Then no partial or corrupt checkpoint file is left behind And any previous checkpoint is intact
  - [ ] Given any fault while restoring, When a session starts or is cleared, Then the session starts normally
  - [ ] Given a compaction that is recovering from a context-limit error, When the checkpoint behaviour is on, Then the compaction is never blocked by it

### Should Have Features

#### Feature 8: `/context-bridge` replaces an automatic checkpoint without asking
- **User Story:** As a TCS developer, I want `/context-bridge` to replace an automatic checkpoint without its "overwrite a recent checkpoint?" question, so that the question appears only when it protects a checkpoint I wrote myself.
- **Acceptance Criteria:**
  - [ ] Given an automatic checkpoint younger than 5 minutes, When the user runs `/context-bridge`, Then the skill writes its checkpoint without asking
  - [ ] Given a `/context-bridge` checkpoint younger than 5 minutes, When the user runs `/context-bridge` again, Then the skill asks before overwriting, as today

### Could Have Features

#### Feature 9: Ignore rule covers used checkpoints too
- **User Story:** As a TCS developer, I want the ignore rule that `/context-bridge` adds to cover used (renamed) checkpoints as well, so that none of them shows up as an untracked file.
- **Acceptance Criteria:**
  - [ ] Given a repository where `/context-bridge` adds its ignore rule, When checkpoints are later marked as used, Then git ignores those files too

### Won't Have (This Phase)
- Starting `/compact` or `/clear` automatically (not possible from a skill or hook; see #319).
- A checkpoint for `/clear` without a prior compaction (no event exists before a clear).
- Building the checkpoint by reading the transcript or running a model separately.
- Encrypting the checkpoint file.
- Restoring an automatic checkpoint directly after the compaction that wrote it.
- Editing the repository's ignore rules automatically.
- A configurable age limit (fixed at 3 days for this phase).

## Detailed Feature Specifications

### Feature: Restore rules for automatic checkpoints (Feature 6), with precedence (Feature 4)
**Description:** One checkpoint file per repository can be written by two writers: the user via `/context-bridge`, or the compaction events. Each writer's checkpoint follows its own restore rules, and the deliberate one always wins.

**User Flow:**
1. User works in an opted-in repository; an idle compaction runs while they are away.
2. System steers the summary to end with the checkpoint section, then saves that section as an automatic checkpoint (unless an unrestored `/context-bridge` checkpoint exists, or git does not ignore the path).
3. User returns; the conversation continues on the compacted summary. The checkpoint is not restored.
4. User runs `/clear` (or starts a new session within three days).
5. System restores the automatic checkpoint into the new context and marks it as used.

**Business Rules:**
- Rule 1: When a compaction completes and an unrestored `/context-bridge` checkpoint exists, then the automatic checkpoint is not written.
- Rule 2: When the session continues after a compaction, then only a `/context-bridge` checkpoint is restored, never an automatic one.
- Rule 3: When `/clear` runs or a new session starts, then an automatic checkpoint at most 3 days old is restored; an older one is moved aside unrestored.
- Rule 4: When a session is resumed or forked, then no checkpoint is restored (unchanged from today).
- Rule 5: A restored checkpoint is marked as used and never restored twice.
- Rule 6: A checkpoint with no writer marker counts as a `/context-bridge` checkpoint.

**Edge Cases:**
- The save after compaction and the restore after compaction may happen in either order → Expected: in either order, no automatic checkpoint is restored after the compaction, and a `/context-bridge` checkpoint is restored once. (Whether an automatic checkpoint is left over for a later `/clear` may depend on the order.)
- Two sessions in the same repository compact at nearly the same time → Expected: the file holds one complete checkpoint, never a mix of two.
- The checkpoint's creation time cannot be read → Expected: treated as older than 3 days and not restored.
- The summary is empty → Expected: no checkpoint is written.

## Success Metrics

### Key Performance Indicators

- **Adoption:** TCS's own repositories (this one plus the MiYo repositories that install tcs-helper) opted in within two weeks of release.
- **Engagement:** In opted-in repositories, at least 95% of compactions end with a saved automatic checkpoint or a recorded reason for skipping (skill precedence, not ignored).
- **Quality:** 0 compactions blocked or failed by the feature; at least 90% of automatic checkpoints come from the checkpoint section rather than the full-summary fallback.
- **Business Impact:** At least 80% of restore decisions on `/clear` or session start where an automatic checkpoint is present end in `restored` (not `expired`), measured from the outcome log over the first month.

### Tracking Requirements

| Event | Properties | Purpose |
|-------|------------|---------|
| Checkpoint save outcome (once per compaction) | outcome: written / written-fallback / skipped-skill-precedence / skipped-not-ignored / skipped-no-repo / skipped-empty / skipped-off / failed; trigger: manual or auto; shortened: yes/no (for written and written-fallback) | Engagement and quality KPIs |
| Checkpoint restore outcome (once per `/clear` or session start with a checkpoint present) | outcome: restored / expired / skipped-after-compaction / skipped-source; writer; age | Business impact and stale-restore checks |

---

## Constraints and Assumptions

### Constraints
- Ships in the tcs-helper plugin and follows its release path (merge to main, automatic version bump).
- Must run on the Python versions tcs-helper already supports and on macOS and Linux.
- What the compaction events can do is set by Claude Code: instructions to the summary are capped at 10,000 characters, context injected at session start is shown in full only up to 10,000 characters, and the order of the save and the post-compaction restore is not documented.
- The existing `/context-bridge` flow and its restore behaviour must keep working unchanged (Feature 6, last criterion).
- User-facing docs (tcs-helper README hook table, plugin reference, context-bridge skill) are updated with the feature.

### Assumptions
- Claude follows the summary instructions reliably; the #319 spike showed an exact match in one manual compaction, and the fallback covers the cases where it does not.
- Automatic and idle compactions fire the same events as a manual one, as the Claude Code docs state; the spike tested only manual.
- Opted-in repositories ignore `.claude/` contents or can add a rule; TCS repositories already ignore `.claude/*`.
- One developer per repository checkout; checkpoints are not shared between people.

## Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| The feature blocks a compaction that recovers from a context-limit error, failing the user's request | High | Low | Feature 7: never block, any fault means "no checkpoint"; pinned by acceptance tests |
| The checkpoint carries sensitive conversation content (a pasted secret) | Medium | Low | Only the checkpoint section is stored; written only where git ignores it (Feature 5); opt-in only |
| An outdated checkpoint is restored and presented as current | Medium | Medium | 3-day limit; never restored after the compaction that wrote it; used checkpoints are not restored again |
| The summary drops or reshapes the checkpoint section | Low | Medium | Full-summary fallback (Feature 3); fallback share tracked as a quality KPI |
| The automatic checkpoint replaces a deliberate one | Medium | Low | Feature 4: an unrestored `/context-bridge` checkpoint always wins |
| Changed summaries surprise users of other repositories | Medium | Low | Off by default; per-repository switch (Feature 1) |

## Open Questions

- [x] How is the feature switched on? → TCS configuration, repository over global, off by default (decided 2026-11-30).
- [x] What happens to an unrestored `/context-bridge` checkpoint? → It always wins (decided 2026-11-30).
- [x] When is an automatic checkpoint restored? → `/clear` and new session, at most 3 days old, never after the compaction (decided 2026-11-30).
- [x] What if git does not ignore the path? → Skip with a note, never edit ignore rules (decided 2026-11-30).

---

## Supporting Research

### Competitive Analysis
Claude Code's own guidance re-injects context after compaction with a SessionStart hook on the `compact` source (hooks guide, "re-inject context after compaction"). That covers the running conversation only; nothing in Claude Code keeps compaction state across a `/clear` or a new session. TCS's existing `/context-bridge` does, but only on request.

### User Research
- Issue #319 and its comments: the original request (`--auto` for context-bridge), why a skill cannot start `/compact`, the reopening because compaction also runs unattended, and the benefits/drawbacks analysis.
- Spike (#319 comment of 2026-11-30, CLI 2.1.332): with PreCompact instructions the summary ended with exactly the requested section, all six items correct; without them the default summary kept the same facts, spread over its standard sections. The save event receives the full summary (about 3.5-4 KB in the spike).
- Recurring session-start question "where did we leave off" in this repository, answered today by reconstructing state from git, issues and memory files.

### Market Data
Not applicable: internal developer tooling, single-developer adoption.

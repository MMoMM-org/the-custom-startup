---
title: "Background check-in observability"
status: complete
version: "1.1"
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
The owner can read from the observability report how background check-ins and the subagent guard behave in real sessions, instead of relying on memory of individual incidents.

### Problem Statement
Spec 029 (#366) shipped background check-ins: when the main session ends a turn while background work is still running, a Stop hook holds the turn once and has Claude schedule a check-in, backing off up to a 240-minute cap; a PreToolUse guard refuses background Bash calls inside subagents. Its success metrics ask whether arming happens, how often work outlives the 240-minute window, and how often subagents try to background commands. Spec 029 deferred the recording (Feature 8, ADR-8, #369), so today these metrics rest on the owner's own observation: nothing records an arm, a cap, a window's end or a refusal, and the observability report has nothing to show. The denials report even counts the guard's refusal as an unattributed hook denial, because it does not recognise its text. Without records the owner cannot tell whether the feature works across parallel sessions and repositories, or tune the interval from evidence.

### Value Proposition
The records go where the owner already looks: the existing observability recording, switched on per repository, and its report. No new switch, file or tool. The records carry counts and fixed words only, never command or task text, so turning recording on stays as safe as it is today. When recording is off, nothing changes, not even the cost of a Bash call.

## User Personas

### Primary Persona: The owner tuning background check-ins
- **Demographics:** Solo developer and maintainer of the TCS plugins; expert user of Claude Code; runs long agentic sessions (`/implement`, `/xdd`), often several in parallel, across repositories.
- **Goals:** See whether check-ins arm when work runs in the background, how long background work typically runs, how often the 240-minute cap is hit, and how often subagents try to background commands; tune `bg_checkin_minutes` and the brief rules from that evidence.
- **Pain Points:** Spec 029's metrics can only be judged from memory of single incidents; the observability report is silent about check-ins; the denials report lists the guard's refusal as unattributed.

### Secondary Personas
None. The main-session Claude and its subagents trigger the events but do not read them; no other person reads the observability data of the owner's machine.

## User Journey Maps

### Primary User Journey: Reviewing check-in behaviour
1. **Awareness:** After a few days of long sessions the owner wants to know whether check-ins fire as intended, or wonders whether the default interval suits their work.
2. **Consideration:** Without this feature the only options are reading session transcripts by hand or relying on memory.
3. **Adoption:** Recording is already on in the repositories the owner observes (observability-setup); nothing else to switch on.
4. **Usage:** The owner runs the observability report and reads the "Background check-ins" section: arms per step, cap hits, window ends with typical and longest duration, guard refusals per caller kind. In the denials report the guard's refusals appear under their own name.
5. **Retention:** The section updates with every report run; after a change to the interval or the brief rules the owner compares the numbers again.

### Secondary User Journeys
**Checking that recording stays harmless.** The owner switches recording on in a new repository and keeps working. Hooks decide exactly as before, no command or task text appears in the records, and with recording off a Bash call costs what it cost before.

## Feature Requirements

### Must Have Features

#### Feature 1: Record a check-in being armed
- **User Story:** As the owner, I want a record each time a stop is held and a check-in is scheduled, so that I can see that arming happens, at which step, and what was running.
- **Acceptance Criteria:**
  - [ ] AC-1.1: Given recording is on and background work is running, When a stop is held and a check-in is scheduled, Then exactly one `armed` record is written with the step (1 for the first check-in of a window), the scheduled interval in minutes, and the number of running tasks of kind shell, of kind subagent and of any other kind.
  - [ ] AC-1.2: Given the interval was shortened to fit the 240-minute cap, When the stop is held, Then the record carries the shortened interval, not the nominal one.
  - [ ] AC-1.3: Given a stop is not held (a check-in is still pending, a non-interactive session, check-ins switched off, cron disabled, another wake-up due within the interval, or the check-in state could not be saved), When the turn ends, Then no `armed` record is written.

#### Feature 2: Record the cap being reached
- **User Story:** As the owner, I want a record when a window reaches the 240-minute cap, so that I can see how often background work outlives the check-ins.
- **Acceptance Criteria:**
  - [ ] AC-2.1: Given recording is on and an armed window has reached 240 minutes, When the stop hook asks Claude for its one final status at the cap, Then exactly one `capped` record is written with the number of tasks still running and the window's length in minutes.
  - [ ] AC-2.2: Given a window was already capped, When later stops arrive while work still runs, Then no further `capped` record is written for that window.

#### Feature 3: Record a window's end
- **User Story:** As the owner, I want a record when a check-in window closes, so that I can see how long background work typically keeps a window open and how far the back-off went.
- **Acceptance Criteria:**
  - [ ] AC-3.1: Given recording is on and a window is open, When a stop arrives with no background work running and the closed state is saved, Then exactly one `window_end` record is written with the last step reached, the window's length in minutes and whether the window was capped.
  - [ ] AC-3.2: Given the session is non-interactive or cron is disabled, When it closes a window left open by earlier stops, Then the `window_end` record is written as well.
  - [ ] AC-3.3: Given the closed state cannot be saved, When the stop arrives, Then no `window_end` record is written, so a failing disk does not produce one record per idle stop.
  - [ ] AC-3.4: Given the window's start is unknown, When the window ends, Then the record omits the length instead of writing a wrong one.
  - [ ] AC-3.5: Given no window is open, When a stop arrives with nothing running, Then no record is written.

#### Feature 4: Record a guard refusal
- **User Story:** As the owner, I want a record each time the subagent guard refuses a background Bash call, so that I can see how often and which kinds of subagents try it.
- **Acceptance Criteria:**
  - [ ] AC-4.1: Given recording is on, When the guard refuses a subagent's background Bash call, Then exactly one `guard_refused` record is written with the caller kind (the subagent type).
  - [ ] AC-4.2: Given the caller carries no subagent type (for example an in-process teammate), or one that is not a plain name of at most 64 letters, digits and `_:.-`, When the guard refuses, Then the caller kind is recorded as `unknown`.
  - [ ] AC-4.3: Given the owner allowed background calls for the session (`CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1`), When a subagent starts one, Then no record is written.
  - [ ] AC-4.4: Given a command or other free text in the call contains text shaped like a subagent type, When the guard refuses, Then the recorded caller kind is the caller's real type, not that text.

#### Feature 5: Recording stays opt-in, safe and private
- **User Story:** As the owner, I want these records to follow the rules of the existing recording, so that switching recording on changes nothing about how the hooks behave and exposes nothing new.
- **Acceptance Criteria:**
  - [ ] AC-5.1: Given recording is off, When any of the events above occurs, Then nothing is written, and the guard costs a Bash call exactly what it costs today.
  - [ ] AC-5.2: Given recording is on, When a record is written, Then it lands in the repository's existing observability records, alongside the other records of that repository, with the same rotation and size rules (those rules come from the existing recorder and are covered by its own tests).
  - [ ] AC-5.3: Given any of the events above, When its record is written, Then it contains no command, description, prompt or cron text, no task, cron or agent ids and no paths; only counts, minutes, steps, yes/no and the caller kind, plus the session and repository name every record carries.
  - [ ] AC-5.4: Given recording fails (the recorder is missing, the data directory is unwritable, or the write takes longer than 2 seconds), When a hook decides, Then its decision and output are exactly what they would be with recording off: the same hold, final report or refusal text, no extra output, and the hook still ends normally; a slow write delays the end of the hook by at most the hook's own time limit.
  - [ ] AC-5.5: Given recording is switched on the usual way (observability-setup), When the hooks run in a real interactive session, Then the records appear; this is verified once in a real run before the feature is considered done.

### Should Have Features

#### Feature 6: Report section for background check-ins
- **User Story:** As the owner, I want the observability report to summarise these records, so that I do not have to count them by hand.
- **Acceptance Criteria:**
  - [ ] AC-6.1: Given records of these events exist, When the owner runs the observability report, Then a "Background check-ins" section shows arms per step, the number of cap hits, the number of window ends with their typical (median) and longest duration, and guard refusals per caller kind.
  - [ ] AC-6.2: Given no such records exist in the period, When the report runs, Then the section says none were recorded, like the report's other sections.
  - [ ] AC-6.3: Given a capped window later ends, When the report counts cap hits, Then that window counts once, not twice.
  - [ ] AC-6.4: Given the report shows window durations and refusals, When the owner reads them, Then the section says that a duration is the time to the first stop with nothing running (not the end of the work) and that refusals are not counted while background calls are allowed for the session.
  - [ ] AC-6.5: Given older records were rotated away, When a window end has no matching arm in the period, Then it is still counted as a window end and the report does not fail.

#### Feature 7: Guard refusals named in the denials report
- **User Story:** As the owner, I want the denials report to name the guard's refusals, so that they do not hide among unattributed denials.
- **Acceptance Criteria:**
  - [ ] AC-7.1: Given a session transcript contains the guard's refusal, When the owner runs the denials report, Then the refusal is counted under the subagent background guard, not as an unattributed denial.
  - [ ] AC-7.2: Given the guard's refusal text changes, When the tests run, Then a test fails until the denials report recognises the new text.

### Could Have Features
None. The candidates raised during the brainstorm are listed under Won't Have.

### Won't Have (This Phase)
- A record when a check-in fires: the step sequence of `armed` records shows it (owner decision). Assumption: the harness honours a hold.
- A record when the owner's override lets a subagent's background call through: spec 029 leaves the override unaudited on purpose; the owner sets it for the whole session (owner decision).
- A new switch, file or tool for these records; recording follows the existing observability switch.
- Hashing or pseudonymising session ids; records carry the same session field as every other observability record.
- Teammates in their own sessions and background commands in PowerShell, which spec 029 does not watch.

## Detailed Feature Specifications

### Feature: Record a window's end (Feature 3)
**Description:** A check-in window opens at the first held stop and stays open while background work runs. It ends at the first stop with nothing running. Its record carries the furthest step and the window's length, which the report summarises.

**User Flow:**
1. Claude starts background work and ends its turn; the stop is held and a check-in is scheduled (window opens; an `armed` record, step 1).
2. Check-ins fire and the work continues; each held stop adds an `armed` record with the next step.
3. The work finishes; Claude reports and ends its turn with nothing running.
4. The system closes the window, saves that, and writes one `window_end` record.

**Business Rules:**
- Rule 1: A window end is recorded once per window, only after the closed state was saved.
- Rule 2: It is recorded in every session that closes a window, interactive or not.
- Rule 3: The length is the time from the window's first hold to the stop that closed it, in whole minutes; when the start is unknown the length is left out.
- Rule 4: `capped` is yes when the window reached the cap before it ended.

**Edge Cases:**
- The session quits while work runs → no window end is recorded; a resumed session may later close the window and report a long length (documented in the report, AC-6.4).
- The window was capped → the window end says so and the report does not count a second cap hit (AC-6.3).
- The disk fails when the window closes → no record; the next idle stop tries again (AC-3.3).
- Rotation removed the window's `armed` records → the window end still counts (AC-6.5).

## Success Metrics

### Key Performance Indicators

- **Adoption:** Records appear in every repository where recording is on and check-ins arm, with no setup step beyond observability-setup.
- **Engagement (qualitative, not measured):** The owner reads the "Background check-ins" section after changing the interval or the brief rules.
- **Quality:** Zero records containing command, task or prompt text, ids or paths; zero changes to a hook decision caused by recording; a guard with recording off keeps its single external call.
- **Business Impact:** Spec 029's metrics (arming happens; share of windows reaching the cap; subagent background attempts) become measurable from records instead of memory.

### Tracking Requirements

| Event | Properties | Purpose |
|-------|------------|---------|
| `armed` | step, interval minutes, running tasks by kind (shell, subagent, other) | Confirms arming happens, how often and how far the back-off goes |
| `capped` | tasks still running, window minutes | Shows how often work outlives the 240-minute window |
| `window_end` | last step, window minutes, capped yes/no | Shows how long background work typically keeps a window open |
| `guard_refused` | caller kind (subagent type or `unknown`) | Shows how often, and which, subagents try to background commands |

---

## Constraints and Assumptions

### Constraints
- Recording is opt-in through the existing observability switch; with it off, nothing is written and nothing costs more.
- The guard runs on every Bash call in every session; its cost with recording off must not grow (spec 029 CON-6).
- Records follow the existing recording's privacy rules: names, counts and fixed words only (spec 018 and 021).
- A recording failure must never change a hook's decision or output (the existing recorder's fail-open rule).
- Must work with the bash 3.2 that ships with macOS.

### Assumptions
- Plugin-registered hooks see the observability switch the owner sets through observability-setup; this is unproven and is checked in a real run first (AC-5.5).
- The harness honours a hold, so the step sequence stands in for a "check-in fired" record.
- `background_tasks` entries keep their `type` field (observed: shell, subagent).
- The owner keeps the default observability rotation; older records may be rotated away.

## Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Plugin hooks do not see the observability switch, so nothing is ever recorded while all tests pass | High | Medium | Verify in a real run before building the emitters (AC-5.5); the design chooses a fallback if they do not |
| Records land under a different repository name than the repository's other records (subdirectory or worktree), so the report never sees them | Medium | Medium | Records go to the same repository's records as the others (AC-5.2); covered by a test from a subdirectory |
| A free-text field leaks into a record | High | Low | Only counts and fixed words are written; the caller kind is allow-listed; a test with command and description text in the input (AC-5.3, AC-4.2) |
| Recording slows or breaks the guard | Medium | Low | Off: no extra work (AC-5.1); on: only on the refusal path; failure leaves the refusal unchanged (AC-5.4) |
| Window lengths are inflated by idle time or resumed sessions | Low | Medium | The report says what the length measures (AC-6.4) |

## Open Questions

- [x] Should a "check-in fired" event be recorded? No, inferred from the step sequence (owner, 2026-12-27).
- [x] Should a window's end be recorded? Yes (owner, 2026-12-27), also in non-interactive and cron-disabled sessions (owner, 2026-12-28).
- [x] Should override use be recorded? No (owner, 2026-12-27).
- [x] Report section and denials row in scope? Yes, both (owner, 2026-12-27).

---

## Supporting Research

### Competitive Analysis
Not applicable: an internal plugin feature. The comparison is with the existing recorder, which this feature extends rather than replaces.

### User Research
The owner's report in #366 (background work finishing unnoticed) and spec 029's success metrics and tracking table (requirements.md, Success Metrics) define what must be measurable. Research in this session: spec 029 Feature 8 and ADR-8; the existing recorder (one switch, one writer, report sections keyed by record kind, privacy drop list); the guard's single-call budget pinned by tests; the denials report not recognising the guard's text. A gap review of the design (2026-12-28) added the save-before-record rule for window ends, the caller-kind allow-list and the real-run check of the switch.

### Market Data
Not applicable.

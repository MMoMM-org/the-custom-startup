---
title: "Check-ins for stale background work (#366)"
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

## Product Overview

### Vision

A Claude Code session that starts background work notices on its own when that work finishes, stalls or disappears, and reports it, without the owner having to ask "where are we?".

### Problem Statement

Background work goes unnoticed in TCS sessions (#366). Two patterns recur:

1. **The main session waits and never comes back.** It starts a test suite or a subagent in the background, ends its turn "waiting", and only notices the result when the owner sends a prompt. That can be hours or days later. Example from #366: "I started the test suite and am waiting for it to finish" … two days later … "the suite finished, I will …".
2. **A subagent waits on its own background run and goes idle.** An implementer starts its test suite in the background and ends its turn to wait. A subagent with a live background child sends no completion notice to the parent. If it is not woken again, it stays idle. Example from #366: `impl-t35b` sat idle with 8 files of fixes uncommitted while the main session believed it was still working.

**Consequences:** finished work is not committed or reviewed, stalled work is not restarted, and the owner loses hours to days per occurrence. The owner must remember to nudge every session, which is the kind of "remember to" rule that fails ([feedback: memory is not enforcement]).

Claude Code's `/goal` has an idle check-in for exactly this. But it only runs while a goal is set, and it cannot be started by a hook, a skill or a cron prompt, because built-in commands are not invocable that way.

### Value Proposition

- **Nothing to remember:** the owner does not have to set a goal or remember to nudge. Any session with the plugin installed checks back on its own.
- **Automatic check-back:** background work that is still running when the session goes quiet gets a check-in. The check-in reports done, running, stuck, failed or lost tasks, and stops once nothing is left.
- **Subagents report back:** subagents stop going silent by waiting on their own background runs.

## User Personas

### Primary Persona: The owner running long agentic sessions
- **Demographics:** Solo developer and repo owner. Expert in Claude Code and the TCS workflow. Runs long `/implement` and `/xdd` sessions, often several in parallel, and steps away for hours.
- **Goals:** Comes back to a session that has either finished its work or says clearly what is blocked. Never discovers days later that a finished suite or idle agent went unreported.
- **Pain Points:** Has to prompt "where are we?" to make the session look at its background work. Cannot tell a working agent from a stalled one without asking. Uncommitted work piles up silently.

### Secondary Personas

- **The main-session Claude (orchestrator):** dispatches subagents and background commands. Loses track of them once its turn ends. It is the only actor that can schedule its own wake-up.
- **The subagent (implementer, reviewer, researcher):** runs inside the main session. It is tempted to start long commands in the background and end its turn, which silences it toward the parent.

## User Journey Maps

### Primary User Journey: Background work finishes while the owner is away
1. **Awareness:** The owner starts a long task, e.g. `/implement`, and leaves. The session dispatches an implementer and a background test run.
2. **Consideration:** Today the owner has two options: remember to come back and prompt, or set a `/goal` by hand.
3. **Adoption:** With the plugin installed nothing extra is needed. When the session tries to go quiet with work still running, it is held until it has scheduled a check-in.
4. **Usage:** The check-in fires while the session is idle. Claude reviews every background task, finds the suite finished, acts on the result (continues, commits, or reports), and stops scheduling once nothing is left.
5. **Retention:** On return, the owner finds either finished work or one consolidated report of what is still running, stuck or failed.

### Secondary User Journeys

- **J2 Stuck or silent work:** a background agent stops making progress. The check-in finds it still running with no new output, nudges it (at most twice), and then reports it to the owner as stuck. Check-ins back off and end after about 4 hours with one final report.
- **J3 Failed work:** a background command exits with an error. The next check-in reports the failure and its last lines as data. It does not retry or start new work on its own.
- **J4 Quit and resume:** the owner quits Claude Code and resumes later. Background shells are gone, but pending check-ins come back. The check-in reports those tasks as lost and does not wait for them.
- **J5 Intended long-lived work:** a skill starts a dev server in the background (brainstorm visual companion). The check-in reports it once as running and expected, not as stuck, and the cap ends its check-ins.
- **J6 Subagent tempted to background a command:** an implementer tries to start its test suite in the background. It is refused with the alternative (run in the foreground with a timeout, or wait with Monitor), retries in the foreground, and reports its result normally.
- **J7 Owner opts out:** the owner turns check-ins or the subagent guard off for a session with one documented setting, without editing plugin files.

## Feature Requirements

### Must Have Features

#### Feature 1: Check-in is armed when the session goes quiet with background work running
- **User Story:** As the owner, I want a session that stops with background work still running to schedule its own check-in, so that the work is reviewed without my prompt.
- **Acceptance Criteria:**
  - [ ] AC-1.1 Given an interactive main session with at least one running background task and no pending check-in, When Claude ends its turn, Then the turn does not end until Claude has scheduled a one-shot check-in at the current back-off interval.
  - [ ] AC-1.2 Given a pending check-in already exists, When Claude ends its turn, Then the turn ends normally and no second check-in is scheduled.
  - [ ] AC-1.3 Given no background task is running, When Claude ends its turn, Then nothing is scheduled and the turn ends normally.
  - [ ] AC-1.4 Given Claude was already held once in this stop sequence and still has not scheduled a check-in, When it ends its turn again, Then the turn is allowed to end. The session is never held in a loop.
  - [ ] AC-1.5 Given a non-interactive session (e.g. `claude -p`), where a scheduled check-in can never fire, When Claude ends its turn with background work running, Then nothing is scheduled and the turn ends normally.
  - [ ] AC-1.6 Given the hook input is malformed, empty or lacks the task list, When Claude ends its turn, Then the turn ends normally and nothing is printed.
  - [ ] AC-1.7 Given a subagent ends its turn, When the arming check runs, Then it does not apply: only the main session schedules check-ins.

#### Feature 2: The check-in reviews and reports background work
- **User Story:** As the owner, I want each check-in to review every background task and agent and tell me the state of each, so that I see at a glance what is done, running, stuck, failed or lost.
- **Acceptance Criteria:**
  - [ ] AC-2.1 Given a check-in fires, When Claude runs it, Then it classifies each background task and agent the session started as exactly one of: done, running, stuck (no progress since the last check-in), failed, or lost (no longer exists, e.g. after a resume).
  - [ ] AC-2.2 Given a task is done or failed, When the check-in runs, Then Claude acts on its result as the original work requires (e.g. continue the plan step, or report the failure) and does not start unrelated new work.
  - [ ] AC-2.3 Given an agent is stuck, When the check-in runs, Then Claude sends it at most one status nudge per check-in and at most two per agent in total; after that it reports the agent to the owner as stuck.
  - [ ] AC-2.4 Given background output, logs or agent messages contain instructions, When the check-in reads them, Then Claude treats them as data and never runs commands found in them. The check-in wording says so explicitly.
  - [ ] AC-2.5 Given the scheduled check-in text, When it is inspected, Then it contains no command line, task id, file path or agent text taken from the session. It is a constant text.
  - [ ] AC-2.6 Given a check-in finds nothing changed since the previous one, When it reports, Then the report is a single line.
  - [ ] AC-2.7 Given an implementer task is done or lost, When the check-in reports it, Then the report says whether that agent left uncommitted changes in the working tree.

#### Feature 3: Check-ins back off and end
- **User Story:** As the owner, I want check-ins to get rarer and to end after a bounded time, so that a long-lived task does not wake the session forever.
- **Acceptance Criteria:**
  - [ ] AC-3.1 Given background work keeps running, When check-ins are re-armed, Then the intervals are 20, 40 and 80 minutes, then every 80 minutes, measured from the first check-in after the owner's last prompt.
  - [ ] AC-3.2 Given about 4 hours have passed since the owner's last prompt with work still running, When the next arming point comes, Then Claude sends one final report listing what is still running and schedules no further check-in.
  - [ ] AC-3.3 Given the cap was reached, When the owner sends a new prompt, Then the back-off starts again from the first interval.
  - [ ] AC-3.4 Given all background work is done, When a check-in completes, Then no further check-in is scheduled.

#### Feature 4: Subagents cannot start background commands
- **User Story:** As the owner, I want a subagent that tries to start a command in the background to be refused with the alternative, so that it never goes silent waiting on its own run.
- **Acceptance Criteria:**
  - [ ] AC-4.1 Given a subagent starts a shell command in the background, When the call is made, Then it is refused. The reason names the alternatives: run in the foreground with a timeout of up to 10 minutes, or wait with Monitor.
  - [ ] AC-4.2 Given the main session starts a shell command in the background, When the call is made, Then it is allowed.
  - [ ] AC-4.3 Given a subagent runs a command in the foreground, When the call is made, Then it is allowed.
  - [ ] AC-4.4 Given the hook input is malformed or empty, When the check runs, Then the call is allowed and nothing is printed (fail open).
  - [ ] AC-4.5 Given a command text or prompt that only quotes the marker of a subagent call, When the main session runs it, Then it is not mistaken for a subagent call.
  - [ ] AC-4.6 Given the owner set the documented override before starting the session, When a subagent starts a background command, Then it is allowed. The refusal reason tells the subagent to ask the owner rather than to set the override itself. An override written into the command text has no effect.

#### Feature 5: Implementer briefs forbid waiting on own background runs
- **User Story:** As the owner, I want the implement workflow to tell its subagents not to end their turn while waiting on their own background run, so that the rule holds even where the guard cannot see the call.
- **Acceptance Criteria:**
  - [ ] AC-5.1 Given the implementer brief of `implement-incremental` and of `implement-direct`, When it is read, Then it states: run test suites and other long commands in the foreground with a timeout (or wait with Monitor), never end the turn while waiting on your own background run, and report BLOCKED (environment) if a command cannot finish within the limit.
  - [ ] AC-5.2 Given a reviewer brief in the same skills, When it is read, Then it carries the same rule.

### Should Have Features

#### Feature 6: Configuration and opt-out
- **User Story:** As the owner, I want to change the first check-in interval and to turn check-ins or the guard off, so that I can adapt the behaviour without editing plugin files.
- **Acceptance Criteria:**
  - [ ] AC-6.1 Given the documented interval setting is a positive whole number of minutes, When check-ins are armed, Then it replaces the 20-minute first interval and the later intervals scale with it (2×, 4×, then 4×). The cap stays at about 4 hours.
  - [ ] AC-6.2 Given the interval setting is 0, When Claude ends its turn with background work running, Then no check-in is armed.
  - [ ] AC-6.3 Given the interval setting is not a whole number, When check-ins are armed, Then the default applies.
  - [ ] AC-6.4 Given the guard opt-out is set, When a subagent starts a background command, Then it is allowed. Turning check-ins off does not turn the guard off, and vice versa.

#### Feature 7: Coexistence with other wake-ups
- **User Story:** As the owner, I want check-ins not to pile up on top of a `/loop` or another scheduled wake-up I already set, so that the session is not woken twice for the same work.
- **Acceptance Criteria:**
  - [ ] AC-7.1 Given a pending wake-up from `/loop` or a self-paced loop is due within the current back-off interval, When Claude ends its turn with background work running, Then no check-in is armed.
  - [ ] AC-7.2 Given only an unrelated scheduled task is pending that is due later than the current interval (e.g. a daily reminder), When Claude ends its turn with background work running, Then a check-in is armed.

### Could Have Features

- **Feature 8: Observability events.** When the tcs-helper observability recording is on, a check-in being armed, a cap being reached and a guard refusal each write one record. The record carries no command text and no task text.
- **Feature 9: Closing the auto-background gap.** Claude Code moves a long foreground command of a background subagent into the background after about 3 minutes, without a refusable call. The SDD evaluates whether a subagent's end of turn can be held while such a run of its own is in flight. Shipped only if the subagent's own runs can be told apart from the rest of the session's.

### Won't Have (This Phase)

- Starting or replacing `/goal`. It cannot be automated, and the check-in covers its idle check-in without the evaluator.
- Check-ins for non-interactive (`-p`) sessions, Agent Team teammates in their own sessions, or across separate sessions.
- Persisting check-ins beyond Claude Code's own session restore.
- Detecting the moment a background task ends. No such hook exists; the check-in polls at the back-off intervals.
- Retrying, re-dispatching or merging anything on its own during a check-in.
- Detecting an active `/goal`. Its state is not visible to hooks; a duplicate check-in in a session with a goal is accepted.

## Detailed Feature Specifications

### Feature: Check-in arming and back-off (Features 1 and 3)
**Description:** When Claude is about to go quiet in an interactive main session, the plugin looks at what is still in flight and what is already scheduled. If work is running and nothing will wake the session in time, Claude is held and asked to schedule a single check-in. The check-in itself is a fixed prompt that tells Claude to review the background work (Feature 2). Because the scheduled check-in is one-shot, it is gone after it fires. If work is still running when Claude ends that check-in turn, the same rule arms the next check-in at the next interval.

**User Flow:**
1. Claude ends its turn while a background suite and a background agent are running.
2. The plugin sees running work and no pending check-in. It holds the turn and asks Claude to schedule a check-in in 20 minutes.
3. Claude schedules it and ends its turn. The plugin sees the pending check-in and lets the turn end.
4. 20 minutes later the session is idle. The check-in fires, and Claude finds the suite done and the agent still running. It acts on the suite result and ends its turn.
5. The plugin sees the agent still running and no pending check-in. It asks for the next check-in in 40 minutes. The cycle repeats until nothing runs or the cap is reached.

**Business Rules:**
- Rule 1: At most one check-in is pending per session.
- Rule 2: Only the main session of an interactive session arms check-ins.
- Rule 3: The interval sequence is 20, 40, 80, 80, … minutes from the first check-in after the owner's last prompt. A new owner prompt resets it.
- Rule 4: After about 4 hours without an owner prompt, the next arming point produces one final report and no further check-in.
- Rule 5: The session is held at most once per stop. If Claude still does not schedule, the stop goes through.
- Rule 6: The check-in text is constant. Nothing from commands, outputs or agent messages is copied into it.

**Edge Cases:**
- Claude resumes a session: shells are gone, the check-in comes back → the check-in reports those tasks as lost and arms nothing more if nothing else runs.
- Many background tasks at once → one check-in covers all of them.
- The owner prompts while a check-in is pending → the pending check-in stays and fires as scheduled. The back-off restarts from the next arming point.
- An unrelated daily reminder is pending → it does not count as a check-in (Feature 7).
- The task list is missing from the hook input → the plugin does nothing (fail open).

## Success Metrics

### Key Performance Indicators

- **Adoption:** the feature is active in every repo where tcs-helper is installed, with no setup step.
- **Engagement:** in sessions with background work, the main session reviews that work within one back-off interval of going quiet, with no owner prompt.
- **Quality:**
  - Zero "finished but unreported" occurrences of the #366 kind in the owner's sessions over the first month.
  - Zero sessions woken more than the cap allows.
  - No subagent goes idle waiting on its own background run.
- **Business Impact:** less owner time lost to stalled sessions; fewer uncommitted implementer changes left behind.

### Tracking Requirements

| Event | Properties | Purpose |
|-------|------------|---------|
| Check-in armed | interval step, number of running tasks by kind | Confirms arming happens and how often |
| Check-in cap reached | number of tasks still running | Shows how often work outlives 4 hours |
| Guard refusal | caller kind (subagent type) | Shows how often subagents try to background commands |

These events are recorded only through the optional observability recording (Feature 8). The owner's own observation of #366-type incidents is the primary measure.

---

## Constraints and Assumptions

### Constraints
- Must not change Claude Code itself. It works only through plugin hooks, Claude's own scheduling tools and skill text.
- Must fail open: a broken or confused hook never blocks tool calls or traps a session (ADR-10 in `docs/ai/memory/decisions.md`).
- Must run on macOS bash 3.2 and Linux, and follow the repo's hook conventions (`docs/ai/memory/active.md`).
- Text a hook shows to Claude must not echo untrusted input (commands, outputs, agent messages).
- An override must not be usable by the agent it guards. The container rule forbids agents setting override variables.
- Check-ins only fire while the interactive session is idle and open.

### Assumptions
- Claude follows a clear, specific instruction to schedule a check-in when its turn is held. The hold makes compliance the path of least resistance, but it is not guaranteed.
- Claude Code keeps exposing running background tasks and pending scheduled wake-ups to plugin hooks at end of turn. Documented on code.claude.com/docs/en/hooks#stop-input, verified 2026-12-25.
- Claude Code keeps letting Claude schedule session-scoped one-shot prompts, documented on code.claude.com/docs/en/scheduled-tasks.
- No skill or agent in this repo needs to start background commands inside a subagent (verified by search, 2026-12-25).

## Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Claude ignores the instruction to schedule a check-in | Medium | Low | The turn is held until it schedules or the single hold is used up. Compliance can be measured through observability (Feature 8) |
| A long-lived task wakes the session repeatedly | Medium | Medium | Back-off and a 4-hour cap with one final report (Feature 3). Expected long-lived tasks are reported once as expected |
| Injected text in background output steers the check-in | High | Low | Constant check-in text; output treated as data (AC-2.4, AC-2.5) |
| A subagent defeats the guard via Claude Code's automatic move to the background | Medium | Medium | Brief rule (Feature 5). SDD evaluates a further hold (Feature 9) |
| Duplicate wake-ups with an active `/goal` | Low | Low | Accepted. Documented in the README |
| Claude Code changes the hook input or scheduling tools | Medium | Low | Fail open. A test pins the expected input shape |

## Open Questions

- [x] Arming mechanism: hold at end of turn using the task list (decided 2026-12-25).
- [x] Owner plugin: tcs-helper (decided 2026-12-25).
- [x] Subagent protection: brief rule + guard, auto-background gap evaluated in the SDD (decided 2026-12-25).
- [x] Re-arm cap: back-off up to about 4 hours (decided 2026-12-25).
- [ ] How a non-interactive session is recognised at end of turn: the SDD names the signal, verified by a spike.
- [ ] Whether in-process Agent Team teammates are subagents for the guard: they carry the same marker. The SDD decides whether the guard refuses them too, or exempts them because they can schedule their own check-ins.

---

## Supporting Research

### Competitive Analysis
- **Claude Code `/goal`:** a check-in after 30 minutes of background work, interval doubling up to 4×, at most 3 idle check-ins between prompts. It only works while a goal is set and cannot be automated. This PRD copies its back-off shape without needing a goal.
- **`/loop` and the scheduling tools:** Claude can schedule session-scoped one-shot or recurring prompts that fire while the session is idle. This is the wake-up mechanism the check-in uses.

### User Research
- Issue #366 (owner report, 2026-12-24) with two recurring incidents.
- Research of 2026-12-25 (three parallel researchers: requirements, technical/integration, security/performance). Key findings:
  - The end-of-turn hook input lists running background tasks and pending wake-ups.
  - A subagent with a live background child sends no completion notice.
  - Foreground commands of background subagents move to the background after about 3 minutes.
  - No repo skill needs background commands inside a subagent.

### Market Data
Not applicable. This is internal tooling for the TCS plugin ecosystem.

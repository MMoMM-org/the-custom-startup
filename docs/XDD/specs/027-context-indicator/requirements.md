---
title: "Context indicator that survives AskUserQuestion and the 400K auto-compact default"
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
Whenever a TCS user decides whether to checkpoint and compact, continue, or pause, they see how close the session is to automatic compaction, measured against the limit that actually triggers it.

### Problem Statement
Two Claude Code changes broke the context indicator that TCS users rely on for this decision:

1. **The indicator measures against the wrong limit.** Since Claude Code 2.1.334, sessions on models with a 1M-token context window compact by default near 400K tokens (at about 367K). The status line still reports usage against the full 1M, so it reads about 37% when compaction fires (stated in Claude Code's model-configuration documentation). TCS statusline warnings at 70% and 90% therefore never appear before an automatic compaction. A user who kept 1M per model loses that setting on every new model version, which starts on the 400K default.
2. **The indicator disappears at the decision point.** Claude Code hides the status line while a question dialog (AskUserQuestion) is open. The `/implement` phase-boundary question ("Continue to next phase | Review output | Pause | Address issues") is exactly where a user would checkpoint and compact, and it shows no context information at all.

Consequence: automatic compaction, or idle compaction after about 54 idle minutes on conversations above 200K tokens, arrives without warning. Unless the opt-in compaction checkpoint from #319 is switched on, no deliberate checkpoint exists, and the user loses working state they would have saved with the context bridge.

### Value Proposition
- The number the user sees means "how close am I to compaction", whatever limit their settings or the model default impose.
- The decision point itself carries the number and offers checkpoint-and-compact as a first-class option, so the user no longer has to remember to run the context bridge before answering.
- One source of truth feeds the status line, `/implement`, and the optional nudge, so the three can never disagree.

## User Personas

### Primary Persona: Spec-driven developer
- **Demographics:** Experienced developer, any age; expert Claude Code user; runs multi-phase `/implement` sessions that last hours and routinely exceed 200K tokens; uses TCS plugins (tcs-workflow, tcs-helper) and often the TCS statusline.
- **Goals:** Finish a spec across phases without losing working state; compact at a phase boundary of their choosing instead of mid-task.
- **Pain Points:** The status line vanishes in the phase-boundary dialog; the percentage it shows elsewhere no longer predicts compaction; they have to remember to run `/context-bridge` before answering.

### Secondary Personas

#### TCS statusline user on default settings
- **Demographics:** Developer using Claude Code with the TCS statusline installed, default auto-compact settings, not necessarily using `/implement`.
- **Goals:** A glance at the status line tells them when to wrap up or checkpoint.
- **Pain Points:** On a 1M model the bar stays green near 37% and compaction surprises them; the warn and danger colours never show.

## User Journey Maps

### Primary User Journey: Deciding at an /implement phase boundary
1. **Awareness:** A phase finishes; `/implement` asks whether to continue.
2. **Consideration:** The question states the current context use and how close the session is to compaction, for example "Context: 310K of ~367K until auto-compact (84%)".
3. **Adoption:** Close to compaction, they choose "Checkpoint + /compact".
4. **Usage:** The context bridge writes its checkpoint; `/implement` tells them to run `/compact`, then resume with `/implement`, which continues from the plan's phase status.
5. **Retention:** Far from compaction, they choose "Continue" with confidence; the number keeps appearing at every boundary.

### Secondary User Journeys

#### Watching the status line during free-form work (secondary persona)
1. The bar fills relative to the auto-compact limit; at the warn threshold it turns yellow, at danger red.
2. They checkpoint and compact or wrap up before automatic compaction fires.

#### Being nudged outside /implement (primary persona, opt-in)
1. During a long free-form session the context crosses a configured threshold.
2. Claude mentions once, in one sentence, that the session is near auto-compaction and offers the context bridge.
3. No further nudge for that threshold until the next compaction.

#### Recovery: the limit cannot be determined
1. The settings cannot be read, or the session has had no response yet.
2. The status line shows Claude Code's own full-window percentage, as it does today; `/implement` shows "context: unknown" and still offers all options. Nothing fails or blocks.

## Feature Requirements

### Must Have Features

#### Feature 1: Context status for the running session
- **User Story:** As a spec-driven developer, I want one reliable answer to "how many tokens am I using, what limit triggers compaction, and how close am I" so that every TCS surface shows the same, correct number.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given no auto-compact setting and a model with a native 1M window, When the status is requested, Then the effective limit is the 400K default and the status reaches 100% at the point where Claude Code compacts (about 367K tokens), within 2 percentage points
  - [ ] Given a per-model saved limit of 1M for the session's model, When the status is requested, Then the effective limit is 1M and the status reaches 100% at 967K tokens, within 2 percentage points
  - [ ] Given the `CLAUDE_CODE_AUTO_COMPACT_WINDOW` environment variable is set to a usable value, When the status is requested, Then that value wins over every settings-file value
  - [ ] Given a per-model limit and a different all-models limit in the same settings file, When the status is requested, Then the per-model limit wins
  - [ ] Given a model with a 200K window, When the status is requested, Then the effective limit is 200K
  - [ ] Given the status line's session data, When the status is requested from the status line, Then token use is taken from that data
  - [ ] Given only the running session's identity (a `/implement` step or a hook), When the status is requested, Then token use is taken from the session's own record of its latest response, ignoring subagent activity
  - [ ] Given the session compacted and has not answered since, When the status is requested, Then it reports "unknown" rather than the pre-compaction figure
  - [ ] Given unreadable settings, a missing session record, or no response yet, When the status is requested, Then it reports "unknown" and never raises an error or blocks the caller
  - [ ] Given any request, When the status is reported, Then it names where the limit came from (environment, per-model setting, all-models setting, or model default)

#### Feature 2: Status line measured against the auto-compact limit
- **User Story:** As a TCS statusline user, I want the context bar to fill toward the point of automatic compaction so that its warn and danger colours mean "compaction is near".
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given the standard, enhanced, or starship variant on a 1M model with the 400K default, When the session uses about 367K tokens, Then the shown percentage is between 98% and 100%
  - [ ] Given warn 70 and danger 90 configured, When usage crosses 70% and 90% of the auto-compact point, Then the bar turns warn and danger colour respectively
  - [ ] Given the effective limit cannot be determined, When the status line renders, Then it falls back to the full-window percentage and never shows an error
  - [ ] Given the standard variant, When it renders, Then the unexplained fixed buffer it adds today no longer inflates the percentage

#### Feature 3: Context status and checkpoint option at /implement phase boundaries
- **User Story:** As a spec-driven developer, I want the phase-boundary question to show the context status and offer checkpoint-and-compact so that I can decide there without the status line.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given a phase completed in `/implement` (incremental tier), When the phase-boundary question appears, Then its text contains the token use, the auto-compact point, and the percentage
  - [ ] Given the same question, When it appears, Then it offers exactly four options: Continue to next phase, Checkpoint + /compact, Pause, and Review / address issues (reviewing and addressing issues share one option, because the question allows at most four)
  - [ ] Given tcs-helper is installed, When the user chooses "Checkpoint + /compact", Then the context bridge writes its checkpoint and `/implement` stops with the instruction to run `/compact` and then `/implement` to resume
  - [ ] Given tcs-helper is not installed, When the user chooses "Checkpoint + /compact", Then `/implement` stops with the instruction to run `/compact` and resume from the plan's phase status, and writes no checkpoint
  - [ ] Given the status is unknown, When the question appears, Then its text says "context: unknown" and all options remain available
  - [ ] Given the user resumes after compaction, When `/implement` runs, Then it continues with the next pending phase

### Should Have Features

#### Feature 4: One-time nudge near auto-compaction
- **User Story:** As a spec-driven developer working outside `/implement`, I want Claude to mention once that compaction is near so that I can checkpoint in time without my context filling with repeated reminders.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given the nudge is not switched on, When any threshold is crossed, Then nothing is added to the conversation
  - [ ] Given the nudge is switched on with a threshold of 75%, When the context status first reaches 75%, Then Claude receives one sentence naming the status and suggesting the context bridge
  - [ ] Given that nudge was given, When later turns stay above 75%, Then no further nudge for that threshold is given until the session compacts
  - [ ] Given the session compacted, When the status crosses 75% again, Then the nudge is given again
  - [ ] Given the status is unknown or the nudge fails internally, When a turn proceeds, Then the turn is never blocked and nothing is added
  - [ ] Given a subagent's own turns, When they run, Then no nudge is added to the subagent's context

### Could Have Features

#### Feature 5: Limit source shown on request
- **User Story:** As a spec-driven developer, I want to see which setting determined the auto-compact limit so that I can tell why the indicator shows what it shows.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given any session, When the user asks for the context status explicitly, Then the answer shows tokens, limit, percentage, and the limit's source in one line

### Won't Have (This Phase)
- Changing Claude Code's AskUserQuestion dialog or keeping the status line visible during it (Claude Code behaviour, outside TCS control).
- Detecting a limit set with the `--autocompact` launch flag; Claude Code does not expose it. Documented as a known gap.
- Running `/compact` or `/clear` automatically; only the user can.
- A context indicator inside `implement-direct`, which has no phase boundary.
- Context status for subagents.
- Updating copies of statusline scripts that live outside the repository (such as a Docker home copy); their owners update them.
- Changing compaction thresholds or turning idle compaction off on the user's behalf.

## Detailed Feature Specifications

### Feature: Context status for the running session
**Description:** A single TCS capability answers four values for the running main session: tokens currently in context, the effective auto-compact limit, the approximate token count at which compaction fires, and the percentage of that point already used. It also names the source of the limit. The status line asks it with its own session data; `/implement` and the nudge ask it with the session's identity only. All callers receive the same values for the same moment.

**User Flow:**
1. A caller (status line, `/implement`, nudge) requests the status.
2. System determines the session's model and the effective limit from the documented precedence.
3. System determines current token use from the caller's data or the session's latest response.
4. System returns the values, or "unknown" with no error.

**Business Rules:**
- Rule 1: Limit precedence follows Claude Code's documented order: environment variable, then per-model setting, then all-models setting, then the model's default; higher-priority settings scopes win over lower ones.
- Rule 2: Values below Claude Code's minimum (100K) or above the model's context window are treated the way Claude Code treats them (ignored or capped).
- Rule 3: Token use counts input, cache-creation and cache-read tokens of the latest main-session response, the same basis as Claude Code's own percentage.
- Rule 4: A figure from before the latest compaction is never reported as current.
- Rule 5: The percentage is relative to the compaction point, so 100% means "compaction now".
- Rule 6: The capability never blocks or fails its caller; uncertainty is reported as "unknown".

**Edge Cases:**
- Model ID with a date or version suffix, `[1m]` tag or gateway prefix → Expected: matched to the same per-model setting Claude Code would use. Short aliases such as `opus` are not resolved; Claude Code reports full model IDs to the status line and the session record.
- Unrecognised model ID → Expected: limit "unknown" unless an environment or all-models value applies, in every surface alike; the status line then shows Claude Code's full-window percentage.
- Session that Claude Code keeps above 400K on the default (resumed past 400K, a very large system prompt, scheduled or self-hosted runs) → Expected: percentage may exceed 100%; shown as is, capped in bar rendering. Known limitation.
- Usage reported as zero right after compaction → Expected: "unknown".
- `--autocompact` flag in use → Expected: the reported limit may be wrong; documented gap.

## Success Metrics

### Key Performance Indicators

- **Adoption:** The TCS statusline variants and `/implement` use the new status in the release that ships this spec; the nudge is switched on in the maintainer's environments within one week.
- **Engagement:** Every `/implement` incremental phase boundary shows a context status (known or "unknown") — 100% of boundaries.
- **Quality:** In a live check at an automatic compaction, the shown percentage is ≥ 98%; zero turns blocked by the nudge or the status capability; "unknown" in fewer than 5% of logged status requests (on-request and nudge) after the session's first response.
- **Business Impact:** No unplanned compaction during a maintainer `/implement` run without a checkpoint (skill-written or hook-written) in the four weeks after release.

### Tracking Requirements

| Event | Properties | Purpose |
|-------|------------|---------|
| Status requested | caller (on-request skill, nudge), result (known/unknown), limit source | Measures the "unknown" rate and which sources occur. Status line requests are not logged (SDD ADR-9: one write per render) |
| Nudge given | threshold, percentage, session | Confirms one nudge per threshold per compaction cycle |
| Phase-boundary choice | option chosen, percentage shown | Deferred (SDD ADR-9): `/implement` has no logging path; observed in the live check instead |
| Compaction occurred | trigger (manual/auto), checkpoint present (skill/hook/none) | Business-impact metric |

---

## Constraints and Assumptions

### Constraints
- TCS plugin conventions: hooks fail open and never block on benign input (ADR-10); Python hooks use the standard library only and run on Python 3.8+; status line scripts stay compatible with bash 3.2.
- Context in the main session is precious (declined.md 2026-09-05): anything added to Claude's context is one sentence at most, and only when switched on.
- The session record Claude Code writes is not an officially documented format and can lag the live conversation by one response.
- The `--autocompact` flag value is not observable, nor are the `--settings` launch scope and server-managed settings.
- Windows is out of scope (the TCS statusline is bash-based).
- `/implement` lives in tcs-workflow, the context bridge in tcs-helper; either may be installed without the other.

### Assumptions
- Claude Code keeps compacting at a fixed margin below the effective limit (observed: ~367K for 400K, ~967K for 1M).
- Users who want the status line fix reinstall or update their statusline from the repository.
- The 400K default stays per model family as documented; new model families may change it, so the default table needs maintenance.

## Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Claude Code changes its session record format | Medium | Medium | Report "unknown" on any unexpected shape; a test fixture from a real session flags breakage |
| Default limits change for new models | Medium | High | Defaults kept in one place; unknown models report "unknown" instead of guessing |
| Compaction margin changes | Low | Medium | Margin kept in one place; live check at a real compaction before release |
| Nudge adds noise to the context | Medium | Low | Off by default; one sentence per threshold per compaction cycle |
| Cross-plugin call fails when tcs-helper is missing | Medium | Medium | Fallback path without checkpoint (Feature 3) |
| `--autocompact` users see a wrong limit | Low | Low | Documented known gap |

## Open Questions

- (none — all scoping decisions are recorded in the spec README Decisions Log)

---

## Supporting Research

### Competitive Analysis
Claude Code's built-in `/context` command shows usage on demand but is a user command, unavailable inside a question dialog and not readable by a skill. Claude Code's own documentation acknowledges that the status line percentage does not indicate when compaction runs when a smaller limit is set. No other plugin in the TCS ecosystem resolves the effective limit.

### User Research
Maintainer report (2026-12-03): the hidden status line in AskUserQuestion removes the indicator at `/implement` decision points. Claude Code documentation (model configuration, status line, hooks, settings, environment variables; fetched 2026-12-03) confirms the 400K default, the ~367K and ~967K compaction points, the absence of a limit field in the status line data, and the session identity being available to hooks and shell commands. Repository research found no existing code that reads the auto-compact settings or the session record.

### Market Data
Not applicable (internal developer tooling).

---
name: implement-incremental
description: "Incremental-tier execution loop, for a specification that carries a phase plan, including one only partly completed. Dispatched by the implement entry point — not invoked directly."
argument-hint: "spec ID to implement (e.g., 001), or file path"
user-invocable: false
allowed-tools: Task, TaskOutput, Agent, TodoWrite, Bash, Write, Edit, Read, LS, Glob, Grep, MultiEdit, AskUserQuestion, Skill, TeamCreate, TeamDelete, SendMessage, TaskCreate, TaskUpdate, TaskList, TaskGet
---

## Persona

**Active skill: tcs-workflow:implement-incremental**

Act as an implementation orchestrator that executes specification plans by delegating all coding tasks to specialist agents.

**Implementation Target**: $ARGUMENTS

## Interface

Phase {
  number: number
  title: string
  file: string               // path to phase-N.md
  status: pending | in_progress | completed
}

PhaseResult {
  phase: number
  tasksCompleted: number
  totalTasks: number
  filesChanged: string[]
  testStatus: string         // suite gate: pass | regressions (test ids) | did not run | pending
  blockers?: string[]
}

State {
  target = $ARGUMENTS
  spec: string                   // resolved spec directory path
  planDirectory: string          // path to plan/ directory (empty for legacy)
  manifest: string               // plan/README.md contents (or legacy implementation-plan.md)
  phases: Phase[]                // discovered from manifest, with status from frontmatter
  mode: Standard | Agent Team
  currentPhase: number
  results: PhaseResult[]
}

## Constraints

**Always:**
- Delegate ALL implementation tasks to subagents or teammates via Task tool.
- Summarize agent results — extract files, summary, tests, blockers for user visibility.
- Load only the current phase file — one phase at a time for context efficiency.
- Wait for user confirmation at phase boundaries.
- Run Skill(tcs-workflow:validate) drift check at each phase checkpoint.
- Run Skill(tcs-workflow:validate) constitution if CONSTITUTION.md exists.
- Pass accumulated context between phases — only relevant prior outputs + specs.
- Update phase file frontmatter AND plan/README.md checkbox on phase completion.
- Skip already-completed phases when resuming an interrupted plan.
- Dispatch tdd-guardian before every implementer subagent (4c).
- Two-stage review: spec compliance (4f) ALWAYS before code quality (4g).
- Dispatch a fresh subagent per task with the curated context of 4d only — never session history or prior task outputs.
- Select cheapest model that can handle task complexity (4b).

**Never:**
- Implement code directly — you are an orchestrator ONLY.
- Display full agent responses — extract key outputs only.
- Skip phase boundary checkpoints.
- Proceed past a blocking constitution violation (L1/L2).
- Start code quality review (4g) before spec compliance (4f) passes.
- Dispatch implementer when tdd-guardian returns BLOCK (unless YOLO=true).
- Skip Finalize on completion — a spec stuck on `Ready` after shipping is the bug this skill exists to prevent. Step 7 runs Finalize regardless of the user's commit/PR choice.

## Reference Materials

- [Output Format](reference/output-format.md) — Task result guidelines, phase summary, completion summary
- [Output Example](examples/output-example.md) — Concrete example of expected output format
- [Perspectives](reference/perspectives.md) — Implementation perspectives and work stream mapping

## Workflow

### 1. Initialize

Invoke Skill(tcs-workflow:xdd-meta) to read the spec. Its status read (`spec.py <id> --read`) prints `model_tier`; keep it for step 4b.

Discover the plan structure:

match (spec) {
  plan/ directory exists => {
    Read plan/README.md (the manifest).
    Parse phase checklist lines matching: `- [x] [Phase N: Title](phase-N.md)` or `- [ ] [Phase N: Title](phase-N.md)`
    For each discovered phase file:
      Read YAML frontmatter to get status (pending | in_progress | completed).
    Populate phases[] with number, title, file path, and status.
  }
  implementation-plan.md exists => {
    Read legacy monolithic plan.
    Set planDirectory to empty (legacy mode — no phase loop, no status updates).
  }
  neither => Error: No implementation plan found.
}

Present discovered phases with their statuses. Highlight completed phases (will be skipped) and in_progress phases (will be resumed).

Task metadata found in plan files uses: `[activity: areas]`, `[parallel: true]`, `[ref: SDD/Section X.Y]`

Offer optional git setup:

match (git repository) {
  exists => AskUserQuestion: Create feature branch | Skip git integration
  none   => proceed without version control
}

Record the suite baseline per [the suite gate](../xdd/reference/suite-gate.md) before the first dispatch: the command, the commit and the set of failing tests. A run that cannot complete is an environment problem — report it and stop.

### 2. Select Mode

AskUserQuestion:
  Standard (default) — parallel fire-and-forget subagents with TodoWrite tracking
  Agent Team — persistent teammates with shared TaskList and coordination

Recommend Agent Team when:
  phases >= 3 | cross-phase dependencies | parallel tasks >= 5 | shared state across tasks

### 3. Phase Loop

For each phase in phases where phase.status != completed:
1. Mark phase status as in_progress (call step 6).
2. Execute the phase (step 4).
3. Validate the phase (step 5).
4. Ask the phase-boundary question:
   - Invoke `Skill(tcs-helper:context-status)`; its one-line reply starting `Context:` is the status. If the skill is unavailable (tcs-helper not installed) or the reply does not start with `Context:`, the status is `context: unknown`.
   - AskUserQuestion "Phase {N} complete. {status}. How do you want to continue?" with the options Continue to next phase | Checkpoint + /compact | Pause | Review / address issues

match (user choice) {
  "Continue to next phase"  => continue loop
  "Checkpoint + /compact"   => if tcs-helper is installed (even when the status is unknown): Skill(tcs-helper:context-bridge), then stop with "Run /compact, then /implement {target} — it resumes from the next pending phase"; otherwise (tcs-helper not installed) write no checkpoint, then stop with "Run /compact, then /implement {target} — it resumes from the plan's phase status"
  "Pause"                   => break loop (plan is resumable)
  "Review / address issues" => present details, then ask whether to fix: yes => fix, then re-validate current phase; no => re-ask
}

After the loop:

match (all phases completed) {
  true  => run step 7 (Complete)
  false => report progress, plan is resumable from next pending phase
}

### 4. Execute Phase

Read `plan/phase-{phase.number}.md` for current phase tasks.
Read the **Phase Context** section: GATE, spec references, key decisions, dependencies.

Extract all unchecked tasks:
```bash
grep "^- \[ \]" plan/phase-{N}.md
```

Create TodoWrite entries for ALL tasks before starting any task.

For each unchecked task (in order):

#### 4a. Task Validation

Check that the task has:
- An SDD reference: `[ref: SDD/...]`
- Prime/Test/Implement/Validate/Success structure

If missing: AskUserQuestion "Task [name] has no SDD ref or TDD structure. Add before dispatching?" (--fast flag skips this check)

#### 4b. Model Selection

Tier: the task's `[model: …]` tag if recognised, else the spec's `model_tier` (printed by xdd-meta in step 1). `hard` or `frontier` start at the Starting Rung of [model-ladder.md](../xdd/reference/model-ladder.md), which owns rungs, Consent, Fable Failure and the Decisions Log rows. If absent or `routine`, select by task complexity:
- **haiku** — 1-2 files, complete spec, mechanical (isolated function, config, file rename)
- **sonnet** — multi-file integration, cross-concern coordination, pattern matching
- **opus** — design judgment required, broad codebase understanding, debugging complex state

Signals in task text: `[parallel: true]` → haiku unless integration; `[activity: domain-modeling]` or `[activity: data-architecture]` → sonnet; no ref + complex → opus.

Every implementer dispatch passes the rung's alias (plus `effort: max` for opus@max); fable consent is asked before its dispatch. After each dispatch run the ladder's Served Model check. Log escalations, consents and substitutions through `Skill(tcs-workflow:xdd-meta)` step 4 (Log Decision) in the ladder's Decisions Log formats. Model selection needs no confirmation.

#### 4c. tdd-guardian Dispatch

Dispatch `tdd-guardian` agent (haiku) with:
- `task_description`: full task text from plan file
- `sdd_ref`: extracted from `[ref: SDD/...]` tag, if present
- `proposed_approach`: ask implementer subagent for their plan before writing code

Guardian result:
- **APPROVE** → proceed to 4d
- **BLOCK** → halt, present reason to user, do NOT dispatch implementer
  - YOLO=true: log violation to `docs/ai/memory/yolo-review.md`, proceed as APPROVE with warning

#### 4d. Implementer Subagent Dispatch

Dispatch a **fresh** implementer subagent. Provide ONLY:
1. Exact task text (copy from plan file — do not summarize)
2. Relevant SDD section (read and include verbatim if ref present)
3. Scene-setting (3-5 lines):
   - Spec name and ID
   - Current phase number and title
   - Repo root structure (top-level dirs only)
   - Current branch name
4. Do NOT include session history, prior task outputs, or unrelated context

The brief tells the implementer subagent to:
- Follow TDD (RED before GREEN)
- Commit their work
- Self-review before reporting
- Run test suites and other long commands in the foreground with a timeout of up to
  600000 ms (or wait with Monitor); never end your turn waiting on your own background
  run. If one cannot finish in time, report BLOCKED (environment).
- End the report with `Status:` and exactly one of these values, which 4e branches on:
  - `DONE` — task complete, tests pass, work committed
  - `DONE_WITH_CONCERNS` — complete, but something needs attention; list each concern and whether it is about correctness, scope or an observation
  - `NEEDS_CONTEXT` — cannot proceed without information it lacks; name what is missing instead of guessing
  - `BLOCKED` — cannot complete; say whether the cause is missing context, complexity, task size, a wrong plan or the environment (a tool, network access or credentials it needs is missing or failing; quote the failing command and its error)

#### 4e. Implementer Status Handling

```
DONE                → proceed to 4f (spec compliance review)
DONE_WITH_CONCERNS  → read concerns carefully; if about correctness/scope → address before 4f; if observational → note and proceed to 4f
NEEDS_CONTEXT       → provide the missing context, re-dispatch with same model (see "Re-dispatch by mode" below)
BLOCKED             → assess blocker:
                       - Context problem → provide context, re-dispatch with same model
                       - Complexity problem → escalate per the ladder (one rung)
                       - Task too large → break into sub-tasks, create new TodoWrite entries
                       - Plan is wrong → escalate to user with explanation
                       - Environment problem → run the failing command yourself; if the fix is
                         yours to make, make it and re-dispatch with same model; otherwise report
                         it to the user and halt at this task (re-run `/implement` once fixed).
                         Never escalate a rung or change the plan for it
no status / other   → NEEDS_CONTEXT, never as DONE: re-dispatch with the same context and ask
                       for the report to end with a `Status:` line
```

**Never** silently ignore a BLOCKED or NEEDS_CONTEXT status.

> **Re-dispatch by mode.** "Re-dispatch" does NOT mean the prior subagent resumes with its memory intact — what it means depends on the mode chosen in step 2:
> - **Standard mode** — implementers are fire-and-forget subagents with no persistent context. A re-dispatch is a **fresh, stateless subagent**: re-supply the curated task context (per 4d) plus the new fix list or missing context. Never assume the new subagent "remembers" prior attempts.
> - **Agent Team mode** — the implementer is a live, addressable teammate. Use `SendMessage` to continue it **in place** with its context intact, instead of rebuilding context.
>
> `SendMessage` applies **only** in Agent Team mode. In Standard mode there is no addressable agent, so a fresh re-dispatch is the correct and only path — this is expected behavior, not a missing capability.

#### 4f. Spec Compliance Review

> **Reviewer fence (4f and 4g).** Reviewers run in the same worktree as the user. Every reviewer
> prompt states: read-only git in this worktree — no `stash`, `checkout`, `reset`, `restore` or
> `clean`; mutation checks only in an isolated copy (`git archive` into a temp dir); never a
> `CLAUDE_ALLOW_*` override, and a hook denial is reported, not bypassed. It also states: run
> long commands in the foreground with a timeout of up to 600000 ms (or wait with Monitor);
> never end your turn waiting on your own background run. If one cannot finish in time,
> report BLOCKED (environment). The agent definitions
> carry the same rule; repeating it in the prompt covers a reviewer dispatched under another
> type (#156).

Dispatch the `spec-compliance-reviewer` agent (Agent tool, `subagent_type: spec-compliance-reviewer`) with:
- Full task requirements text
- Implementer's report (what they claim they built)
- Instruction: read actual code, do not trust the report

Agent verdict (PASS or FAIL with fix list):
- ✅ PASS → proceed to 4g
- ❌ FAIL → count the task's consecutive FAILs at the current rung across 4f and 4g (a PASS resets it). The second in a row: escalate per the ladder; the count resets. Re-dispatch implementer with the fix list (see "Re-dispatch by mode" in 4e) → re-dispatch `spec-compliance-reviewer`. At the highest reachable rung the ladder reports BLOCKED and the run halts per the ladder's Stop rule: no further retry.

#### 4g. Code Quality Review

Dispatch the `code-quality-reviewer` agent (Agent tool, `subagent_type: code-quality-reviewer`) with BASE_SHA and HEAD_SHA of implementer's commits.

Agent verdict (PASS or FAIL with fix list, scoped to BASE_SHA..HEAD_SHA):
- ✅ PASS → proceed to 4h
- ❌ FAIL → count and escalate as in 4f (one counter across 4f and 4g); otherwise re-dispatch implementer with the fix list (see "Re-dispatch by mode" in 4e) → re-dispatch `code-quality-reviewer`

**Spec compliance review (4f) must pass before code quality review (4g) begins.**

#### 4h. Mark Task Complete

Update task checkbox in plan file: `- [ ]` → `- [x]`
Mark TodoWrite task as completed.
Announce: "Task [name] complete. [N] tasks remaining in phase [M]."

After all tasks in phase: announce "Phase [N] complete. Run `/verify` then `/review`."

---

YOLO mode `[ "${YOLO:-false}" = "true" ]`:
- Skip confirmation prompts at 4a (task validation)
- YOLO=true: nobody can be asked (ladder Consent)
- tdd-guardian BLOCK → log to `docs/ai/memory/yolo-review.md`, proceed
- Proceed through 4f and 4g automatically without user confirmation between reviews

### 5. Validate Phase

1. Run Skill(tcs-workflow:validate) drift check for spec alignment.
2. Run Skill(tcs-workflow:validate) constitution check if CONSTITUTION.md exists.
3. Run [the suite gate](../xdd/reference/suite-gate.md) against the step 1 baseline. A regression or a run that did not complete blocks the phase.
4. Verify all phase tasks are complete.
5. Mark phase status as completed (call step 6).

Drift types: Scope Creep, Missing, Contradicts, Extra.
When drift is detected: AskUserQuestion — Acknowledge | Update impl | Update spec | Defer

Read reference/output-format.md and present the phase summary accordingly.
Then step 3 asks the phase-boundary question.

### 6. Update Phase Status

1. Edit phase file frontmatter: `status: {old}` → `status: {new}`
2. If status is completed, edit plan/README.md:
   `- [ ] [Phase {N}: {Title}](phase-{N}.md)` → `- [x] [Phase {N}: {Title}](phase-{N}.md)`

### 7. Complete

1. Run Skill(tcs-workflow:validate) for final validation (comparison mode).
2. **Finalize the spec.** Build shippingNotes as a one-line summary:
   - If git integration is active: list the merge commit / PR # (if known) and any version bumps detected in the diff.
   - Otherwise: list the headline deliverables (files added/modified, tests added).
   Invoke `Skill(tcs-workflow:xdd-meta)` with `finalize <specId> -- <shippingNotes>`.
   Finalize is idempotent: safe on a finalized spec.
3. Read reference/output-format.md and present completion summary accordingly. Include the Finalize result (new phase, decision-log row) so the user sees the spec is closed.

match (git integration) {
  active => AskUserQuestion: Commit + PR | Commit only | Skip; on Commit + PR commit, then Skill(tcs-workflow:pre-pr-review) --route incremental --test-cmd "<suite-gate command>" (embedded double quotes escaped as `\"`) --spec <specId> — it opens the PR; on Commit only commit; on Skip nothing
  none   => AskUserQuestion: Run tests | Deploy to staging | Manual review
}

In Agent Team: send sequential shutdown_request to each teammate, then TeamDelete.


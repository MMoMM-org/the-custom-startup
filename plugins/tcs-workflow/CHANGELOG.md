# Changelog

All notable changes to `tcs-workflow` are documented here.

Patch versions are bumped automatically when a merge touches this plugin
(`.github/workflows/auto-bump-versions.yml`), so not every version has an entry.
Add one when a change is worth a reader's attention. The top entry must never
name a version `plugin.json` does not carry — `scripts/ci/check-changelog-version-sync.sh`
enforces that on every merge.

## [4.5.0] - 2027-01-02

### Added

- **Pre-PR review of the whole change before the pull request opens (#397).** The new internal
  skill `pre-pr-review` runs when you choose the PR option: "Commit + PR" in `implement-incremental`
  and `implement-direct`, and "Push + PR" in tcs-helper's `finish-branch`. The new read-only agent
  `pre-pr-reviewer` reviews the branch's diff against its base; a second, adversarial pass runs only
  when an executable path changes, decided by rule in `pre_pr_review.py`. Each finding is fixed
  (tests compared against a baseline) or rejected with a reason, up to 3 rounds, then you choose:
  fix further, reject with reasons, or open with the findings listed. The open and rejected findings
  are listed under `## Pre-PR review` in the PR body. A clean review is never called an approval:
  the PR reviewer still decides. See [Pre-PR Review](README.md#pre-pr-review).
- **`[tcs] pre_pr_review_paths_add` / `pre_pr_review_paths_remove` (#397).** Optional TOML arrays in
  `.claude/startup.toml` or `~/.claude/startup.toml` that add to, or drop entries from, the default
  list of executable paths. Per key the repository file replaces the global one; any failure in
  either file ignores the whole config. The repository file is read at the base commit, so a config
  change on a branch takes effect after it merges.
- **Eval cases for the pre-PR reviewer (#397).** `evals/pre-pr-*/` replay past pull requests.

### Changed

- **`xdd-sdd` and `xdd-plan` check a weakened guard at design time (#397).** A solution design that
  replaces a guard, parser or permission check must list the inputs the new check stops catching,
  and the plan must turn each into a recorded decision or a test case.

## [4.4.29] - 2026-12-26

### Changed

- **Implementer and reviewer briefs forbid waiting on an own background run (#366).** The
  `implement-incremental` and `implement-direct` implementer briefs and the `implement-incremental`
  reviewer fence now say: run test suites and other long commands in the foreground with a timeout
  of up to 600000 ms (or wait with Monitor), never end the turn waiting on your own background run,
  and report BLOCKED (environment) if a command cannot finish in time. With tcs-helper installed,
  a hook also refuses background commands in subagents.

## [4.4.28] - 2026-12-03

### Changed

- **The implement phase boundary shows the context status (#332).** Before asking how to go on,
  `implement-incremental` shows the `/tcs-helper:context-status` line and offers Continue to next
  phase, Checkpoint + /compact, Pause, or Review / address issues (the former "Review output" and
  "Address issues" options are merged). Checkpoint runs `tcs-helper:context-bridge` when tcs-helper
  is installed; otherwise it tells you to run `/compact` and then `/implement`.

## [4.4.27] - 2026-11-25

### Changed

- **`pickup` and `receive-review` treat issue and review text as data, not instructions (#295).**
  A review item that asks for anything outside the code under review (run a command, push, fetch a
  URL, change config, permissions, CI or credentials, edit files the PR does not touch) is
  classified Question and shown to you, never Accept; each item's author is noted. `pickup` puts
  such a request into its plan as a finding instead of acting on it.

## [4.4.26] - 2026-11-12

### Changed

- **Every rationalization row in the TDD and test-ownership tables names a counter-action (#272).**
  `xdd-tdd/reference/iron-law.md` (column renamed Rejection → Counter-action; new row "It's
  obviously correct", which the skill body cited but the table lacked) and
  `test/reference/failure-investigation.md` (Ownership Enforcement Phrases → Ownership
  Counter-Actions: what to do, not what to say). `xdd-tdd` points to the table instead of
  repeating four "— rejected" lines.

## [4.4.25] - 2026-11-11

### Fixed

- **`/implement` handles a broken environment, a report without a status, and a red suite it
  already found red (#271).** Both tiers:
  - An implementer can now report `BLOCKED` because of the environment (a missing tool, network
    access or credentials), quoting the failing command. The orchestrator runs that command
    itself and fixes it or halts at the task; it never escalates a model rung or changes the plan
    for it.
  - A report with no `Status:` line, or a value outside the four, is handled as `NEEDS_CONTEXT`
    and never as `DONE`.
  - "The suite is green" is defined in `skills/xdd/reference/suite-gate.md`: one full-suite
    command taken from the project's own instructions, a baseline of failing tests recorded
    before the first dispatch, and a gate that compares the failure sets by test id, not by
    count. A new failure or a run that did not complete blocks the phase or the direct run.

## [4.4.24] - 2026-11-11

### Fixed

- **Shell and awk examples in `/pickup` and `/xdd-meta` are no longer rewritten with skill arguments (#270).**
  Claude Code substitutes `$0`, `$1` and so on in a SKILL.md with the arguments the skill was
  called with, so awk's `$0` or a shell function's `$1` turned into a word of the request. They
  are escaped as `\$0`/`\$1` now, which renders as the literal text.

## [4.4.23] - 2026-11-11

### Fixed

- **`stop-server.sh` no longer reports a stopped brainstorm server as still running.** `kill -0`
  also succeeds on a zombie, a process that is dead but not yet reaped by its parent, so the
  script waited its two-second grace period, sent SIGKILL to the dead process and answered
  `{"status": "failed"}`. Both scripts now check the process state as well; `start-server.sh`
  uses the same check, so a server reaped right after starting is reported as killed instead
  of as started.

## [4.4.22] - 2026-11-10

### Security

- **The brainstorm companion server requires a per-session key (#269).** Any page open in the
  browser could connect to the companion's localhost port and write click events, which the agent
  reads back as user input. The server now generates a key per session and puts it in the URL it
  reports (`?key=…`); the first visit trades it for an `HttpOnly`, `SameSite=Strict` cookie, and
  every page, `/files/*` and the WebSocket upgrade need that cookie. The upgrade also rejects a
  foreign `Origin`. A WebSocket frame declaring more than 1 MiB is refused with close code 1009
  before anything is buffered, and screen content containing `$&` or `$1` is inserted literally
  instead of being expanded by `String.replace`. `server-info` and the session directory are
  owner-only. Based on the hardening in upstream superpowers (June 2026).

## [4.4.16] - 2026-10-29

### Added

- **Model tiers and an escalation ladder (#158, spec 022).** `/xdd` step 6 now classifies a spec as
  `routine`, `hard` or `frontier` (from four signals in `reference/classifier.md`) and confirms it
  together with the decomposition tier; `xdd-meta` records it as a `Model tier` row and
  `spec.py --read` prints `model_tier`; `xdd-plan` accepts a `[model: …]` task tag that overrides
  the spec tier. `/implement` dispatches each task at the rung its tier maps to and escalates
  haiku, sonnet, opus, opus with `effort: max`, fable on a complexity BLOCKED or two review
  failures in a row. Fable is never used without consent, and the served model is checked from the
  subagent transcript after each dispatch. Rules live in `skills/xdd/reference/model-ladder.md`.
  `opus@max` needs Claude Code 2.1.292 or later, and `CLAUDE_CODE_EFFORT_LEVEL` in your
  environment overrides it. The fable usage-credit consent paths could not be tested (#242).

### Changed

- **The implement-incremental review loop is bounded (#158).** `implement-incremental` no longer
  repeats implement and review until PASS: it counts review failures per task, and the count
  drives escalation or a BLOCKED report. `implement-direct` has no review chain; its complexity
  escalation follows the ladder and is capped. A BLOCKED report halts the run at that task; re-run
  `/implement` after resolving it. A `frontier` task tag runs at the `hard` rung, without asking,
  once fable is off for the run.

## [4.4.15] - 2026-10-25

### Fixed

- **`xdd-tdd` triggers before production code is written (#238).** The description now names the
  situations a request contains (a new function, module, feature or bug fix) instead of "the start
  of each implementation task". New eval cases: `xdd-tdd-plain` (fires 3/3, was 0/3) and
  `xdd-tdd-no-trigger` (stays out of a documentation-only request, 3/3).

## [4.4.14] - 2026-10-25

### Added

- **Eval suite under `evals/` (#84).** Four `claude plugin eval` cases: `xdd-tdd` holding test-first
  under deadline pressure (typed, and unprompted), and `review` leading with a breaking change and
  returning REQUEST CHANGES. Each case was run against a weakened copy of its rule and scored
  lower. Run locally; see `evals/README.md` for the command, scores and cost.

## [4.4.13] - 2026-10-25

### Changed

- **`receive-review` judges a finding and its proposed fix separately (#227).** Before applying an
  accepted fix it checks whether the fix still matches the current contract, reaches the path,
  exists on every supported platform and fits what it lands among. When it substitutes another
  fix, it says why.

## [4.4.12] - 2026-10-23

### Changed

- **SDD validation now checks that the Building Block View lists every new unit (#223).** A
  module, skill or script named only in an implementation example, interface or data model is
  flagged before the plan step. The xdd classifier counts components from the view alone, so
  such a unit was invisible to tier selection.

## [4.4.11] - 2026-10-23

### Changed

- **The xdd complexity classifier now says what a component is (#161).** A module, skill,
  agent, hook, service or script counts; a single function is part of the unit it lives in. A
  run had counted two helper functions as two components, which is enough on its own to force
  the Incremental tier. New code that appears only in an implementation example, not in the
  Building Block View, is still not counted, and is now named in the rationale.

## [4.4.10] - 2026-10-11

### Fixed

- **The gate agents can no longer damage the worktree they review (#156).** `tdd-guardian` had
  no `tools:` line and inherited every tool, Write and Edit included. It now carries
  `Read, Grep, Glob`, and its YOLO logging, which already happens in the dispatching
  coordinator, is gone from the agent. `code-quality-reviewer` gains a Worktree Safety section:
  read-only git only, no stash/pop pair, mutation checks in a `git archive` copy, and no
  `CLAUDE_ALLOW_*` override after a hook denial. `implement-incremental` repeats the rule in
  every reviewer prompt (4f/4g). It was written after a reviewer's stash/pop popped a user's
  unrelated stash.

 - 2026-10-07

### Changed

- **`xdd-tdd` references patterns as `tcs-<name>`.** After tcs-patterns 2.0 `tcs-patterns:testing`,
  `tcs-patterns:mutation-testing` and `tcs-patterns:test-design-reviewer` resolve to nothing; they
  are repo skills installed with `/tcs-patterns:patterns-setup`.

## [4.4.8] - 2026-09-03

### Added

- **Complexity-tier dispatch (spec 017, #83)** — `/xdd` now classifies a specification into a decomposition tier and `/implement` routes to the matching execution loop. A one-line fix gets a real artifact for roughly the cost of skipping the workflow, which is the pressure that produced the repo's own `feedback_spec_first` correction.
  - **`implement-direct`** (new, hidden) — phase-less loop: one to three delivery units, no plan artifact, no phase boundaries. Keeps `tdd-guardian`, the approval gate, and the drift and constitution checks; drops only the per-task spec-compliance and code-quality review chain. Escalates to Incremental rather than growing an unstructured loop.
  - **`implement-incremental`** (new, hidden) — today's phase loop, moved verbatim. A diff of its Workflow section against the pre-split `implement` is empty.
  - **`xdd/reference/classifier.md`** (new) — five signals read from the two documents already written, ordered rules, first match wins. Breadth is checked before change type, so a refactor spanning three components is not Direct just because it is a refactor.
  - **`decomposition_tier`** — a first-class lifecycle field, recorded in the spec README Status table (machine-readable), the Decisions Log (audit), and `spec.py --read`.

### Changed

- **`implement` is now a dispatcher**, not an orchestrator. It keeps its name and its `/implement` invocation; it detects which decomposition artifact a spec carries and hands off. 296 lines became 99. Routing reads artifacts rather than the recorded tier, because artifacts are ground truth while a record goes stale when a specification run is interrupted — the recorded tier cross-checks and reports the disagreement.
- **`xdd` step 6 is now Decompose**, not Write PLAN. It classifies, shows the signals that produced the recommendation, lets the user confirm or override, records the choice, and only then routes to `xdd-plan` or to nothing.
- **Skill count corrected from 20 to 23.** The documented figure was already wrong before this change — 21 directories described as 20 — and nothing checked it. A test now derives the number from the filesystem.

### Fixed

- **A new spec no longer scaffolds an empty `plan/`.** `spec.py` created one for every spec, so a Direct spec — which carries no decomposition artifact by design — was handed the directory that marks a spec Incremental. Dispatch survived it, but `--read` reported a `plan_dir` for a spec with no plan. The directory is now created only when the plan template is added, and an empty one reads as absent.
- **A Direct spec's `plan/` documents row now reads `skipped`.** It stayed `pending`, so a finished Direct spec looked as though a plan were still outstanding.
- **A tier mismatch is now logged, not only reported.** The PRD counts "tier mismatch reported" as an artifact-based event; the dispatcher reported it in conversation and wrote nothing, leaving the event uncountable for the purpose it exists to serve. The cross-check now writes a Decisions Log row through `xdd-meta` before asking.

All three were found by the spec's own end-to-end walkthroughs rather than by its tests.

### Note on scope

`Factory` is a reserved tier name with **no implementation**. TCS has no units, holdout scenarios, information barriers or retry loop, and every piece of evidence behind this change is about work too *small* for the current ceremony. The classifier never recommends it, the dispatcher stops rather than guessing a route for it, and no surface advertises it. Adding it later changes neither the classify nor the dispatch contract.

## [4.4.6] - 2026-09-03

Changelog started at the version the plugin already carried. Nothing is
reconstructed here — earlier history is in the repository's git log and in the
root `CHANGELOG.md`.

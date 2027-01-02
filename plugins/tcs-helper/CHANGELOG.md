# Changelog

## [4.10.3] - 2027-01-02

### Changed

- **finish-branch's PR option runs the pre-PR review first (#397).** With tcs-workflow 4.5.0 or
  later, "Push + PR" calls `tcs-workflow:pre-pr-review`, which reviews the whole change, fixes what
  is real and opens the PR itself; finish-branch reports its outcome and keeps the worktree. Without
  the skill, the PR opens as before and the body says "pre-PR review skipped: the pre-PR review skill
  is not available".

## [4.10.2] - 2026-12-31

### Fixed

- **finish-branch and git-worktree no longer run a branch delete the guard refuses (#384).**
  Both escalated to a bare `git branch -D`, which tcs-git-helpers refuses as
  `FORCE_BRANCH_DELETE`. The finish-branch discard path now runs
  `CLAUDE_ALLOW_FORCE_BRANCH_DELETE=1 git branch -D` as its own call after the typed `discard`.
  git-worktree forces only when a merged PR's head is the branch tip, and otherwise shows the
  commits no remote has and asks first.

## [4.10.1] - 2026-12-30

### Fixed

- **Observability's git-op extraction follows the guard's heredoc fix (#385).**
  `observability/git_ops.sh` carries the new copy `_git_ops_heredoc_feeds_interpreter`, so a
  `git reset` named in a heredoc after an earlier `sed … &&` is not recorded as a git operation,
  and a
  heredoc piped into a shell or fed to `{ …; }` still is. The parity corpus covers the new cases.

## [4.10.0] - 2026-12-28

### Added

- **Background check-ins are recorded by observability (#369).** With
  `CLAUDE_OBSERVABILITY_ENABLED=1`, `scripts/bg_checkin.py` and `scripts/subagent_bg_guard.sh`
  write `bg_checkin` records through `observability/logwrite.sh`: `armed` (a held turn, with the
  step, the interval and the tasks in flight by type), `capped` (the 240-minute cap),
  `window_end` (the last step, whether the cap was hit, and the window length) and
  `guard_refused` (the refused caller's type, or `unknown`). No command, task or prompt text, ids
  or paths. The observability report shows them in a "Background check-ins" section; see
  "How to read the Background check-ins section" in `scripts/observability/README.md`. After
  switching recording on, start a new session.

## [4.9.1] - 2026-12-27

### Fixed

- **security-baseline refuses deeply nested settings on every Python version (#373).** The
  64-level limit is now checked before parsing. It used to rely on `json` raising
  `RecursionError`, which Python 3.14 does not do at the same depth, so an unterminated depth
  bomb read as `invalid-json` instead of `too-deep`.

## [4.9.0] - 2026-12-26

### Added

- **Background check-ins (#366).** A new `Stop` hook, `scripts/bg_checkin.py`: when the main
  session ends its turn with background work still running and nothing else will wake it in time,
  it holds the turn once and has Claude schedule a one-shot check-in (`CronCreate`) with a constant
  review prompt. Intervals back off 20, 40, 80, 80 minutes and end with one final report 240
  minutes after the first. Tune or switch off with `[tcs] bg_checkin_minutes = <0..240>` in
  `.claude/startup.toml` or `~/.claude/startup.toml` (0 = off, default 20). Skipped under
  `claude -p`, the Agent SDK and `CLAUDE_CODE_DISABLE_CRON=1`.
- **Subagent background guard (#366).** A new `PreToolUse(Bash)` hook,
  `scripts/subagent_bg_guard.sh`, refuses `run_in_background` inside a subagent or in-process
  teammate and names the foreground alternative. Only `CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1`, set
  when starting Claude Code, lifts it. See the README section "Background check-ins and the
  subagent guard", including its limits.

## [4.8.1] - 2026-12-16

### Fixed

- **Headless `claude -p` calls in tcs-helper no longer run the repository's hooks (#342).** The
  memory hook's semantic checks (`scripts/lib/semantic_detector.py`) and the doc-product reader
  test (`reader-test.sh`) started `claude -p` in the user's repository, which loads its
  `.claude/settings.json` without a trust prompt. A `SessionStart` hook planted by a pull, as in
  the AI-Hulud campaign, would have run unseen. Both now pass `--setting-sources ""`,
  `--settings '{"disableAllHooks": true}'` and `--strict-mcp-config`.

## [4.8.0] - 2026-12-03

### Added

- **`/context-status` shows how close the session is to auto-compaction (#332).** One line, e.g.
  `Context: 310K of ~367K until auto-compact (84%) — limit 400K from default`. The provider
  `scripts/lib/context_status.py` resolves the auto-compact window from
  `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, then the highest settings scope's
  `modelSettings.<model>.autoCompactWindow` or `autoCompactWindow`, then the model default (400K on
  native-1M models); the compaction point is that window minus 33K. When the status cannot be read,
  the line is `Context: unknown (<reason>)`.
- **An opt-in context nudge (#332).** With `[tcs] context_nudge = <1..100>` in
  `.claude/startup.toml` (or `~/.claude/startup.toml`), a `UserPromptSubmit` and `PostToolBatch`
  hook adds one sentence to Claude's context when the session first reaches that percent of the
  auto-compact point, and again only after compaction. Silent in subagents. Calls and nudges are
  logged to `${CLAUDE_PLUGIN_DATA}/context-status.jsonl`. See the README section "Context status
  and nudge", including its known gaps (`--autocompact` is not detected).

## [4.7.0] - 2026-12-01

### Added

- **An opt-in automatic checkpoint survives every compaction (#319).** With
  `[tcs] compaction_checkpoint = true` in `.claude/startup.toml` (or `~/.claude/startup.toml`),
  a new PreCompact hook asks the summary to end with a `## Session checkpoint` section, and a new
  PostCompact hook saves it to `.claude/.session-checkpoint.md` as a hook checkpoint. It is
  restored after `/clear` or at the next session start within 3 days, never right after the
  compaction that wrote it; older ones expire. A `/context-bridge` checkpoint always wins, and
  nothing is written unless git ignores the file. Each decision is logged to
  `${CLAUDE_PLUGIN_DATA}/compaction-checkpoint.jsonl`. Off by default; see the README section
  "Automatic compaction checkpoint".

## [4.6.1] - 2026-11-29

### Fixed

- **The global CLAUDE.md template no longer sends Claude into plan mode on its own (#281).** Its
  rule "Use Plan Mode before tasks touching more than 2 files" made Claude call `EnterPlanMode`
  itself. The rule now asks for a plan first, via `/tcs-workflow:xdd` for a feature or a short
  plan in chat otherwise, and leaves Plan Mode to the user. If you copied the template into
  `~/.claude/CLAUDE.md`, replace that line there too.

## [4.6.0] - 2026-11-28

### Added

- **`/security-baseline` audits and sets up Claude Code security settings (#298).** Read-only
  audit of the settings layers with HIGH, MED and LOW findings and a coverage block; profiles
  macos-host, linux-native and container. `setup` proposes changes as diffs and writes only after
  an explicit yes, through a content-bound single-use plan (15-minute expiry). It never touches
  managed settings and never proposes an allow rule for itself. The tool cannot prove that a human
  typed the yes.

## [4.5.0] - 2026-11-26

### Added

- **`skill-import` pins to a commit and scans before it installs (#297).** The ref is resolved to
  one commit SHA and every file is fetched at it (`scripts/skill_fetch.sh`) into a staging dir.
  `scripts/skill_security_scan.sh` then lists each executable (scripts, `hooks.json`,
  `.mcp.json`) and flags network calls, credential paths, dynamic execution, writes outside the
  skill and instruction text that overrides the user or hides actions. Each executable needs its
  own yes; the other flags need one acknowledgement. The installed skill carries
  `.tcs-import.json` with source, SHA, files and the flag verdicts.
- **`skill-evaluate` has a security gate (#297).** In File mode it runs the same scan; an
  unacknowledged flag caps the verdict at MERGE. The report gains a Security table.
  **What to know:** `skill-evaluate` now needs Bash; the scan finds patterns, not intent, so the
  skill still reads the text itself.

## [4.4.15] - 2026-11-12

### Fixed

- **`rule-enforcer` and `memory-claude-md-optimize` keep their later steps after a compaction
  (#274).** Claude Code re-attaches only the first ~5,000 tokens of a skill after compacting, and
  both bodies were larger. Step 8 of `rule-enforcer` (the hand-off) moved to
  `reference/hand-off.md`; there its `$ARGUMENTS` stays literal, where `SKILL.md` had substituted
  the user's rule into the instructions for building the target skill's arguments.
  `memory-claude-md-optimize` moved the extra categorize checks to
  `reference/categorize-checks.md` and the proposal layout, report sections, `@AGENTS.md` handling
  and verification prompt to `reference/proposal-format.md`. Text moved verbatim; each step now
  reads its file at that step.

## [4.4.14] - 2026-11-11

### Fixed

- **Shell and awk examples in `git-worktree`, `finish-branch`, `memory-cleanup` and `memory-sync` are no longer rewritten with skill arguments (#270).**
  Claude Code substitutes `$0`, `$1` and so on in a SKILL.md with the arguments the skill was
  called with, so awk's `$0` or a shell function's `$1` turned into a word of the request. They
  are escaped as `\$0`/`\$1` now, which renders as the literal text.

## [4.4.12] - 2026-11-10

### Fixed

- **Observability recognises `bash -lc`, `bash -e -c` and `sh -xc` as running a payload (#268).**
  The git-command recorder's copy of the shell-executor check now matches the tcs-git-helpers
  guard again, so a git command inside such a wrapper is recorded as code. Bundle marker h3.
  **What to know:** the session-start drift notice asks you to re-run `/observability-setup` in
  repos that record.

## [4.4.9] - 2026-10-30

### Changed

- **`skill-author`'s eval guide covers scaffolding and publishing:** `claude plugin eval init --bare`
  writes a blank case without the interactive interview, the runner also reads `case.yaml`, and
  `--no-publish` keeps the report off claude.ai, where it goes by default.

## [4.4.8] - 2026-10-29

### Fixed

- **A session warns when observability hooks call a bundle this `$HOME` lacks (#246).** The hooks
  sit in the repository's `.claude/settings.local.json`, which a host and a dev container share,
  but the bundle lives under each environment's own `$HOME`. Installed from one side, the other
  recorded nothing for weeks without any sign. A new SessionStart hook names the missing scripts
  and says to run `/tcs-helper:observability-setup install` there.

## [4.4.7] - 2026-10-29

### Changed

- **`skill-author` describes building one SKILL.md across several plan tasks:** scaffold one
  `<!-- T2.3 will populate -->` marker per task and count the markers left to track RED → GREEN.

## [4.4.6] - 2026-10-25

### Changed

- **`skill-author`'s eval guide says how to measure triggering (#238):** with a neutral request, because
  an explicit user waiver beats any description, and paired with a request the skill must stay out of.

## [4.4.5] - 2026-10-25

### Added

- **`skill-author` asks a new plugin skill to ship with an eval case (#84).** The new
  `reference/plugin-evals.md` covers the case layout, putting inputs in the prompt, triggering
  versus discipline cases, which graders to trust, and proving the case fails when its rule is
  weakened.

## [4.4.4] - 2026-10-25

### Changed

- **`skill-author` lists two more common failures (#227):** a skill backend that confirms through
  `input()` or `isatty()`, which an agent can never drive (give it `--yes` after the user approves
  in chat), and an `AskUserQuestion` label with a parenthetical reused as an exact-match key (strip
  on capture, or prefix-match on dispatch).

## [4.4.3] - 2026-10-25

### Added

- **Writing a skill or agent definition now points at its authoring skill (#226).** A new
  `PostToolUse(Write|Edit|MultiEdit)` hook adds a one-line reminder to run
  `/tcs-helper:skill-author` after any `SKILL.md` is written, or `/tcs-helper:agent-author`
  after an `agents/**.md`. This is ADR-4's first enforcement layer. It used to live only in a
  personal `~/.claude` hook, which a per-repo container never saw.
  **What to do:** if you have such a hook in `~/.claude/settings.json`, remove it, or the
  reminder appears twice.

## [4.4.2] - 2026-10-24

### Fixed

- **The pre-compact learnings backup keeps umlauts readable (#226).** `check_learnings.py` wrote
  `ä` as `\u00e4`; it now writes UTF-8 text, as the queue itself already did. The
  `TCS_QUEUE_OVERRIDE` path of `capture_learning.py` does the same.

## [4.4.1] - 2026-10-24

### Fixed

- **`observability-setup` finds its installed dispatcher.** Step 1's `find -path` pattern omitted
  the cache's `<version>/` directory, so it never matched and the skill fell back to a repo
  checkout. It now matches every installed version and picks the highest with `sort -V`.

## [4.4.0] - 2026-10-12

### Added

- **The observability recorder now sees a typed `/plugin:skill`, a named subagent dispatch and
  your git operations (#165, #166, #172).** Until now a skill you typed made no `Skill` tool call,
  so it left no record; a dispatched subagent was only visible by the agent type it ended up as;
  and `git reset --hard`, `git stash pop` and friends left no trace at all. Three new records
  close those gaps:
  - `kind: skill` now carries `route: typed` or `route: tool`. A typed command that resolves
    to nothing, or to an MCP prompt, writes no record. Arguments are kept as presence only, never
    as text.
  - `kind: dispatch` records the `subagent_type` and the spawn `name` of every `Agent` call.
  - `kind: git` records every `git` call except a read-only allowlist: the subcommand, a sub-verb
    such as `stash pop`, flag names, override-variable names and their position, and whether the
    main session or a subagent ran it. It never records values or the command line, not even in
    detail mode. Commands behind `env`, `sudo`, `time` and similar wrappers, and inside `bash -c` or
    `eval`, are read too; a command above 4 KB gets one value-free `(oversize)` record. Git run
    through `xargs`, `find -exec` or a script file is not recognised.
- **`scripts/observability/report.py` reads the new records.** Skills show their typed and tool
  counts side by side. A dispatched subagent credits the agent it names, and a name that matches
  nothing is listed as `uncreditable` instead of silently dropped. A new "Git operations" section
  lists each operation per session and caller; identical operations collapse to one line with
  `(N records)`.
- **`observability-setup` reports a repository with some of the four hooks as `OURS-INCOMPLETE`
  (#165, #166, #172).** The new records need a changed `PreToolUse` registration (`log_tool.sh`
  replaces `log_skill.sh`) and a new `UserPromptExpansion` one. A repository that has only the older ones is judged on its own registration,
  not against the bundle, so it no longer reads as current while recording nothing new.
- **`scripts/observability/e2e_probe.sh` is a live end-to-end probe** of all of the above against
  real headless sessions in a scratch repository. It costs a rate-limit window, so it is not part
  of CI; `--keep` leaves the scratch repository for the one manual step (an interactive spawn name).

### Changed

- **The record file is now owner-only: directories `0700`, `events.jsonl` `0600`.** Recording
  commands raises how sensitive the file is. The writer creates missing directories and files
  owner-only and appends to existing ones; `observability-setup install` tightens ones an earlier
  version created.
- **`args` is on the reduced-mode deny list.** It was an open spec-018 recommendation.
- **The observability bundle marker moves to `h2`** (a different marker from the rule-enforcer
  one below). Installs from before this release read as outdated.

**What to do:** after updating the plugin, run `/tcs-helper:observability-setup install` once in
every repository that records, and check it with `observability-setup status`. The running hooks
load from the plugin cache and the registered scripts from each repository's bundle, so nothing
new is recorded until you do. A repository you do not re-install keeps recording what it recorded
before and reports as outdated.

## [4.3.13] - 2026-10-11

### Fixed

- **The rule-enforcer bundle marker moves to `h2` (#174).** The pre-push template gained the
  new-branch push fix (`REMOTE_SHA=0000…0`) after `h1` was set, so an install from before that
  fix read as current. `/rule-enforcer` now reports such installs as outdated. The template's
  test moved to `tests/tcs-helper/`, so editing it no longer counts as a bundle change.

## [4.3.5] - 2026-09-05

### Added

- **The memory skills know about `declined.md`**, the new journal of structural things ruled out.
  `/memory-add` routes rejection wording (`rejected`, `declined`, `deferred`, `ruled out`,
  `decided against`) to it, and is told the distinction that makes the file worth having:
  `decisions.md` records what was chosen, `declined.md` records what was not and the condition that
  reopens it — written in the journal's own entry form, not as a one-line memory entry.
  `/memory-setup` scaffolds it, and the shipped `routing-reference.md` template carries a row.

  `/memory-sync` excludes it — and `routing-reference.md` — from the 24 KB bank budget. Neither is
  auto-loaded, and a journal pruned to fit a budget deletes the history it exists to keep; counting
  them would report a bank near its limit while the always-loaded cost had not moved.

- **`agent-author` warns that `memory:` silently widens the tool whitelist** (issue #85). Setting
  `memory: user|project|local` auto-enables `Read`, `Write` and `Edit`, and the write access is
  **general-purpose — not confined to the agent's memory directory**. Measured on Claude Code
  2.1.252 against a control differing in exactly that one frontmatter line: with the field, an
  agent declaring `tools: Read` had `Read, Write, Edit` and wrote to an absolute path outside its
  memory directory; without it, the same agent had no write tool at all.

  The danger is that the frontmatter denies it — `tools: Read, Grep, Glob` alongside
  `memory: project` still reads as read-only. Reviewer, explorer, security and audit agents are
  exactly the ones that would most benefit from remembering findings across runs, and exactly the
  ones that must not have this. Documented in `conventions.md` § Tool Scoping (with the measurement
  table), flagged on the `memory` row of the frontmatter reference, and added to `anti-patterns.md`.

  The auto-memory dependency is recorded alongside it: with auto memory disabled, `memory:` is a
  silent no-op, so an agent that relies on it must still work without it.

  Whether Anthropic scopes this later is tracked in #144.

- **Five subagent frontmatter fields the `agent-author` reference did not carry** (issue #85):
  `effort`, `observer`, `observerMessage`, `observeSubagents` and `experimental`.

  The issue reported two missing, a later spike found three. Reading the schema out of the shipped
  bundle in Claude Code 2.1.252 turned up five — `observeSubagents` and the shape of
  `experimental.cacheTtl` were on nobody's list, and none of the five appear in the documentation's
  own field reference either. Descriptions in the table are the schema's own wording rather than a
  paraphrase, so a later reader can tell what is quoted from what is inferred.

  `observer` gained a short section of its own. It is a **read-only background watcher** spawned on
  every run of the observed agent — concurrent with the work, fed activity digests, reporting via
  its own `ObserverReport` tool, never participating. That is a different mechanism from the
  `tcs-workflow` review agents, which see a finished diff, and it costs a second agent's budget per
  run. `observeSubagents` defaults to `true`, so on a fan-out the observation multiplies quietly.

## [4.3.1] - 2026-08-31

### Fixed

- **`finish-branch` worktree cleanup never ran.** Three independent defects stacked into one silent no-op, all verified rather than inferred:
  - `IN_WORKTREE=$(git rev-parse --git-common-dir | grep -v "^\.git$" && echo "yes" || echo "no")` captured the *pipeline's* output, so inside a worktree it evaluated to `"/abs/path\nyes"`, never the bare `"yes"` every later comparison tested for. Replaced with a `--git-dir` vs `--git-common-dir` comparison.
  - The path lookup `git worktree list --porcelain | grep -B1 "branch refs/heads/$BRANCH" | grep "^worktree"` returns **nothing**: porcelain records are `worktree` / `HEAD` / `branch` (optionally with `locked`/`prunable`), so the two lines are never adjacent. `grep -A1` — the variant in `git-worktree` — fails for the same reason. Replaced with an `awk` walk over the records; verified against a fixture containing detached and locked entries.
  - Even with both fixed, cleanup ran *after* `git branch -d/-D`, so a lookup by branch name could no longer match. The worktree root is now captured in Step 1 before any checkout or deletion, and removal runs before branch deletion — which is also the only correct order, since git refuses to delete a branch checked out in a live worktree.
- **`finish-branch` and `git-worktree` could destroy uncommitted work.** Both force-removed a worktree whose removal git had refused. `finish-branch` skipped the confirmation entirely when the user had already confirmed a *branch* discard — but untracked files were never on the branch, so that confirmation never covered them. `git-worktree` auto-forced in YOLO mode with no prompt at all. Neither named the files at risk. Both now stop on refusal, run `git status --porcelain -uall` to show exactly what exists nowhere else, and offer commit / move / delete. Never `--force` on our own initiative.

### Changed

- **`finish-branch` no longer offers discarding as a menu option.** Option 4 sat beside merge and PR at the moment the branch had just gone green, advertising the destruction of finished, passing work. The menu is now three options; discarding survives as an explicit-request-only path with the same typed-`discard` confirmation, which now enumerates the branch, its commits, and the worktree before asking. The `description` frontmatter and `argument-hint` no longer advertise it either — the description drives auto-trigger routing. Follows the same change upstream made in `obra/superpowers` v6.2.0.
- **`finish-branch` PR creation is forge-agnostic.** `gh pr create --fill` is used when the GitHub CLI is present; otherwise the skill points at the creation URL forges print on push, instead of assuming one tool.
- **`skill-author` § Instruction Purity now carves out discipline-enforcing skills.** "Strip on sight: rationale" is right for a procedural skill and wrong for one that enforces a rule against pressure, where the rationale *is* the mechanism — the counter-argument that fires while the model is talking itself out of the rule. `obra/superpowers` deleted exactly such a section as redundant prose and measured test-first behaviour fall from 8/10 to 5/10 under "just write it, tests after" pressure, on two model families. The convention now prescribes **relocation, not deletion** (each argument moves into the excuse → reality row where that excuse appears), states that an argument at the point of rationalization beats the same argument in a section already read past, and requires measuring an unsure cut with the subagent-probe method in `testing-with-subagents.md` rather than judging it redundant by reading. Recaps, restatements, and benefit-selling prose stay strippable.

## [4.3.0] - 2026-07-02

### Added

- **`rule-enforcer` batch/extraction mode — sweep `CLAUDE.md` + memory files and mechanize the enforceable rules in one pass.** The skill now has two entry modes. The existing interactive flow (describe one rule → 4-question triage → hand-off) is unchanged; a new batch mode is reached via `/rule-enforcer --scan` (or `--from-file <path>`). Batch mode scans the repo+project rule sources (root `CLAUDE.md`, nested `**/CLAUDE.md`, `docs/ai/memory/*.md`, transitive `@`-imports; `~/.claude/` global set is opt-in via `--scope global`), extracts the deterministically-enforceable rules, classifies each non-interactively against the existing `mechanism-matrix.md` (which stays the single source of truth), deduplicates against already-installed `tcs-git-helpers` hooks, and presents **one consolidated proposal table** plus a "left as guidance" list for judgment-only rules. A single confirm then hands each accepted rule to the existing author skills — no new writer, the Step 8 hand-off (and its slug-validation gates) is reused verbatim.
  - **Design:** Q1 (recurrence) is skipped and Q2/Q3/Q4 are inferred, documented as a batch-only exception in `docs/XDD/adr/0001`. Inspired by the aihero.dev "turn your CLAUDE.md into hooks" prompt, generalized across the full mechanism matrix (7 intervention points + CI + pre-push) with dedup and a single-confirm UX.
  - **New reference files:** `scan-sources.md` (source set + `@`-import policy + exclusions), `extraction-heuristics.md` (enforceable-vs-judgment filter, Q3 bucket cues, Q4 defaults, and the 7 canonical Q3 bare labels), `installed-enforcement-catalog.md` (dedup hint layer; live `.githooks/` + `hooks.json` inspection is authoritative).
  - **Safety:** slug-validation gate now also guards attacker-influenced scanned text; `--from-file` paths are confined (no `..`, no out-of-repo absolutes); personal `~/.claude/` content is paraphrased, never pasted into committed artifacts.
  - **Tests:** `test_batch_q3_labels.sh` (label↔matrix-heading drift guard), `test_batch_parity.sh` (batch inference == interactive mechanism, matrix read at runtime), `test_batch_security.sh` (slug gate + path confinement + doc-contract). All green; interactive self-tests unchanged.
- **`memory-claude-md-optimize` now points at batch mode.** When the optimizer detects `always/never/must` directives that look mechanically enforceable, it counts them and its report suggests running `/rule-enforcer --scan` after the optimization applies — a one-directional pointer (no back-call), so the optimizer relocates content and rule-enforcer mechanizes it, each authoritative on its own domain.

## [4.2.0] - 2026-06-30

### Added

- **`TCS Dark` theme, shipped natively via the plugin `themes/` directory.** Claude Code loads custom themes from each enabled plugin's `themes/<slug>.json` (auto-discovered, no `plugin.json` entry needed) in addition to `~/.claude/themes/`, since v2.1.118. Installing `tcs-helper` now adds **TCS Dark** to every user's `/theme` picker, and updates propagate via `/plugin marketplace update` — no per-machine file copying.
  - **What it is:** `base: "dark"` with four `overrides` — `claude: #0a84ff` (Apple blue accent, replacing the default warm clay/orange used for the response bullet, spinner, and "Claude" branding), `success: #34c759`, `error: #ff3b30`, `warning: #ff9f0a` (Apple system green/red/orange). Background, text, and syntax highlighting inherit unchanged from the dark base.
  - **Discovery:** verified against the installed binary (v2.1.195) — plugin theme loading confirmed (`join(plugin, "themes")` iteration, `themes` registered as a plugin component), so distribution no longer depends on the Docker-home template mechanism.
  - **Note:** a newly added theme file appears in the `/theme` picker only after a Claude Code **restart** (the theme index is built at startup); editing an already-loaded theme hot-reloads into the active session.

## [4.1.4] - 2026-06-03

### Fixed

- **`doc-product` default persona: removed a self-referential question that produced spurious `partial` findings.** The `config-explorer` persona's non-required `setting-impact` question read *"For that same setting, what happens if I leave it at its default?"* — referring back to the setting chosen in the preceding `setting-purpose` question. But the review harness runs every `persona × question` tuple as an **independent, stateless** `claude -p` call (the reader is explicitly told it has no context beyond the document corpus and never sees another question or its answer). So *"that same setting"* had no antecedent at runtime: the reader guessed which setting was meant and hedged, yielding a `partial` regardless of documentation quality — a false gap that was a persona artifact, not a doc problem. The question now re-establishes its subject independently (*"Pick the most prominent configuration option in the document. If you leave it at its default value, what happens?"*). Added a **self-contained-question** authoring rule to the persona file's Usage Notes so overrides and future questions don't reintroduce cross-question references.

## [4.1.3] - 2026-06-03

### Fixed

- **`doc-product` review mode no longer reports a vacuous `PASS` on Linux.** On systems where `/usr/bin/awk` is **mawk** (Debian/Ubuntu default), the persona parser in `scripts/lib-personas.sh` matched nothing: every indentation pattern used POSIX `{n}` interval regexes (`[[:space:]]{2}`, `{6}`, …), which mawk silently ignores. The work plan came out empty and `scripts/run-review.sh` emitted `{"outcome":"PASS","pages_tested":[],"tuples":[]}` with exit 0 — a dangerous false green where authors believed their docs passed a reader test that never ran. (macOS One True AWK supports intervals, so the bug never reproduced locally.) Three-part fix:
  - **Zero-coverage guard (`run-review.sh`):** an unfiltered run (`--page`/`--since` absent) that produces an empty work plan now exits `2` with a loud error instead of `PASS`. A zero-coverage run can never be a silent pass again.
  - **mawk-portable parser (`lib-personas.sh`):** all 44 `[[:space:]]{n}` interval patterns replaced with literal-space anchors (`/^  -/`, `/^      /`), since YAML indentation is fixed-width. Behaviour is identical on One True AWK; now also correct on mawk.
  - **awk-capability prereq probe (`run-review.sh`):** a functional self-test parses the bundled persona set before any work; if the local awk cannot parse it, the run fails fast (exit 2) with an actionable message rather than proceeding to a zero-coverage run.
  - Regression tests added: static interval-free guard (`lib-personas.test.sh` S5, with negative control), zero-coverage refusal (`run-review.test.sh` S8), and broken-awk prereq refusal (S9). `run-review.sh` exit code `2` is now documented in `modes/review.md`.

## [4.1.0] - 2026-05-11

### Added

- **`context-bridge` skill + `SessionStart` hook integration.** Bridges session continuity across `/clear` and `/compact` resets.
  - **Skill (`tcs-helper:context-bridge`)** — invoked by the user before running `/clear` or `/compact`. Introspects current session state (open TODOs, branch, in-flight specs under `docs/XDD/specs/`, recently active files, recent decisions, next steps), classifies whether `/clear` or `/compact` better fits the planned next work, and writes a structured Markdown checkpoint to `.claude/.session-checkpoint.md` (repo-local, gitignored). The skill announces the recommended slash command but does not invoke it — the user runs it.
  - **Hook (`scripts/session_start_context_bridge.py`)** — registered as a second `SessionStart` handler alongside the existing `session_start_reminder.py`. Fires after every session start; acts only when `source` is `clear` or `compact`. Reads the checkpoint, prints it to stdout (Claude Code injects it as additional context for the new session's first response), then renames the file to `.session-checkpoint.consumed-<timestamp>.md` so it cannot be re-injected on subsequent session starts. Silent no-op when no checkpoint exists or when source is `startup`/`resume`.
  - **Why:** large multi-turn sessions accumulate noise that compaction can mask, and `/clear` discards everything — losing the user's place. The bridge lets the user reset context aggressively without losing the thread.
  - **Discovery:** verified against the official Claude Code hooks reference (https://code.claude.com/docs/en/hooks.md) — `SessionStart` payload includes `source ∈ {startup, resume, clear, compact}`, and stdout from the hook is injected as additional context for the new session.

## [4.0.0] - 2026-05-11

### Changed (BREAKING)

- **`setup` → `memory-setup` rename.** The skill that provisions the memory bank (`docs/ai/memory/` + CLAUDE.md hierarchy) is renamed for two reasons:
  - It collided with `tcs-git-helpers:setup` (bare name `setup` in the `/` menu was ambiguous).
  - The new name slots into the existing `memory-*` skill family (`memory-add`, `memory-cleanup`, `memory-promote`, `memory-sync`, `memory-claude-md-optimize`).

  Source directory renamed (`plugins/tcs-helper/skills/setup/` → `skills/memory-setup/`). Frontmatter `name:` field, persona announcement string, and the two consumer templates (`templates/claude-root.md`, `templates/stacks/generic.md`) updated to reference the new name.

  **User-visible impact:** anyone who scripted `/tcs-helper:setup` must update to `/tcs-helper:memory-setup`. The skill's behaviour, output, and templates are unchanged — name only.

## [3.5.0] - 2026-05-07

### Added

- **`doc-product`: root README `## Documentation` section management** — `plan` and `write` modes now refresh a `## Documentation` section in the consumer repo's root `README.md` via the new shared script `scripts/update-readme-docs-section.sh`. Closes the discoverability gap dogfood feedback identified — visitors landing on a project's GitHub README now see a single top-level entry into the docs tree instead of having to track down scattered in-flow links.

  **Behaviour:**
  - Section is delimited by HTML marker comments (`<!-- doc-product:documentation:start -->` / `<!-- doc-product:documentation:end -->`) so subsequent runs replace the block content idempotently without touching surrounding README content.
  - Hand-written `## Documentation` sections **without** markers are detected and **left alone** — the script emits a warning suggesting the author wrap their section in markers if they want auto-refresh.
  - Insertion: before `## License` if present, otherwise appended.
  - Page ordering: canonical (`installation`, `setup`, `configuration`, `usage`, `template-syntax`, `instructions-json`, `troubleshooting`, `faq`) then remaining pages alphabetically.
  - Excluded: `README.md` (in-tree index), `CLAUDE.md`, `AGENTS.md`, `CONSTITUTION.md` — AI/project metadata, not user-facing pages.
  - Bullet text: H1 page title + (optional) one-sentence summary extracted from a `> blockquote` immediately following the H1. No blockquote → bullet is just the title link.
  - Missing root README → notice + skip (does **not** create one).
  - In-flow `[…](docs/foo.md)` references in surrounding prose are **untouched** — only the marker block and the section heading are managed.

  Wired into `plan` Step 7 (Final Report renumbered to Step 8) and `write` Step 10 (Final Report renumbered to Step 11). 33 new tests in `tests/update-readme-docs-section.test.sh` covering INSERT / UPDATE / APPEND / WARN / no-README / no-docs paths plus idempotency, dry-run, ordering, and bad-argument handling. Total doc-product suite: 404 passing (was 371).

## [3.4.2] - 2026-05-07

### Changed

- **`doc-product` SKILL.md: enriched mode-selection menu** — when `/doc-product` is invoked without a mode (or with an unrecognised mode), the receptionist's `AskUserQuestion` previously listed only bare option labels (`plan / write / extract / review`). Users had to read the mode files to know what each one did. The Mode menu is now a documented table under `Workflow / 1. Parse Mode`, with concrete one-line descriptions per mode plus the intended `plan → write → extract → review` flow. The receptionist pattern is preserved — descriptors are user-facing data, not mode logic.

### Fixed

- **`doc-product` review mode: `claude -p --output-format json` wrapper unwrapping** — `scripts/reader-test.sh` ran `jq -e '.found'` against the outer wrapper object instead of the nested model payload. `claude -p --output-format json` returns `{"type":"result","subtype":"success","result":"<inner-JSON-as-string>",...}` where the model's `.found`/`.answer`/etc. live inside `.result` as a stringified payload. The pre-fix script saw `.found` missing on the wrapper and routed every tuple through the `unparseable_response` branch — a uniform failure across every `/doc-product review` run against real `claude`. Fix: unwrap via `try (.result | fromjson) catch empty`, validate the inner has `.found`, and emit the inner JSON. The existing test stubs were also updated to emit the realistic wrapper shape (they previously emitted flat JSON, which masked the bug). New scenario S8 covers the wrapper-without-`.result` subtype path (e.g. `error_max_turns`).

### Changed (breaking — slash command rename)

- **3.4.1 rename reverted; `docs` skill renamed to `claude-docs` instead** — the 3.4.1 rename targeted the wrong skill. The `claude-docs` name belongs on the Claude-Code-documentation fetcher (formerly `/docs`), not on the user-facing-doc-authoring skill. Two corrective renames:
  1. **`claude-docs` (the doc-authoring skill from 3.4.1) → `doc-product`** — restores the spec-010 name. The skill directory, `name:` frontmatter, active-skill announcement (`tcs-helper:claude-docs` → `tcs-helper:doc-product`), all `/claude-docs {plan|write|extract|review}` invocations across mode files, gap-report template, personas-default header, `lib-personas.sh` comment, and `write-mode.test.sh` assertions are reverted to `doc-product`.
  2. **`docs` (the doc fetcher) → `claude-docs`** — the slot is now occupied by the skill that actually fetches Claude Code documentation. Updates: skill directory (`plugins/tcs-helper/skills/docs/` → `plugins/tcs-helper/skills/claude-docs/`), `name:` frontmatter, `tcs-helper:docs` → `tcs-helper:claude-docs`, and the `/docs {topic} --refresh` example in the cache header → `/claude-docs {topic} --refresh`.

  The cache output directory `docs/ai/external/claude/` is **unchanged**. Spec ID `010-doc-product-skill` remains as a historical reference. Previous `/claude-docs {plan|write|extract|review}` invocation is gone — use `/doc-product {plan|write|extract|review}`. Previous `/docs` is gone — use `/claude-docs`.

## [3.4.1] - 2026-05-07

### Changed (breaking — slash command rename)

- **Skill renamed `doc-product` → `claude-docs`** — initial dogfood feedback from Marcus: the v1 slash command `/doc-product` was unintuitive in TCS / MiYo contexts. Renamed throughout: skill directory (`plugins/tcs-helper/skills/doc-product/` → `plugins/tcs-helper/skills/claude-docs/`), `name:` frontmatter field, active-skill announcement (`tcs-helper:doc-product` → `tcs-helper:claude-docs`), all `/doc-product {plan|write|extract|review}` slash command invocations across the four mode files, the gap-report template, the personas-default header, the `lib-personas.sh` reference, the `write-mode.test.sh` test assertions, and "the doc-product skill" prose in error messages and template intros. Spec ID `010-doc-product-skill` preserved as a historical reference (the spec name is stable; only the skill identity changed). The output directory `docs/` is **unchanged** — the skill still writes user-facing documentation to a target repo's `docs/` tree.

  All 369 test assertions across 13 test files green. The previous `/doc-product` invocation is no longer available; users invoke `/claude-docs {plan|write|extract|review}` instead.

## [3.4.0] - 2026-05-07

### Added

- **`doc-product` skill — Phases 1–4 functional** — Mode-router skill (`/doc-product {plan|write|extract|review}`) for authoring and reviewing user-facing documentation. Implements all four modes per spec-010: `plan` (repo analysis + `docs/` skeleton), `write` (section-by-section drafting via discover → document → review), `extract` (settings → configuration page from TS / JSON Schema / Pydantic sources), `review` (persona-driven reader testing via `claude -p` subprocess). Includes built-in persona library, four skeleton templates, configuration + gap-report templates, and Bash parsers per source type. Phase 5 (dogfood) outstanding.

## [3.3.0] - 2026-05-06

### Added

- **`doc-product` skill scaffold (Phase 1 of spec-010)** — Skill skeleton with mode-router SKILL.md and TODO stubs for the four mode files. Routes `/doc-product {plan|write|extract|review}` via case-insensitive leading-token match with AskUserQuestion fallback. Mode bodies progressively disclosed.

## [3.2.0] - 2026-04-25

### Changed

- **`agent-author` conventions overhauled** — re-grounded in `rsmdt/the-startup` `docs/PRINCIPLES.md` (April 2026) and the actual ICMDA layout used by all `tcs-team` agents. Replaces the earlier Perplexity-based PICS draft. Updates: conventions.md (ICMDA + frontmatter schema + tool/model/color tables), description-patterns.md (first-50-char rule, third-person, `<example>` blocks), output-formats.md (typed-table per archetype), anti-patterns.md (PRINCIPLES § 4.5 list), canonical-agent.md (full ICMDA reviewer example), audit-output.md (ICMDA-aware audit checklist), SKILL.md (Mechanism Check as Step 1).
- **`skill-author` Mechanism Check** — symmetric Step 1 added before mode selection. Walks the load-bearing question from PRINCIPLES § 5.2 ("should output remain visible in parent conversation?"). Recommends handoff to `agent-author` if a subagent is the right mechanism instead of a skill.

### Added

- **Shared `decision-tree.md`** — identical content in both `agent-author/reference/` and `skill-author/reference/`. Sourced from PRINCIPLES § 5.2 sequential decision tree + worked examples + common confusions. Sync header in both files.
- **`agent-author/evals/pressure-scenarios.md`** — three persisted pressure-test scenarios (lazy spec, wrong mechanism, lazy audit) with expected behaviors, failure modes to watch, and 2026-04-25 baseline PASS verdicts. Per PRINCIPLES § 2.7 evaluation-first authoring; re-run after any non-trivial skill change.

## [3.1.0] - 2026-04-25

### Added

- **`agent-author` skill** — Authoring assistant for Claude Code subagents (mirrors `skill-author` for skills). Supports Create / Audit / Modernize modes. Enforces TCS opinions: `sonnet` as default model (rejects `inherit`), action-oriented descriptions with `Use PROACTIVELY`/`MUST BE USED` triggers, minimum tool sets per archetype, and fixed output formats. Includes reference docs (conventions, description-patterns, decision-tree, output-formats, anti-patterns) and annotated examples.

## [3.0.3] - 2026-04-11

### Fixed

- **`post_commit_reminder.py` JSON schema** — The PostToolUse(Bash) hook was emitting `{"hookSpecificOutput": "text"}` (string), which Claude Code rejects with "JSON validation failed". Fixed to emit the required object shape `{"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "text"}}`. Triggered after every `git commit` (non-amend). Tests updated accordingly (17/17 pass).

## [3.0.0] - 2026-03-30

### Breaking Changes

- **Removed `merge_hooks.py`** — Claude Code natively loads `hooks/hooks.json` from enabled plugins. The merge script and its 13 tests are deleted. The `/setup` skill no longer calls it.

### Added

- **CJK correction patterns** — 13 patterns ported from claude-reflect v3.1.0 (Japanese 8, Chinese 3, Korean 2)
- **False positive filtering** — Non-correction phrases ("no problem", "don't worry") are filtered out
- **Code block exclusion** — Correction keywords inside ``` code blocks are ignored
- **Confidence tuning** — Context-aware scoring: short text boost, long text penalty, multi-pattern boost (cap 0.95)
- **Tool error detection** — PostToolUse hook captures persistent tool errors (seen 2+ times), categorized by type (module_not_found, connection_refused, etc.)
- **Cross-category deduplication** — `find_duplicates()` checks all 6 Memory Bank files using Jaccard similarity
- **Semantic AI validation** (optional) — `semantic_detector.py` validates low-confidence items via `claude -p`. Disabled by default; enable by ensuring `TCS_SEMANTIC_VALIDATION` is not `false`.
- **Contradiction detection** — Flags conflicting entries during `/memory-add`, with keyword-based fallback when claude CLI unavailable
- **Test suite expansion** — 31 → 160 tests (5x increase)
- **conftest.py** — Shared pytest fixtures for all test files

### Changed

- **Hook input contract** — Scripts now read `cwd` from JSON stdin instead of `${PWD}` CLI argument. Fallback to `os.getcwd()` when `cwd` absent.
- **hooks.json** — Removed `"${PWD}"` from all hook commands
- **detect_learning()** — Refactored into 8-step pipeline with CJK-aware length calculation
- **`/memory-add` skill** — Added tool error auto-routing to troubleshooting.md, cross-category dedup, optional semantic validation, contradiction detection

## [2.1.1] - Previous

- Initial TCS fork of claude-reflect with Memory Bank integration

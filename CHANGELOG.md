# Changelog

All notable changes to The Custom Agentic Startup will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased] — live tests with obsidian-e2e

### Changed

- **The `obsidian-plugin` pattern's live-testing guide starts from `obsidian-e2e` (#399).**
  tcs-patterns 2.0.8, pattern version 4. A new plugin no longer writes its own harness for a real
  Obsidian: the guide builds on the npm package `obsidian-e2e` at an exact version, a thin launcher
  (build first, exit 3 when no Obsidian was found, English on every machine, clean-up in a
  container) and one shared test setup, with MMoMM-org/obsidian-orbital as the worked example. Live
  runs are described for a Linux container as well as a Mac, and six new gotchas are listed.

## [Unreleased] — pre-PR review

### Added

- **A review of the whole change before the pull request opens (#397).** tcs-workflow 4.5.0 ships
  the internal skill `pre-pr-review` and the read-only agent `pre-pr-reviewer`. On "Commit + PR" in
  `/implement` and "Push + PR" in `/finish-branch` (tcs-helper 4.10.3), the branch's diff is reviewed,
  with a second adversarial pass only when an executable path changes; findings are fixed or rejected
  with a reason for up to 3 rounds, and open findings are listed in the PR body. It is never called an
  approval: the PR reviewer still decides. `[tcs] pre_pr_review_paths_add` / `pre_pr_review_paths_remove`
  in `.claude/startup.toml` adjust which paths count as executable, read at the base commit.

## [Unreleased] — git skill and rule-specific refusals

### Added

- **`/tcs-git-helpers:git`, the form each guard accepts (#351).** A short skill an agent reads
  before committing, pushing, branching, merging or deleting a branch, and after a refusal: each
  action, the guard rule that refuses it, and a command form that passes. It covers override
  placement, the forms that work from a fresh shell (subagents), and the refusals from the git
  hooks and the Edit tool.
- **A drift test keeps the skill in step with the guards (#351).** It fails when the skill leaves
  a rule out, or when the skill or a reference names a rule or a `CLAUDE_ALLOW_*` override that
  does not exist.
- **A wait for the pull request after auto-merge is armed (#395).** tcs-git-helpers 2.9.0 ships
  `scripts/pr_wait.py`: it polls a pull request and ends with one `OUTCOME=` line when it is
  merged or closed, a change request or a failed required check lands, a conflict appears or
  auto-merge is switched off. `gh pr checks --watch` never shows a review, so a change request
  used to stop the merge unnoticed. The nudge hook names the command after `gh pr merge --auto`
  and `gh pr checks --watch`, and `/tcs-git-helpers:git` has the outcome loop in "After arming".

### Changed

- **Refusals point to the skill and give advice that fits the rule (#351).** Every tcs-git-helpers
  refusal names `/tcs-git-helpers:git`. `SANDBOX_CHAINED_GIT` no longer suggests a prefix override
  as if it always worked, and a refusal cites the reference for the rule that fired.
- **tcs-git-helpers nudges reach the model (#395).** The nudge hook wrote to stderr, which Claude
  Code does not show for a hook that exits 0; the nudges are now `additionalContext` on stdout.
  The hook also decodes the command's JSON escapes before matching: a trigger in a heredoc body no
  longer fires, and, as a side effect, a trigger on a line of its own in a multi-line command now
  does.

### Fixed

- **The pre-commit hook and the references advise an unstage the guard accepts (#387).** They
  said `git restore --staged`, which the guard refuses; now `git reset -q -- <file>`, and
  `git stash push -- <path>` to keep a change. Hook bundle h18.
- **finish-branch and git-worktree delete branches in forms the guard accepts (#384).** Their
  force delete now carries the `FORCE_BRANCH_DELETE` override as a call of its own; git-worktree
  forces only when a merged PR's head is the branch tip, and asks otherwise.
- **Merge and `--no-verify` refusals cite the right reference (#390).** A refused `gh pr merge`
  now points to the reference index, and a refused `--no-verify` to the destructive-operations
  reference, as the skill does. Before, both listed three references that did not fit. A test now
  fails when a refusal and the skill name different references for the same rule.
- **Git text in a heredoc after an earlier command is no longer refused (#385).** `cat >>
  notes.md <<'EOF'` after a `sed` on the same line kept the body in scope, and a git command named
  in it was refused. Now commands before the last `;`, `&&` or `||` ahead of the heredoc no longer
  decide whether its body is code; an interpreter that receives it or is named later on the line
  is still checked (`| bash`, `ssh host 'bash -s'`, `&& ./s.sh`), and so, newly, is one fed to
  `{ …; }`, `( … )` or `source`. Observability's copy of the check follows.

## [Unreleased] — background check-in observability

### Added

- **Observability records background check-ins and guard refusals (#369).** With
  `CLAUDE_OBSERVABILITY_ENABLED=1`, tcs-helper's check-in `Stop` hook and subagent background
  guard write `bg_checkin` records: each held turn, the 240-minute cap, each window end and each
  refusal. They carry counts, minutes, steps, yes/no and the refused caller's type, never command,
  task or prompt text, ids or paths. `report.py` shows them per source in a new "Background
  check-ins" section (arms by step, cap hits, median and longest window length, refusals by
  caller), and the denials report names the guard as `tcs-helper/subagent_bg_guard`. After
  switching recording on, start a new session.

## [Unreleased] — merge-gate and JSON nesting fixes

### Fixed

- **Override audit rows stay short and on one line (#379).** The audit writer cuts commands to
  256 characters and flattens them, whichever hook logs them.
- **`git-audit --overrides` survives a damaged or crafted log (#363).** Bad lines are skipped,
  terminal escapes are shown as `?`, and rotated log files are listed too.
- **tcs-git-helpers no longer blocks an agent's auto-merge over its own comments (#376).** On a
  pull request opened by a GitHub App, the `MERGE_WITH_FINDINGS` gate read the App's own reply to
  a review as a new finding, because the author's login carries an `app/` prefix its comments do
  not.
- **The denials report skips deeply nested rows on every Python version (#373).** Transcript and
  override-log rows nested more than 1000 levels are skipped before parsing. Python 3.14 parsed a
  100,000-level row the old `RecursionError` guard was meant to skip, and counted its override.

## [Unreleased] — background check-ins

### Added

- **tcs-helper reminds an idle session to check on its background work (#366).** A new `Stop`
  hook, `scripts/bg_checkin.py`: when the main session ends its turn with background work in
  flight and nothing else wakes it in time, it holds the stop once and hands Claude a ready
  one-shot `CronCreate` call with a constant check-in prompt. The check-in classifies each task and
  agent as done, running, stuck, failed or lost and reports it. Intervals back off from
  `[tcs] bg_checkin_minutes` (default 20, 0 = off, up to 240) and end with one final report 240
  minutes after the first hold; `claude -p`, the Agent SDK and `CLAUDE_CODE_DISABLE_CRON=1` are
  left alone. A check-in pinned in the hour a daylight-saving fall-back repeats still counts as
  scheduled at the second pass of that hour. Active on update; no setup step.
- **tcs-helper refuses background commands inside subagents (#366).** A new `PreToolUse(Bash)`
  hook, `scripts/subagent_bg_guard.sh`, refuses a background command inside a subagent or
  in-process teammate and names the alternatives: a foreground run with a timeout of up to
  600000 ms, the Monitor tool, or BLOCKED (environment). The main session and foreground calls
  pass; only `CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1` set at Claude Code start lifts it. Limits
  (session-only check-ins, teammates in their own sessions, `/goal`, the automatic move to the
  background after about 180 s, Windows) are in the tcs-helper README, "Background check-ins and
  the subagent guard". Recording these events in observability is #369.

### Changed

- **tcs-workflow implementer and reviewer briefs forbid waiting on an own background run (#366).**
  `implement-incremental` and `implement-direct` tell their subagents to run long commands in the
  foreground with a timeout of up to 600000 ms (or wait with Monitor), never to end the turn
  waiting on their own background run, and to report BLOCKED (environment) if a command cannot
  finish in time.

## [Unreleased] — dev tooling

### Added

- **`./scripts/dev/test.sh` writes a log of every run.** Each pytest/bats run leaves
  `.test-logs/<stamp>-<target>-<pid>/` (gitignored) with `env.txt` (commit, OS, the bash the bats
  suites run under, tool versions), `pytest.log`, `bats.tap` and `summary.txt` with only the failing
  tests, which is also printed at the end. `.test-logs/latest` points at the newest run; the last 20
  are kept.

## [Unreleased] — tcs-git-helpers harness check

### Added

- **tcs-git-helpers warns when a pull, merge or switch changes agent harness files (#343).** The new
  `post-checkout` hook and the extended `post-merge` hook print a warning, never a block, when
  `.claude/settings.json`, `.mcp.json`, hook scripts, `.githooks/*`, `CLAUDE.md`, `AGENTS.md` or similar
  files change, with an `inspect` and an `undo` command and a line for an AI agent that ran the pull.
  `TCS_ENABLE_HARNESS_CHECK` and `.githooks/harness-paths` tune it. Update tcs-git-helpers and run
  `/tcs-git-helpers:git-setup --update` in each repo. Gaps, residual risk and the recommended git,
  GitHub, agent and runtime setup around the check: `plugins/tcs-git-helpers/references/harness-check.md`.
- **tcs-git-helpers records harness warnings and lists them with `git-audit --harness` (#345).** Each
  critical warning and each tamper notice is appended as one JSON line to
  `<plugin data dir>/audit/harness.jsonl`; `/tcs-git-helpers:git-audit --harness` shows the newest
  records of the repository. The log is advisory (a missing record proves nothing). Hook bundle h17:
  run `/tcs-git-helpers:git-setup --update` in each repo.

### Fixed

- **tcs-git-helpers `pre-commit` no longer misses a credential early in a staged `.claude/` JSON or
  JSONL file larger than the pipe buffer (#343).**
- **tcs-git-helpers `post-checkout` no longer reports your own changes after your branch was
  squash-merged (#352).** Switching to the updated `main` listed every harness file the pull request
  touched as "changed by this checkout", with an `undo` that restored nothing. Paths identical before
  and after the checkout are now left out. Run `/tcs-git-helpers:git-setup --update` (bundle `h15`).
- **tcs-git-helpers `MERGE_WITH_FINDINGS` no longer blocks the merge an approving review approved
  (#358).** A review in state `APPROVED` with a body ("Approved `<sha>` — no findings") counted as a
  new comment and denied `gh pr merge --auto`. Approving reviews no longer count; commenting reviews
  with a body still do. Update the plugin; no `git-setup --update` needed.
- **tcs-git-helpers config parser no longer stalls on a long blank-padded `.githooks/.config` line
  (#346).** The 320-character cap now applies before whitespace trimming, whose cost grew with the
  square of the line length. Run `/tcs-git-helpers:git-setup --update` (bundle `h16`).
- **tcs-git-helpers cleanup hints name the hook or plugin update `git-audit --cleanup` needs first
  (#341).** The SessionStart brief, the nudge after `gh pr merge` and the refusal itself now say
  what to update, then to run the cleanup.
- **tcs-git-helpers `git-setup --with-gha` always recognises its own `pr-title-check.yml`.** The
  header test piped `head` into `grep -q` under `pipefail`, so `head` could die of SIGPIPE and the
  plugin's own workflow be left stale as a foreign file. Update the plugin; no `git-setup --update`
  needed.

### Changed

- **tcs-git-helpers `/git-setup` installs on its own branch (#340).** On the default or a protected
  branch it creates `chore/git-hooks-<plugin version>` before writing, so the hooks land in their own
  pull request.

## [Unreleased] — prompt-author

### Changed

- **The statusline configurator no longer asks for a plan and token budget for the enhanced variant (#336).**
  Its budget bar reads `rate_limits` from the payload, so the plan only drives the fallback bar
  without `rate_limits`; the configurator writes `plan = "auto"`. The standard variant keeps one
  plan question, worded as the session-cost colours it sets. New `--plan pro|max5x|max20x|api`
  skips the question. `ccusage` is reported as optional instead of "token budget bar unavailable".

### Added

- **The statusline and `/context-status` measure context against the auto-compact point (#332).**
  New tcs-helper skill `/context-status` prints one line, e.g. `Context: 310K of ~367K until
  auto-compact (84%) — limit 400K from default`. The limit is resolved from
  `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, then `autoCompactWindow` in settings, then the model default
  (400K on native-1M models). An opt-in nudge, `[tcs] context_nudge = <1..100>` in
  `.claude/startup.toml` or `~/.claude/startup.toml`, adds one sentence to Claude's context when the
  session reaches that percent. All three statusline variants now show the percent of the
  auto-compact point, and `[thresholds.context]` means that percent; re-run
  `./scripts/the-custom-startup-configure-statusline.sh` (or `install.sh`) to install the provider
  copy, without which the statusline keeps the full-window figure. `/tcs-workflow:implement` shows
  the line at each phase boundary and offers Checkpoint + /compact. Known gap: a session launched
  with `--autocompact` is not detected. See docs/guides/statusline.md "Context percent".

- **tcs-helper can save an automatic checkpoint at every compaction (#319).** Opt-in with
  `[tcs] compaction_checkpoint = true` in `.claude/startup.toml` or `~/.claude/startup.toml`. The
  compaction summary ends with a `## Session checkpoint` section, which is saved to
  `.claude/.session-checkpoint.md` and restored after `/clear` or at the next session start within
  3 days. A `/context-bridge` checkpoint always wins; nothing is written unless git ignores the
  file. Decisions are logged to `${CLAUDE_PLUGIN_DATA}/compaction-checkpoint.jsonl`. See the
  tcs-helper README "Automatic compaction checkpoint".

- **`/security-baseline` audits and sets up Claude Code security settings (#298).** New tcs-helper
  skill. It reads the settings layers on this machine and reports HIGH, MED and LOW findings with
  a coverage block. Profiles: macos-host, linux-native, container. `setup` shows diffs and writes
  only after an explicit yes, through a content-bound single-use plan that expires after 15
  minutes. It never touches managed settings and never proposes an allow rule for itself. The tool
  binds approval to the shown content but cannot prove a human typed the yes.

- **The observability report can count denials from session transcripts (#300).** Claude Code
  records no event when a hook, a rule or a permission prompt blocks a tool call, so the report
  reads the local transcripts instead: per category, hook rule and week, with override counts and
  the list of what it cannot see. Opt-in per source with `denials = true` in
  `.claude/observability-sources.toml`; period via `--denials-weeks N` or `--denials-since DATE`.
  Reads local files only and never prints command or message text. See the README "Denials" part.

- **tcs-git-helpers can ask before irreversible actions (#299).** Opt-in: list commands and paths in
  `.githooks/ask-guard.conf` (terraform apply, migrations, IAM) and Claude Code asks before running
  them. Update tcs-git-helpers and run `/tcs-git-helpers:git-setup --update` for the example file.

- **tcs-helper's `skill-import` pins skills to a commit SHA and scans them before install (#297).**
  Executables need a yes each; network calls, credential reads, dynamic execution, outside
  writes and injected instructions are flagged. `skill-evaluate` blocks adoption on an
  unacknowledged flag. Update tcs-helper.

- **tcs-git-helpers denies chained `.git/config` writes under the sandbox template (#311).**
  `git push -u …; echo $?` stayed sandboxed, set no upstream and exited 0; the new rule
  `SANDBOX_CHAINED_GIT` says to run such a command alone. Update tcs-git-helpers.

- **tcs-git-helpers makes git work under the Bash sandbox (#303).** `git-setup` offers a settings
  template that runs push/fetch/pull, branch creation, `git remote` and `gh` unsandboxed and
  write-protects `.githooks/`; `scripts/git-sandbox-repair.sh` sets an upstream a sandboxed
  `push -u` missed. Run `/tcs-git-helpers:git-setup --update`.

### Fixed

- **Headless `claude -p` calls in tcs-helper no longer run the repository's hooks (#342).** The
  memory hook's semantic checks (`scripts/lib/semantic_detector.py`) and the doc-product reader
  test (`reader-test.sh`) started `claude -p` in the user's repository, which loads its
  `.claude/settings.json` without a trust prompt. A `SessionStart` hook planted by a pull, as in
  the AI-Hulud campaign, would have run unseen. Both now pass `--setting-sources ""`,
  `--settings '{"disableAllHooks": true}'` and `--strict-mcp-config`.

- **tcs-git-helpers handles a read-only `.githooks/` mount (#324).** In a container that mounts
  `.githooks/` read-only, `git-setup` reported a lock held by another run that did not exist, and
  the branch-switch guard trusted `dangerouslyDisableSandbox`, which cannot lift a mount. The lock
  now says the directory is not writable, the guard denies a hook-changing switch whenever the
  hook process cannot write `.githooks/`, and the docs give the host-terminal commands.

- **tcs-git-helpers stops a sandboxed branch switch from half-failing on `.githooks/` (#322).**
  With `.githooks/` write-protected, `git switch` to a branch with different hooks moved HEAD and
  left the old hook files behind for a later `git commit -a`. The new rule
  `SANDBOX_GITHOOKS_SWITCH` denies the switch, and `pre-commit` refuses a commit mixing
  `.githooks/*` with other paths. Update tcs-git-helpers and run `/tcs-git-helpers:git-setup --update`.

- **The global CLAUDE.md template no longer sends Claude into plan mode on its own (#281).** The
  tcs-helper template's "Use Plan Mode before tasks touching more than 2 files" made Claude call
  `EnterPlanMode` itself. It now asks for a plan first (`/tcs-workflow:xdd` for a feature, a short
  plan in chat otherwise) and leaves Plan Mode to the user. Replace that line in a copied
  `~/.claude/CLAUDE.md` too.

- **tcs-git-helpers no longer denies reading `core.hooksPath` without `--get` (#280).**
  `git config core.hooksPath` (also with `--local`, `--global`, `--show-origin`) only prints the
  value, but `HOOKSPATH_OVERRIDE` refused it. The key as the clause's last token with no write
  flag now counts as a read; `--unset`, `--replace-all`, `--add`, `set`, `unset` stay refused.
  Update tcs-git-helpers.

- **tcs-git-helpers' Edit/Write and worktree-exit guards block when they fail themselves (#296).**
  A crashed or timed-out guard used to let the call through; these three now set
  `onFailure: "block"`. The Bash guard stays fail-open so Bash remains usable to repair a broken
  hook. Needs Claude Code 2.1.295+. Update tcs-git-helpers.

- **tcs-team `review-security` checks coding-agent configuration in a diff (#301).** Broad allow
  rules, removed deny rules, sandbox weakening, new hooks, MCP servers and plugin sources, and
  instruction changes that skip confirmation are reviewed as dependencies, with a new checklist
  section and finding category `agent-config`. Update tcs-team.

- **Issue, comment and review text is treated as data, not instructions (#295).** `tcs-issues`
  (`issue`, `link-issue`, the comment-read hook) and `tcs-workflow` (`pickup`, `receive-review`)
  report a request in that text to run, push, fetch or change settings instead of acting on it; a
  review item asking for such an action is classified Question. Update both plugins.

- **tcs-git-helpers `pre-commit` scans every staged file for pasted credentials (#294).** Content
  was checked only under `.claude/`; a token in `src/config.ts` passed. Now every added line is
  checked for GitHub, Anthropic/OpenAI, AWS, Slack and GitLab tokens and private key blocks; the
  message names file and kind, never the value. **What to know:** run
  `/tcs-git-helpers:git-setup --update`; exempt fixture paths in `.githooks/exclude-paths`.

### Added

- **tcs-git-helpers denies `gh pr merge` while a PR has unaddressed review findings (#292).**
  A PR was merged 25 seconds after CodeQL had posted two review threads, with every check green.
  The guard now lists unresolved threads, change requests, comments after the last commit, open
  code-scanning alerts and running checks, and denies the merge until they are handled. **What to
  know:** the override is `CLAUDE_ALLOW_MERGE_WITH_FINDINGS=1`; a failed GitHub lookup allows the
  merge. Update tcs-git-helpers.

- **`/tcs-helper:prompt-author` writes, audits and ports prompts outside Claude Code skills and
  agents (spec 023, #250-#253).** It covers API system prompts, subagent briefs, AGENTS.md and
  GEMINI.md, chat templates, and non-Claude targets (OpenAI, Google, small local models). Each
  finding or change cites an entry in a shared failure catalog (PA-01 to PA-52, 33 entries), and
  the catalog is now the single source for skill-author, agent-author and
  memory-claude-md-optimize, which cite it instead of restating rules. It ships a lint
  (`prompt_lint.py`) and two before/after runners: `prompt_eval.py` for any target, with consent
  gates, a cost ceiling and judge validation against your labels, and `eval_compare.py` for
  plugin-eval suites. Writing an AGENTS.md, GEMINI.md, `*.prompt.md` or `prompts/` file now shows a
  one-line reminder to audit it. **What to know:** a live run asks for consent per provider and
  runs only with an explicit `--max-cost-usd`; local models need Ollama. Update tcs-helper. See
  `plugins/tcs-helper/skills/prompt-author/SKILL.md`.

- **The `obsidian-plugin` pattern now explains how to test against real Obsidian (#289).** A new
  `reference/live-testing.md` describes a harness that launches Obsidian on a throw-away vault
  and profile, drives it over CDP, and captures every mockup state on desktop and phone, in light
  and dark, refusing to write an image it cannot verify. Seventeen Obsidian 1.15 gotchas found
  that way are filed under the harness, the API reference or the UI conventions. Proven on
  macOS only. Update tcs-patterns, then `/tcs-patterns:patterns-setup update` where
  `obsidian-plugin` is installed.

### Fixed

- **Five large skills no longer lose their last steps when a session compacts mid-skill (#274).**
  Claude Code keeps only the first ~5,000 tokens of a skill after compacting; `rule-enforcer`,
  `memory-claude-md-optimize`, `obsidian-plugin`, `bff-entry-points` and `event-sourcing` were
  larger, so their hand-off, report or checklist steps disappeared. That detail now lives in
  `reference/` files read at the step, and a test holds every SKILL.md body to 17,000 bytes.
  Update tcs-helper and tcs-patterns, then `/tcs-patterns:patterns-setup update` where the three
  patterns are installed.

- **Three tcs-patterns defects (#273).** `mutation-testing` no longer pipes the Stryker run
  through `tail`, which dropped every surviving mutant; `frontend-testing` no longer allows a
  `fetch` mock its own reference forbids; `observability`'s one-event-per-request test now covers
  every exit, not only the throwing one. Update tcs-patterns, then run
  `/tcs-patterns:patterns-setup update` in repos that installed these three.

- **The TDD rationalization tables now say what to do instead (#272).**
  Rows such as "Later never comes" or "I'm fixing this now" only restated the rule; each row in
  `xdd-tdd/reference/iron-law.md` and `test/reference/failure-investigation.md` now names the next
  action (reproduce the bug first, run a suspected flaky test 3 times, mock only at the process
  boundary). Update tcs-workflow.
- **`/implement` no longer reads a broken environment as a spec problem, or a missing status as
  done (#271).** An environment failure has its own `BLOCKED` cause and is never escalated, a
  report without a `Status:` line counts as `NEEDS_CONTEXT`, and the suite gate compares failing
  tests against a baseline recorded before the first task, by test id. Update tcs-workflow.
- **Shell and awk examples in seven skills no longer turn into words of your request (#270).**
  `$0` and `$1` in a SKILL.md are skill-argument placeholders, so `/issue create …` rendered its
  board lookup as `sed … "title"`. They are escaped now, and a test rejects a new unescaped one.
  Update tcs-workflow, tcs-issues and tcs-helper.
- **The brainstorm visual companion can no longer be driven by another web page (#269).** Any
  page open in the browser could connect to its localhost port and write the click events the
  agent reads back as your input. The URL the agent gives you now carries a per-session key, and
  the server refuses every request and WebSocket without it or from a foreign origin. Oversized
  WebSocket frames are refused, and `$&` in a screen is no longer rewritten. **What to know:**
  open the complete URL, including `?key=`. Update tcs-workflow.
- **Stopping the brainstorm visual companion no longer reports a failure for a server that is
  already gone.** A dead but unreaped server process counted as running. Update tcs-workflow.
- **`git restore` on a directory or glob is now denied like `git restore .`.** Named files stay
  allowed, so an agent can still discard its own edit without an override. Update
  tcs-git-helpers.
- **The tcs-git-helpers guard catches destructive git commands it used to miss (#268).** A quoted
  `git -C "<dir>"`, `bash -lc` and `bash -e -c` wrappers, `git push -f`, `git restore .` and
  `git push --no-verify` were allowed, and the dry run `git clean -ndx` was denied. All are
  decided correctly now, and both command corpora run through the hook in CI. Update
  tcs-git-helpers.
- **`/implement` now asks each implementer for the status it branches on (#250).** Both tiers
  branched on `DONE`, `DONE_WITH_CONCERNS`, `NEEDS_CONTEXT` and `BLOCKED`, but the brief never
  requested one, so a missing-context or blocked task could come back as an unlabelled report.
  The brief now defines all four values. Update tcs-workflow.

- **`/review` reviewers now return findings in the shape synthesis sorts on, and stay in scope
  (#251).** The brief requests severity, confidence and location for every finding, forbids git
  commands that change the worktree, and limits reviewers to the reviewed range and its files, so
  a teammate's uncommitted work is no longer flagged. Update tcs-workflow.

- **Memory capture can no longer be steered by text inside the session it classifies (#253).**
  `/memory-add` asks `claude -p` whether a message is a learning and whether two entries
  contradict. Both prompts pasted that text in undelimited, so an instruction inside it could
  change the verdict. The text now sits in its own tag, its copies of that tag are escaped, and the
  prompt marks it as data. `prompt_lint` reports no errors in the repo. Update tcs-helper.

- **`/review staged`, `/review <PR>` and `/review <branch>` now review the right diff (#258).**
  The range was always taken from the checked-out `HEAD`, so a staged review was given the
  branch's commit history and a PR or branch that was not checked out got the current branch's
  changes. Each target now resolves its own boundary. Update tcs-workflow.

- **The observability load report no longer merges your User and Project `CLAUDE.md` (#262).**
  Paths outside the repo are recorded by file name only, so `~/.claude/CLAUDE.md` and the
  project's `CLAUDE.md` printed as one line with the sum of both. A path that loaded under more
  than one scope now gets one line per scope, such as `CLAUDE.md [User]` and
  `CLAUDE.md [Project]`. A path with a single scope reads as before.

- **`/git-setup` repos now keep Claude Code's approval file and tokens out of git.**
  `.claude/settings.local.json` stores "don't ask again" commands verbatim, tokens included, and
  Claude Code ignores it only through the machine's global excludes. `pre-commit` (hook bundle
  h10) blocks the staged file and credential-shaped values in staged `.claude/*.json` and
  `*.jsonl`, without printing them; removing a leaked file still commits. `git-setup` writes
  `.claude/.gitignore` with the rule. Update tcs-git-helpers and re-run `/git-setup`.

- **The "I keep forgetting" hint now names a command that exists.** When a prompt carries a
  recurrence phrase, tcs-helper suggests triaging it as a rule. The hint said `/enforce-rule`,
  which was never a command; it now says `/tcs-helper:rule-enforcer`, and a test checks that the
  suggested skill ships. Update tcs-helper.

### Added

- **tcs-issues blocks reading a GitHub issue without its comments.** Twice, work was recommended
  from an issue's title or body that its comments showed was already done. A PreToolUse hook now
  denies `gh issue view` reads that skip the comments (a plain view, or `--json` with `body`
  and no `comments`), and a PostToolUse hook adds a note after `gh issue list`. `/pickup` now
  loads the comments with the issue. **What to know:** add `--comments`, or `comments` to the
  `--json` fields; `--web` and status-only reads such as `--json state` are not blocked. Update
  tcs-issues and tcs-workflow. See `plugins/tcs-issues/README.md`.

## [Unreleased] — model tiers

### Added

- **`/xdd` classifies a spec's model tier and `/implement` escalates by a ladder (#158, spec 022).**
  A spec is `routine`, `hard` or `frontier`, confirmed with you at step 6. `/implement` dispatches
  each task on the model that tier maps to and moves it up (haiku, sonnet, opus, opus with max
  effort, fable) after a complexity BLOCKED or two review failures in a row. Fable is never used
  without your consent, because it can bill usage credits. **What to know:** max effort needs
  Claude Code 2.1.292 or later, and `CLAUDE_CODE_EFFORT_LEVEL` in your environment overrides it.
  The implement-incremental review loop is now bounded instead of repeating until PASS. Not
  covered: the fable usage-credit consent paths could not be tested (#242). Update tcs-workflow.
  See `plugins/tcs-workflow/README.md`, section Model Tiers.

## [Unreleased] — observability v2

### Fixed

- **`report.py` no longer counts a record twice when two configured homes are one directory
  (#245).** Inside a dev container, `~` is the bind-mounted `claude-docker-home`, so a sources
  config listing both doubled every figure for that repository. Each physical home is now read
  once; both still get their status line.

- **A session now says when it records nothing because the observability bundle is missing from
  its `$HOME` (#246).** A repository whose hooks were installed on the host recorded nothing
  inside its dev container, and the reverse, with no error anywhere. **What to do:** update
  tcs-helper; if a session warns, run `/tcs-helper:observability-setup install` in that
  environment.

### Added

- **The observability recorder now records a typed `/plugin:skill`, a named subagent dispatch and
  git operations (#165, #166, #172, spec 021).** A skill you type made no `Skill` tool call, so
  it never showed up; a subagent dispatch showed only the agent type it became; and a destructive
  git command left no trace. Skill records now carry `route: typed` or `tool`, a new dispatch
  record carries the agent type and spawn name, and a new git record carries the subcommand, flag
  names, override-variable names and who ran it (main session or subagent), never values or the
  command line. `report.py` counts both skill routes, credits a dispatched agent through its
  name, lists a name that matches nothing as `uncreditable`, and gains a "Git operations" section.
  `observability-setup` calls a repository with only some of the hooks `OURS-INCOMPLETE`.
  **What to do:** after updating tcs-helper, run `/tcs-helper:observability-setup install` in
  every repository that records; nothing new is recorded there until you do.
  Not covered: git calls made through `xargs`, `find -exec` or a script file are not recognised.
  An interactively named subagent is credited once, through its dispatch; the report dedupes the
  spawn-name record.

### Changed

- **The record file is now `0600` and its directories `0700`**, because it now holds commands'
  shapes. `args` is also on the reduced-mode deny list.
- **The git guard returns early for a Bash call with no `git` in it (spec 021).** About 59 ms
  became about 4 ms per call; calls that mention `git` are checked as before. Update tcs-git-helpers.

## [Unreleased] — tcs-git-helpers setup and pre-push fixes

### Changed

- **`/xdd` counts components by unit, not by function (#161).** Two new helper functions no
  longer count as two components when the classifier picks the Direct or Incremental tier.
- **`/xdd-sdd` flags a new unit missing from the Building Block View (#223).** One named only
  in an example, interface or data model is now a validation finding.
- **Two shell constructs that break on one CI leg are now rejected by a test (#226).** BSD-only
  `[[:<:]]`/`[[:>:]]` fail open under glibc, and a bare `timeout` in bats exits 127 on macOS.
  `tests/test_shell_portability_lints.py` checks every tracked shell file; a deliberate use
  carries `# lint-ok: <name>`.

- **`xdd-tdd` now triggers on a plain implementation request (#238).** Its description named no
  trigger a request contains, so the skill fired only when typed. Measured with the new eval
  cases: a plain "add this function" request invokes it in 3 of 3 runs (0 of 3 before), and a
  documentation-only request still does not. When the user explicitly postpones tests, it is
  still not invoked unless typed.
- **tcs-workflow has its first eval suite, and skill-author asks new plugin skills for one (#84).**
  `plugins/tcs-workflow/evals/` holds four `claude plugin eval` cases for `xdd-tdd` and `review`, each
  shown to score lower when the rule it defends is weakened. They run locally only;
  `evals/README.md` lists the command, the scores and the cost (about $5 for the suite). The
  `xdd-tdd` trigger case scores 0: the skill does not fire unless it is typed.
- **The testing and mutation-testing patterns name the checks that pass while code is wrong (#227).**
  `testing` gains `reference/expectation-sources.md` (expectations that come from the code under
  test, agreement and partition tests, stubs, parser fixtures); `mutation-testing` gains
  `reference/verdict-pitfalls.md` (fixtures that miss the gap, vacuous digests, stale `.pyc`).
  Both patterns are now version 2: run `/tcs-patterns:patterns-setup update` where installed.
- **`/receive-review` checks a reviewer's proposed fix before applying it (#227).** A correct
  finding is no evidence that its remedy works: the Accept path now tests the fix against the
  current contract, its reach, platform facts and its surroundings, and says which half it took.
- **`/skill-author` knows two more failures (#227):** a backend that waits for a TTY an agent
  never has, and a display label with a parenthetical reused as an exact lookup key.

### Fixed

- **JSON files people read keep their umlauts (#226).** The learnings backup and the
  `/link-issue sync` plan wrote `ä` as `\u00e4`. A new test requires every `json.dump` in
  shipped code to set `ensure_ascii` or mark its output machine-read.

- **tcs-helper reminds you to audit a skill or agent you just wrote (#226).** After a `SKILL.md`
  or an `agents/**.md` is written, a hook points at `/tcs-helper:skill-author` or
  `/tcs-helper:agent-author`. Remove any personal `~/.claude` hook that does the same.

- **`/tcs-git-helpers:git-audit --cleanup` removes what worktree agents leave behind (#226).**
  A clean `.claude/worktrees/agent-*` worktree of a merged PR, its branch, and the merged
  `worktree-agent-*` base branch are now listed and cleaned. Dirty agent worktrees and your own
  worktrees are left alone. Update tcs-git-helpers.

- **`/tcs-helper:observability-setup` finds its installed dispatcher again.** Its lookup pattern
  left out the plugin cache's version directory, so it never matched and the skill fell back to a
  repo checkout. It also sorted versions as text, which would rank 4.9 above 4.10.

- **The SessionStart hint no longer tells you to downgrade your hooks (#221).** When a repo's
  hooks were newer than the installed plugin, it still said to run `git-setup --update`, which
  would copy the older hooks over them. It now tells you to update the plugin, and git-setup
  refuses to install in that case.

- **`/tcs-git-helpers:git-audit --cleanup` works from a Claude session again (#216).** The
  sandbox blocks the cache the cleanup writes, and the script crashed on that instead of going
  on. It now warns and lists the merged branches it just looked up.

- **The git guard no longer blocks a heredoc or commit message just because it mentions
  `bash -c` (#213).** One such mention made the guard check the whole text again, so a
  destructive git command described in the same body was blocked as if it were run. Commands
  that really execute a shell are still checked.

- **The `implement` review agents no longer touch your stashes or working tree (#156).** A
  code-quality reviewer wrapped a check in `git stash` / `git stash pop`. The stash saved
  nothing, so the pop applied an unrelated stash of yours. Reviewers now use read-only git and
  test mutations in a separate copy. `tdd-guardian` lost the write tools it never needed.

 the new-branch push fix now show as outdated
  (#174).** The bundle marker stayed at `h1` through two template changes, so the drift check
  called old installs current. It is now `h2`, and CI rejects a template change without a bump.
  **What to do:** if `/rule-enforcer` reports the marker differs, re-install the hook.

- **The "cache-write skipped" message no longer gives wrong advice inside Claude Code's Bash
  sandbox (#160).** It told you to check write permissions on a directory that the sandbox
  blocks by policy. It now names the sandbox and says the skip is harmless. Install the new
  hook bundle (`h9`) with `/tcs-git-helpers:git-setup --update`.

- **The `post-merge` hook now clears the stale-branch cache when nothing is stale (#206).** It
  only wrote the cache when it found stale branches, so rows from an earlier run stayed in it.
  A failed `gh` query still leaves the cache alone. The cache it writes now also carries the
  timestamp header, so `git-audit --brief` can report its age again (#208). **What to do:** run
  `/tcs-git-helpers:git-setup --update` in each repo to install the new hook bundle (`h8`).

- **The session-start cleanup hint no longer names a branch `gh pr merge --delete-branch` already
  deleted (#203).** `gh` pulls before it deletes the local branch, so the `post-merge` hook
  recorded the branch as stale-merged while it still existed, and the SessionStart hint and
  `git-audit --brief` kept pointing at a `--cleanup` with nothing to do. Both now count only
  cached branches that still exist locally.

- **Plugin hooks now run when the plugin is installed under a path with a space (#175).** Six
  tcs-git-helpers hooks and the tcs-patterns ESLint hook put `${CLAUDE_PLUGIN_ROOT}` into their
  shell command unquoted. Claude Code substitutes that path before the shell splits the command,
  so a space in the install path (for example a macOS home directory such as
  `/Users/Jane Doe`) turned the path into several words, and the hook never executed. The
  destructive-git-op guard, the edit-on-`main` guard, the git-internals guard and the
  worktree-exit guard all looked installed and enforced nothing, with no error shown. The
  commands are now quoted, and a test runs every plugin hook from a path with a space.
  **What to do:** update the plugins (`/plugin`). The running hooks load from the plugin cache,
  so nothing changes until you do.

- **`/tcs-git-helpers:git-setup` no longer refuses a repository whose `core.hooksPath` already
  points at its own `.githooks` (#181).** An absolute path, `./.githooks` or a symlinked spelling
  was reported as a foreign hooks path and setup aborted. **What to do:** nothing; the next
  `--update` accepts it and rewrites it to the relative form.
- **`git-setup`'s conflict detector no longer lets a warning hide an abort (#181).** When several
  conditions fired, the detector reported the highest exit code rather than the most severe, so
  a foreign hooks path plus an outdated install went into the update flow instead of stopping,
  and hand-written hooks plus a stray `.git/hooks` file skipped the per-file diff before
  overwrite. Severity is now ranked ABORT > CONFLICT > WARN.
- **`pre-push` no longer warns on every push when `gh` is logged in as an account that cannot
  see the repository (#184).** Common with two GitHub accounts on one machine, where the push
  credential comes from outside `gh`: the push works, but every push printed "gh error (exit 1)
  … check gh CLI status" with nothing to check. That case is now silent and still fails open;
  genuine `gh` failures keep warning. **What to do:** run `/tcs-git-helpers:git-setup --update`
  in each repository (hook bundle h7).
- **The destructive-git-operation guard can no longer be bypassed with a git global option (#171).**
  `git -C <path> reset --hard`, `git --no-pager reset --hard` and `git -c k=v push --force` ran
  without a refusal: 18 of the 20 rules only recognised `git` directly followed by the subcommand.
  That included `git -C <abspath>`, the form the override guidance recommends. Every rule now sees
  through global options, `-c core.hooksPath=…` is caught in any position and any letter case, and
  a path ending in `.git` no longer counts as the `git` command. The rules that check repository
  state (push to a closed PR, a branch from unfinished work, resuming a squash-merged branch) now
  check the repository `-C` names. **What to do:** nothing. Commands that were silently allowed
  before can now be refused; override them as usual with `CLAUDE_ALLOW_<RULE>=1` as the first
  token.
- **Setting `core.hooksPath` through `git config` can no longer slip past the guard (#192).**
  Lower-case `core.hookspath`, `--file <f>`, several options, `git config set`, and a write
  chained after a read such as `git config --get core.hooksPath && git config core.hooksPath …`
  were all allowed. Each disables every `.githooks/` hook without the setup sentinel. They are now
  refused; reads stay allowed. A key like `core.hooksPathology` is no longer refused by mistake.
  **What to do:** nothing.

## [Unreleased] — tcs-patterns selective install

### Changed

- **BREAKING: `tcs-patterns` 2.0.0 no longer registers its 21 pattern skills; a repository
  installs the ones it wants.** After updating, `/tcs-patterns:ddd`, `/tcs-patterns:hexagonal`
  and the rest are gone. **What to do:** in each repository that used them, run
  `/tcs-patterns:patterns-setup install`. It scans the repo, proposes a selection and asks at
  most three questions. Installed patterns are files in `<repo>/.claude/skills/tcs-<pattern>/`,
  prefixed `tcs-` (`ddd` becomes `tcs-ddd`), reviewed and committed like any other file. To
  read one without installing it, run `/tcs-patterns:pattern ddd`.

  **Why.** The skill listing is budgeted, and `tcs-patterns` spent 5918 of the 21128 characters
  the six TCS plugins put into it on 21 descriptions most repositories never use. Removing them
  saves little in tokens (about 220, measured) because the listing was already clipped; the cost
  is that every other skill's description is shortened to make room, including the routing
  contracts that stop the model picking the wrong skill. The plugin description has always said
  "Install only the patterns relevant to your stack"; now that is true.

### Added

- **`/tcs-patterns:patterns-setup <install|update|remove|status>`** to install, refresh, remove
  and inspect patterns. `update` shows a diff for a pattern you edited locally instead of
  overwriting it; `remove` of an edited pattern needs `--discard-edits` and shows the diff first.
- **`/tcs-patterns:pattern <name>`** to read a pattern without installing it.
- **A session-start advisory in `tcs-git-helpers`** that names installed patterns the catalogue
  has moved past, and patterns it can no longer account for, and points at
  `/tcs-patterns:patterns-setup update` or `status`.

### Fixed

- **`tcs-patterns` 2.0.2: `/tcs-patterns:patterns-setup` stops proposing patterns from
  submodules and gitignored caches (#183).** On this repository a submodule proposed
  `typescript-strict` and `mcp-server`, and a gitignored tool cache was read as evidence. The scan
  now skips what git ignores and does not enter a nested repository; the proposal screen names
  the nested repositories it skipped. **What to do:** nothing. Patterns proposed from committed
  test fixtures still appear with their `tests/fixtures/...` path, so decline them at
  confirmation.
- **`tcs-patterns` 2.0.1: the `event-sourcing` pattern no longer cites a path that is missing
  where it is installed.** Its provenance line named `docs/about/sources.md`, a path in this
  repository only; it now gives the URL. Repositories with `tcs-event-sourcing` installed see
  `patterns event-sourcing v1 → v2` at the next session start; run
  `/tcs-patterns:patterns-setup update`.

## [Unreleased] — observability

### Added

- **`plugins/tcs-helper/scripts/observability/logwrite.sh` — a shared, fork-free bash
  library that turns key=value pairs into one durable, redacted JSON line (#153, PR #154,
  spec 018 phase 1 of 3).** It is **not wired to anything yet** — no hooks call it, and it
  does not ship until `plugins/tcs-helper/.claude-plugin/plugin.json` is bumped. Phase 2
  registers the three adapters (instructions, skills, agents); phase 3 adds the report.
  Landed with a 50-test bats suite, grown from a planned 10 — most of the growth came from
  mutation testing finding tests that were green and could not fail.

  It was nearly invisible before this PR. The writer was first placed at
  `.claude/observability/logwrite.sh`, which `.gitignore` ignores wholesale — untracked,
  with no installer, it existed on exactly one machine. CI could not see it, so all 50
  tests passed locally and failed on both runners. Moving it into `plugins/tcs-helper/`
  follows the convention every other tested hook script in this repo already uses.

  It also failed **closed** under `set -e`: the writer aborted its calling script outright
  whenever `git`, `date`, or the append itself returned non-zero — and this repo's real
  hooks run under `set -euo pipefail`. An instrument whose entire purpose is transparency
  would have killed the hooks it was supposed to be measuring, and the suite could not see
  the defect because its own caller wrapper never set those flags either.

  The specified redaction extractor leaks on an empty key. `"":"value"` is legal JSON, the
  prefix-removal regex matches it, and the absent-key guard the SDD calls "the
  redaction-critical line of the whole design" never fires — the value comes back
  unredacted. The shipped implementation carries a second guard the SDD never specified;
  without it, the leak stands.

  **CON-7 (≤1 ms per hook invocation) is not met** — measured at roughly 9× the budget,
  and the dominant cost is command substitution rather than the `jq`/`sed` execs the
  design was built to avoid. Recorded and deferred to phase 2 by decision, not silently
  accepted.

---

- **Spec 019 rolls the observability instrument out across the repositories where work
  actually happens (#162, in progress).** Spec 018 shipped a working recorder and left it
  pointed at a repository where little happens; its own Won't-Have deferred distribution
  until "the record has answered a real question", a condition that could never be met from
  there. Phases 1 and 2 (the versioned bundle, and the registration editor) and the first
  three tasks of phase 3 have landed; **phases 3 and 4 are not finished, and nothing new is
  wired into a hook yet.**

  `scripts/observability/sources.py` is new: a stdlib-only reader for a TOML locations
  config, resolving each configured repository to its record locations and classifying every
  configured home as missing, not-yet-recording, or recording. `report.py` gains
  `instruction_stats_by_repo`, so two repositories' identically-named instruction files are
  counted separately instead of collapsing into a single plausible, wrong number.

  Two things worth knowing before touching this code. **`tomllib.TOMLDecodeError` carries
  `lineno` on Python 3.14 and not on 3.11**, which is what CI runs — and the obvious remedy,
  `getattr(e, "lineno", None)` with a message fallback, is *also* wrong: for an
  end-of-document error the attribute returns a line while the error's own message names
  none, so one malformed config produced two different errors depending on the interpreter.
  The line is derived from the message text only, measured byte-identical across both
  versions. **And `sources.py` imports nothing local on purpose** — the reader that consumes
  it must import it, so the reverse edge would be a genuine cycle. The record-path formula is
  duplicated once, deliberately, with a test calling both private functions to pin that they
  agree.

  The reader's `--events` output is frozen as a golden fixture captured *before* any of this
  landed, so backwards compatibility is proven rather than asserted; regenerating it requires
  an explicit `--force`, because a golden fixture quietly overwritten to silence a red test is
  the usual way one dies.

## [Unreleased] — memory

### Changed

- **`skill-author` describes how to build one SKILL.md across several plan tasks.** The
  placeholder-per-task technique moved there from the memory bank, which keeps rules, not recipes.
  Update tcs-helper.

- **`skill-author`'s eval guide now holds the plugin-eval gotchas that sat in the memory bank:**
  `init --bare`, the `case.yaml` layout and `--no-publish`. Three of the four bank entries were
  already in the guide; all four left the bank, which only agents working on evals needed.
  Update tcs-helper.

### Added

- **`docs/ai/memory/declined.md` — a journal of what was ruled out, and the condition that reopens
  it.** The memory bank stores what is true now; nothing stored what we decided *not* to do. A
  rejected idea therefore resurfaced weeks later as if fresh and was re-argued from zero by a
  session that never saw the original conversation.

  This session alone produced eight structural declines, and they were scattered across two pull
  request bodies, two issue comments, a changelog entry and `sources.md` — a parallel session would
  have found none of them. The journal is seeded with all eight, each with a `Revisit if` condition,
  so a decline reopens on a stated trigger rather than on forgetting.

  Wired so it fires rather than sitting there: `/memory-add` routes rejection wording to it and is
  told that a decline is not a decision; `docs/ai/CLAUDE.md` says to read it before proposing
  anything structural; it appears in the index, the routing reference, the shipped routing template,
  and `/memory-setup`'s scaffold.

  It sits **outside** the 24 KB bank budget, along with `routing-reference.md` — neither is
  auto-loaded, and a journal pruned to fit a budget deletes exactly the history it exists to keep.
  `/memory-sync` excludes both, with that reasoning recorded, so the bank number keeps tracking the
  always-loaded cost.

  Adapted from [`tonydzi/claude-bible`](https://github.com/tonydzi/claude-bible) (MIT) § 5. Their
  frontmatter precedence scheme was evaluated in the same pass and declined — the first entry the
  journal records about itself.

---

## [Unreleased] — agent authoring

### Added

- **A routing rule for agent memory** (#85), so the fourth store does not become the fragmentation
  `/memory-sync` exists to prevent. The discriminating question: would the main session, another
  agent, or a human reviewing later need this? → Memory Bank. Is it useful only to this one agent,
  built up across repetitions only it witnesses? → agent memory. Almost everything is the first
  case.

  `routing-reference.md` now also records *why* the store exists — what actually reaches a
  subagent is narrower than it looks. The `CLAUDE.md` hierarchy and its `@`-imports arrive in full,
  but `memory.md` links the category files as plain Markdown rather than `@`-imports, so an agent
  must choose to read them; user auto-memory never arrives at all. And a subagent can write to none
  of these layers — what it learns dies with it unless a human notices it in the report and runs
  `/memory-add`. Agent memory is the only write-back channel there is.

  Two hard constraints are stated with it: never on a read-only agent (the field grants unscoped
  `Write`/`Edit` — #144), and never for anything a second party needs.

- **`agent-author` warns that `memory:` silently widens an agent's tool whitelist** (#85). The
  field auto-enables `Read`, `Write` and `Edit`, and the write access is general-purpose rather
  than confined to the memory directory — measured on Claude Code 2.1.252 against a control
  differing in that one line. A reviewer declaring `tools: Read, Grep, Glob` alongside
  `memory: project` can write anywhere while every line a reader would check still says read-only.
  Documented in `conventions.md` § Tool Scoping with the measurement, on the `memory` row of the
  frontmatter table, and as an `anti-patterns.md` entry. Whether this gets scoped upstream is
  tracked in #144.

- **`agent-author` documents five subagent frontmatter fields it was missing** (#85): `effort`,
  `observer`, `observerMessage`, `observeSubagents`, `experimental`. Read out of the shipped schema
  in Claude Code 2.1.252 — the issue had two, a spike had three, and none of the five appear in the
  documentation's own field reference. `observer` gained a section: a read-only background watcher
  spawned on every run of the observed agent, which is not the same thing as the review agents
  `tcs-workflow` dispatches against a finished diff.

- **Agent types are indexed at session start**, so a just-authored agent is not dispatchable in the
  session that created it — `Agent type '<name>' not found`, the same shape as the already-recorded
  plugin cache staleness. A nested `claude -p` run indexes at its own startup and is the workaround.
  Found while spiking #99, and true of agent authoring generally.

### Changed

- **§ Observers is rewritten around what the #99 spike measured**, and the description above it
  ("a read-only background watcher") turned out to be the schema's framing rather than the
  behaviour.

  The mechanism is gated on the environment flag `CLAUDE_CODE_EXPERIMENTAL_OBSERVER_AGENTS`, and
  when it is unset an `observer:` declaration is a **silent no-op** — no spawn, no error, no entry
  in `permission_denials`, no `[agentObserver]` log, because the gate sits upstream of the arming
  code that would log. Four probe runs produced exactly that nothing before the flag was found, and
  the hypothesis those runs supported — that observers cannot supervise a headless run — was wrong.

  With the flag set, three measured behaviours differ from the framing:

  - **"Read-only" describes the digest, not the observer.** An observer with no `tools:` line
    received `Bash, Edit, Read, Write, Skill, ToolSearch, ObserverReport`, does not inherit the
    observed agent's scoping, and used `Bash` to write into the observed agent's workspace. Ship
    every observer with an explicit `tools:` line.
  - **A report to the observed agent is advisory.** It arrives as a mid-run message and the agent
    may refuse it — the probe worker did, on the grounds that an observer message is not user
    consent. On a *fan-out* pairing the routing differs: reports go to the coordinating agent, not
    to the worker.
  - **Delivery races the observed agent.** `Report queued for <agent>` is an acceptance receipt,
    not proof of delivery; a report queued after the observed agent's last turn is never seen.

  Digest shape is now recorded from an observer's own transcript rather than from strings in the
  binary: per-turn `<{agentName}-activity>` blocks carrying assistant text, `<tool-call name="…">`
  with full JSON arguments, and the matching `<tool-result>`.

### Fixed

- **`tcs-team` registered a reference document as an agent (PR #168).**
  `agents/the-architect/reference/robustness-checklists.md` is reference material for the
  `review-robustness` agent, not an agent itself. The agents tree is scanned recursively for
  `.md` files, so it was registered as one and appeared in **every** session's agent roster as
  `tcs-team:the-architect:reference:robustness-checklists`, carrying the placeholder description
  "Agent from tcs-team plugin" — what a file with no frontmatter gets.
  `claude plugin validate` had been reporting it as a warning.

  Moved to `plugins/tcs-team/reference/the-architect/`, outside the scanned tree, mirroring the
  role nesting the agents themselves use. `agents/` now holds 15 files, all of them agents, and
  validation passes with no warnings. Nesting agents under a role is deliberate and documented
  (`agent-author/SKILL.md:110`); what is unsupported is a non-agent file anywhere beneath
  `agents/`. This was the only one in any plugin.

  Side effect worth knowing: the skill/agent inventory drops from 84 entries to 83, so spec-019's
  firing coverage reads `15/83` rather than `15/84`. That is a correction — the phantom entry had
  no frontmatter and could never have been dispatched, so it was inflating the denominator. The
  figure in spec 019's decision log describes the inventory as it stood during the collection
  period and is left as the point-in-time record it is.

  Not fixed here: the reference is still named by a bare path, and a plugin agent cannot reliably
  resolve one — at runtime the plugin loads from the cache, not the repository, and
  `$CLAUDE_PLUGIN_ROOT` is empty in a Bash-tool subprocess. That is the same class as #163 and is
  recorded there.

- **`tcs-team`'s 15 skills were invisible, and with them every agent's declared context
  (`tcs-team` 3.4.4).** The skills sat one directory level too deep for the harness to discover
  (`skills/<category>/<name>/` instead of `skills/<name>/`). Since all 15 are
  `user-invocable: false` and exist to be **preloaded** into the plugin's agents via their
  `skills:` frontmatter — which resolves by name against the discovered registry and skips an
  unresolvable name with only a debug-log warning — all 15 agents ran without the context they
  declare. Silently, for as long as they existed.

  Flattened to one level as 14 pure renames. `testing` became `test-practices`, because making
  the skills discoverable would otherwise have put two skills named `testing` in one registry and
  left preload resolution undefined. 11 descriptions were rewritten into routing contracts, each
  naming the reachable skill it must not be confused with, since they were authored when nothing
  competed with them.

  Two things worth carrying forward: `claude plugin details <name>` reads the **installed cache
  copy**, not the working tree, so it cannot verify a change like this before publication — the
  observability report's inventory walk can, and went from 83 to 98 entries with its "unreachable
  skill files" section disappearing. And `claude plugin validate` passed over ten skill frontmatter
  blocks that YAML could not parse at all; it does not validate skill frontmatter.

---

## [Unreleased] — git hooks

### Fixed

- **`pre-push` warned on every push in any repo whose remote is an SSH host alias (#136).** The
  hook has a branch that fails open *silently* for the ordinary case of a repo `gh` cannot map to
  a GitHub host — a non-GitHub remote, or the common multi-account setup using
  `git@github-alias:owner/repo.git`. That branch matched on the string `no GitHub remote`, which
  `gh` has never emitted. What it actually says is "none of the git remotes configured for this
  repository point to a known GitHub host". So the silent branch was unreachable and every push
  printed the catch-all `gh error (exit 1)` warning instead. Pushing always worked — fail-open is
  correct — but a warning that fires on literally every push trains people to ignore hook output,
  which is the part that matters.

  Both wordings are now matched, so a future rewording in either direction stays silent rather
  than becoming noise again. A genuine `gh` failure still warns; the silent branch stays narrow
  on purpose.

  The issue diagnosed a second cause — that `2>/dev/null` discarded the message before it could
  be matched. That was true of 2.2.12 but not of the current hook: `_gh_with_timeout` already
  merges the child's stderr into its own stdout, so the text does arrive. Implementing the
  suggested patch as written would have added a stderr capture that collects nothing and quietly
  re-broken the match.

  **Why it shipped:** the regression test stubbed `gh` emitting the literal string
  `no GitHub remote`, a message `gh` does not produce. It asserted the right behaviour against a
  fabricated wire format and stayed green while production was broken. The stub now carries the
  real text, with the legacy wording kept as a separate case.

---

## [Unreleased] — merge automation

### Added

- **`docs-sync` blocks a pull request that leaves a documentation surface unanswered.** Auto-merge
  is now enabled on the repository, which removes the pause where somebody used to notice the docs
  had not been updated — so the check has to exist or the habit does not.

  The cheaper version of this check would not have worked. #129 *did* change
  `docs/guides/statusline.md`, and its first commit still had no changelog entry, a README
  describing the superseded ccusage bar, and an untouched configurator — which writes its own
  `statusline.toml`, so the new option did not exist at all for anyone setting the statusline up
  through the wizard. "Did any documentation change?" passes on that commit. So `docs-sync` asks
  per surface instead: any change under `scripts/` or `plugins/` needs a `CHANGELOG.md` entry, and
  `.github/docs-map` names, per code glob, the surfaces that must move with it. Both can be waived
  from the pull request body — `Docs: <path> — <reason>`, at least 20 characters — because a waiver
  should cost more than the edit it avoids, and never be silent.

  The map is deliberately small and holds only entries with a demonstrated omission behind them.
  `README.md` is left out on purpose: almost no code change needs it, and a rule that is usually
  wrong gets switched off within a week. It lives in the new pull request template instead.

- **`.github/PULL_REQUEST_TEMPLATE.md`** — the surfaces `docs-sync` deliberately does not enforce,
  as a checklist, plus the waiver syntax.

### Changed

- **Auto-merge is enabled on the repository. The `main` ruleset exists but is `disabled`, so no
  check is required and nothing blocks a merge.** It carries the six contexts — `pytest` and
  `bats` on both runners, `Hook bundle version check`, `docs-sync` — ready to switch on once the
  problem below is solved.

  It was active briefly and had to be suspended. **Required status checks in a ruleset apply to
  direct pushes, not only to merges**, and a freshly created commit has no check runs, so the
  push is rejected:

      remote: error: GH013: Repository rule violations found for refs/heads/main.
      remote: - 6 of 6 required status checks are expected.

  `auto-bump-versions.yml` pushes its version bump straight to `main`, so every merge broke the
  release automation. Its retry loop reports the rejection as *"origin/main moved underneath us"*,
  which reads like a race and hides the cause — read the `remote:` lines, not the summary. The
  first blocked run left `tcs-git-helpers` with a CHANGELOG documenting 2.2.21 against a manifest
  carrying 2.2.20, the inconsistency `check-changelog-version-sync.sh` reports (#93).

  Rulesets cannot be scoped to merges: they evaluate ref updates, and a merge is one. The only
  levers are which branches, and who is exempt. Of the bypass actors this repository accepts,
  only `RepositoryRole: admin` is available — GitHub refuses the GitHub Actions integration
  ("must be part of the ruleset source or owner organization") with no app installation to name
  instead. **A personal access token would not fix this honestly**: it acts as its owner, an
  admin, so the bypass would cover every merge that owner makes — the checks would stop applying
  to the case they exist for, and auto-merge would again have nothing to wait for. A GitHub App
  is the one option that exempts only the bump push. Until then the ruleset stays off, no bypass
  actor is stored (one left behind would silently reopen that hole the moment somebody re-enables
  it), and merges wait on `gh pr checks` rather than on enforcement.

  `strict_required_status_checks_policy` is off in the stored config, so a branch will not have
  to be rebased onto the tip of `main` — that setting turns every parallel pull request into a
  rebase queue and buys little here.

- **`docs-sync` still runs on every pull request and still fails when a surface is unanswered.**
  With the ruleset off it does not *block* the merge, so it is a red job to read rather than a
  gate. That is a weaker guarantee than intended and is worth remembering before relying on it.

---

## [Unreleased] — docs navigation

### Fixed

- **Five relative links pointed outside their own directories (#137).** Fallout from the docs
  rewrite, which moved the flat `docs/*.md` files into `getting-started/`, `guides/` and
  `reference/` without updating the prefixes aimed at them. Every target existed one directory
  over, so each link looked plausible while resolving to nothing. Three sat in
  `installation.md` alone, sending anyone following the manual install to a 404 for the
  `startup.toml` format, the output styles and the multi-AI templates — the three things that
  section tells them to read next. A sixth of the same class, the statusline guide, was fixed in
  #135.

### Added

- **`tests/test_docs_links.py` resolves every relative link in the user-facing docs.** Nothing
  catches this class by reading a diff, so it is checked rather than remembered. It runs in the
  existing pytest job — no new CI surface — skips fenced blocks and inline code spans (the
  plan-file checklist in `xdd.md` and the Starship TOML in `statusline.md` are examples, not
  links), and names where a failing link *would* have resolved without its leading `../`.

---

## [Unreleased] — statusline hardening

### Added

- **Extra-usage credit consumption on the enhanced statusline (#129), opt-in.** `rate_limits`
  covers the 5-hour and 7-day windows and says nothing about credits — the spend that accrues
  once a plan's included usage is exhausted. Nothing else reported it either: ccusage prices
  tokens at API list rates against a subscription profile, which is not the credit balance and
  reads reassuringly low while credits drain. Set `show_extra_usage = true` for
  `💳 ██░░░░░░░░ 23% €34.10/€150.00`.

  It is **off by default**, because it is the only part of the statusline that leaves the machine
  or reads a credential. Credential resolution (`CLAUDE_CODE_OAUTH_TOKEN`,
  `~/.claude/.credentials.json`, the system keychain) happens on the fetch path only — a render
  served from cache touches none of the three. That ordering is load-bearing rather than tidy:
  `security find-generic-password` can raise an access dialog, and Claude Code waits on the
  statusline synchronously, so a credential read per render would be a hung prompt rather than a
  slow one. Keychain lookups are bounded to 2s by the new `tcs_bounded` (which emulates
  `timeout(1)`, absent from stock macOS), the fetch to 5s; a failure backs off for one
  `usage_cache_ttl`; the last good reading is served for up to 24h; the token reaches curl through
  a config file on stdin rather than argv, and is charset-checked first; concurrent sessions share
  one in-flight fetch.

  **The currency is read, not assumed.** Verifying against a live account found
  `extra_usage.utilization` returning `null` while a parallel `spend` object carried the real
  `percent`, a `currency` and a per-amount `exponent` — and that account bills in EUR. `spend` is
  therefore read first and `extra_usage` is the fallback. The endpoint is undocumented: every
  field is guarded and the segment being absent is unremarkable.

### Changed

- **The payload is read in one `jq` pass (#130).** The enhanced variant spawned eight
  `echo | jq` per render, on a path the client waits for synchronously. One `@tsv` pass replaces
  them. Every field carries a `-` sentinel: without it an absent field collapses to nothing, the
  positional read slides by one, and every value after it is silently wrong — a missing model
  name would arrive as the directory.

### Fixed

- **Caches no longer sit as loose files in a world-writable directory (#131).** They were named
  `/tmp/tcs-statusline-<kind>-<cksum of repo path>` — a predictable name anyone sharing the
  machine can pre-create as a symlink and have the statusline write through. They now live in a
  per-uid directory created `mode 700`, preferring `XDG_RUNTIME_DIR`, checked for symlink and
  ownership before every use. When that check fails, caching is switched off rather than
  redirected. The daily cleanup is scoped to that directory instead of globbing all of `/tmp`.
- **The standard variant rendered `null` for missing fields.** No `//` fallbacks meant a payload
  without `.model` displayed `🤖 null`, and a missing `context_window_size` silently removed the
  context bar entirely. Each field now has a fallback.

---

## [Unreleased] — statusline

### Changed

- **The budget bar reads `rate_limits` from the statusline payload (#118).** That is the
  server's own subscription usage — the same figures `/usage` reports — so it needs no plan
  constant, no `bun x ccusage` subprocess per cache window, no 5s timeout to stall on, and no
  ever-growing `~/.bun/install/cache`. The ccusage token bar stays as the fallback. Both the
  5-hour and 7-day windows are shown, with a countdown derived from `resets_at`.
- **No dollar figure beside the rate-limit bar.** `cost` is not part of the statusline payload
  contract — verified against the schema Claude Code ships in its own statusline authoring
  instructions, through 2.1.252. The enhanced variant had been reading `.cost.total_cost_usd`
  and rendering a permanent `$0.00`; it now reads the field as empty and prints nothing when it
  is absent, so a real value lights up if the key ever appears.

### Fixed

- **ccusage was still being fetched even when `rate_limits` supplied the bar.** The loader ran
  unconditionally before rendering, so preferring `rate_limits` stopped *using* the result
  without stopping the `bun x ccusage` spawn, the up-to-5s timeout stall, or the growth of
  `~/.bun/install/cache`. It now runs only when the fallback bar will actually be drawn.
- **The documented config path did not exist.** Script headers, `--help` output and the example
  TOML all named `~/.config/the-agentic-startup/`, while the code reads
  `~/.config/the-custom-startup/` — so a config placed as documented was silently ignored.
- **The bar emitted invalid UTF-8.** It was built with `printf "%Ns" | tr ' ' '█'`, and `tr`
  maps byte to byte while `█` is three bytes (`e2 96 88`) — so a "full" bar was ten bare `e2`
  bytes, rendering as replacement glyphs in every terminal. Built by appending whole characters
  now.
- **The bar is clamped to ten cells.** One cell per 10% with no upper bound meant a value above
  100 — documented as possible for `spend_limit` — drew a wider bar and broke the fixed-width
  layout. The drawn value is clamped; the true percentage is still reported next to it.
- **The bar accepts fractional percentages.** `rate_limits` reports floats, and the integer
  comparison against the warn/danger thresholds could not take them.
- **`awk`'s output honours `LC_NUMERIC` even though its parsing does not.** The remaining
  unguarded call in the standard variant rendered `$12,50` in a comma-decimal locale. All
  currency formatting now runs under `LC_ALL=C`.

---

## [Unreleased] — spec-013

### Added

- **rule-enforcer skill** (`plugins/tcs-helper/skills/rule-enforcer/`) — user-invocable triage skill for converting recurrence rules into concrete enforcement mechanisms via a 4-question workflow (Q1: scope, Q2: durable-state?, Q3: automation type, Q4: decision gate). Routes to CI workflows, git hooks, Claude PostToolUse hooks, or memory capture.
- **intercept-rule-recurrence hook** (`plugins/tcs-helper/scripts/intercept_rule_recurrence.py`) — UserPromptSubmit hook that watches prompts for recurrence trigger phrases (English: "always", "every", "remember to"; German: "immer", "jedes Mal", "erinnern") and suggests `/rule-enforcer` when detected.
- **Mechanism matrix** (`plugins/tcs-helper/skills/rule-enforcer/reference/mechanism-matrix.md`) — 7 × 3 decision matrix (scope × automation-type × mechanism) documenting 21 (Q3, Q4) → mechanism routes (CI, pre-push, PostToolUse, memory).
- **3 session-violation fixtures** (`tests/fixtures/`) documenting motivating rule violations from 2026-04 → 05-21: (a) forgot to bump marketplace.json after plugin changes (PR #29), (b) forgot to update CHANGELOG/README after shipping a feature, (c) forgot to run skill-author after editing skills.

### Context

This spec was motivated by a pattern of session violations. Recurring mental load of remembering to (1) bump marketplace.json on plugin edits, (2) update CHANGELOG + README after shipping, (3) run skill-author post-edit, led to the rule-enforcer: a single triage entry point that routes recurrence rules to durable enforcement mechanisms rather than relying on ad-hoc memory.

---

## [4.3.0] - 2026-05-21

### Added

- **`tcs-workflow:xdd-meta` Finalize step (PR #27)** — `xdd-meta` skill gained Step 5 "Finalize" with a new `Implemented` phase enum and verb-dispatch entry point. Closes the spec README atomically when implementation completes (sets `Current Phase` to `Implemented`, appends a shipping note to the Decisions Log). Idempotent — safe to call on an already-finalized spec.
- **`tcs-workflow:implement` Step 7 auto-closes spec (PR #27)** — `implement` now invokes `xdd-meta finalize <specId>` before the commit/PR prompt. Fixes the bug where shipped specs stayed stuck on `Ready (implement-ready)` because no workflow step transitioned the spec-level README.
- **Auto-bump CI workflow** (`.github/workflows/auto-bump-versions.yml`, PR #29) — patch-bumps `plugins/<X>/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` on push to `main` whenever plugin code changes without a matching manifest bump. Plugin-aware, no-op when nothing under `plugins/` changed, escape hatch for manual minor/major bumps (CI sees the diff and skips). `[skip ci]` in commit message prevents recursive trigger. Bash 3.2 + python3 helper at `scripts/ci/auto-bump-versions.sh`.

### Fixed

- 9 of 12 specs (005–011) were stuck on `Ready` despite shipping (PR #30 retroactive close-out). The Finalize step prevents recurrence; this fixed the existing stale spec READMEs in one batch.

### Internal

- `plugins/tcs-workflow/.claude-plugin/plugin.json`: `4.2.0 → 4.3.0` (PR #28 catch-up for PR #27).
- `.claude-plugin/marketplace.json` `metadata.version`: `4.2.1 → 4.3.0`.

---

## [4.0.0] - 2026-03-28

> For full history see `git log`.

### Breaking Changes

- **Plugin renamed: `tcs-start` → `tcs-workflow`** — upgraders must reinstall the core workflow plugin under its new name. Any references to `tcs-start:*` in project CLAUDE.md files or scripts must be updated to `tcs-workflow:*`.

### Added

- **`tcs-patterns` plugin** (v1.1.0, optional) — 17 domain pattern skills, install only what your stack needs:
  - Architecture: `ddd`, `hexagonal`, `functional`, `event-driven`
  - API & Types: `api-design`, `typescript-strict`
  - Testing: `testing`, `mutation-testing`, `frontend-testing`, `react-testing`, `test-design-reviewer`
  - Platforms: `node-service`, `python-project`, `go-idiomatic`
  - DevOps: `twelve-factor`
  - Integrations: `mcp-server`, `obsidian-plugin`
  - All 17 skills include `reference/` files with extended protocols (v1.1.0)
- **XDD workflow skills** (6 new skills in `tcs-workflow`):
  - `xdd` — spec-driven development entry point
  - `xdd-meta` — spec metadata management
  - `xdd-prd` — Product Requirements Document generation
  - `xdd-sdd` — Solution Design Document generation
  - `xdd-plan` — execution plan generation
  - `xdd-tdd` — Test-Driven Development integration
- **`tcs-team` v3.3.0** — new `record-decision` agent for capturing architectural decisions

### Changed

- **Documentation restructured** — flat `docs/` reorganized into 4-subdirectory information architecture:
  - `getting-started/` — installation and quickstart
  - `reference/` — skills, agents, plugins, commands
  - `guides/` — workflow and multi-AI guides
  - `about/` — philosophy, principles, changelog

---

## [3.2.3] - 2026-03-23

### Changed
- `find-agents.sh` moved from `scripts/` into `skills/skill-author/` — co-located with the skill that uses it
- Cache directory path format corrected to `marketplace/plugin/version/` throughout all docs and references
- `AGENTS.md` repo structure updated with correct `tcs-start`/`tcs-team`/`tcs-helper` plugin names

### Fixed
- Removed incorrect `get-specs-dir.sh` reference from `tcs-helper` README and `docs/plugins.md` — that script belongs to `tcs-start`/`tcs-team`, not the helper plugin
- `find-agents.sh` header comment updated to reflect 3-segment cache path (`marketplace/plugin/version/`)

### Docs
- `tcs-helper` plugin added to root README plugins section and `docs/installation.md`
- `docs/output-styles.md` cache path examples now include version segment

---

## [3.2.2] - 2026-03-23

> **Note:** This is the initial release of the MMoMM-org fork of [rsmdt/the-startup](https://github.com/rsmdt/the-startup). All entries below are additions on top of the upstream 3.2.x baseline.

### Added
- **Plugin rename** — `start` → `tcs-start`, `team` → `tcs-team` for marketplace namespacing
- **`tcs-helper` plugin** (optional) — skill authoring tools for plugin developers
  - `skill-author` skill: create, audit, and convert Claude Code skills with PICS structure, duplicate detection, model selection, agent discovery, and deployment verification
  - `find-agents.sh`: discovers all installed agents across `~/.claude/agents/` and plugin caches
- **Self-announcement** — all skills and agents now identify themselves at activation (`Active skill: …` / `Active agent: …`)
- **Configurable specs directory** — `get-specs-dir.sh` reads `.claude/startup.toml` (local or global) and falls back through standard path chain
- **Local clone install** — `install.sh` can install directly from a local repo clone without requiring a published marketplace release
- **Docs expansion** — `docs/concepts.md`, `docs/installation.md`, `docs/plugins.md` added; README restructured

### Changed
- All hardcoded `.start/specs` paths replaced with configurable references via `startup.toml`

---

## [3.2.1] - 2026-03-16

> Initial fork from [rsmdt/the-startup](https://github.com/rsmdt/the-startup) as MMoMM-org/the-custom-startup.

### Added
- **Interactive install wizard** (`install.sh`) — guided setup for install target (global / repo / custom), plugin selection, output style, statusline, multi-AI templates, and startup config; confirmation summary before writing anything
- **Interactive uninstall wizard** (`uninstall.sh`) — mirrors install choices, removes only what was installed
- **3 statusline variants**:
  - Standard — single-line git branch + token usage
  - Enhanced — adds live token budget bar (requires `ccusage`)
  - Starship bridge — integrates with Starship prompt
  - All configured via `statusline.toml`
- **Multi-AI workflow** — `export-spec.sh` and `import-spec.sh` scripts; prompt templates for Claude.ai and Perplexity; `docs/multi-ai-workflow.md` guide
- **Startup configuration** — `.claude/startup.toml` for specs directory and other project settings
- **Script naming convention** — all statusline scripts share `the-custom-startup-*` prefix
- **Bash 3.2 compatibility** — `case`-based lookup functions replace `declare -A` associative arrays (macOS default shell)

### Changed
- Branding updated to `the-custom-startup` / `MMoMM-org`
- README restructured with docs/ directory and full workflow documentation

---

## [2.0.0] - 2025-10-12

### Changed
- **BREAKING:** Complete migration from npm CLI package to Claude Code plugin architecture
- Installation now uses `/plugin install` instead of `npx the-agentic-startup install`
- Removed Ink-based TUI installer (no longer needed with plugin system)
- Simplified installation process - one command installs everything

### Added
- **Hooks System**: SessionStart and UserPromptSubmit hooks
  - Welcome banner on first plugin session
  - Git branch statusline integration
- **Plugin Manifest**: `.claude-plugin/plugin.json` for plugin discovery
- **Scripts Directory**: `scripts/spec.sh` for spec generation
- **Spec Command**: `/s:spec` for creating numbered specification directories
- Auto-incrementing spec IDs (001, 002, 003...)
- TOML output format for spec metadata reading
- Template generation support via `--add` flag

### Improved
- **File References**: Commands now use @ notation (`@rules/agent-delegation.md`) instead of placeholders
- **Component Discovery**: All components (agents, commands, hooks) auto-discovered by Claude Code
- **Directory Structure**: Flattened structure with all components at repository root
- **Documentation**: Updated README for plugin installation and usage
- **Agent Access**: All 50 agents immediately available after installation

### Removed
- npm package installation workflow
- Interactive TUI installer (Ink components)
- Lock file management system
- Settings.json merger and backup/restore
- CLI-specific source code (`src/cli/`, `src/ui/`, `src/core/installer/`)
- Build-time placeholder replacement

### Technical
- Plugin structure follows official Claude Code specifications
- Hooks use `${CLAUDE_PLUGIN_ROOT}` for script paths
- Commands use @ notation for runtime file references
- No build step required - files used as committed to Git
- Cross-platform statusline support (bash/PowerShell)

### Migration Guide

**From 1.x (npm) to 2.x (plugin):**

1. Uninstall npm package:
   ```bash
   npx the-agentic-startup uninstall
   npm uninstall -g the-agentic-startup
   ```

2. Install plugin:
   ```bash
   /plugin install irudiperera/the-startup
   ```

3. Output style (manual installation):
   - Copy `assets/claude/output-styles/the-startup.md` to `~/.claude/output-styles/`
   - Activate: `/settings add "outputStyle": "the-startup"`

**What stays the same:**
- All 50 agents work identically
- All slash commands work identically
- Specification workflow unchanged
- Documentation structure unchanged
- Agent delegation rules unchanged

**What's better:**
- Simpler installation (one command)
- Automatic updates via plugin system
- Welcome banner on first use
- Git statusline integration

## [1.0.0] - 2025-09-13

### Added
- Initial release as npm CLI package
- Interactive installation via Ink-based TUI
- 50 specialized agents across 9 professional roles
- 5 slash commands: `/s:specify`, `/s:analyze`, `/s:implement`, `/s:refactor`, `/s:init`
- The Startup output style
- Statusline integration (manual configuration)
- Agent delegation rules and cycle patterns
- Template system for PRD, SDD, PLAN, DOR, DOD, TASK-DOD
- Lock file system for tracking installed components
- Settings.json deep merge with backup/restore
- Rollback mechanism for failed installations
- Component selection during installation
- Cross-platform support (macOS, Linux, Windows)

### Technical
- Built with TypeScript
- CLI using Commander.js
- TUI using Ink (React for CLI)
- Published to npm registry
- Installable via `npx` or `npm install -g`

---

[4.0.0]: https://github.com/MMoMM-org/the-custom-startup/compare/v3.2.3...v4.0.0
[3.2.3]: https://github.com/MMoMM-org/the-custom-startup/compare/v3.2.2...v3.2.3
[3.2.2]: https://github.com/MMoMM-org/the-custom-startup/compare/v3.2.1...v3.2.2
[3.2.1]: https://github.com/MMoMM-org/the-custom-startup/releases/tag/v3.2.1
[2.0.0]: https://github.com/irudiperera/the-startup/compare/v1.0.0...v2.0.0
[1.0.0]: https://github.com/irudiperera/the-startup/releases/tag/v1.0.0

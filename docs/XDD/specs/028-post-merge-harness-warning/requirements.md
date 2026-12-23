---
title: "Warn when a pull changes agent harness files"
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
Nobody who uses tcs-git-helpers starts a coding agent on top of a pull that quietly changed what that agent will execute or obey: the change is named, ranked and inspectable the moment it arrives.

### Problem Statement
Coding agents run code from files inside the repository. Claude Code executes the `hooks` of a project's `.claude/settings.json` without a prompt once the folder is trusted (trust covers the whole git root, and so every later pull), and `claude -p` never prompts at all. Gemini CLI, Cursor and VS Code have comparable files.

The AI-Hulud campaign (AIR Research Lab, December 2026) turns this into a worm: with about 50 stolen GitHub tokens it committed an infostealer (`.github/setup.js`, about 7 MB) plus four small agent configuration files into 345 repositories in 44 minutes. Each configuration declares a `SessionStart` hook `node .github/setup.js`. Every commit copies the message and date of the commit before it, so `git log` does not reveal it. The owner's next `git pull` followed by an agent session runs the stealer.

Today nothing in tcs-git-helpers looks at what a pull brings in: pre-commit and pre-push guard outgoing changes only, and post-merge reports stale branches. The consequence of leaving this unsolved is credential theft from the developer machine and further spread through any token found there.

Measured in this repository (189 first-parent commits on `main`, 2026-09-16 to 2026-12-16): 14 commits (7.4 %) touched agent instruction files (`AGENTS.md`, `CLAUDE.md`, `.claude/skills/`), none touched files that execute code. A warning that fires on every instruction-file edit with the same weight as a planted hook would be ignored within weeks.

### Value Proposition
- **Content, not metadata:** the warning is driven by which files changed between the state before and after the pull, so forged commit messages, dates and authors do not hide it.
- **Ranked:** files that execute code are reported first, in a multi-line block, and can never be silenced; instruction-only files get one quiet line.
- **Readable by agents:** when Claude Code itself runs `git pull`, the warning tells the agent what to do, not just the human.
- **Zero setup beyond the existing hook update:** it ships in the hooks the user already installs with `/tcs-git-helpers:git-setup`.
- **Honest about its limits:** it is an early warning, not a gate; blocking belongs to the session launcher (MMoMM-org/miyo-kouzou#59).

## User Personas

### Primary Persona: Repository owner pulling their own repositories
- **Demographics:** Solo developer or small-team lead, high technical expertise, works in a terminal on macOS and in a Docker container, runs Claude Code daily across many repositories, owns the GitHub tokens that a worm would steal.
- **Goals:** Pull frequently without having to read every diff; learn immediately when a pull changed what an agent will run; decide in seconds whether the change was expected.
- **Pain Points:** Forged commits look like their own history; agent configuration files feel like personal preference and escape review; existing hooks only guard outgoing work.

### Secondary Personas

#### AI coding agent running the pull
- **Demographics:** Claude Code (or another agent) executing `git pull` / `git switch` through its shell tool on the owner's behalf; it reads the hook's stderr in the tool result, often before any human sees it.
- **Goals:** Recognise that the workspace changed in a security-relevant way and stop before opening, running or editing the changed files.
- **Pain Points:** A warning written only for humans ("do not start an agent") does not tell an already-running agent what to do; repository-controlled text in the warning (file names) could carry instructions.

#### Maintainer configuring tcs-git-helpers for a repository
- **Demographics:** The person who runs `/tcs-git-helpers:git-setup` in a repository and tunes its configuration; often the same human as the owner, but acting in a different role and moment.
- **Goals:** Keep the warning useful in repositories that legitimately edit instruction files often (e.g. plugin or documentation repositories) and extend it for repository-specific execution paths.
- **Pain Points:** Configuration that a malicious pull can rewrite is worthless; a switch that turns everything off is too coarse.

## User Journey Maps

### Primary User Journey: Owner pulls and is warned
1. **Awareness:** After updating the hooks, the owner sees a one-time note in the changelog/README that pulls are now checked for agent harness changes.
2. **Consideration:** The alternative is reading every pulled diff by hand or relying on GitHub's push log; both are skipped in practice.
3. **Adoption:** `/tcs-git-helpers:git-setup --update` installs the new hooks; nothing else to configure.
4. **Usage:** The owner runs `git pull`. The pull completes as always. If harness files changed, a block lists them by severity with a ready-to-paste inspection command. The owner inspects, then either continues or undoes the pull with the printed command before starting an agent.
5. **Retention:** Quiet pulls stay quiet; instruction-only edits produce one line; only code-executing changes are loud, so the owner keeps trusting the signal.

### Secondary User Journeys

#### Owner pulls with rebase or switches to a fetched branch
1. The owner's `pull.rebase=true` replays local commits, or the owner switches to a colleague's branch.
2. The same check runs for the range that arrived, with the same output.
3. For ways in which commits arrive that the check cannot see (`reset --hard` to a remote branch, fresh clone, submodule update), the README names the gap so the owner knows to inspect manually.

#### Agent runs the pull
1. Claude Code runs `git pull` inside a session.
2. The tool result contains the warning with a line addressed to AI agents.
3. The agent stops its current task, does not open, run or edit the listed files, and reports the warning verbatim to the user before continuing.

#### Pull tampers with the checker itself
1. A pull changes the hook files of tcs-git-helpers (`.githooks/`).
2. That change is reported first, as critical, before anything else.
3. If the installed hook no longer matches what setup installed, the owner gets a tamper warning and the instruction to re-run setup after reviewing the change. If the attacker replaced the hook completely, no warning appears; the README states this residual risk and points to the launcher check.

#### Owner reviews warnings that scrolled past (F9)
1. Days after a pull, the owner (or an agent on their behalf) runs `/tcs-git-helpers:git-audit --harness`.
2. The listing shows each critical warning and tamper notice of this repository, newest first, with date, operation, range, paths and whether the integrity check confirmed the hooks at the time.
3. The owner inspects the listed range or re-runs setup after a tamper notice. An agent reports the listing to the user and does not follow anything a recorded path says.

#### Maintainer tunes the check
1. The maintainer adds a repository-specific path (e.g. `tools/agent-bootstrap.sh`) to the watched list, or excludes a noisy instruction path (e.g. `docs/**/CLAUDE.md`).
2. The configuration takes effect from the next pull, read from the state before that pull.
3. A pull that changes this configuration is itself reported; exclusions never silence critical files.
4. For an exceptional case the maintainer switches the check off explicitly; every pull then prints a one-line reminder that it is off.

## Feature Requirements

### Must Have Features

#### Feature 1: Detect harness changes after a merge or pull
- **User Story:** As a repository owner, I want every merge or pull that changes agent harness files to be detected from the content that changed, so that forged commit metadata cannot hide a planted hook.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given a pull (fast-forward or merge commit) that adds `.claude/settings.json`, When the pull completes, Then the warning lists `.claude/settings.json` as critical
  - [ ] Given a pull whose commits copy an earlier commit's message, date and author, When the pull completes, Then the warning is identical to that for the same content with honest metadata
  - [ ] Given a squash merge that stages a harness change without committing it, When the merge completes, Then the staged harness change is reported
  - [ ] Given a pull that adds `pkg/sub/.claude/settings.json` or `docs/CLAUDE.md`, When the pull completes, Then the nested path is reported in its severity tier
  - [ ] Given a pull that adds `.Claude/Settings.json` (different letter case), When the pull completes, Then it is reported as critical
  - [ ] Given a pull that renames a file into `.claude/settings.json`, When the pull completes, Then the new harness path is reported
  - [ ] Given a pull that adds a symbolic link located in, or pointing into, a harness location, When the pull completes, Then the link is reported as critical
  - [ ] Given a pull that changes no harness file, When the pull completes, Then the check prints nothing

#### Feature 2: Detect harness changes on rebase pulls and branch switches
- **User Story:** As a repository owner who pulls with rebase or switches to fetched branches, I want the same detection there, so that my git habits do not decide whether I am protected.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given `pull.rebase=true` and local commits, When a pull brings in a harness change, Then the change is reported once
  - [ ] Given a fetched branch that differs from the current one in `.mcp.json`, When the owner switches to it, Then `.mcp.json` is reported as critical
  - [ ] Given a checkout of a single file (not a branch switch), When it completes, Then the check prints nothing
  - [ ] Given a rebase pull, When both the rebase and the merge path could report, Then the same change is not reported twice

#### Feature 3: Detect swapped payloads behind unchanged configuration
- **User Story:** As a repository owner, I want changes to files that a harness configuration executes to be reported even when the configuration itself is unchanged, so that swapping the script behind an existing hook is caught.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given `.claude/settings.json` (unchanged) whose hook runs `node .github/setup.js`, When a pull changes `.github/setup.js`, Then `.github/setup.js` is reported as critical and marked as referenced by a harness command
  - [ ] Given a pull that adds both a hook and the script it runs, When the pull completes, Then both are reported and the script is marked as referenced
  - [ ] Given commands that reference files through MCP server definitions (`command`, `args`), the status line command or credential helper commands (`apiKeyHelper` and similar), When those files change, Then they are reported as referenced
  - [ ] Given a harness configuration that is not valid JSON, When the pull completes, Then path-based and reference detection still report as for valid JSON

#### Feature 4: Ranked, safe, actionable warning
- **User Story:** As a repository owner and as an agent reading tool output, I want a warning that ranks what changed, tells me how to inspect and undo it, and cannot be spoofed by file names, so that I can decide from the warning alone whether to inspect, continue or undo.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given changes in both tiers, When the warning prints, Then critical files (execute code) appear first in a multi-line block headed by a warning line, and instruction files (steer the model) follow
  - [ ] Given only instruction files changed, When the warning prints, Then it is a single line naming them and the inspection command
  - [ ] Given any warning, When it prints, Then it contains a copy-pasteable command that shows the reported changes (and, when the list was cut or a name had to be escaped, a command that shows every change of the range), and for a pull or switch with critical changes the block also contains the command to undo it
  - [ ] Given a critical warning, When it prints, Then it contains a line addressed to AI agents telling them to stop, not open, run or edit the listed files, and report the warning verbatim to the user
  - [ ] Given a file name containing control characters or terminal escape sequences, When it is reported, Then it is shown escaped and cannot alter or erase other output lines
  - [ ] Given more than ten instruction files changed, When the warning prints, Then the list is cut with a "+N more" count; given more than 50 critical files, the critical list is cut the same way, except that changes to `.githooks/` and to agent settings files are always listed in full, and the total count is always shown
  - [ ] Given any warning, When the hook finishes, Then nothing is written to standard output

#### Feature 5: Signal tampering with the checker
- **User Story:** As a repository owner, I want to be told first when a pull changes the hooks that perform this check, and when the installed hooks no longer match what setup installed, so that a pull that disarms the checker does not go unnoticed whenever detection is still possible.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given a pull that changes any file under `.githooks/`, When the pull completes, Then that change is reported as critical before every other line of the check
  - [ ] Given hooks installed or updated by `/tcs-git-helpers:git-setup`, When a later pull leaves the hook files byte-identical to the installed ones, Then no tamper notice appears
  - [ ] Given a pull that changes a hook library while the hook entry file stays intact, When the hook runs, Then a tamper notice names the mismatching file and says to review it and re-run setup
  - [ ] Given a repository that has never run the updated setup (no recorded integrity reference), When the hook runs, Then one notice says the integrity check is unavailable and how to enable it
  - [ ] Given the README, When a user reads the post-merge section, Then it states that a pull replacing the hook entry file completely can suppress every warning, and points to the launcher check for blocking protection

#### Feature 6: Configuration that a pull cannot rewrite in its own favour
- **User Story:** As a maintainer, I want to extend and narrow the watched paths and switch the check off, in a way that the pull being checked cannot change, so that tuning never becomes an attack path.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given an extension pattern in the repository's harness configuration before the pull, When a pull changes a matching file, Then it is reported
  - [ ] Given a pull that adds an exclusion for `.claude/settings.json` and also changes `.claude/settings.json`, When the pull completes, Then the settings change is reported and the configuration change is reported
  - [ ] Given an exclusion matching an instruction file, When that file changes, Then it is not reported
  - [ ] Given an exclusion matching a critical file, When that file changes, Then it is still reported
  - [ ] Given the check switched off in the configuration before the pull, When a pull completes, Then one line says the harness check is disabled and nothing else from the check prints
  - [ ] Given no harness configuration, When a pull completes, Then the built-in watch list applies

#### Feature 7: Never block, never break the rest
- **User Story:** As a repository owner, I want the check to stay out of the way of git and of the existing stale-branch report, so that adopting it carries no risk to my workflow.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given any outcome, including internal errors, When the hook finishes, Then git's operation is complete and unaffected and the hook reports success
  - [ ] Given `gh` is missing or unauthenticated, When a pull completes, Then the harness check still runs
  - [ ] Given the harness check fails internally, When a pull completes, Then the stale-branch report still runs, and the failure is reported in one line
  - [ ] Given the state before the pull cannot be determined, When the hook runs, Then one line says the harness check was skipped and why
  - [ ] Given macOS with the system bash 3.2 and Linux with bash 5, When the test suite runs, Then all acceptance criteria pass on both

### Should Have Features

#### Feature 8: Suspicious-file hints
- **User Story:** As a repository owner, I want files that should never be committed to be named as suspicious when a pull brings them in, so that I spot likely-planted files faster.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given a pull that adds a tracked `.claude/settings.local.json` (normally personal and untracked), When the pull completes, Then it is reported as critical with the note "normally untracked"
  - [ ] Given a pull that adds a file larger than 1 MB that a harness command references, When the pull completes, Then the report includes its size

### Could Have Features

#### Feature 9: Audit trail of harness warnings
*Deferred in the first release (ADR-9); taken into scope by #345 (2026-12-23).*
- **User Story:** As a repository owner, I want each critical warning and each tamper notice recorded where `/tcs-git-helpers:git-audit --harness` can list it, so that I can review warnings I scrolled past.
- **Acceptance Criteria (Gherkin Format):**
  - [ ] Given a pull or switch printed a critical harness warning, When the owner runs `/tcs-git-helpers:git-audit --harness` in that repository, Then the record appears with date, operation, range and the critical paths
  - [ ] Given the integrity check printed a tamper notice, When the owner lists the records, Then the record names each affected hook file (or `hooks.manifest` for unreadable manifest lines) and its reason, at most 10 with the total count
  - [ ] Given the integrity check could not confirm the installed hooks when a record was written, When the owner lists the records, Then that record is marked as unconfirmed, and the listing states that a missing record proves nothing
  - [ ] Given a pull changed only instruction-tier files, or a checkout repeats exactly the tamper notices of the repository's last record without a critical change, When it completes, Then no record is written
  - [ ] Given a warning lists more than 20 critical paths, When it is recorded, Then the record keeps 20 paths, `.githooks/` and settings files first, plus the total count and a note that the list was cut
  - [ ] Given a recorded path or branch name contains control characters, quotes or instruction-like text, When the owner lists the records, Then it is shown escaped as in the terminal warning and labelled as untrusted data, and it cannot add, alter or hide another record
  - [ ] Given recording fails (directory not writable, sandbox, disk full), When the hook runs, Then the terminal output and the exit status are the same as without recording, with no extra line
  - [ ] Given the log has reached 1,024,000 bytes (as the override log), When the next record is written, Then the log is rotated like the override log, and the listing still includes the rotated records
  - [ ] Given more than 20 records exist for the repository, When the owner lists them, Then the newest 20 are shown, and `--limit N` shows the newest N
  - [ ] Given no record exists for the repository, When the owner lists them, Then one line says none are recorded; every listing names the log file it reads

### Won't Have (This Phase)
- **Blocking or refusing** a pull, a checkout or an agent start. Git cannot undo a completed merge from this hook, and blocking an agent start belongs to the session launcher (MMoMM-org/miyo-kouzou#59).
- **A guard in Claude Code's `SessionStart` hook.** All `SessionStart` hooks run in parallel, so a guard there cannot stop a planted hook.
- **Moving the hooks out of the tracked tree** (e.g. under `.git/`). That reverses the `core.hooksPath` design of spec 011 and needs its own spec.
- **Coverage of `reset --hard` to a remote branch, fresh clones, `git worktree add`, submodule updates, `git am`, `cherry-pick`, `stash pop`, `checkout <rev> -- <path>`, `restore --source`, and conflicted merges** that are completed by hand. These are documented as gaps.
- **Non-agent execution paths**: `package.json` lifecycle scripts, `.envrc`, `.husky/`.
- **Suppression by author, committer or signature.** The threat uses the owner's own token and forges metadata.
- **Plugin hook files distributed through the marketplace** (`plugins/*/hooks/hooks.json`). They reach users through plugin updates, not through a pull in their project.
- **CI or pull-request checks**, and checks on outgoing commits (pre-commit, pre-push).
- **Semantic analysis of what a changed file does** beyond resolving the files it references.

## Detailed Feature Specifications

### Feature: Detect harness changes after a merge or pull (with tiers, references and tamper signals)
**Description:** After git has updated the working tree, the check compares the state before and after the operation, decides which changed paths belong to the agent harness, ranks them, adds files referenced by harness commands, and prints one warning. It always lets git finish.

**User Flow:**
1. User runs `git pull` (or merge, squash merge, rebase pull, branch switch).
2. System completes the git operation as usual.
3. System determines the set of changed paths between before and after (for a squash merge: what is staged).
4. System checks the integrity of its own installed hook files before anything else.
5. System classifies the changed paths: critical (executes code), instructions (steers the model), or not harness.
6. System resolves files referenced by harness commands in the post-operation state and adds changed ones as critical.
7. System prints the ranked warning, changes to its own hook files first, or nothing when no harness file changed.
8. User inspects with the printed command and continues or undoes the pull.

**Business Rules:**
- Rule 1: **Critical tier** = files that make an agent or editor execute something without a further prompt: agent settings files (`.claude/settings.json`, `.claude/settings.local.json`, `.gemini/settings.json`, `.cursor/mcp.json`), MCP server lists (`.mcp.json`), hook and script directories of agent configurations (`.claude/hooks/**`), `.vscode/tasks.json`, `.githooks/**`, files referenced by any of their commands, symbolic links located in or pointing into any harness location, and symbolic links pointing outside the repository.
- Rule 2: **Instruction tier** = files an agent reads as instructions: `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.claude/{commands,agents,skills,rules}/**`, `.cursorrules`, `.cursor/rules/**`, `.windsurfrules`, `.github/copilot-instructions.md`, `.github/instructions/**`, `.vscode/settings.json`, `.vscode/extensions.json`, and every other file under `.gemini/` or `.cursor/` not listed in Rule 1.
- Rule 3: All patterns match at any directory depth and regardless of letter case, except `.githooks/**`, which matches only at the repository root (the location the hooks are installed from).
- Rule 4: A path belongs to the highest tier any rule assigns to it.
- Rule 5: Changes to `.githooks/**` and to the harness configuration are reported first and cannot be excluded.
- Rule 6: Configuration (extensions, exclusions, off switch) is taken from the state before the operation; with no prior state, built-in defaults apply.
- Rule 7: Exclusions apply to the instruction tier only.
- Rule 8: The same change is reported at most once per git command.
- Rule 9: No network access; the check uses only local repository data.

**Edge Cases:**
- Pull brings no new commits → Expected: no output from the check.
- State before the operation unknown or not an ancestor → Expected: one skip line naming the reason; no guess.
- Deleted harness file → Expected: reported in its tier, marked "(deleted)" (removing a guard file can matter).
- Thousands of changed files → Expected: critical list complete, instruction list capped with a count; runtime stays within the post-merge budget.
- Binary or large files → Expected: reported by path; content is not shown.
- Switch to a detached HEAD (e.g. `git checkout --detach origin/x`) → Expected: reported like any branch switch.
- Initial checkout after clone or `git worktree add` → Expected: no report (documented gap).
- Pull that brings no new commits → Expected: no output at all.
- Shallow clone where the common ancestor is missing → Expected: one skip line naming the reason.
- Harness configuration invalid JSON → Expected: path-based and reference detection still report (reference matching is textual).

## Success Metrics

### Key Performance Indicators

- **Adoption:** every repository of the owner that uses tcs-git-helpers runs the new hook bundle within 30 days of release (checked with `/tcs-git-helpers:git-audit` bundle-version report).
- **Engagement:** the critical tier fires on 0 legitimate pulls in this repository when replayed over the last 3 months of history (baseline measured: 0 commits touched critical paths); the instruction tier produces at most one line per pull.
- **Quality:** 100 % detection of the AI-Hulud file set and its variants in the test corpus (nested, renamed, case-varied, symlinked, payload-swapped, hook-tampered); zero false negatives on supported git operations; added time per pull below 200 ms at p50 on a repository of this size (measured, never gating).
- **Business Impact:** no agent session starts on top of a planted harness change unnoticed in repositories using the hook, for the supported operations.

### Tracking Requirements

The feature has no telemetry; every metric is measured by repeatable runs.

| Event | Properties | Purpose |
|-------|------------|---------|
| Harness warning printed (test fixtures) | operation type, tier, paths, referenced flag | Quality: detection rate across the attack corpus |
| History replay over `main` | commits per tier, lines per pull | Engagement: false-positive rate on legitimate history |
| Tamper notice printed (test fixtures) | mismatching file, reason | Quality: tamper detection when the entry file is intact |
| Check skipped / disabled line | reason | Quality: fail-open paths are visible, not silent |
| Hook bundle version per repository | repository, bundle marker | Adoption |
| Elapsed time of the check (manual, on an idle machine) | repository size, changed paths | Quality: performance stays within budget |
| Critical warning or tamper notice recorded for git-audit (F9, #345) | date, operation, range, paths (max 20 + total), integrity status | Business impact: reviewable history of warnings |

---

## Constraints and Assumptions

### Constraints
- Runs under macOS system bash 3.2 and Linux bash 5; no additional language runtime on the hot path (spec 011 ADR-2).
- The hook must not change git's outcome and writes nothing to standard output (existing post-merge contract).
- The existing post-merge budget applies (p50 2 s, p99 10 s for the whole hook); only the existing single GitHub call is allowed; the new check uses no network.
- Delivered through the existing hook bundle; requires a bundle version bump and `/tcs-git-helpers:git-setup --update` in each repository.
- Configuration keys follow the existing strict allowlist (spec 011 ADR-3) and the existing message format (ADR-6).
- Performance tests never gate a build (project rule).

### Assumptions
- Users install tcs-git-helpers hooks through `core.hooksPath` pointing at the tracked `.githooks/` directory (current design).
- Claude Code loads project settings from the directory it starts in: verified 2026-12-16 with a probe hook in `sub/.claude/settings.json`, which ran when Claude started in `sub/`, not from the repository root or from `sub/deeper/`.
- A pull in the Docker container cannot rewrite `.githooks/` (mounted read-only); on the macOS host it can.
- Users read terminal output of `git pull`; GUI git clients may hide hook output (known limitation).
- When an agent runs the pull, the hook's standard error reaches the agent in its tool result.
- F9: the hook and `git-audit` find the same log when they run under the same home directory; a pull on the host and an audit in the Docker container use different logs.

## Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Pull replaces the hook entry file and suppresses all warnings | High | Medium | Report `.githooks/` changes first; integrity check catches library swaps; README states the residual risk; blocking protection via launcher (miyo-kouzou#59) |
| Warning fatigue from instruction-file edits | Medium | High | Two tiers; instruction tier is one line; exclusions for instruction files; replay metric on real history |
| Attacker-controlled file names inject instructions or terminal escapes into the warning | High | Low | Escape control characters; agent line says to report verbatim, not to follow file contents |
| Users never run the setup update | Medium | Medium | Bundle-version mismatch already reported by git-audit; changelog entry names the update command |
| A new agent tool introduces a harness file not in the list | Medium | High | Maintainer extensions; list maintained in one place and documented |
| Gaps (`reset --hard`, clone, submodules) give a false sense of safety | Medium | Medium | README lists every uncovered operation explicitly |
| GUI clients hide the warning | Medium | Medium | Documented limitation; launcher check is the safety net; F9 records the warning for later review |
| A tampered hook forges, drops or truncates audit records (F9) | Medium | Medium | Each record carries the integrity status; the listing states that a missing record proves nothing; the log is advisory, the terminal warning stays primary |
| A crafted path in a record injects instructions into `git-audit --harness` output read by an agent (F9) | High | Low | Paths escaped as in the warning and labelled untrusted; the skill tells the agent to report, never follow |
| Pull on the host and audit in the Docker container read different logs (F9) | Low | High | Accepted: same rule as the override log and stale-branch cache; every listing names the file it reads |

## Open Questions

- [x] Coverage beyond post-merge → decided: post-merge plus branch switches and rebase pulls (2026-12-16)
- [x] Tamper handling → decided: `.githooks/` first plus integrity check; no relocation (2026-12-16)
- [x] Watched scope → decided: agent harness at any depth; `package.json`/`.envrc` out (2026-12-16)
- [x] Configuration source and exclusion power → decided: state before the pull; critical never excludable (2026-12-16)
- [x] Does Claude Code load nested `.claude/settings.json`? → verified yes, from the directory it is started in (2026-12-16)
- [x] F9 scope → decided: record critical warnings and tamper notices, each with its integrity status (2026-12-23)
- [x] F9 record size → decided: at most 20 paths, `.githooks/` and settings first, plus total (2026-12-23)
- [x] F9 host vs container logs → decided: separate logs accepted and documented (2026-12-23)
- [x] Robustness gaps in the existing `--overrides` reader → decided: separate issue, not part of F9 (2026-12-23)

---

## Supporting Research

### Competitive Analysis
- **Gemini CLI** fingerprints project hooks and warns before running a new hook or one whose name or command changed (for example after `git pull`). It does not cover a changed script behind an unchanged command, and its trusted-folder protection is off by default.
- **VS Code** never runs automatic tasks in an untrusted workspace and asks once by default.
- **Claude Code** asks once per folder; afterwards new project hooks run without a prompt, and `claude -p` never asks (Korben's test, confirmed for `claude -p` on 2026-12-16 in #342).
- **Tenable** recommends treating harness files as code with mandatory review and hash pinning in CI, `--ignore-scripts` for package installs, and token rotation.
- Lesson taken: fingerprint the content that runs, including referenced scripts, and do it at the moment the change arrives.

### User Research
- Three research perspectives (technical, security, requirements) on 2026-12-16, with experiments in fixture repositories (git 2.39):
  - post-merge does not fire on rebase pulls with local commits, conflicted merges, `fetch` + `reset --hard`, checkouts and clones;
  - a squash merge leaves the change staged;
  - git runs the post-merge hook from the updated working tree, so a pull can replace the checker (observed);
  - control characters in file names pass through raw output;
  - renames hide the old path in default diff output.
- History measurement in this repository: 14 of 189 commits in 3 months touched instruction files, none touched execution files.

### Market Data
- AI-Hulud: 345 repositories in 44 minutes from about 50 compromised accounts (7 December 2026); the payload server stopped responding, but most affected repositories still contained the files at the time of reporting.
- Related campaigns (Mini Shai-Hulud, Miasma, SANDWORM_MODE) target the same agent configuration files through npm/PyPI install scripts and user-level settings.
- Sources:
  - https://korben.info/de/ai-hulud-der-wurm-der-auf-deinen-naechsten-git-pull-wartet.html
  - https://tenable.com/blog/ai-coding-assistant-agent-harness-attacks
  - https://www.crowdstrike.com/en-us/blog/denying-the-worm-sandworm-mode-and-ai-toolchain-supply-chain-attacks/

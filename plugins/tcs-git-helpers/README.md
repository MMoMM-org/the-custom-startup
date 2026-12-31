# tcs-git-helpers Plugin

Git workflow discipline for Claude Code — machine-enforces the recurring git mistakes Claude makes across repos: pushes to closed PRs, branches off unfinished work, squash-merge resume, destructive ops, worktree-exit data loss, and more.

See [CHANGELOG.md](CHANGELOG.md) for version history. Hooks load natively from `hooks/hooks.json` via Claude Code's plugin system — no manual installation step.

Claude has no persistent memory across sessions and reflexively reproduces a small set of expensive git mistakes. This plugin closes that loop with structured `permissionDecision: deny` denials, granular single-shot overrides, audit logging, and reference docs cited from the denial messages themselves.

## Skills

| Skill | Description |
|-------|-------------|
| `/tcs-git-helpers:git` | Compliant forms for the git commands the guards refuse — what to run instead of a refused push, commit, merge, reset or branch delete, the single-shot overrides, and the git-side (`.githooks/`) and Edit-tool refusals. Every refusal names it on its first line. |
| `/tcs-git-helpers:git-setup` | Per-repo install — on the default branch it first creates `chore/git-hooks-<version>`, then writes `.githooks/`, sets `core.hooksPath`, detects and aborts on Husky/lefthook/pre-commit/simple-git-hooks conflicts. Offers sandbox-compatible git settings for `.claude/settings.json` (see below). Optional `--with-branch-protection` (GitHub single-coder preset) and `--with-gha` (PR-title check workflow). |
| `/tcs-git-helpers:git-audit` | Per-repo health check — branch state, stale-merged branches, override audit. `--cleanup` to interactively delete stale branches (with outdated hooks it names the update to run first); `--overrides` to review recent override consumption events; `--harness` to list recorded harness warnings. |

## Hooks

Hooks are **natively loaded** by Claude Code from `hooks/hooks.json` when the plugin is enabled. No installation step required.

| Event | Script | Purpose |
|-------|--------|---------|
| `PreToolUse(Bash)` | `block-bad-git-ops.sh` | Deny 14+ destructive git/gh patterns: push to closed PR, branch from unfinished work, squash-merge resume, `reset --hard`, `clean -f`, `branch -D`, `--force` (without `--force-with-lease`), `--no-verify`, `stash drop/clear`, `reflog expire`, `checkout .`, `restore --worktree`, `push --delete`, `core.hooksPath` overrides; `gh pr merge` while review findings are open (see below); a git command that writes `.git/config` chained in one call while the sandbox template is applied |
| `PreToolUse(Edit\|Write\|NotebookEdit)` | `pre-edit-branch-check.sh` | Block edits to `main`/`master` unless the path is in `.gitignore` |
| `PreToolUse(Edit\|Write\|NotebookEdit)` | `protect-git-internals.sh` | Block edits to `.git/` internals |
| `PreToolUse(Bash)`, `PreToolUse(Edit\|Write\|NotebookEdit)` | `ask-guard.sh` | Opt-in: ask before a command or write that matches `.githooks/ask-guard.conf` (terraform apply, migrations, IAM); off without the file |
| `PreToolUse(ExitWorktree)` | `worktree-exit-guard.sh` | Four-check guard before worktree exit — uncommitted, untracked, unmerged, unpushed |
| `PostToolUse(Bash)` | `nudge-hook.sh` | Soft, success-only nudges after `git checkout -b`, `gh pr create`, first `git push -u`, `gh pr merge`, `git rebase`, `git stash pop` (60s same-nudge dedup). After `gh pr merge --auto` or `gh pr checks --watch`: how to wait for the merge with `scripts/pr_wait.py` (see [Scripts](#scripts)). Printed as `additionalContext` on stdout, so the model reads them; before, they went to stderr, which Claude Code does not show for a hook that exits 0 |
| `SessionStart` | `session-start-brief.sh` | One-line branch awareness brief — branch, working-tree state, ahead/behind, stale-merged count (cached rows whose branch still exists locally, ≤300ms p99, no `gh` calls) |

### When a guard itself fails

A hook that crashes, times out or cannot start normally lets the tool call through. The Edit/Write
guards and the worktree-exit guard (`pre-edit-branch-check.sh`, `protect-git-internals.sh`,
`worktree-exit-guard.sh`) set `onFailure: "block"` instead, so a broken guard denies the edit
rather than silently disappearing (Claude Code 2.1.295 or later). `block-bad-git-ops.sh` stays
fail-open: it runs on every Bash call, and a crash there would otherwise lock Bash, the tool you
need to repair it. If a guard keeps blocking because it fails, disable the plugin with `/plugin`
and report the error; `CLAUDE_ALLOW_*` overrides cannot help, since the script never gets that far.

### Asking before irreversible actions

`ask-guard.sh` makes Claude Code ask you before a Bash command or a file write that matches a rule in
`.githooks/ask-guard.conf`: `terraform apply`, `pulumi up`, `kubectl delete`, `prisma migrate deploy`,
`aws iam …`, edits to `*.tf` or `migrations/`. It asks, never denies, and does nothing until you create the
file. `git-setup` installs `.githooks/ask-guard.conf.example` with those rules commented out:

```
cp .githooks/ask-guard.conf.example .githooks/ask-guard.conf   # then uncomment what you need
```

Quoted mentions (`echo "terraform apply"`) do not match. `CLAUDE_ALLOW_ASK_<NAME>=1` skips one prompt and
is audited. The agent cannot edit the file, since `.githooks/` is protected. Format and regex rules:
[ask-guard.md](references/ask-guard.md).

### Merging with open review findings

Before `gh pr merge` (or `gh api -X PUT …/pulls/N/merge`) runs, `block-bad-git-ops.sh` asks
GitHub what is still open on the PR and denies the merge, listing up to five findings, while
there are:

- unresolved review threads that are not outdated
- reviewers whose latest review is `CHANGES_REQUESTED`
- reviews or comments by anyone other than the author after the last commit (bots included,
  hidden comments and approving reviews excluded)
- open code-scanning alerts on `refs/pull/<n>/merge`
- checks still running on the head commit

Green checks are not enough: CodeQL concludes `success` on medium findings and reports them as
review threads. Address the findings, or wait with `gh pr checks <n> --watch`, then merge again.
`--disable-auto` is not a merge. A `cd <dir> &&` before the merge is honoured. A lookup that fails (no auth, network, timeout) allows the merge with a note on
stderr. Not covered: the GraphQL `mergePullRequest` mutation and merges in the browser.

### Git under the Bash sandbox

The sandbox denies writes to `.git/config`, so `git push -u` sets no upstream and a `git checkout -b`
that sets tracking can leave HEAD behind, without a hard error. `git-setup` offers a settings template that runs
`git push|fetch|pull`, branch creation, `git remote` and `gh` outside the sandbox and write-protects
`.githooks/` inside it; it writes `.claude/settings.json` only after you confirm the diff. For what
already went wrong, run the repair script from the prompt so it runs unsandboxed:

```
! bash ~/.claude/plugins/cache/the-custom-startup/tcs-git-helpers/*/scripts/git-sandbox-repair.sh
```

It sets a missing upstream and reports, never fixes, an index that matches another branch. The
exclusions match only a call that is the git command alone: `git push -u …; echo $?` stays sandboxed
and exits 0 without an upstream, so `block-bad-git-ops.sh` denies such a chain
(`SANDBOX_CHAINED_GIT`) once the template is applied. Because `.githooks/` is write-protected, a
sandboxed `git switch <b>` to a branch with different hooks would move HEAD and leave the old hook
files behind; it is denied (`SANDBOX_GITHOOKS_SWITCH`) with the advice to run it outside the
sandbox (`! git switch <b>`) or merge the hook PR first. A `.githooks/` mounted read-only (some
containers) is denied the same way, whatever the sandbox settings; run `git-setup` from the host
then. Limits
and the reasoning: [sandbox-and-git-config.md](references/sandbox-and-git-config.md#sandbox-compatible-git).

## Scripts

Scripts run directly, not through a hook or a skill:

| Script | Purpose |
|--------|---------|
| `scripts/pr_wait.py` | Waits on a pull request after auto-merge is armed, until something needs the session. `python3 "<plugin>/scripts/pr_wait.py" [<number>] [--timeout S] [--interval S]`; without a number, the pull request of the current branch. Prints one line, `OUTCOME=<outcome> pr=<n> head=<sha> waiting_on=<w> failed_required=<n> failed_other=<n> polls=<n> reason=<r>`, with the outcome `merged`, `closed`, `changes_requested`, `check_failed`, `conflict` or `auto_merge_off` (exit 0), `timeout` (exit 2) or `unknown` (exit 3; exit 64 on bad arguments). Read-only: it never merges, reviews or comments, and no text from the pull request reaches its output. What to do on each outcome: `/tcs-git-helpers:git`, section "After arming" |
| `scripts/git-sandbox-repair.sh` | Sets the upstream a sandboxed `git push -u` did not write, and reports an index that matches another branch (see [Git under the Bash sandbox](#git-under-the-bash-sandbox)) |

## How It Works

`/tcs-git-helpers:git-setup` installs a self-contained bundle into `.githooks/` that works independently of the Claude Code plugin:

- **Self-contained install:** Five hooks (`pre-commit`, `pre-push`, `commit-msg`, `post-merge`, `post-checkout`) plus four shared libraries (`lib-bundle.sh`, `lib-config-parser.sh`, `lib-harness.sh`, `lib-audit.sh`) are copied directly into the target repo's `.githooks/` directory. The hooks require no environment variables from the harness and work in any shell.
- **Bundle versioning:** A version marker file `.githooks/tcs-git-helpers-version` (e.g., `h1`) tracks the bundle's code version independently of the plugin's semantic version. This allows users to stay on older plugin versions while receiving hook improvements.
- **Drift detection:** When you run hook-dependent skills (`/tcs-git-helpers:git-audit --cleanup`, `--default`, or `--json`), the skill checks if the installed bundle matches its expectations. If the versions differ, a prompt informs you to re-run `/tcs-git-helpers:git-setup` to update the hooks. This check fires at skill invocation time, not at session start, keeping your SessionStart brief silent.
- **Updates:** Run `/tcs-git-helpers:git-setup` again to refresh all five hooks and the version marker atomically. Setup also records a hash of every installed file in an integrity manifest under the git directory (see [Harness check](#harness-check)).

## Defense in Depth

The installed hooks enforce their rules **even when the Claude Code plugin is disabled**:

| Hook | Enforces |
|------|----------|
| `pre-commit` | Direct commits to protected branches; staged secret files (`.env*`, `credentials.json`, `*.pem`/`*.key`/`*.p12`/`*.pfx`, SSH keys); Claude Code's `.claude/settings.local.json`, which stores approved commands verbatim; credential-shaped values (GitHub, Anthropic, OpenAI, AWS, Slack, GitLab tokens, private keys) in staged `.claude/*.json` and `*.jsonl`, and on lines added to any other staged file. Removing a leaked file or key is never blocked; `.githooks/exclude-paths` exempts a path. A commit that mixes `.githooks/*` with other paths, usually a half-failed sandboxed branch switch; the files git-setup writes next to the hooks do not count (`TCS_ALLOW_MIXED_HOOK_COMMIT=1` allows it) |
| `pre-push` | Push-to-closed-PR, force-push to protected branch |
| `commit-msg` | Conventional Commits format (allowlisted types; merge commits exempt; `[skip-format-check]` escape; optional `TCS_REQUIRE_SCOPE=1`) |
| `post-merge` | Stale-merged branch surfacing + branch awareness brief; after `git pull`/`git merge`, a warning when agent harness files changed (see [Harness check](#harness-check)) |
| `post-checkout` | The same harness warning after `git switch`/`git checkout <branch>` and after the checkout step of a rebase pull |

Each hook carries a banner comment identifying its bundle version (e.g., `# tcs-git-helpers: h1`); `/tcs-git-helpers:git-setup` stamps the banner at install time.

## Harness check

`post-merge` and `post-checkout` warn, never block, when a pull, merge, switch or rebase pull changes files that make a coding agent run code or obey instructions. The check reads the content that changed, so forged commit metadata cannot hide a planted hook. Nothing harness-related changed: no output.

- **Two tiers.** `critical`: files that run code or grant permissions (`.claude/settings.json`, `.mcp.json`, `.claude/hooks/*`, `.gemini/settings.json`, `.cursor/mcp.json`, `.vscode/tasks.json`, everything under `.githooks/`, symlinks into these, and files such a command names). `instructions`: files an agent reads (`CLAUDE.md`, `AGENTS.md`, `.claude/skills/*`, `.cursor/rules/*`, ...). Instruction-only changes print one line; critical changes print a block with an `inspect` command, an `undo` command and a line addressed to an AI agent that ran the pull.
- **Configuration.** `TCS_ENABLE_HARNESS_CHECK=0|1` in `.githooks/.config` (default 1) and `.githooks/harness-paths` (`+glob` extends the critical tier, `-glob` hides instruction paths; copy `harness-paths.example`). Both are read from the state before the pull, so a pull cannot disable its own warning, and exclusions never hide a critical file.
- **Audit trail.** Each critical warning and tamper notice is also written as one JSON line to `<plugin data dir>/audit/harness.jsonl` (hook bundle h17, via `lib-audit.sh`). `/tcs-git-helpers:git-audit --harness [--limit N]` lists the newest records of this repository; records written while the integrity gate was not ok are marked `[unconfirmed]`. The log is advisory: a missing record proves nothing, and recorded paths are untrusted data. A pull on the host and `git-audit` in a container read different logs. Fields, caps and limits: [references/harness-check.md](references/harness-check.md#audit-trail).
- **Tamper notice.** Before the check, the hook compares `.githooks/` with the integrity manifest `git-setup` wrote under the git directory; a changed, replaced or unknown executable file gives a notice. After review, run `/tcs-git-helpers:git-setup --update`.
- **Gaps.** Pulls that arrive through `worktree add`, clone, `reset --hard`, `git am`, `cherry-pick`, `stash pop` and similar are not checked; inspect them by hand. Full list: [references/harness-check.md](references/harness-check.md#gaps).
- **Reference detection limits (unresolved reference encodings).** A file is reported as referenced only when a harness command names its path in plain text (JSON-escaped slashes, `./` and `//` are normalised); paths built from variables or encoded otherwise are not found.
- **What it does not do.** It warns after git has written the files and blocks nothing. A fresh clone has no hooks, so it is unprotected; a pulled hook can run in the same pull; an agent session already running in the repository can pick up a settings change before anyone reads the warning. What is covered and what is not: [references/harness-check.md](references/harness-check.md#what-this-protects-against--and-what-it-does-not); git workflow, GitHub, agent and runtime settings to put around it: [Recommended setup around it](references/harness-check.md#recommended-setup-around-it).
- **Residual risk.** A pull that replaces an entry hook file completely (for example `.githooks/post-merge`) skips the integrity check, so this layer cannot see it. Fetch and review before merging, and block at agent start with a configuration fingerprint (see [Recommended setup around it](references/harness-check.md#recommended-setup-around-it)).

Watched paths, grammar, notices and examples: [references/harness-check.md](references/harness-check.md).

## Overrides

Every safety rule has a single-shot env-var override. Set the env-var, run the command once, and the override is consumed automatically (5-second sentinel prevents double-tap):

```bash
CLAUDE_ALLOW_RESET_HARD=1 git reset --hard origin/main
CLAUDE_ALLOW_PUSH_TO_CLOSED_PR=1 git push
CLAUDE_ALLOW_MERGE_WITH_FINDINGS=1 gh pr merge 50 --squash
CLAUDE_ALLOW_BRANCH_FROM_UNFINISHED=1 git checkout -b feat/new
CLAUDE_ALLOW_WORKTREE_EXIT_WITH_CHANGES=1   # exit worktree with dirty tree
```

The master override `CLAUDE_ALLOW_GIT_BAD_OPS=1` exists as a tripwire-style escape but emits a loud stderr warning recommending the granular form. All consumption events are appended to `${CLAUDE_PLUGIN_DATA}/audit/overrides.jsonl` (rotated at 1MB). Audit-write failures NEVER block hook decisions.

Overrides are environment variables, so a subagent can set them as easily as the main session. Nothing intercepts a delegated agent that decides its case is exceptional. Do not treat these hooks as the last line of defense for delegated work; fence the agent itself (#156).

## References

Cited from denial messages by absolute plugin path. See [references/INDEX.md](references/INDEX.md) for the full by-topic and by-failure-mode index.

| Reference | Topic |
|-----------|-------|
| `squash-merge-trap.md` | Push-to-closed-PR, squash-merge fingerprint, cherry-pick recovery |
| `branch-lifecycle.md` | Full branch Create → Work → PR → Wait → Merge → Cleanup loop |
| `conventional-commits.md` | Format spec, allowlisted types, skip-format-check escape |
| `destructive-ops.md` | Full destructive-op set and granular overrides |
| `worktree-discipline.md` | Worktree usage, four-check exit guard, recovery |
| `migrating-from-husky.md` | Removal procedures for Husky, lefthook, pre-commit-framework, simple-git-hooks |
| `force-push-safety.md` | `--force` vs `--force-with-lease`, protected-branch behaviour |
| `rebase-vs-merge.md` | When each is appropriate, what each rewrites, post-rebase verification |
| `stale-branch-cleanup.md` | How stale branches accumulate and how `--cleanup` surfaces them |
| `working-tree-hygiene.md` | Clean-tree discipline, stash vs branch, `.orig` leak detection |
| `pr-vs-commit-messages.md` | Why PR title becomes the commit on squash-merge |
| `harness-check.md` | Harness warning after pull/switch: watched paths per tier, config grammar, tamper notices, audit trail, gaps, residual risk |
| `sandbox-and-git-config.md` | Claude Code sandbox interactions, `core.hooksPath` deny semantics, sandbox settings template, repair script |
| `gh-token-hygiene.md` | Required scopes for `--with-branch-protection`, excessive-scope detection |
| `best-practices.md` | Overview philosophy and four core principles |

## Tests

```bash
bats plugins/tcs-git-helpers/tests/bats/
plugins/tcs-git-helpers/tests/e2e/dogfood.sh
```

## Maintenance

**Hook bundle version contract:** Any change to files under `templates/githooks/` (the five hook scripts, shared libraries, or the version marker file) MUST be accompanied by a bump to `templates/githooks/tcs-git-helpers-version`. The CI check at `scripts/ci/check-hook-bundle-version.sh` enforces this and fails the build on mismatch.

The rationale: hook bundles are installed into user repos independently and are versioned separately from the plugin's semantic version. Without this strict contract, drift between what a user has installed and what the plugin expects can silently accumulate. The version marker lets skills detect and surface outdated bundles at runtime.

**GitHub branch-protection rule requirement:** The `Hook bundle version check` CI gate must be marked as a required status for PR merge. This cannot be automated in code — it must be configured in the repository's GitHub branch-protection settings under Settings → Branches → Branch protection rules. Without it, changes to hook code can bypass the version-bump check.

## Attribution

Patterns absorbed via re-implementation from [Boucle-framework](https://github.com/Bande-a-Bonnot/Boucle-framework) (`git-safe`, `branch-guard`, `worktree-guard`). Conventional Commits per the [1.0.0 spec](https://www.conventionalcommits.org/en/v1.0.0/). GitHub branch protection via the [Branch Protection API](https://docs.github.com/rest/branches/branch-protection).

## Installation

```bash
/plugin marketplace add MMoMM-org/the-custom-startup
/plugin install tcs-git-helpers@the-custom-startup
```

Then, in each repo where you want the `.githooks/` defense-in-depth layer:

```bash
/tcs-git-helpers:git-setup
```

The setup skill detects existing tooling (Husky, lefthook, pre-commit framework, simple-git-hooks) and aborts with a migration reference rather than silently coexisting. It does NOT auto-commit — review the `.githooks/` diff and commit manually. It also writes `.claude/.gitignore` with a `settings.local.json` rule; commit it so every clone ignores the approval file, which Claude Code itself only excludes on the machine that created it.

## License

MIT — see repository root.

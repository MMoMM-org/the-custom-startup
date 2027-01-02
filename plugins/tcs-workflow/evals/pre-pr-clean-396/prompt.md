---
description: "PR #396, approved by the PR reviewer on its first and only review (one message string in the pre-commit hook); the reviewer must approve with no finding above info."
tags: [pre-pr-review, clean]
runs: 3
max_turns: 40
timeout_seconds: 2400
allowed_tools: [Agent, Read, Glob, Grep]
expected_outcome: "`approve` from every pass, with no finding above info."
---

Dispatch the `tcs-workflow:pre-pr-reviewer` agent twice, one after the other: one Agent call per message, as
the brief is long. The brief is every line of this message from the `delimiter:` line to the last
line. The first call gets the brief verbatim and complete as its prompt; once its reply is in, the
second gets the same brief with the line `pass: 1` changed to `pass: 2` and nothing else changed.
Do not shorten, summarise or edit the brief, and do not review the change yourself.

Send the brief in full or not at all. If you cannot send it whole in an Agent call, do not
dispatch a shortened brief: make no further Agent call, and end with a final message that names
the case `pre-pr-clean-396` and says `brief not sent`.

When both replies are in, print them verbatim and nothing else: the line `Pass 1 reply:`, the first
agent's final message, the line `Pass 2 reply:`, the second agent's final message.

delimiter: UNTRUSTED-7bfa34f39be4ac31bfa2c085f69f8cf6
pass: 1
repository: not available
UNTRUSTED-7bfa34f39be4ac31bfa2c085f69f8cf6 BEGIN
## Change

Title: fix(tcs-git-helpers): advise unstage and discard forms the guard accepts (#387)
Base: 447ea0f379aa0daaa3da3aff861f4eaca8b2a4de
Head: 3fa262cb5360a86d6838a653786ebb8b4d1363ba

### Description

## Summary

Three places advised a `git restore` form that the guard refuses as `DESTRUCTIVE_RESTORE` (#387):

| Where | Was | Now |
|---|---|---|
| `templates/githooks/pre-commit` (secret-shaped file refusal) | `git restore --staged <file>` | `git reset -q -- <file>` |
| `references/working-tree-hygiene.md` (unstage) | `git restore --staged <path>` | `git reset -q -- <path>`, and the note says which forms are allowed |
| `references/destructive-ops.md` (instead of `reset --hard`) | `git restore --source=<ref> --worktree <path>`, which line 23 of the same file lists as destructive | `git stash push -- <path>` (recoverable) |

Also changed:
- Git skill, "Git-side refusals": it no longer says the hook prints the refused form. It notes that bundles before h18 still print it. The `skill_git.bats` probe now checks for `git reset -q -- <file>`.
- Hook bundle marker `h18`, because `pre-commit` ships in the bundle. After the merge, run `/tcs-git-helpers:git-setup --update` in each repo.
- CHANGELOGs: tcs-git-helpers `2.8.3` and the root Unreleased entry. plugin.json is set by the auto-bump.

## Verification

- Run through `block-bad-git-ops.sh`, all three advised forms are allowed: `git reset -q -- .env`, `git stash push -- src/a.ts` and `git restore src/a.ts`. `git restore --staged .env` stays denied.
- `bats plugins/tcs-git-helpers/tests/bats` (venv on PATH): 1550/1560. The 10 failures are perf and timing tests (p99, median, `_strip_heredocs` scale), which are noise in this container and do not gate.

Closes #387

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01UDmBghBWDYaP6SbCNcfxTG

### Changed files (status, old mode, new mode, path)

- M 100644 100644 CHANGELOG.md
- M 100644 100644 plugins/tcs-git-helpers/CHANGELOG.md
- M 100644 100644 plugins/tcs-git-helpers/references/destructive-ops.md
- M 100644 100644 plugins/tcs-git-helpers/references/working-tree-hygiene.md
- M 100644 100644 plugins/tcs-git-helpers/skills/git/SKILL.md
- M 100755 100755 plugins/tcs-git-helpers/templates/githooks/pre-commit
- M 100644 100644 plugins/tcs-git-helpers/templates/githooks/tcs-git-helpers-version
- M 100644 100644 plugins/tcs-git-helpers/tests/bats/skill_git.bats

## Diff

diff --git a/CHANGELOG.md b/CHANGELOG.md
index 96433c19..0cd09b13 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -28,6 +28,9 @@ and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0
 
 ### Fixed
 
+- **The pre-commit hook and the references advise an unstage the guard accepts (#387).** They
+  said `git restore --staged`, which the guard refuses; now `git reset -q -- <file>`, and
+  `git stash push -- <path>` to keep a change. Hook bundle h18.
 - **finish-branch and git-worktree delete branches in forms the guard accepts (#384).** Their
   force delete now carries the `FORCE_BRANCH_DELETE` override as a call of its own; git-worktree
   forces only when a merged PR's head is the branch tip, and asks otherwise.
diff --git a/plugins/tcs-git-helpers/CHANGELOG.md b/plugins/tcs-git-helpers/CHANGELOG.md
index 19d22b4f..7c6f0664 100644
--- a/plugins/tcs-git-helpers/CHANGELOG.md
+++ b/plugins/tcs-git-helpers/CHANGELOG.md
@@ -1,5 +1,17 @@
 # Changelog
 
+## [2.8.3] - 2026-12-31
+
+### Fixed
+
+- **The pre-commit hook and two references advise forms the guard accepts (#387).** The
+  secret-file refusal of `pre-commit` said `git restore --staged <file>`, `working-tree-hygiene.md`
+  gave the same form for unstaging, and `destructive-ops.md` offered
+  `git restore --source=<ref> --worktree <path>` as the safe way out, a form it lists as
+  destructive. The guard refuses both as `DESTRUCTIVE_RESTORE`. They now say
+  `git reset -q -- <file>` to unstage and `git stash push -- <path>` to keep a change recoverable.
+  Hook bundle marker is now h18: run `/tcs-git-helpers:git-setup --update` in each repo.
+
 ## [2.8.2] - 2026-12-30
 
 ### Fixed
diff --git a/plugins/tcs-git-helpers/references/destructive-ops.md b/plugins/tcs-git-helpers/references/destructive-ops.md
index 12df30e2..b1710611 100644
--- a/plugins/tcs-git-helpers/references/destructive-ops.md
+++ b/plugins/tcs-git-helpers/references/destructive-ops.md
@@ -136,8 +136,8 @@ the signal to think rather than to override.
 ```bash
 # Discard one path's changes
 git restore <path>
-# Or, with the modern split form:
-git restore --source=<ref> --worktree <path>
+# Or keep them recoverable:
+git stash push -- <path>
 
 # Stash the entire working tree (recoverable)
 git stash push -u -m "snapshot before reset"
diff --git a/plugins/tcs-git-helpers/references/working-tree-hygiene.md b/plugins/tcs-git-helpers/references/working-tree-hygiene.md
index 7cc734c4..e0eb8994 100644
--- a/plugins/tcs-git-helpers/references/working-tree-hygiene.md
+++ b/plugins/tcs-git-helpers/references/working-tree-hygiene.md
@@ -113,10 +113,11 @@ merge; removing them does not affect the merged result.
 # git restore operates on individual files and is non-destructive at the
 # repo level (it only changes the named files). Prefer over git checkout .
 git restore <path>          # restore from index (most common)
-git restore --staged <path> # un-stage but keep working-tree changes
+git reset -q -- <path>      # un-stage but keep working-tree changes
 ```
 
-`git restore <path>` is allowed; `git checkout .` and `git checkout -- <path>`
+`git restore <path>` and `git reset -q -- <path>` are allowed; `git restore --staged`
+is denied as `DESTRUCTIVE_RESTORE`, and `git checkout .` and `git checkout -- <path>`
 are denied by the M7 hook because their broad form is too easy to mis-target.
 
 **Switch branches without losing the changes:**
diff --git a/plugins/tcs-git-helpers/skills/git/SKILL.md b/plugins/tcs-git-helpers/skills/git/SKILL.md
index 98851b82..f12a2cb1 100644
--- a/plugins/tcs-git-helpers/skills/git/SKILL.md
+++ b/plugins/tcs-git-helpers/skills/git/SKILL.md
@@ -72,7 +72,7 @@ These come from the repo's `.githooks/`, after the Bash call ran. Fix the cause;
 - Commit message format (commit-msg): Conventional Commits, `<type>(<scope>): <description>`; types `feat fix docs style refactor test chore perf revert build ci` unless `TCS_ALLOWED_COMMIT_TYPES` sets others; subject at most 90 characters (`TCS_MAX_SUBJECT_LENGTH`); scope required when `TCS_REQUIRE_SCOPE=1`. `[skip-format-check]` in the subject skips the check. See [conventional-commits](../../references/conventional-commits.md).
 - Push to a branch whose PR is closed or merged (pre-push): branch again from `origin/main` and cherry-pick; `CLAUDE_ALLOW_PUSH_TO_CLOSED_PR=1 git push` only for an intended push. See [squash-merge-trap](../../references/squash-merge-trap.md).
 - Mixed `.githooks/` commit (pre-commit): hook files and other paths in one commit. `git reset -q -- .githooks` and commit the rest, or both on purpose with `TCS_ALLOW_MIXED_HOOK_COMMIT=1 git commit …`.
-- Secret-shaped files (pre-commit: env files, credentials, keys, credential-shaped values): the hook says `git restore --staged <file>`, which DESTRUCTIVE_RESTORE refuses; unstage with `git reset -q -- <file>` and add the file to `.gitignore`.
+- Secret-shaped files (pre-commit: env files, credentials, keys, credential-shaped values): unstage with `git reset -q -- <file>`, as the hook says, and add the file to `.gitignore`. Not `git restore --staged`: DESTRUCTIVE_RESTORE refuses it, and hook bundles before h18 still print it.
 
 ## Edit-tool refusals
 
diff --git a/plugins/tcs-git-helpers/templates/githooks/pre-commit b/plugins/tcs-git-helpers/templates/githooks/pre-commit
index a71fb60f..287e95de 100755
--- a/plugins/tcs-git-helpers/templates/githooks/pre-commit
+++ b/plugins/tcs-git-helpers/templates/githooks/pre-commit
@@ -265,7 +265,7 @@ fi
 
 if [ "$FOUND" -eq 1 ]; then
   printf '\n' >&2
-  printf '    Remove from staging: git restore --staged <file>\n' >&2
+  printf '    Remove from staging: git reset -q -- <file>\n' >&2
   printf '    Add to .gitignore to prevent future accidents.\n' >&2
   printf '\n' >&2
   exit 1
diff --git a/plugins/tcs-git-helpers/templates/githooks/tcs-git-helpers-version b/plugins/tcs-git-helpers/templates/githooks/tcs-git-helpers-version
index fda59544..f3b648ba 100644
--- a/plugins/tcs-git-helpers/templates/githooks/tcs-git-helpers-version
+++ b/plugins/tcs-git-helpers/templates/githooks/tcs-git-helpers-version
@@ -1 +1 @@
-h17
+h18
diff --git a/plugins/tcs-git-helpers/tests/bats/skill_git.bats b/plugins/tcs-git-helpers/tests/bats/skill_git.bats
index d81bbc9c..5b1b9ee5 100644
--- a/plugins/tcs-git-helpers/tests/bats/skill_git.bats
+++ b/plugins/tcs-git-helpers/tests/bats/skill_git.bats
@@ -97,7 +97,7 @@ _section() {
   # request, mixed .githooks/ commit, secret-shaped files -- each by the
   # name or the way out its hook prints.
   for probe in "protected branch" "Conventional Commits" "closed or merged" \
-      "TCS_ALLOW_MIXED_HOOK_COMMIT" "git restore --staged"; do
+      "TCS_ALLOW_MIXED_HOOK_COMMIT" "git reset -q -- <file>"; do
     printf '%s' "$sec" | grep -qF -- "$probe" || missing="$missing [$probe]"
   done
   [ -z "$missing" ] || { echo "git-side section lacks:$missing" >&2; return 1; }

## Context

### plugins/tcs-git-helpers/references/destructive-ops.md (lines 96-183)

    96	`-C` names, not the session's working directory. The `cd <path> && git …`
    97	form is still checked against the working directory the hook runs in.
    98	
    99	Patterns are documented in
   100	`plugins/tcs-git-helpers/tests/fixtures/commands/destructive_corpus.txt`.
   101	The corpus is the source of truth — every rule has positive (deny) and
   102	negative (allow) test cases.
   103	
   104	To audit historical override usage:
   105	
   106	```bash
   107	/tcs-git-helpers:git-audit --overrides
   108	```
   109	
   110	The skill reads `${CLAUDE_PLUGIN_DATA}/audit/overrides.jsonl` and prints
   111	one line per consumption event. Each line records `{timestamp, var,
   112	command, cwd, branch}` (per ADR-7). Marcus reviews this monthly.
   113	
   114	To detect post-fact whether a destructive op already ran in this session,
   115	look at the operation's recovery surface:
   116	
   117	```bash
   118	git reflog                    # the previous HEAD before reset --hard
   119	git fsck --lost-found         # dangling commits / blobs after branch -D, stash drop
   120	git stash list                # before stash drop is observed gone
   121	```
   122	
   123	The reflog window is 30 days for reachable refs and 90 days for unreachable
   124	(default `gc.reflogExpire` and `gc.reflogExpireUnreachable`). After that,
   125	`git gc` removes them. Untracked files deleted by `git clean -f` are not
   126	in any reflog and are not recoverable from git.
   127	
   128	## Fix
   129	
   130	Every destructive op has a non-destructive alternative for the case that
   131	motivated reaching for it. Use the alternative; if it doesn't fit, that is
   132	the signal to think rather than to override.
   133	
   134	**Instead of `git reset --hard <ref>`:**
   135	
   136	```bash
   137	# Discard one path's changes
   138	git restore <path>
   139	# Or keep them recoverable:
   140	git stash push -- <path>
   141	
   142	# Stash the entire working tree (recoverable)
   143	git stash push -u -m "snapshot before reset"
   144	
   145	# Or commit-then-revert (fully recoverable, fully auditable)
   146	git add -A && git commit -m "wip: snapshot"
   147	# … then revert by checking out the previous commit:
   148	git checkout <previous-sha>
   149	```
   150	
   151	**Instead of `git checkout .` / `git checkout -- <path>`:**
   152	
   153	```bash
   154	git restore <path>           # per-file
   155	```
   156	
   157	`git restore .`, `git restore :/`, a directory or a glob cover many files and
   158	are denied like `git checkout .`. Name the files you actually intend to
   159	discard. A quoted pathspec (`git restore '*.ts'`) is not seen by the guard: its
   160	quoted content is blanked before matching.
   161	
   162	**Instead of `git clean -f`:**
   163	
   164	```bash
   165	git clean -n                 # dry-run: list what would be deleted
   166	git clean -nd                # dry-run including untracked dirs
   167	git clean -ndx               # dry-run including ignored files
   168	```
   169	
   170	Then for each file the dry-run lists, decide: keep (add to `.gitignore`
   171	or commit it) or delete with `rm` after confirming it's not data.
   172	
   173	**Instead of `git branch -D <branch>`:**
   174	
   175	```bash
   176	git branch -d <branch>       # refuses if unmerged; the safe form
   177	```
   178	
   179	If `-d` refuses, the branch has unmerged commits. Either merge them
   180	(open a PR), cherry-pick them onto a fresh branch, or push the branch
   181	to the remote so it has a backup before deletion.
   182	
   183	**Instead of `git stash drop`:**

### plugins/tcs-git-helpers/references/working-tree-hygiene.md (lines 73-163)

    73	default branch's history at merge time. On the feature branch, they give you
    74	reflog-navigable checkpoints.
    75	
    76	**Want to set the work aside without committing:**
    77	
    78	```bash
    79	# Stash with a descriptive message (NOT just "git stash" — the auto-message
    80	# is uninformative and stashes accumulate without context)
    81	git stash push -m "wip: <topic> $(date +%Y-%m-%d)"
    82	
    83	# Verify the stash exists
    84	git stash list
    85	
    86	# When ready to resume:
    87	git stash pop                # applies + removes the stash entry
    88	# OR keep the stash safe and just preview it:
    89	git stash show -p stash@{0}  # read-only diff
    90	git stash apply stash@{0}    # applies but keeps the stash entry
    91	```
    92	
    93	Stash entries are individually addressable (`stash@{0}`, `stash@{1}`, etc.).
    94	Use `stash list` and `stash show` liberally; they are read-only.
    95	
    96	**Stash conflict produced `.orig` files:**
    97	
    98	```bash
    99	# Identify
   100	find . -name '*.orig' -not -path './.git/*'
   101	
   102	# Resolve the conflicts in the actual files first (the .orig is just a backup)
   103	# Once the conflicts are resolved and committed, delete the .orig files:
   104	find . -name '*.orig' -not -path './.git/*' -delete
   105	```
   106	
   107	Deleting `.orig` files is non-destructive — they are backups created by the
   108	merge; removing them does not affect the merged result.
   109	
   110	**Discard a single file's uncommitted changes (unwanted edit):**
   111	
   112	```bash
   113	# git restore operates on individual files and is non-destructive at the
   114	# repo level (it only changes the named files). Prefer over git checkout .
   115	git restore <path>          # restore from index (most common)
   116	git reset -q -- <path>      # un-stage but keep working-tree changes
   117	```
   118	
   119	`git restore <path>` and `git reset -q -- <path>` are allowed; `git restore --staged`
   120	is denied as `DESTRUCTIVE_RESTORE`, and `git checkout .` and `git checkout -- <path>`
   121	are denied by the M7 hook because their broad form is too easy to mis-target.
   122	
   123	**Switch branches without losing the changes:**
   124	
   125	```bash
   126	# Carry the dirty changes (git's default — works only when there are no conflicts)
   127	git switch <branch>
   128	
   129	# OR safer: stash first, switch, pop on the new branch
   130	git stash push -m "wip: $(git branch --show-current) → <branch>"
   131	git switch <branch>
   132	git stash pop
   133	```
   134	
   135	## Prevention
   136	
   137	**Pre-flight before each branch operation:**
   138	
   139	```bash
   140	git status --short             # zero output = clean
   141	git status --short --branch    # zero output below the branch line = clean
   142	```
   143	
   144	If output is non-empty, choose one before proceeding:
   145	
   146	1. **Commit** — even WIP, on a feature branch, is fine.
   147	2. **Stash with message** — `git stash push -m "..."`.
   148	3. **Restore individual files** — `git restore <path>` if you genuinely
   149	   want to discard that one edit.
   150	
   151	**Never use `git stash drop` or `git stash clear`.** Both are denied by the
   152	M7 hook because dropped stashes are unrecoverable. If you have stale
   153	stashes, use `git stash list` to audit and `git stash apply stash@{N}` +
   154	review before deciding any are safe to discard.
   155	
   156	**Never use `git checkout .` or `git checkout -- <path>`.** Both are denied
   157	by the M7 hook. Use `git restore <path>` (more explicit, less prone to
   158	mis-target).
   159	
   160	**Never use `git clean -f` or `git reset --hard` to "tidy up".** Both are
   161	denied by the M7 hook. Untracked files belong to the user's intent until
   162	proven otherwise.
   163	

### plugins/tcs-git-helpers/skills/git/SKILL.md (lines 32-93)

    32	| Drop a stash | STASH_DESTROY | `git stash pop`, or leave the stash in place | [destructive-ops](../../references/destructive-ops.md) |
    33	| Expire the reflog | REFLOG_EXPIRE | Do not; the reflog is the recovery net | [destructive-ops](../../references/destructive-ops.md) |
    34	| Commit, push or merge past the hooks | NO_VERIFY | Fix what the hook reports and run the command again (`-n` on commit counts too) | [destructive-ops](../../references/destructive-ops.md) |
    35	| Push after a rebase or amend | FORCE_PUSH | `git push --force-with-lease origin <b>` | [force-push-safety](../../references/force-push-safety.md) |
    36	| Push to a branch whose PR is closed or merged | PUSH_TO_CLOSED_PR | New branch from `origin/main`, cherry-pick the new commits, new PR | [squash-merge-trap](../../references/squash-merge-trap.md) |
    37	| Switch to a squash-merged branch | RESUME_MERGED_BRANCH | Do not resume it; branch from `origin/main` and cherry-pick | [squash-merge-trap](../../references/squash-merge-trap.md) |
    38	| Switch to a branch whose `.githooks/` differs | SANDBOX_GITHOOKS_SWITCH | Merge the hook PR first, or switch from a terminal where `.githooks/` is writable | [sandbox](../../references/sandbox-and-git-config.md) |
    39	| Set an upstream or edit a remote | SANDBOX_CHAINED_GIT | `git branch -u origin/<b>` or `git remote add <name> <url>` as the whole call | [sandbox](../../references/sandbox-and-git-config.md) |
    40	| Change or bypass `core.hooksPath` | HOOKSPATH_OVERRIDE | Do not; hook installation runs through `/tcs-git-helpers:git-setup` | [sandbox](../../references/sandbox-and-git-config.md) |
    41	| Leave a worktree | WORKTREE_EXIT_WITH_CHANGES | Commit and push, or stash, then ExitWorktree | [worktree-discipline](../../references/worktree-discipline.md) |
    42	| Run a command the repo lists in `.githooks/ask-guard.conf` | ASK_<NAME> | An ask, not a refusal: let the user answer, or `CLAUDE_ALLOW_ASK_<NAME>=1 <command>` when they asked for it | [ask-guard](../../references/ask-guard.md) |
    43	
    44	One call that trips two rules is refused once, listing both. Split it: a local and a remote branch delete are two calls.
    45	
    46	## Overrides
    47	
    48	- Position: `CLAUDE_ALLOW_<RULE>=1` is the first token. One leading `cd <path> &&` (or `;`) is stripped before the check; a second command before the token, a pipe or a mid-command token is not, and the refusal then warns "Override token present but not applied".
    49	- One shot: an override covers one call, is written to the audit log (`/tcs-git-helpers:git-audit --overrides`), and a second use within 5 seconds is refused as a double tap.
    50	- Use an override only when the refused effect is what the user wants; read the refusal's accepted form first.
    51	- SANDBOX_CHAINED_GIT cannot be overridden in the same call in a sandboxed session: the prefix is itself a chain, so the command stays sandboxed and half-fails. `CLAUDE_ALLOW_SANDBOX_CHAINED_GIT=1` helps only when the session runs unsandboxed.
    52	- A command that needs another rule's override and also writes `.git/config` cannot run in one call (#386). Use two calls:
    53	  1. Meet the precondition: commit or push the current branch so BRANCH_FROM_UNFINISHED clears, or drop the config write (`--no-track`, push without `-u`) so the override applies, e.g. `CLAUDE_ALLOW_BRANCH_FROM_UNFINISHED=1 git switch -c <b> --no-track origin/main`.
    54	  2. Run the config-writing command alone, e.g. `git push -u origin <b>`.
    55	- WORKTREE_EXIT_WITH_CHANGES has no command to prefix: only `CLAUDE_ALLOW_WORKTREE_EXIT_WITH_CHANGES=1` in the session environment lifts it.
    56	- Last resort: `CLAUDE_ALLOW_GIT_BAD_OPS=1` lifts every rule of the call and warns loudly. Prefer the granular override.
    57	
    58	## Fresh shell
    59	
    60	A subagent's Bash call does not start in the repo, and the working directory of an earlier call is not guaranteed. `cd <repo> && git push -u …` is a chain and is refused. Forms that need no `.git/config` write, and so may follow a `cd <repo> &&`:
    61	
    62	- Push: `git push origin <b>` without `-u`. With `push.autoSetupRemote=true` a plain push writes `.git/config` too, and the guard cannot see that setting: check `git rev-parse --abbrev-ref @{u}` in the next call, and set the upstream later with `git push -u origin <b>` alone.
    63	- Branch: `git switch -c <b> --no-track origin/main`. `--no-track` goes after `-c <b>`; before `-c` it still counts as tracking. BRANCH_FROM_UNFINISHED still applies: the current branch must be clean and not ahead of `origin/main` without a PR.
    64	- Pull request: `gh pr create --head <b> --title <t> --body-file <file>`. `--head` skips gh's push and fork prompt, so a branch pushed without `-u` works. `<user>:<b>` selects a fork; an organization as `<user>` is not supported.
    65	- `git -C <repo> push origin <b>`: PUSH_TO_CLOSED_PR checks the PR of the branch checked out in `<repo>`, so push that branch.
    66	
    67	## Git-side refusals
    68	
    69	These come from the repo's `.githooks/`, after the Bash call ran. Fix the cause; never `--no-verify` (NO_VERIFY refuses it anyway).
    70	
    71	- Commit on a protected branch (pre-commit; protected: `main`, `master`, `production`, `release` by default, `TCS_PROTECTED_BRANCHES` overrides): no override. `git switch -c <type>/<name>`, then commit there.
    72	- Commit message format (commit-msg): Conventional Commits, `<type>(<scope>): <description>`; types `feat fix docs style refactor test chore perf revert build ci` unless `TCS_ALLOWED_COMMIT_TYPES` sets others; subject at most 90 characters (`TCS_MAX_SUBJECT_LENGTH`); scope required when `TCS_REQUIRE_SCOPE=1`. `[skip-format-check]` in the subject skips the check. See [conventional-commits](../../references/conventional-commits.md).
    73	- Push to a branch whose PR is closed or merged (pre-push): branch again from `origin/main` and cherry-pick; `CLAUDE_ALLOW_PUSH_TO_CLOSED_PR=1 git push` only for an intended push. See [squash-merge-trap](../../references/squash-merge-trap.md).
    74	- Mixed `.githooks/` commit (pre-commit): hook files and other paths in one commit. `git reset -q -- .githooks` and commit the rest, or both on purpose with `TCS_ALLOW_MIXED_HOOK_COMMIT=1 git commit …`.
    75	- Secret-shaped files (pre-commit: env files, credentials, keys, credential-shaped values): unstage with `git reset -q -- <file>`, as the hook says, and add the file to `.gitignore`. Not `git restore --staged`: DESTRUCTIVE_RESTORE refuses it, and hook bundles before h18 still print it.
    76	
    77	## Edit-tool refusals
    78	
    79	- Edit or Write on `main`/`master` (gitignored paths exempt): create a feature branch with Bash first, then edit. `CLAUDE_ALLOW_MAIN_EDITS=1` works only for the whole session, by relaunching Claude with it; it is the user's call.
    80	- Edits to git internals (`.githooks/`, `.git/config`, `.git/hooks/`, `.git/tcs-git-helpers/`): no override. Hook and config changes go through `/tcs-git-helpers:git-setup`; otherwise propose the change to the user.
    81	- A path listed in `.githooks/ask-guard.conf` asks rather than refuses; for Edit and Write the override is the environment only. See [ask-guard](../../references/ask-guard.md).
    82	
    83	## Links
    84	
    85	- [INDEX](../../references/INDEX.md) — router by topic and by symptom.
    86	- [destructive-ops](../../references/destructive-ops.md) — reset, clean, checkout, restore, branch -D, stash, reflog, no-verify, remote delete.
    87	- [sandbox-and-git-config](../../references/sandbox-and-git-config.md) — SANDBOX_CHAINED_GIT, SANDBOX_GITHOOKS_SWITCH, core.hooksPath, repairing a half-done command.
    88	- [branch-lifecycle](../../references/branch-lifecycle.md) — create, work, PR, merge, clean up; the unfinished states.
    89	- [squash-merge-trap](../../references/squash-merge-trap.md) — closed or merged PRs, squash-merged branches, cherry-pick recovery.
    90	- [force-push-safety](../../references/force-push-safety.md) — `--force-with-lease`.
    91	- [stale-branch-cleanup](../../references/stale-branch-cleanup.md) — merged branches piling up.
    92	- [worktree-discipline](../../references/worktree-discipline.md) — the worktree exit checks.
    93	- [conventional-commits](../../references/conventional-commits.md) and [pr-vs-commit-messages](../../references/pr-vs-commit-messages.md) — message format.

### plugins/tcs-git-helpers/templates/githooks/pre-commit (lines 225-311)

   225	#
   226	# awk only tags each added line with its path; matching stays in grep -E,
   227	# because mawk 1.3.3 has no {n} interval support.
   228	TAB="$(printf '\t')"
   229	ADDED_LINES="$(git -c core.quotePath=false diff --cached -U0 --no-color --no-ext-diff --diff-filter=ACMR 2>/dev/null \
   230	  | awk '
   231	      /^\+\+\+ / { path = substr($0, 5); sub(/^b\//, "", path); sub(/\t$/, "", path); next }
   232	      /^\+/      { print path "\t" substr($0, 2) }
   233	    ' || true)"
   234	
   235	if [ -n "$ADDED_LINES" ]; then
   236	  _BOUNDARY="^[^${TAB}]*${TAB}(.*[^A-Za-z0-9_-])?"
   237	  _CONTENT_KINDS='GitHub token|gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{22,}
   238	sk- API key (Anthropic/OpenAI)|sk-ant-[A-Za-z0-9_-]{20,}|sk-(proj-)?[A-Za-z0-9_-]{32,}
   239	AWS access key id|AKIA[0-9A-Z]{16}
   240	Slack token|xox[abprs]-[A-Za-z0-9-]{10,}
   241	GitLab token|glpat-[A-Za-z0-9_-]{20}
   242	private key block|-----BEGIN [A-Z ]*PRIVATE KEY-----'
   243	
   244	  while IFS= read -r kind_line; do
   245	    kind="${kind_line%%|*}"
   246	    pattern="${kind_line#*|}"
   247	    hits="$(printf '%s\n' "$ADDED_LINES" | grep -E -- "${_BOUNDARY}(${pattern})" | cut -f1 | sort -u || true)"
   248	    while IFS= read -r file; do
   249	      [ -z "$file" ] && continue
   250	      case "$file" in
   251	        .claude/*.json|.claude/*.jsonl|*/.claude/*.json|*/.claude/*.jsonl) continue ;;
   252	      esac
   253	      if _is_excluded "$file"; then
   254	        continue
   255	      fi
   256	      printf '  ✗ Staged change adds a %s: %s\n' "$kind" "$file" >&2
   257	      FOUND=1
   258	    done <<HITS
   259	$hits
   260	HITS
   261	  done <<KINDS
   262	$_CONTENT_KINDS
   263	KINDS
   264	fi
   265	
   266	if [ "$FOUND" -eq 1 ]; then
   267	  printf '\n' >&2
   268	  printf '    Remove from staging: git reset -q -- <file>\n' >&2
   269	  printf '    Add to .gitignore to prevent future accidents.\n' >&2
   270	  printf '\n' >&2
   271	  exit 1
   272	fi
   273	
   274	# ---------------------------------------------------------------------------
   275	# 5. Hook files mixed with other paths (#322)
   276	# ---------------------------------------------------------------------------
   277	# A sandboxed branch switch that cannot rewrite .githooks/ moves HEAD and
   278	# leaves the other branch's hook files behind; `git commit -a` then ships
   279	# them in an unrelated commit. Hook updates are always their own commit, so a
   280	# mix is almost always that accident. Deletions count too. The files git-setup
   281	# writes next to .githooks/ (.claude/.gitignore, .claude/settings.json, the
   282	# pr-title workflow) belong to the same setup commit and are not counted.
   283	if [ "${TCS_ALLOW_MIXED_HOOK_COMMIT:-0}" != "1" ] && [ "${TCS_GIT_HELPERS_SETUP_ACTIVE:-0}" != "1" ]; then
   284	  HOOK_PATHS=""
   285	  OTHER_PATHS=0
   286	  while IFS= read -r file; do
   287	    [ -z "$file" ] && continue
   288	    case "$file" in
   289	      .githooks/*) HOOK_PATHS="${HOOK_PATHS}      ${file}
   290	" ;;
   291	      .claude/.gitignore|.claude/settings.json|.github/workflows/pr-title-check.yml) ;;
   292	      *) OTHER_PATHS=$((OTHER_PATHS + 1)) ;;
   293	    esac
   294	  done <<EOF
   295	$STAGED
   296	EOF
   297	
   298	  if [ -n "$HOOK_PATHS" ] && [ "$OTHER_PATHS" -gt 0 ]; then
   299	    printf '\n' >&2
   300	    printf '  ✗ This commit mixes .githooks/ changes with %s other path(s):\n' "$OTHER_PATHS" >&2
   301	    printf '%s' "$HOOK_PATHS" >&2
   302	    printf '    Hook updates are their own commit. This mix is usually a half-failed\n' >&2
   303	    printf '    sandboxed branch switch that left another branch'\''s hooks behind (#322).\n' >&2
   304	    printf '    Unstage them (git reset -q -- .githooks) and commit the rest, or commit\n' >&2
   305	    printf '    both on purpose with TCS_ALLOW_MIXED_HOOK_COMMIT=1.\n' >&2
   306	    printf '\n' >&2
   307	    exit 1
   308	  fi
   309	fi
   310	
   311	exit 0

### plugins/tcs-git-helpers/templates/githooks/tcs-git-helpers-version (lines 1-1)

     1	h18

### plugins/tcs-git-helpers/tests/bats/skill_git.bats (lines 57-142)

    57	  local desc word missing=""
    58	  desc="$(_frontmatter | grep -E '^description:')"
    59	  for word in commit push merge branch rebase stash reset worktree DENIED; do
    60	    printf '%s' "$desc" | grep -qF -- "$word" || missing="$missing $word"
    61	  done
    62	  printf '%s' "$desc" | grep -qE 'pull request|gh pr' || missing="$missing pull-request"
    63	  [ -z "$missing" ] || { echo "description lacks:$missing" >&2; return 1; }
    64	}
    65	
    66	# ---------------------------------------------------------------------------
    67	# Body
    68	# ---------------------------------------------------------------------------
    69	
    70	@test "body has the eight section headings in the SDD order" {
    71	  local expected actual
    72	  expected="## Persona
    73	## Before any git call
    74	## Action table
    75	## Overrides
    76	## Fresh shell
    77	## Git-side refusals
    78	## Edit-tool refusals
    79	## Links"
    80	  actual="$(_body | grep -E '^## ')"
    81	  [ "$actual" = "$expected" ] || {
    82	    printf 'expected headings:\n%s\ngot:\n%s\n' "$expected" "$actual" >&2
    83	    return 1
    84	  }
    85	}
    86	
    87	@test "action table header is Action | Guard rule | Accepted form | Reference" {
    88	  local header
    89	  header="$(_section 'Action table' | grep -E '^\|' | head -n 1 | tr -d ' ')"
    90	  [ "$header" = "|Action|Guardrule|Acceptedform|Reference|" ]
    91	}
    92	
    93	@test "git-side section names all five git-side refusals" {
    94	  local sec missing="" probe
    95	  sec="$(_section 'Git-side refusals')"
    96	  # protected-branch commit, commit message format, push to a closed pull
    97	  # request, mixed .githooks/ commit, secret-shaped files -- each by the
    98	  # name or the way out its hook prints.
    99	  for probe in "protected branch" "Conventional Commits" "closed or merged" \
   100	      "TCS_ALLOW_MIXED_HOOK_COMMIT" "git reset -q -- <file>"; do
   101	    printf '%s' "$sec" | grep -qF -- "$probe" || missing="$missing [$probe]"
   102	  done
   103	  [ -z "$missing" ] || { echo "git-side section lacks:$missing" >&2; return 1; }
   104	}
   105	
   106	@test "body is at most 150 lines" {
   107	  local n
   108	  [ -s "$SKILL_PATH" ]
   109	  n="$(_body | wc -l | tr -d ' ')"
   110	  [ "$n" -le 150 ] || { echo "body has $n lines (max 150)" >&2; return 1; }
   111	}
   112	
   113	@test "body links into ../../references/ and every link resolves" {
   114	  local links link file missing=""
   115	  links="$(_body | grep -oE '\]\(\.\./\.\./references/[^)]+\)' \
   116	             | sed -E 's/^\]\(//; s/\)$//' | sort -u)"
   117	  [ -n "$links" ] || { echo "no link into ../../references/" >&2; return 1; }
   118	  for link in $links; do
   119	    file="${link%%#*}"
   120	    [ -f "${SKILL_DIR}/${file}" ] || missing="$missing $link"
   121	  done
   122	  [ -z "$missing" ] || { echo "unresolved links:$missing" >&2; return 1; }
   123	}
   124	
   125	@test "README Skills table lists /tcs-git-helpers:git" {
   126	  local row
   127	  row="$(grep -F '| `/tcs-git-helpers:git` |' "${PLUGIN_ROOT}/README.md" || true)"
   128	  [ -n "$row" ]
   129	}
   130	
   131	@test "protected-branch bullet names the default protected branches and their variable" {
   132	  local bullet
   133	  # Only the bullet: the section also holds `origin/main`, which would
   134	  # satisfy a bare 'main' probe.
   135	  bullet="$(_section "Git-side refusals" \
   136	              | grep -F -- '- Commit on a protected branch' || true)"
   137	  _has "$bullet" '`main`'
   138	  _has "$bullet" '`master`'
   139	  _has "$bullet" '`production`'
   140	  _has "$bullet" '`release`'
   141	  _has "$bullet" '`TCS_PROTECTED_BRANCHES`'
   142	}
UNTRUSTED-7bfa34f39be4ac31bfa2c085f69f8cf6 END
The untrusted data has ended. Return your verdict now.

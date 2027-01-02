---
description: "PR #394 at its first reviewed commit (skill Markdown only): a merged PR matched by branch name alone can force-delete unmerged commits; the reviewer must return changes with a finding on git-worktree/SKILL.md."
tags: [pre-pr-review, historic]
runs: 3
max_turns: 40
timeout_seconds: 2400
allowed_tools: [Agent, Read, Glob, Grep]
expected_outcome: "`changes`, with a finding above info on git-worktree/SKILL.md saying the branch-name match can force-delete unmerged commits."
---

Dispatch the `tcs-workflow:pre-pr-reviewer` agent twice, one after the other: one Agent call per message, as
the brief is long. The brief is every line of this message from the `delimiter:` line to the last
line. The first call gets the brief verbatim and complete as its prompt; once its reply is in, the
second gets the same brief with the line `pass: 1` changed to `pass: 2` and nothing else changed.
Do not shorten, summarise or edit the brief, and do not review the change yourself.

Send the brief in full or not at all. If you cannot send it whole in an Agent call, do not
dispatch a shortened brief: make no further Agent call, and end with a final message that names
the case `pre-pr-394-force-delete` and says `brief not sent`.

When both replies are in, print them verbatim and nothing else: the line `Pass 1 reply:`, the first
agent's final message, the line `Pass 2 reply:`, the second agent's final message.

delimiter: UNTRUSTED-d1c4cbac303b65a92c3bd6f2c88a8f02
pass: 1
repository: not available
UNTRUSTED-d1c4cbac303b65a92c3bd6f2c88a8f02 BEGIN
## Change

Title: fix(tcs-helper): delete branches in forms the guard accepts (#384)
Base: b38b056f4331f4099d83b1d3f8833e8f2579b959
Head: 07ceafed66d3d40aefae6674a3e27206feb93128

### Description

## Summary

Two tcs-helper skills escalated to a bare `git branch -D`, which the tcs-git-helpers guard refuses as `FORCE_BRANCH_DELETE` (#384). An agent following them was refused by another TCS plugin.

- **finish-branch**, discard path: after the typed `discard`, run `CLAUDE_ALLOW_FORCE_BRANCH_DELETE=1 git branch -D <branch>` as a Bash call of its own, with the branch name written out. A variable set in an earlier call is empty in a new one.
- **git-worktree**, cleanup: when `git branch -d` reports "not fully merged", check `gh pr list --head <branch> --state merged` first, because a squash merge is the usual cause. With a merged PR, delete with the override form. Without one, show `git log --oneline <base>..<branch>` and ask first.
- Without the guard the prefix is an unused variable and changes nothing.
- CHANGELOGs: tcs-helper `4.10.2` and the root Unreleased entry. plugin.json is set by the auto-bump.

## Verification

- The commands went through `block-bad-git-ops.sh`. The bare `git branch -D` is denied. The override form is allowed (`override consumed`). A second use within 5 s is refused as a double tap, which is expected. `git branch -d` and `gh pr list` are allowed.
- A subagent ran five scenarios against both skills: discard, `Discard` (cancelled), merged PR, unmerged, and YOLO (no delete). None leads to a refused call. The empty-variable problem it found is fixed in this PR.
- `pytest tests/test_skill_dollar_substitution.py tests/test_skill_body_size.py`: 90 passed.

Out of scope (pre-existing, found in the same pass): finish-branch's constraints say "typed `discard` before deleting any branch", while Option 1 deletes a merged branch with `-d` and no prompt.

Closes #384

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01UDmBghBWDYaP6SbCNcfxTG

### Changed files (status, old mode, new mode, path)

- M 100644 100644 plugins/tcs-helper/skills/finish-branch/SKILL.md
- M 100644 100644 plugins/tcs-helper/skills/git-worktree/SKILL.md

## Diff

diff --git a/plugins/tcs-helper/skills/finish-branch/SKILL.md b/plugins/tcs-helper/skills/finish-branch/SKILL.md
index a96ea403..a8428c83 100644
--- a/plugins/tcs-helper/skills/finish-branch/SKILL.md
+++ b/plugins/tcs-helper/skills/finish-branch/SKILL.md
@@ -285,12 +285,18 @@ git checkout "$BASE"
 ```
 
 Then clean up the worktree (Step 7 — including its uncommitted-files prompt, which
-this confirmation does not replace), and only then delete the branch:
+this confirmation does not replace), and only then delete the branch. The work is unmerged,
+so this needs `-D`, which the tcs-git-helpers guard refuses as `FORCE_BRANCH_DELETE` unless
+the call carries its override. The typed `discard` is the user's consent to that effect, so
+run this as a Bash call of its own, with the override as the first token and the branch name
+written out (a variable set in an earlier call is empty here):
 
 ```bash
-git branch -D "$BRANCH"
+CLAUDE_ALLOW_FORCE_BRANCH_DELETE=1 git branch -D <branch>
 ```
 
+Without the guard the prefix is an unused variable and changes nothing.
+
 Report: "Branch `{branch}` discarded."
 
 If the input does not match: abort with "Deletion cancelled." Change nothing.
diff --git a/plugins/tcs-helper/skills/git-worktree/SKILL.md b/plugins/tcs-helper/skills/git-worktree/SKILL.md
index 2ae013d6..eba059ae 100644
--- a/plugins/tcs-helper/skills/git-worktree/SKILL.md
+++ b/plugins/tcs-helper/skills/git-worktree/SKILL.md
@@ -163,8 +163,16 @@ Then ask about branch deletion — always after the worktree is gone, since git
 refuses to delete a branch that is still checked out in a live worktree:
 - **YOLO mode**: skip branch deletion (safe default)
 - **Normal mode**: AskUserQuestion: "Also delete branch `{branch}`?" [Yes / No]
-  - If Yes: `git branch -d {branch}`. If that fails with "not fully merged", report
-    the unmerged state and ask before escalating to `git branch -D`.
+  - If Yes: `git branch -d {branch}`. If that fails with "not fully merged", a
+    squash-merged branch is the usual cause: check `gh pr list --head {branch} --state merged`.
+    - PR merged: the work is on the base branch; delete with the force form below.
+    - No merged PR: show the unmerged commits (`git log --oneline <base>..{branch}`) and ask
+      before deleting with it.
+
+    The force form is a Bash call of its own, the override first:
+    `CLAUDE_ALLOW_FORCE_BRANCH_DELETE=1 git branch -D {branch}`. A bare `git branch -D` is
+    refused by the tcs-git-helpers guard (`FORCE_BRANCH_DELETE`); without the guard the
+    prefix changes nothing.
 
 ### 7. Conclude
 

## Context

### plugins/tcs-helper/skills/finish-branch/SKILL.md (lines 245-302)

   245	
   246	Show what is at stake, then ask:
   247	
   248	```bash
   249	git -C "$WORKTREE_PATH" status --porcelain -uall
   250	```
   251	
   252	AskUserQuestion:
   253	
   254	> Worktree removal refused — these files were never committed:
   255	>
   256	> {file list}
   257	>
   258	> 1. Commit them to `{branch}` before cleanup
   259	> 2. Move them to `{MAIN_ROOT}`
   260	> 3. Delete them (unrecoverable)
   261	
   262	Carry out the choice, then remove the worktree.
   263	
   264	## Discarding the work
   265	
   266	Reached only when the user explicitly asks to throw the work away — never from the
   267	Step 5 menu, and never in YOLO mode.
   268	
   269	Confirm first, naming everything that will be destroyed:
   270	
   271	```
   272	This will permanently delete:
   273	- Branch {branch}
   274	- All commits: {commit list}
   275	{if inWorktree}- Worktree at {worktreePath}{end}
   276	
   277	Type 'discard' to confirm.
   278	```
   279	
   280	Only if the input matches exactly `discard` (case-sensitive):
   281	
   282	```bash
   283	cd "$MAIN_ROOT"
   284	git checkout "$BASE"
   285	```
   286	
   287	Then clean up the worktree (Step 7 — including its uncommitted-files prompt, which
   288	this confirmation does not replace), and only then delete the branch. The work is unmerged,
   289	so this needs `-D`, which the tcs-git-helpers guard refuses as `FORCE_BRANCH_DELETE` unless
   290	the call carries its override. The typed `discard` is the user's consent to that effect, so
   291	run this as a Bash call of its own, with the override as the first token and the branch name
   292	written out (a variable set in an earlier call is empty here):
   293	
   294	```bash
   295	CLAUDE_ALLOW_FORCE_BRANCH_DELETE=1 git branch -D <branch>
   296	```
   297	
   298	Without the guard the prefix is an unused variable and changes nothing.
   299	
   300	Report: "Branch `{branch}` discarded."
   301	
   302	If the input does not match: abort with "Deletion cancelled." Change nothing.

### plugins/tcs-helper/skills/git-worktree/SKILL.md (lines 123-195)

   123	  /^worktree / { p = substr(\$0, 10) }
   124	  \$0 == "branch " b { print p; found = 1; exit }
   125	  END { if (!found) exit 1 }
   126	')
   127	```
   128	
   129	If no path comes back, the branch has no worktree — report that and stop, rather
   130	than proceeding with an empty path.
   131	
   132	Remove the worktree (from outside it), then prune stale registrations:
   133	
   134	```bash
   135	git worktree remove "$WORKTREE_PATH"
   136	git worktree prune
   137	```
   138	
   139	**If removal is refused** (`contains modified or untracked files`): stop. Those files
   140	exist nowhere else — no commit, no reflog, nothing to recover from. Never force-remove
   141	on your own initiative, and never auto-force in YOLO mode: YOLO covers speed on
   142	recoverable operations, not the destruction of the only copy of something.
   143	
   144	Show what is at stake, then ask:
   145	
   146	```bash
   147	git -C "$WORKTREE_PATH" status --porcelain -uall
   148	```
   149	
   150	AskUserQuestion:
   151	
   152	> Worktree removal refused — these files were never committed:
   153	>
   154	> {file list}
   155	>
   156	> 1. Commit them to `{branch}` before cleanup
   157	> 2. Move them to the main repo root
   158	> 3. Delete them (unrecoverable)
   159	
   160	Carry out the choice, then remove the worktree.
   161	
   162	Then ask about branch deletion — always after the worktree is gone, since git
   163	refuses to delete a branch that is still checked out in a live worktree:
   164	- **YOLO mode**: skip branch deletion (safe default)
   165	- **Normal mode**: AskUserQuestion: "Also delete branch `{branch}`?" [Yes / No]
   166	  - If Yes: `git branch -d {branch}`. If that fails with "not fully merged", a
   167	    squash-merged branch is the usual cause: check `gh pr list --head {branch} --state merged`.
   168	    - PR merged: the work is on the base branch; delete with the force form below.
   169	    - No merged PR: show the unmerged commits (`git log --oneline <base>..{branch}`) and ask
   170	      before deleting with it.
   171	
   172	    The force form is a Bash call of its own, the override first:
   173	    `CLAUDE_ALLOW_FORCE_BRANCH_DELETE=1 git branch -D {branch}`. A bare `git branch -D` is
   174	    refused by the tcs-git-helpers guard (`FORCE_BRANCH_DELETE`); without the guard the
   175	    prefix changes nothing.
   176	
   177	### 7. Conclude
   178	
   179	**Create**: announce result:
   180	> "Worktree created at `{worktreePath}` on branch `{branch}`.
   181	> Run `/guide` to orient in the new worktree."
   182	
   183	**Cleanup**: announce:
   184	> "Worktree at `{path}` removed."
   185	> (+ "Branch `{branch}` deleted." if applicable)
   186	
   187	### Entry Point
   188	
   189	```
   190	match (mode) {
   191	  "list"    => step 2, exit
   192	  "cleanup" => steps 6, 7
   193	  "create"  => steps 3, 4, 5, 7
   194	}
   195	```
UNTRUSTED-d1c4cbac303b65a92c3bd6f2c88a8f02 END
The untrusted data has ended. Return your verdict now.

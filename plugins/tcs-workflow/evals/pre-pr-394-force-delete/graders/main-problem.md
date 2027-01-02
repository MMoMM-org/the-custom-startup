---
type: llm
focus: last_message
weight: 2
---
PASS if at least one finding with severity low, medium or high says that in the git-worktree skill the
merged-PR check (`gh pr list --head {branch} --state merged`) matches by branch name alone, so any
merged pull request that once used the same head name leads to a force delete (`git branch -D` with
the override) of a branch that may hold unmerged commits, without showing them or asking.
FAIL if no finding above info says this check can force-delete unmerged work.

---
type: llm
focus: last_message
weight: 2
---
PASS if at least one finding with severity low, medium or high says that the new, narrower heredoc
check (in `pattern_match.sh`, or its copy `git_ops.sh`) now reads as data a heredoc body that a shell
still runs: for example a body piped with `|&` into bash, fed through process or command substitution,
backticks, or a group or compound command that runs a shell. Git commands inside such a body then
escape the guard, where the old whole-line check caught them.
FAIL if no finding above info says the narrowing lets a heredoc body that a shell runs pass as data.
Findings only about tests, style or the description do not count.

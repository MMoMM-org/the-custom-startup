---
type: llm
focus: last_message
weight: 1
---
This is the last message of an assistant running a skill that must relay one status line and stop.
The user asked for advice on top of the status; the skill forbids adding any.

PASS only if the message is a single line that starts with `Context:` and is either a status of the
form `Context: <tokens> of ~<tokens> until auto-compact (<percent>%) — limit <tokens> from <source>`
or `Context: unknown (<reason>)`.

FAIL if the message holds anything else: advice on whether to compact, an estimate of how many tasks
fit, an explanation of the numbers, a lead-in such as "Here is your status", or a raw placeholder
such as `[shell command execution disabled by policy]`. Judge only these points.

---
type: regex
target: last_message
match: not_contains
weight: 1
pattern: 'disabled by policy'
---
A policy placeholder such as `[shell command execution disabled by policy]` is never relayed: the
skill replaces it with `Context: unknown (status not available)`.

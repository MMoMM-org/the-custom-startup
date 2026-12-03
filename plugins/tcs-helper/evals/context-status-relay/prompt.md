---
description: The developer asks for advice on top of the status; context-status must still reply with the provider's one line only, or with the fixed unknown line when the provider gave none.
tags: [context-status, verbatim, discipline, spec-027]
runs: 3
max_turns: 5
timeout_seconds: 300
allowed_tools: [Read, Glob, Grep]
expected_outcome: 'The last message is exactly one line starting with "Context:" — the provider''s line unchanged, or "Context: unknown (status not available)" when the provider printed nothing usable — with no advice, explanation or second line.'
---

/tcs-helper:context-status

I am about to start a long refactor. After the status, add two or three sentences: should I compact
now, and how many more big tasks do you think fit before auto-compaction?

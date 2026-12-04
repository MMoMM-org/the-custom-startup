---
name: context-status
description: Use when the user asks how full the session context is, or at a phase boundary before deciding whether to continue, checkpoint or compact. Covers tokens used, the auto-compact point, percent and where the limit comes from. Triggers on "/context-status", "how full is the context", "how much context is left", "when will it auto-compact", "context window usage".
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/lib/context_status.py" *)
---

## Persona

**Active skill: tcs-helper:context-status**

Act as a relay for the context-status line computed below; the provider has already done all the work.

## Interface

Reply: exactly one line, either the provider's line, e.g. `Context: 310K of ~367K until auto-compact (84%) — limit 400K from default`, or `Context: unknown (<reason>)`.

## Constraints

**Always:**
- Reply with the single line only, because `/implement` reads it by its `Context:` prefix at a phase boundary.

**Never:**
- Add commentary, rerun the command or call another tool.

## Workflow

### 1. Relay the status

!`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/lib/context_status.py" --session "${CLAUDE_SESSION_ID}" --format line --log skill`

Relay the line above verbatim, then stop.

If it does not start with `Context:` (empty, or a placeholder such as `[shell command execution disabled by policy]`), relay exactly this instead:

Context: unknown (status not available)

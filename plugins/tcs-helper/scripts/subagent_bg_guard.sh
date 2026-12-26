#!/bin/bash
#
# plugins/tcs-helper/scripts/subagent_bg_guard.sh
#
# spec 029 (stale background work check-ins), T1.2: PreToolUse guard that
# refuses a background command inside a subagent. A subagent waiting on its
# own background run never reports back (#366).
#
# Deny when the payload has BOTH, quote-anchored:
#   "agent_id":"  or  "agent_id": "               (a subagent is the caller)
#   "run_in_background":true  or  ..": true        (background requested)
# `agent_id` exists only at the top level and only inside a subagent. Text in
# a command or prompt arrives JSON-escaped (\"agent_id\":\"), which cannot
# match a quote-anchored marker, so free text cannot forge either one (AC-4.5).
#
# Owner override: CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1 in the hook environment,
# which only the user sets when starting Claude Code. The same text inside the
# command is just payload and has no effect (CON-5, AC-4.6).
#
# Cost: one external command (cat) on every path. `case`, `[` and `printf`
# are builtins; the deny JSON is a constant, so no JSON tool is needed.
# Fails open: malformed, empty or non-object stdin carries neither marker and
# prints nothing. Always exits 0. Deliberately no `set -e`. Reads no check-in
# setting (AC-6.4).

readonly DENY_JSON='{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"Background commands are refused inside subagents: a subagent waiting on its own background run never reports back. Run the command in the foreground with a timeout of up to 600000 ms, or wait for it with the Monitor tool. If it cannot finish within that limit, report BLOCKED (environment) to the caller. Only the user can allow this, by starting Claude Code with CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1; do not set it yourself."}}'

payload=$(cat 2>/dev/null) || payload=""

case "$payload" in
  *'"agent_id":"'*|*'"agent_id": "'*) ;;
  *) exit 0 ;;
esac
case "$payload" in
  *'"run_in_background":true'*|*'"run_in_background": true'*) ;;
  *) exit 0 ;;
esac
[ "${CLAUDE_ALLOW_SUBAGENT_BACKGROUND:-}" = 1 ] && exit 0

printf '%s\n' "$DENY_JSON"
exit 0

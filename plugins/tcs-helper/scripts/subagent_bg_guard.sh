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
# Recording (spec 030 F4, ADR-5): with CLAUDE_OBSERVABILITY_ENABLED=1, a
# refusal writes one kind=bg_checkin event=guard_refused record, AFTER the
# deny JSON is printed. caller_type is the top-level agent_type if it matches
# [A-Za-z0-9_:.-]{1,64} (byte-wise, LC_ALL=C), else `unknown`; agent_type and
# session_id are quote-anchored like agent_id, so free text cannot set them.
# A missing writer or a failed write changes no output (AC-5.4).
#
# Cost: one external command (cat) on every path while recording is off.
# `case`, `[` and `printf` are builtins; the deny JSON is a constant, so no
# JSON tool is needed. Fails open: malformed, empty or non-object stdin
# carries neither marker and prints nothing. Always exits 0. Deliberately no
# `set -e`. Reads no check-in setting (AC-6.4).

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
if [ "${CLAUDE_OBSERVABILITY_ENABLED:-}" = 1 ]; then
  LC_ALL=C # byte ranges and byte length for the allow-list
  caller=unknown
  case "$payload" in
    *'"agent_type":"'*) rest=${payload#*\"agent_type\":\"} ;;
    *'"agent_type": "'*) rest=${payload#*\"agent_type\": \"} ;;
    *) rest= ;;
  esac
  if [ -n "$rest" ]; then
    agent_kind=${rest%%\"*}
    case "$agent_kind" in
      '' | *[!A-Za-z0-9_:.-]*) ;;
      *) [ "${#agent_kind}" -le 64 ] && caller=$agent_kind ;;
    esac
  fi
  case "$payload" in
    *'"session_id":"'*) sid=${payload#*\"session_id\":\"} ;;
    *'"session_id": "'*) sid=${payload#*\"session_id\": \"} ;;
    *) sid= ;;
  esac
  sid=${sid%%\"*} # the writer caps and sanitises it
  # shellcheck source=./observability/logwrite.sh
  . "${BASH_SOURCE[0]%/*}/observability/logwrite.sh" >/dev/null 2>&1 &&
    _observability_write kind=bg_checkin "session=$sid" event=guard_refused "caller_type=$caller" >/dev/null 2>&1
fi
exit 0

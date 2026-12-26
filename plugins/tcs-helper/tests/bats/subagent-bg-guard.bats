#!/usr/bin/env bats
#
# plugins/tcs-helper/tests/bats/subagent-bg-guard.bats
#
# spec 029 (stale background work check-ins), T1.2: subagent_bg_guard.sh, the
# PreToolUse guard that refuses background commands inside a subagent.
# File under test: plugins/tcs-helper/scripts/subagent_bg_guard.sh
#
# The guard is exec'd as an external process, payload on stdin, as the
# harness does. Text inside a command or prompt reaches the hook JSON-escaped
# (`\"agent_id\":\"`), so the forge tests put the markers there escaped.
#
# bash 3.2 compatible.

bats_require_minimum_version 1.5.0

load 'lib/assert'

DENY_REASON='Background commands are refused inside subagents: a subagent waiting on its own background run never reports back. Run the command in the foreground with a timeout of up to 600000 ms, or wait for it with the Monitor tool. If it cannot finish within that limit, report BLOCKED (environment) to the caller. Only the user can allow this, by starting Claude Code with CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1; do not set it yourself.'
DENY_JSON='{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"'"$DENY_REASON"'"}}'

setup() {
  REPO="$(git -C "$BATS_TEST_DIRNAME" rev-parse --show-toplevel)"
  GUARD="$REPO/plugins/tcs-helper/scripts/subagent_bg_guard.sh"
  unset CLAUDE_ALLOW_SUBAGENT_BACKGROUND
  export HOME="$BATS_TEST_TMPDIR/home"
  export XDG_CONFIG_HOME="$BATS_TEST_TMPDIR/xdg"
  mkdir -p "$HOME"
}

# _payload TOOL_INPUT [TOP_LEVEL_EXTRA]  prints a PreToolUse Bash payload.
_payload() {
  printf '{"session_id":"s-1","transcript_path":"/t/x.jsonl","cwd":"/w","hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":%s%s}' \
    "$1" "${2:-}"
}

# _guard PAYLOAD  runs the guard with PAYLOAD on stdin.
_guard() {
  printf '%s' "$1" > "$BATS_TEST_TMPDIR/payload.json"
  run --separate-stderr "$GUARD" < "$BATS_TEST_TMPDIR/payload.json"
}

_assert_denied() {
  [ "$status" -eq 0 ]
  [ -z "$stderr" ]
  [ "$output" = "$DENY_JSON" ]
}

_assert_allowed() {
  [ "$status" -eq 0 ]
  [ -z "$stderr" ]
  [ -z "$output" ]
}

AGENT=',"agent_id":"ag-1","agent_type":"general-purpose"'
BG='{"command":"sleep 30","run_in_background":true}'

# ---------------------------------------------------------------------------
# Deny (AC-4.1)
# ---------------------------------------------------------------------------

@test "agent caller, compact agent_id and compact run_in_background: denied" {
  _guard "$(_payload "$BG" "$AGENT")"
  _assert_denied
}

@test "agent caller, compact agent_id and spaced run_in_background: denied" {
  _guard "$(_payload '{"command":"sleep 30","run_in_background": true}' "$AGENT")"
  _assert_denied
}

@test "agent caller, spaced agent_id and compact run_in_background: denied" {
  _guard "$(_payload "$BG" ', "agent_id": "ag-1", "agent_type": "general-purpose"')"
  _assert_denied
}

@test "agent caller, spaced agent_id and spaced run_in_background: denied" {
  _guard "$(_payload '{"command": "sleep 30", "run_in_background": true}' ', "agent_id": "ag-1"')"
  _assert_denied
}

@test "teammate caller, agent_id without agent_type (ADR-6): denied" {
  _guard "$(_payload "$BG" ',"agent_id":"tm-1"')"
  _assert_denied
}

@test "the deny output is one line of valid PreToolUse JSON naming the alternatives" {
  _guard "$(_payload "$BG" "$AGENT")"
  [ "${#lines[@]}" -eq 1 ]
  printf '%s' "$output" | python3 -c 'import json,sys; d=json.load(sys.stdin)["hookSpecificOutput"]; assert d["hookEventName"]=="PreToolUse" and d["permissionDecision"]=="deny"'
  _has "$output" "foreground with a timeout of up to 600000 ms"
  _has "$output" "Monitor tool"
  _has "$output" "BLOCKED (environment)"
  _lacks "$output" "  "
}

# ---------------------------------------------------------------------------
# Allow (AC-4.2, AC-4.3)
# ---------------------------------------------------------------------------

@test "main session with run_in_background true: allowed" {
  _guard "$(_payload "$BG")"
  _assert_allowed
}

@test "agent caller in the foreground: allowed" {
  _guard "$(_payload '{"command":"sleep 30","run_in_background":false}' "$AGENT")"
  _assert_allowed
}

@test "agent caller without a run_in_background key: allowed" {
  _guard "$(_payload '{"command":"ls"}' "$AGENT")"
  _assert_allowed
}

# ---------------------------------------------------------------------------
# Fail open (AC-4.4)
# ---------------------------------------------------------------------------

@test "malformed stdin prints nothing and exits 0" {
  _guard '{"tool_name":"Bash","tool_input":{'
  _assert_allowed
}

@test "empty stdin prints nothing and exits 0" {
  _guard ''
  _assert_allowed
}

@test "non-object stdin prints nothing and exits 0" {
  local p
  for p in '[1,2]' '"agent_id"' '42' 'null'; do
    _guard "$p"
    _assert_allowed
  done
}

# ---------------------------------------------------------------------------
# Forge-proof (AC-4.5)
# ---------------------------------------------------------------------------

@test "main session whose command quotes the agent_id marker escaped: allowed" {
  _guard "$(_payload '{"command":"echo {\"agent_id\":\"forged\"}","run_in_background":true}')"
  _assert_allowed
}

@test "agent caller whose command quotes run_in_background true escaped: allowed" {
  _guard "$(_payload '{"command":"echo {\"run_in_background\":true} {\"run_in_background\": true}"}' "$AGENT")"
  _assert_allowed
}

@test "main session whose prompt quotes both markers escaped: allowed" {
  local p
  p='{"session_id":"s-1","hook_event_name":"PreToolUse","tool_name":"Agent","tool_input":{"description":"d","prompt":"{\"agent_id\": \"x\",\"run_in_background\":true}","subagent_type":"Explore"}}'
  _guard "$p"
  _assert_allowed
}

# ---------------------------------------------------------------------------
# Override (AC-4.6)
# ---------------------------------------------------------------------------

@test "CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1 in the environment allows" {
  printf '%s' "$(_payload "$BG" "$AGENT")" > "$BATS_TEST_TMPDIR/payload.json"
  CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1 run --separate-stderr "$GUARD" < "$BATS_TEST_TMPDIR/payload.json"
  _assert_allowed
}

@test "CLAUDE_ALLOW_SUBAGENT_BACKGROUND set to another value does not allow" {
  printf '%s' "$(_payload "$BG" "$AGENT")" > "$BATS_TEST_TMPDIR/payload.json"
  CLAUDE_ALLOW_SUBAGENT_BACKGROUND=true run --separate-stderr "$GUARD" < "$BATS_TEST_TMPDIR/payload.json"
  _assert_denied
}

@test "the override written as a prefix in the command has no effect" {
  _guard "$(_payload '{"command":"CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1 sleep 30","run_in_background":true}' "$AGENT")"
  _assert_denied
}

# ---------------------------------------------------------------------------
# Cost: one external command per call (cat)
# ---------------------------------------------------------------------------

# _count_execs PAYLOAD  runs the guard under env -i with PATH holding only a
# counting `cat` shim; any other external command fails "command not found".
_count_execs() {
  local shimdir="$BATS_TEST_TMPDIR/shim"
  COUNTER="$BATS_TEST_TMPDIR/cat.count"
  mkdir -p "$shimdir"
  printf '#!/bin/bash\nprintf x >> "%s"\nexec /bin/cat "$@"\n' "$COUNTER" > "$shimdir/cat"
  chmod +x "$shimdir/cat"
  : > "$COUNTER"
  printf '%s' "$1" > "$BATS_TEST_TMPDIR/payload.json"
  # shellcheck disable=SC2016 # $1/$2 expand in the inner shell
  run --separate-stderr env -i PATH="$shimdir" /bin/bash -c '"$1" < "$2"' _ "$GUARD" "$BATS_TEST_TMPDIR/payload.json"
}

@test "the non-matching path execs exactly one external command (cat)" {
  _count_execs "$(_payload '{"command":"ls"}')"
  _assert_allowed
  [ "$(wc -c < "$COUNTER" | tr -d ' ')" = "1" ]
}

@test "the deny path execs exactly one external command (cat)" {
  _count_execs "$(_payload "$BG" "$AGENT")"
  _assert_denied
  [ "$(wc -c < "$COUNTER" | tr -d ' ')" = "1" ]
}

# ---------------------------------------------------------------------------
# Script hygiene
# ---------------------------------------------------------------------------

@test "the guard is executable, starts with #!/bin/bash and uses no set -e or jq" {
  [ -x "$GUARD" ]
  [ "$(head -n 1 "$GUARD")" = "#!/bin/bash" ]
  # Code lines only: the header comment may name what the guard avoids.
  run grep -vE '^[[:space:]]*#' "$GUARD"
  [ "$status" -eq 0 ]
  _lacks "$output" "set -e"
  _lacks "$output" "set -o errexit"
  run grep -cE '(^|[^[:alnum:]_])jq([^[:alnum:]_]|$)' "$GUARD"
  [ "$output" = "0" ]
}

@test "check-ins turned off do not turn the guard off (AC-6.4)" {
  local proj="$BATS_TEST_TMPDIR/proj" toml
  toml=$'[tcs]\nbg_checkin_minutes = 0\n'
  mkdir -p "$proj/.claude" "$HOME/.claude"
  printf '%s' "$toml" > "$proj/.claude/startup.toml"
  printf '%s' "$toml" > "$HOME/.claude/startup.toml"
  printf '{"session_id":"s-1","cwd":"%s","hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":%s%s}' \
    "$proj" "$BG" "$AGENT" > "$BATS_TEST_TMPDIR/payload.json"
  cd "$proj"
  run --separate-stderr "$GUARD" < "$BATS_TEST_TMPDIR/payload.json"
  _assert_denied
}

@test "the guard reads no check-in setting (AC-6.4)" {
  local body
  body="$(cat "$GUARD")"
  _lacks "$body" "startup.toml"
  _lacks "$body" "checkin"
  _lacks "$body" "check_in"
}

@test "bash -n accepts the guard" {
  bash -n "$GUARD"
}

@test "the guard is shellcheck-clean" {
  command -v shellcheck >/dev/null 2>&1 || skip "shellcheck not installed"
  shellcheck "$GUARD"
}

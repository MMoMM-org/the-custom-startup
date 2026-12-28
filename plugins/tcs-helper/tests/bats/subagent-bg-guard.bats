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
  unset CLAUDE_ALLOW_SUBAGENT_BACKGROUND CLAUDE_OBSERVABILITY_ENABLED CLAUDE_OBSERVABILITY_DATA
  OBS="$BATS_TEST_TMPDIR/obs"
  EVENTS="$OBS/observability/events.jsonl"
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

# _count_execs PAYLOAD [VAR=VALUE...]  runs the guard under env -i with PATH
# holding only a counting `cat` shim and the given variables; any other
# external command fails "command not found".
_count_execs() {
  local shimdir="$BATS_TEST_TMPDIR/shim" payload="$1"
  shift
  COUNTER="$BATS_TEST_TMPDIR/cat.count"
  mkdir -p "$shimdir"
  printf '#!/bin/bash\nprintf x >> "%s"\nexec /bin/cat "$@"\n' "$COUNTER" > "$shimdir/cat"
  chmod +x "$shimdir/cat"
  : > "$COUNTER"
  printf '%s' "$payload" > "$BATS_TEST_TMPDIR/payload.json"
  # shellcheck disable=SC2016 # $1/$2 expand in the inner shell
  run --separate-stderr env -i PATH="$shimdir" "$@" /bin/bash -c '"$1" < "$2"' _ "$GUARD" "$BATS_TEST_TMPDIR/payload.json"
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

@test "recording off with a data dir set: still one external command on both paths" {
  local p
  for p in "$(_payload '{"command":"ls"}' "$AGENT")" "$(_payload "$BG" "$AGENT")"; do
    _count_execs "$p" CLAUDE_OBSERVABILITY_ENABLED=0 CLAUDE_OBSERVABILITY_DATA="$OBS"
    [ "$status" -eq 0 ]
    [ -z "$stderr" ]
    [ "$(wc -c < "$COUNTER" | tr -d ' ')" = "1" ]
  done
  [ ! -e "$OBS" ]
}

# ---------------------------------------------------------------------------
# Recording guard_refused (spec 030 F4, F5)
# ---------------------------------------------------------------------------

# _recording_on  switches recording on into the test's own data dir.
_recording_on() {
  export CLAUDE_OBSERVABILITY_ENABLED=1
  export CLAUDE_OBSERVABILITY_DATA="$OBS"
}

# _only_record  asserts events.jsonl holds exactly one line; sets REC to it.
_only_record() {
  [ -f "$EVENTS" ]
  [ "$(wc -l < "$EVENTS" | tr -d ' ')" = "1" ]
  REC="$(cat "$EVENTS")"
}

# _field KEY  prints KEY of the one record ("<absent>" when missing).
_field() {
  printf '%s' "$REC" | python3 -c 'import json,sys; print(json.load(sys.stdin).get(sys.argv[1], "<absent>"))' "$1"
}

# _caller_for AGENT_TYPE_JSON_VALUE  refuses a call whose top-level agent_type
# is the given raw JSON string body; sets CALLER to the recorded caller_type.
_caller_for() {
  rm -rf "$OBS"
  _guard "$(_payload "$BG" ',"agent_id":"ag-1","agent_type":"'"$1"'"')"
  _assert_denied
  _only_record
  CALLER="$(_field caller_type)"
}

@test "a refusal writes one guard_refused record with the caller's agent_type (compact)" {
  _recording_on
  _guard "$(_payload "$BG" "$AGENT")"
  _assert_denied
  _only_record
  [ "$(_field kind)" = "bg_checkin" ]
  [ "$(_field event)" = "guard_refused" ]
  [ "$(_field caller_type)" = "general-purpose" ]
  [ "$(_field session)" = "s-1" ]
}

@test "a refusal writes one guard_refused record with the caller's agent_type (spaced)" {
  _recording_on
  _guard '{"session_id": "s-2", "hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "sleep 30", "run_in_background": true}, "agent_id": "ag-1", "agent_type": "Explore"}'
  _assert_denied
  _only_record
  [ "$(_field event)" = "guard_refused" ]
  [ "$(_field caller_type)" = "Explore" ]
  [ "$(_field session)" = "s-2" ]
}

@test "a refusal without session_id or with an empty one records session as empty" {
  local p
  _recording_on
  for p in "$(_payload "$BG" "$AGENT" | sed 's/"session_id":"s-1",//')" \
           "$(_payload "$BG" "$AGENT" | sed 's/"session_id":"s-1"/"session_id":""/')"; do
    _lacks "$p" "s-1"
    rm -rf "$OBS"
    _guard "$p"
    _assert_denied
    _only_record
    [ "$(_field event)" = "guard_refused" ]
    [ "$(_field session)" = "" ]
  done
}

@test "recording on from a repo subdirectory names the repo and uses its data dir (AC-5.2)" {
  local repo="$BATS_TEST_TMPDIR/myrepo" events
  GIT_CONFIG_GLOBAL=/dev/null git -C "$BATS_TEST_TMPDIR" init -q myrepo
  [ -d "$repo/.git" ]
  mkdir -p "$repo/sub/deeper"
  export CLAUDE_OBSERVABILITY_ENABLED=1
  export GIT_CONFIG_GLOBAL=/dev/null
  events="$HOME/.claude/plugins/data/observability-myrepo/observability/events.jsonl"
  printf '%s' "$(_payload "$BG" "$AGENT")" > "$BATS_TEST_TMPDIR/payload.json"
  cd "$repo/sub/deeper"
  run --separate-stderr "$GUARD" < "$BATS_TEST_TMPDIR/payload.json"
  _assert_denied
  EVENTS="$events"
  _only_record
  [ "$(_field repo)" = "myrepo" ]
  [ "$(_field event)" = "guard_refused" ]
  [ ! -e "$OBS" ]
}

@test "a teammate caller without agent_type records caller_type=unknown" {
  _recording_on
  _guard "$(_payload "$BG" ',"agent_id":"tm-1"')"
  _assert_denied
  _only_record
  [ "$(_field caller_type)" = "unknown" ]
}

@test "agent_type outside the allow-list records unknown; a plugin name with : is kept" {
  local max over
  _recording_on
  max="$(printf 'a%.0s' $(seq 1 64))"
  over="${max}b"
  _caller_for "$max"
  [ "$CALLER" = "$max" ]
  _caller_for "$over"
  [ "$CALLER" = "unknown" ]
  _caller_for "general purpose"
  [ "$CALLER" = "unknown" ]
  _caller_for "a/b"
  [ "$CALLER" = "unknown" ]
  _caller_for 'a$b'
  [ "$CALLER" = "unknown" ]
  _caller_for "a*"
  [ "$CALLER" = "unknown" ]
  _caller_for ""
  [ "$CALLER" = "unknown" ]
  _caller_for "tcs-team:the-tester:test-strategy"
  [ "$CALLER" = "tcs-team:the-tester:test-strategy" ]
  _caller_for "v1.2_x"
  [ "$CALLER" = "v1.2_x" ]
}

@test "a non-ASCII agent_type records unknown in a UTF-8 locale" {
  local loc used=0
  _recording_on
  for loc in en_US.UTF-8 C.UTF-8; do
    # Only a locale bash accepts: an unknown one makes bash warn on stderr.
    [ -z "$(LC_ALL="$loc" bash -c : 2>&1)" ] || continue
    used=1
    printf '%s' "$(_payload "$BG" ',"agent_id":"ag-1","agent_type":"agé"')" > "$BATS_TEST_TMPDIR/payload.json"
    rm -rf "$OBS"
    LC_ALL="$loc" run --separate-stderr "$GUARD" < "$BATS_TEST_TMPDIR/payload.json"
    _assert_denied
    _only_record
    [ "$(_field caller_type)" = "unknown" ]
  done
  [ "$used" -eq 1 ] || skip "no UTF-8 locale available"
}

@test "the override writes no record (AC-4.3)" {
  _recording_on
  printf '%s' "$(_payload "$BG" "$AGENT")" > "$BATS_TEST_TMPDIR/payload.json"
  CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1 run --separate-stderr "$GUARD" < "$BATS_TEST_TMPDIR/payload.json"
  _assert_allowed
  [ ! -e "$EVENTS" ]
}

@test "an allowed call writes no record" {
  _recording_on
  _guard "$(_payload '{"command":"sleep 30","run_in_background":false}' "$AGENT")"
  _assert_allowed
  [ ! -e "$EVENTS" ]
}

@test "recording off writes no record" {
  export CLAUDE_OBSERVABILITY_DATA="$OBS"
  _guard "$(_payload "$BG" "$AGENT")"
  _assert_denied
  [ ! -e "$OBS" ]
}

@test "agent_type and session_id quoted inside the command set neither field (AC-4.4)" {
  _recording_on
  # No top-level session_id or agent_type: only the escaped forged ones exist.
  _guard '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"echo {\"agent_type\":\"evil\",\"session_id\":\"evil\"} {\"agent_type\": \"evil\", \"session_id\": \"evil\"}","run_in_background":true},"agent_id":"ag-1"}'
  _assert_denied
  _only_record
  [ "$(_field caller_type)" = "unknown" ]
  _lacks "$REC" "evil"
}

@test "the record holds no command text, no agent_id and no path (AC-5.3)" {
  _recording_on
  _guard '{"session_id":"s-1","transcript_path":"/secret/t.jsonl","cwd":"/secret/work","hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"curl https://example.invalid/token-secret","description":"secret job","run_in_background":true},"agent_id":"ag-secret","agent_type":"general-purpose"}'
  _assert_denied
  _only_record
  _lacks "$REC" "secret"
  _lacks "$REC" "curl"
  printf '%s' "$REC" | python3 -c '
import json, sys
rec = json.load(sys.stdin)
assert set(rec) == {"ts", "kind", "session", "repo", "event", "caller_type"}, sorted(rec)
assert not any("/" in v for v in rec.values()), rec
'
}

@test "recording on: the deny JSON is printed before any external command but cat" {
  local shimdir="$BATS_TEST_TMPDIR/oshim" log="$BATS_TEST_TMPDIR/order.log" cmd real
  mkdir -p "$shimdir"
  for cmd in cat git date stat mkdir; do
    real="$(command -v "$cmd")"
    printf '#!/bin/bash\nprintf "EXEC %s\\n" >> "%s"\nexec "%s" "$@"\n' "$cmd" "$log" "$real" > "$shimdir/$cmd"
    chmod +x "$shimdir/$cmd"
  done
  : > "$log"
  printf '%s' "$(_payload "$BG" "$AGENT")" > "$BATS_TEST_TMPDIR/payload.json"
  # Guard stdout and every shim append to the same file, in execution order.
  # shellcheck disable=SC2016 # $1-$3 expand in the inner shell
  run --separate-stderr env -i PATH="$shimdir" CLAUDE_OBSERVABILITY_ENABLED=1 CLAUDE_OBSERVABILITY_DATA="$OBS" \
    /bin/bash -c '"$1" < "$2" >> "$3"' _ "$GUARD" "$BATS_TEST_TMPDIR/payload.json" "$log"
  [ "$status" -eq 0 ]
  [ -z "$stderr" ]
  run cat "$log"
  [ "${lines[0]}" = "EXEC cat" ]
  [ "${lines[1]}" = "$DENY_JSON" ]
  [ "${#lines[@]}" -gt 2 ]
  local i
  for ((i = 2; i < ${#lines[@]}; i++)); do
    case "${lines[$i]}" in "EXEC cat") false ;; "EXEC "*) ;; *) false ;; esac
  done
  _only_record
  [ "$(_field event)" = "guard_refused" ]
}

@test "recording on with every external command but cat missing: deny output unchanged" {
  _count_execs "$(_payload "$BG" "$AGENT")" CLAUDE_OBSERVABILITY_ENABLED=1 CLAUDE_OBSERVABILITY_DATA="$OBS"
  _assert_denied
  [ ! -e "$EVENTS" ]
}

@test "recording on with the writer missing: deny output unchanged (AC-5.4)" {
  local copy="$BATS_TEST_TMPDIR/copy"
  mkdir -p "$copy"
  cp "$GUARD" "$copy/subagent_bg_guard.sh"
  _recording_on
  printf '%s' "$(_payload "$BG" "$AGENT")" > "$BATS_TEST_TMPDIR/payload.json"
  run --separate-stderr "$copy/subagent_bg_guard.sh" < "$BATS_TEST_TMPDIR/payload.json"
  _assert_denied
  [ ! -e "$OBS" ]
}

@test "recording on with an unwritable data dir: deny output unchanged (AC-5.4)" {
  # A regular file as the parent makes mkdir fail even for root.
  : > "$BATS_TEST_TMPDIR/not-a-dir"
  export CLAUDE_OBSERVABILITY_ENABLED=1
  export CLAUDE_OBSERVABILITY_DATA="$BATS_TEST_TMPDIR/not-a-dir/obs"
  _guard "$(_payload "$BG" "$AGENT")"
  _assert_denied
  [ -f "$BATS_TEST_TMPDIR/not-a-dir" ]
  [ ! -s "$BATS_TEST_TMPDIR/not-a-dir" ]
}

# ---------------------------------------------------------------------------
# Script hygiene
# ---------------------------------------------------------------------------

@test "the guard is executable, starts with #!/bin/bash and uses no set -e, =~ or jq" {
  [ -x "$GUARD" ]
  [ "$(head -n 1 "$GUARD")" = "#!/bin/bash" ]
  # Code lines only: the header comment may name what the guard avoids.
  run grep -vE '^[[:space:]]*#' "$GUARD"
  [ "$status" -eq 0 ]
  _lacks "$output" "set -e"
  _lacks "$output" "set -o errexit"
  _lacks "$output" "=~" # CON-6: bash 3.2 regex forms fail silently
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

@test "the guard reads no check-in setting (AC-6.4, spec 030 ADR-6)" {
  # Code lines only: the guard records under kind=bg_checkin, so the word
  # itself is allowed; reading the check-in configuration is not.
  run grep -vE '^[[:space:]]*#' "$GUARD"
  [ "$status" -eq 0 ]
  _lacks "$output" "bg_checkin_minutes"
  _lacks "$output" "startup.toml"
}

@test "bash -n accepts the guard" {
  bash -n "$GUARD"
}

@test "the guard is shellcheck-clean" {
  command -v shellcheck >/dev/null 2>&1 || skip "shellcheck not installed"
  shellcheck "$GUARD"
}

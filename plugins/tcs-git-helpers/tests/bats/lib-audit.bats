#!/usr/bin/env bats
#
# tests/bats/lib-audit.bats
#
# Test suite for templates/githooks/lib-audit.sh (spec 028, F9, T4.3):
# tcs_audit_record, the writer of <plugin data dir>/audit/harness.jsonl.
#
# Not to be confused with lib_audit_log.bats: that suite covers
# scripts/lib/audit_log.sh (the override log overrides.jsonl, a different
# unit with a similar name). Only the rotation rule is shared (ADR-14).
#
# Spec references:
#   - SDD §Data Storage Changes (harness.jsonl, <TCS_AUDIT_TMP>/paths)
#   - SDD §Internal API Changes (tcs_audit_record), §Example: Audit record
#   - SDD ADR-13 (record format, caps, dedup), ADR-14 (rotation, lock)
#   - PRD AC-9.2 to AC-9.8
#
# Every call runs in a fresh `bash` under `set -uo pipefail`, with
# lib-bundle.sh, lib-harness.sh and lib-audit.sh sourced in that order (as
# _audit_stage does), and asserts empty stdout, empty stderr and status 0.
# TCS_AUDIT_NOW pins the record timestamp (test-only override).
#
# Constraints exercised:
#   - bash 3.2 compatible; _has/_lacks instead of non-final [[ ]] or `! cmd`
#   - GIT_CONFIG_GLOBAL=/dev/null + git -C; CLAUDE_PLUGIN_DATA and HOME
#     inside BATS_TEST_TMPDIR (never the real ~/.claude)

bats_require_minimum_version 1.5.0

load 'lib/helpers'

setup() {
  TESTS_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")" && pwd)"
  PLUGIN_ROOT="$(cd "$TESTS_DIR/../.." && pwd)"
  GH_DIR="$PLUGIN_ROOT/templates/githooks"
  export GH_DIR
  # Host git excludes/attributes apply even with GIT_CONFIG_GLOBAL=/dev/null;
  # a nonexistent XDG dir keeps them out of fixture commits.
  export XDG_CONFIG_HOME="$BATS_TEST_TMPDIR/xdg"
  export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
  export HOME="$BATS_TEST_TMPDIR/home"
  export CLAUDE_PLUGIN_DATA="$BATS_TEST_TMPDIR/data"
  export TCS_AUDIT_NOW="2026-12-23T10:15:02Z"
  mkdir -p "$HOME"
  AUDIT_DIR="$CLAUDE_PLUGIN_DATA/audit"
  LOG="$AUDIT_DIR/harness.jsonl"
  PATHS="$BATS_TEST_TMPDIR/paths"
  _init_repo "$BATS_TEST_TMPDIR/repo"
}

teardown() {
  chmod -R u+rwX "$BATS_TEST_TMPDIR" 2>/dev/null || true
}

# Fresh repo on branch main with one commit; cd into it (hooks run at the
# toplevel). REPO_TOP is git's spelling of the toplevel.
_init_repo() {
  mkdir -p "$1"
  git -C "$1" init -q
  git -C "$1" symbolic-ref HEAD refs/heads/main
  git -C "$1" -c user.email=t@t.t -c user.name=t commit -q --allow-empty -m init
  REPO_TOP="$(git -C "$1" rev-parse --show-toplevel)"
  [ "$REPO_TOP" = "$(cd "$1" && pwd -P)" ] \
    || { echo "fixture repo not initialised: $1" >&2; return 1; }
  cd "$1"
}

# Run tcs_audit_record "$@" in a fresh bash under set -uo pipefail; the
# libs sourced are $LIBS (default: all three, in _audit_stage order).
_record() {
  local libs="${LIBS:-lib-bundle.sh lib-harness.sh lib-audit.sh}"
  run --separate-stderr bash -c '
    set -uo pipefail
    for l in $1; do . "$GH_DIR/$l"; done
    shift
    tcs_audit_record "$@"
  ' _ "$libs" "$@"
}

# Assert the last _record was silent and returned 0.
_silent_ok() {
  [ "$status" -eq 0 ] || { echo "status $status" >&2; return 1; }
  [ -z "$output" ] || { echo "stdout: [$output]" >&2; return 1; }
  [ -z "$stderr" ] || { echo "stderr: [$stderr]" >&2; return 1; }
}

# Number of lines in the log (0 when missing).
_lines() {
  if [ -f "$LOG" ]; then wc -l < "$LOG" | tr -d ' '; else echo 0; fi
}

# Run python assertions $1 against the last log line, parsed as `d`; the
# raw line is `raw`, the whole file `lines`. Fails on any assertion.
_check_last() {
  python3 - "$LOG" "$1" <<'PY'
import json, sys
with open(sys.argv[1], "rb") as fh:
    data = fh.read()
assert data.endswith(b"\n"), "log does not end with LF"
lines = data.decode("ascii").split("\n")[:-1]
raw = lines[-1]
d = json.loads(raw)
assert isinstance(d, dict)
exec(sys.argv[2])
PY
}

_write_paths() {  # header line, then one path per argument
  printf '%s\n' "$@" > "$PATHS"
}

_rep() {  # $1 repeated $2 times
  local s="" i=0
  while [ "$i" -lt "$2" ]; do s="$s$1"; i=$((i + 1)); done
  printf '%s' "$s"
}

FIELDS='["v","ts","repo","branch","hook","op","range","gate","tamper","tamper_total","paths","paths_total","truncated","escaped"]'

# ---------------------------------------------------------------------------
# Record content (ADR-13)
# ---------------------------------------------------------------------------

@test "traced example: exactly the SDD line, field order kept" {
  _write_paths "$(printf '3\t0\ta1b2c3d..e4f5a6b')" \
    .githooks/post-merge .claude/settings.json 'tools/x".sh'
  _record post-merge merge tamper "post-merge differs" "$PATHS"
  _silent_ok
  expected='{"v":1,"ts":"2026-12-23T10:15:02Z","repo":"'"$REPO_TOP"'","branch":"main","hook":"post-merge","op":"merge","range":"a1b2c3d..e4f5a6b","gate":"tamper","tamper":[{"file":"post-merge","reason":"differs"}],"tamper_total":1,"paths":[".githooks/post-merge",".claude/settings.json","tools/x\".sh"],"paths_total":3,"truncated":false,"escaped":false}'
  [ "$(_lines)" -eq 1 ]
  [ "$(cat "$LOG")" = "$expected" ] \
    || { printf 'got  %s\nwant %s\n' "$(cat "$LOG")" "$expected" >&2; return 1; }
  _check_last "assert list(d) == $FIELDS, list(d); assert d['paths'][2] == 'tools/x\".sh'"
}

@test "gate ok without a paths file: no record" {
  _record post-merge merge ok "" "$BATS_TEST_TMPDIR/missing"
  _silent_ok
  [ ! -e "$LOG" ]
}

@test "gate unavailable without paths: no record (AC-9.4)" {
  _record post-checkout checkout unavailable "" ""
  _silent_ok
  [ ! -e "$LOG" ]
}

@test "gate tamper without paths: record with empty paths (AC-9.2)" {
  _record post-checkout checkout tamper "lib-harness.sh differs" "$BATS_TEST_TMPDIR/missing"
  _silent_ok
  [ "$(_lines)" -eq 1 ]
  _check_last "assert d['paths'] == [] and d['paths_total'] == 0 and d['range'] == ''
assert d['gate'] == 'tamper' and d['hook'] == 'post-checkout' and d['op'] == 'checkout'
assert d['tamper'] == [{'file': 'lib-harness.sh', 'reason': 'differs'}] and d['tamper_total'] == 1
assert d['truncated'] is False and d['escaped'] is False"
}

@test "paths file argument empty: tamper record only" {
  _record post-merge merge tamper "$(printf 'post-merge differs\nx?y unlisted')" ""
  _silent_ok
  _check_last "assert d['paths'] == [] and d['tamper_total'] == 2
assert d['tamper'][1] == {'file': 'x?y', 'reason': 'unlisted'}"
}

@test "dedup: same tamper set without paths once; new set or paths recorded (AC-9.4)" {
  _record post-merge merge tamper "post-merge differs" ""
  _silent_ok
  _record post-checkout checkout tamper "post-merge differs" ""
  _silent_ok
  [ "$(_lines)" -eq 1 ]
  _record post-merge merge tamper "$(printf 'post-merge differs\nlib-audit.sh differs')" ""
  _silent_ok
  [ "$(_lines)" -eq 2 ]
  _write_paths "$(printf '1\t0\ta..b')" .mcp.json
  _record post-merge merge tamper "$(printf 'post-merge differs\nlib-audit.sh differs')" "$PATHS"
  _silent_ok
  [ "$(_lines)" -eq 3 ]
  _check_last "assert d['paths'] == ['.mcp.json']"
}

@test "dedup: another repo's line in between means no dedup" {
  _record post-merge merge tamper "post-merge differs" ""
  _silent_ok
  printf '%s\n' '{"v":1,"ts":"x","repo":"/other","branch":"main","gate":"tamper"}' >> "$LOG"
  _record post-merge merge tamper "post-merge differs" ""
  _silent_ok
  [ "$(_lines)" -eq 3 ]
}

@test "15 tamper entries with 100-char names: 10 kept, cut at 64 (AC-9.2)" {
  local list="" i=0 name
  while [ "$i" -lt 15 ]; do
    name="$(printf '%02d' "$i")$(_rep a 98)"
    list="$list${list:+$'\n'}$name differs"
    i=$((i + 1))
  done
  _record post-merge merge tamper "$list" ""
  _silent_ok
  _check_last "assert len(d['tamper']) == 10 and d['tamper_total'] == 15 and d['truncated'] is True
assert all(len(t['file']) == 64 for t in d['tamper'])
assert d['tamper'][9]['file'].startswith('09') and d['tamper'][0]['reason'] == 'differs'"
}

@test "repo and branch at 200 chars plus 20 maximal paths: line <= 3500 bytes" {
  local long_dir
  long_dir="$BATS_TEST_TMPDIR/$(_rep r 240)"
  _init_repo "$long_dir"
  git -C "$long_dir" branch -m "$(_rep '"' 200)"
  local args=() i=0
  while [ "$i" -lt 20 ]; do args+=("$(_rep '"' 200)"); i=$((i + 1)); done
  _write_paths "$(printf '20\t0\ta..b')" "${args[@]}"
  _record post-merge merge tamper "post-merge differs" "$PATHS"
  _silent_ok
  [ "$(_lines)" -eq 1 ]
  [ "$(wc -c < "$LOG" | tr -d ' ')" -le 3500 ]
  _check_last "assert len(d['repo']) == 200 and d['repo'].endswith('...')
assert d['branch'] == '\"' * 200 and d['escaped'] is True
assert 0 < len(d['paths']) < 20 and d['paths_total'] == 20 and d['truncated'] is True"
}

@test "gate unavailable with paths: recorded as unavailable (AC-9.3)" {
  _write_paths "$(printf '1\t0\ta..b')" .claude/settings.json
  _record post-merge merge unavailable "" "$PATHS"
  _silent_ok
  _check_last "assert d['gate'] == 'unavailable' and d['tamper'] == [] and d['tamper_total'] == 0
assert d['paths'] == ['.claude/settings.json']"
}

@test "branch and path with quote and backslash: one valid line, no forged record (AC-9.6)" {
  git -C "$REPO_TOP" branch -m 'b"},{"v"1'
  local forged='p\"},{"v":1,"gate":"ok"}\'
  _write_paths "$(printf '2\t0\ta..b')" "$forged" 'q\n'
  _record post-merge merge ok "" "$PATHS"
  _silent_ok
  [ "$(_lines)" -eq 1 ]
  export FORGED="$forged"
  _check_last "import os
assert len(lines) == 1 and list(d) == $FIELDS
assert d['branch'] == 'b\"},{\"v\"1' and d['paths'] == [os.environ['FORGED'], 'q\\\\n']
assert d['gate'] == 'ok'"
}

@test "20 paths of 200 backslashes: line <= 3500 bytes, truncated (AC-9.5)" {
  local args=() i=0
  while [ "$i" -lt 20 ]; do args+=("$(_rep '\' 200)"); i=$((i + 1)); done
  _write_paths "$(printf '20\t0\ta..b')" "${args[@]}"
  _record post-merge merge ok "" "$PATHS"
  _silent_ok
  [ "$(wc -c < "$LOG" | tr -d ' ')" -le 3500 ]
  _check_last "assert d['truncated'] is True and d['paths_total'] == 20
assert 0 < len(d['paths']) < 20 and all(p == '\\\\' * 200 for p in d['paths'])"
}

@test "escaped flag from the paths file header is kept" {
  _write_paths "$(printf '1\t1\ta..b')" 'x\303'
  _record post-merge merge ok "" "$PATHS"
  _silent_ok
  _check_last "assert d['escaped'] is True"
}

@test "detached HEAD: branch is (detached)" {
  git -C "$REPO_TOP" checkout -q --detach
  _record post-checkout checkout tamper "post-checkout differs" ""
  _silent_ok
  _check_last "assert d['branch'] == '(detached)'"
}

# ---------------------------------------------------------------------------
# Rotation and lock (ADR-14)
# ---------------------------------------------------------------------------

_big_log() {
  mkdir -p "$AUDIT_DIR"
  yes '{"v":0}' | head -c 1024000 > "$LOG"
}

@test "log at 1,024,000 bytes: rotated, .1 -> .2 -> .3, oldest overwritten (AC-9.8)" {
  _big_log
  echo one > "$LOG.1"
  echo two > "$LOG.2"
  echo three > "$LOG.3"
  _record post-merge merge tamper "post-merge differs" ""
  _silent_ok
  [ "$(wc -c < "$LOG.1" | tr -d ' ')" -eq 1024000 ]
  [ "$(cat "$LOG.2")" = one ]
  [ "$(cat "$LOG.3")" = two ]
  [ ! -e "$LOG.4" ]
  [ "$(_lines)" -eq 1 ]
  _check_last "assert d['gate'] == 'tamper'"
  [ ! -e "$LOG.lock" ]
}

@test "log below 1,024,000 bytes: no rotation" {
  mkdir -p "$AUDIT_DIR"
  yes '{"v":0}' | head -c 1023992 > "$LOG"
  _record post-merge merge tamper "post-merge differs" ""
  _silent_ok
  [ ! -e "$LOG.1" ]
}

@test "lock dir present: no rotation, line still appended" {
  _big_log
  mkdir "$LOG.lock"
  _record post-merge merge tamper "post-merge differs" ""
  _silent_ok
  [ ! -e "$LOG.1" ]
  [ "$(wc -c < "$LOG" | tr -d ' ')" -gt 1024000 ]
  _check_last "assert d['gate'] == 'tamper'"
  [ -d "$LOG.lock" ]
}

@test "lock older than one minute: removed, rotation runs" {
  _big_log
  mkdir "$LOG.lock"
  touch -t 202001010000 "$LOG.lock"
  _record post-merge merge tamper "post-merge differs" ""
  _silent_ok
  [ ! -e "$LOG.lock" ]
  [ -f "$LOG.1" ]
  [ "$(_lines)" -eq 1 ]
}

# ---------------------------------------------------------------------------
# Silent failure (AC-9.7)
# ---------------------------------------------------------------------------

@test "unwritable data dir: silent, status 0, no record" {
  [ "$(id -u)" -ne 0 ] || skip "root ignores permissions"
  mkdir -p "$CLAUDE_PLUGIN_DATA"
  chmod 555 "$CLAUDE_PLUGIN_DATA"
  _record post-merge merge tamper "post-merge differs" ""
  _silent_ok
  [ ! -e "$AUDIT_DIR" ]
}

@test "read-only log file: silent, status 0, file unchanged" {
  [ "$(id -u)" -ne 0 ] || skip "root ignores permissions"
  mkdir -p "$AUDIT_DIR"
  echo keep > "$LOG"
  chmod 444 "$LOG"
  _write_paths "$(printf '1\t0\ta..b')" .mcp.json
  _record post-merge merge ok "" "$PATHS"
  _silent_ok
  [ "$(cat "$LOG")" = keep ]
}

@test "lib-bundle.sh missing: silent, status 0, no record" {
  LIBS="lib-harness.sh lib-audit.sh" _record post-merge merge tamper "post-merge differs" ""
  _silent_ok
  [ ! -e "$LOG" ]
}

@test "lib-harness.sh missing: silent, status 0, no record" {
  LIBS="lib-bundle.sh lib-audit.sh" _record post-merge merge tamper "post-merge differs" ""
  _silent_ok
  [ ! -e "$LOG" ]
}

@test "outside a git repo without CLAUDE_PLUGIN_DATA: silent, status 0" {
  unset CLAUDE_PLUGIN_DATA
  cd "$BATS_TEST_TMPDIR"
  mkdir -p norepo
  cd norepo
  export GIT_CEILING_DIRECTORIES="$BATS_TEST_TMPDIR"
  _record post-merge merge tamper "post-merge differs" ""
  _silent_ok
  [ ! -e "$HOME/.claude" ]
}

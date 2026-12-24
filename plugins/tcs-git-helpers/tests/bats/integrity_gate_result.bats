#!/usr/bin/env bats
#
# tests/bats/integrity_gate_result.bats
#
# Coverage for the result variables of the integrity gate block in
# templates/githooks/post-merge (byte-identical in post-checkout; the sync
# test in githooks_post_checkout.bats keeps the copies equal).
#
# Spec references:
#   - spec 028 SDD ADR-12 (gate result in variables), Internal API Changes
#     (Integrity Gate)
#
# Each test sources the marked gate block into the test shell and calls
# _tcs_integrity_gate there, so the globals it sets are visible afterwards.
# Both variables are pre-set to stale values first: every case must
# overwrite them. Printed lines are compared with the exact texts the gate
# printed before ADR-12.
#
# Constraints exercised:
#   - bash 3.2 compatible; _has/_lacks instead of non-final [[ ]] or `! cmd`
#   - GIT_CONFIG_GLOBAL=/dev/null + git -C (no parent-repo pollution)
#   - mktemp scratch directories only

bats_require_minimum_version 1.5.0

load 'lib/helpers'
load 'lib/harness_fixtures'

setup_file() {
  TESTS_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")" && pwd)"
  PLUGIN_ROOT="$(cd "$TESTS_DIR/../.." && pwd)"
  TPL="$PLUGIN_ROOT/templates/githooks"
  export TESTS_DIR PLUGIN_ROOT TPL
}

setup() {
  export GIT_CONFIG_GLOBAL=/dev/null
  export GIT_CONFIG_SYSTEM=/dev/null
  export XDG_CONFIG_HOME="$BATS_TEST_TMPDIR/xdg"
  export GIT_AUTHOR_NAME="tcs-test"
  export GIT_AUTHOR_EMAIL="test@tcs.invalid"
  export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME"
  export GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"

  SCRATCH="$(mktemp -d "${TMPDIR:-/tmp}/tcs-gate-result.XXXXXX")"
  REPO="$SCRATCH/repo"
  export SCRATCH REPO
  git -C "$SCRATCH" init -q -b main repo
  _config_identity "$REPO"
  _stage_bundle "$REPO"
  _write_manifest "$REPO"
  MANIFEST="$(_common_dir "$REPO")/tcs-git-helpers/hooks.manifest"
  export MANIFEST

  # shellcheck disable=SC1090
  eval "$(sed -n '/^# >>> tcs-git-helpers integrity gate >>>$/,/^# <<< tcs-git-helpers integrity gate <<<$/p' "$TPL/post-merge")"
}

teardown() {
  if [ -n "${SCRATCH:-}" ] && [ -d "$SCRATCH" ]; then
    chmod -R u+rwX "$SCRATCH" 2>/dev/null || true
    rm -rf "$SCRATCH"
  fi
}

# Run the gate in the test shell from directory $1 (default $REPO) on
# $1/.githooks, with both result variables pre-set (exported, as if
# inherited from the environment). Sets $gate_out (printed lines) and
# $gate_rc.
_run_gate() {
  local wd="${1:-$REPO}" here
  _TCS_GATE_STATUS=stale
  _TCS_GATE_TAMPER="stale-name differs"
  export _TCS_GATE_STATUS _TCS_GATE_TAMPER
  here="$PWD"
  cd "$wd" || return 1
  gate_rc=0
  _tcs_integrity_gate "$wd/.githooks" > "$SCRATCH/gate.out" || gate_rc=$?
  cd "$here" || return 1
  gate_out="$(cat "$SCRATCH/gate.out")"
}

_unavailable_line() {
  printf 'tcs-git-helpers: integrity check unavailable %s run /tcs-git-helpers:git-setup --update to enable it' "$_EM"
}

_unreadable_line() {
  printf 'tcs-git-helpers: %s integrity manifest has %s unreadable line(s), not checked %s re-run /tcs-git-helpers:git-setup --update' \
    "$_WARN" "$1" "$_EM"
}

_unlisted_line() {
  printf 'tcs-git-helpers: %s executable file not installed by setup: .githooks/%s %s review it; git may run it as a hook' \
    "$_WARN" "$1" "$_EM"
}

@test "gate result: matching manifest gives ok and an empty list" {
  _run_gate

  [ "$gate_rc" -eq 0 ]
  [ -z "$gate_out" ]
  [ "$_TCS_GATE_STATUS" = "ok" ]
  [ -z "$_TCS_GATE_TAMPER" ]
}

@test "gate result: differing file gives tamper with '<name> differs'" {
  printf '# planted\n' >> "$REPO/.githooks/post-merge"

  _run_gate

  [ "$gate_rc" -eq 0 ]
  [ "$gate_out" = "$(_tamper_line post-merge)" ]
  [ "$_TCS_GATE_STATUS" = "tamper" ]
  [ "$_TCS_GATE_TAMPER" = "post-merge differs" ]
}

@test "gate result: two differing files give one line each, in manifest order" {
  printf '# planted\n' >> "$REPO/.githooks/post-merge"
  printf '# planted\n' >> "$REPO/.githooks/lib-harness.sh"

  _run_gate

  [ "$gate_out" = "$(_tamper_line post-merge)"$'\n'"$(_tamper_line lib-harness.sh)" ]
  [ "$_TCS_GATE_STATUS" = "tamper" ]
  [ "$_TCS_GATE_TAMPER" = "post-merge differs"$'\n'"lib-harness.sh differs" ]
}

@test "gate result: unlisted executable gives tamper with the ?-masked name" {
  local planted="$REPO/.githooks/evil"$'\033'"x"
  printf '#!/bin/sh\n' > "$planted"
  chmod +x "$planted"

  _run_gate

  [ "$gate_out" = "$(_unlisted_line 'evil?x')" ]
  [ "$_TCS_GATE_STATUS" = "tamper" ]
  [ "$_TCS_GATE_TAMPER" = "evil?x unlisted" ]
}

@test "gate result: unreadable manifest lines give hooks.manifest manifest-unreadable" {
  printf 'not-an-id post-commit\n' >> "$MANIFEST"
  printf '%s ../escape\n' "$(printf '%040d' 0)" >> "$MANIFEST"

  _run_gate

  [ "$gate_out" = "$(_unreadable_line 2)" ]
  [ "$_TCS_GATE_STATUS" = "tamper" ]
  [ "$_TCS_GATE_TAMPER" = "hooks.manifest manifest-unreadable" ]
}

@test "gate result: missing manifest gives unavailable and an empty list" {
  rm "$MANIFEST"

  _run_gate

  [ "$gate_out" = "$(_unavailable_line)" ]
  [ "$_TCS_GATE_STATUS" = "unavailable" ]
  [ -z "$_TCS_GATE_TAMPER" ]
}

@test "gate result: manifest without a valid entry gives unavailable" {
  : > "$MANIFEST"

  _run_gate

  [ "$gate_out" = "$(_unavailable_line)" ]
  [ "$_TCS_GATE_STATUS" = "unavailable" ]
  [ -z "$_TCS_GATE_TAMPER" ]
}

@test "gate result: only malformed lines give tamper (tamper wins over unavailable)" {
  printf 'garbage\nalso garbage here\n' > "$MANIFEST"

  _run_gate

  [ "$gate_out" = "$(_unreadable_line 2)"$'\n'"$(_unavailable_line)" ]
  [ "$_TCS_GATE_STATUS" = "tamper" ]
  [ "$_TCS_GATE_TAMPER" = "hooks.manifest manifest-unreadable" ]
}

@test "gate result: no git common dir gives unavailable and prints nothing" {
  mkdir -p "$SCRATCH/norepo/.githooks"
  export GIT_CEILING_DIRECTORIES="$SCRATCH"

  _run_gate "$SCRATCH/norepo"

  [ "$gate_rc" -eq 0 ]
  [ -z "$gate_out" ]
  [ "$_TCS_GATE_STATUS" = "unavailable" ]
  [ -z "$_TCS_GATE_TAMPER" ]
}

@test "gate result: differing file, unreadable line and unlisted executable all listed" {
  printf '# planted\n' >> "$REPO/.githooks/pre-push"
  printf 'garbage\n' >> "$MANIFEST"
  printf '#!/bin/sh\n' > "$REPO/.githooks/post-commit"
  chmod +x "$REPO/.githooks/post-commit"

  _run_gate

  [ "$gate_out" = "$(_tamper_line pre-push)"$'\n'"$(_unreadable_line 1)"$'\n'"$(_unlisted_line post-commit)" ]
  [ "$_TCS_GATE_STATUS" = "tamper" ]
  [ "$_TCS_GATE_TAMPER" = "pre-push differs"$'\n'"hooks.manifest manifest-unreadable"$'\n'"post-commit unlisted" ]
}

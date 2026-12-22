#!/usr/bin/env bats
#
# tests/bats/lib_cleanup_hint.bats
#
# cleanup_hint (#341): the stale-branch cleanup hint names the step that
# git-audit --cleanup needs first, by the same marker comparison as its
# drift gate. Every variant ends in the cleanup command itself.

load 'lib/helpers'

setup() {
  PLUGIN_ROOT="$(cd "${BATS_TEST_FILENAME%/*}/../.." && pwd)"
  LIB="$PLUGIN_ROOT/scripts/lib/cleanup_hint.sh"
  # A fake plugin root whose shipped marker is fixed at h16.
  FAKE_PLUGIN="$BATS_TEST_TMPDIR/plugin"
  mkdir -p "$FAKE_PLUGIN/templates/githooks"
  printf 'h16\n' > "$FAKE_PLUGIN/templates/githooks/tcs-git-helpers-version"
  REPO="$BATS_TEST_TMPDIR/repo"
  mkdir -p "$REPO/.githooks"
}

_hint() {
  run bash -c '. "$1"; cleanup_hint "$2" "$3"' _ "$LIB" "$REPO" "$1"
}

_installed() { printf '%s\n' "$1" > "$REPO/.githooks/tcs-git-helpers-version"; }

@test "hooks current: the bare cleanup command" {
  _installed h16
  _hint "$FAKE_PLUGIN"
  [ "$status" -eq 0 ]
  [ "$output" = "run /tcs-git-helpers:git-audit --cleanup" ]
}

@test "hooks older: update the hooks first, then clean up" {
  _installed h15
  _hint "$FAKE_PLUGIN"
  [ "$output" = "update the hooks first (/tcs-git-helpers:git-setup --update), then run /tcs-git-helpers:git-audit --cleanup" ]
}

@test "hooks newer: update the plugin first, never git-setup" {
  _installed h17
  _hint "$FAKE_PLUGIN"
  _has "$output" "update the tcs-git-helpers plugin first (/plugin, then /reload-plugins), then run /tcs-git-helpers:git-audit --cleanup"
  _lacks "$output" "git-setup"
}

@test "a two-digit marker compares numerically (h9 is older than h16)" {
  _installed h9
  _hint "$FAKE_PLUGIN"
  _has "$output" "update the hooks first"
}

@test "an unparsable marker reads as older" {
  _installed v2
  _hint "$FAKE_PLUGIN"
  _has "$output" "update the hooks first"
}

@test "hooks not installed: install first, then clean up" {
  _hint "$FAKE_PLUGIN"
  [ "$output" = "install the hooks first (/tcs-git-helpers:git-setup), then run /tcs-git-helpers:git-audit --cleanup" ]
}

@test "unreadable plugin marker fails open to the bare command" {
  _installed h15
  _hint "$BATS_TEST_TMPDIR/no-such-plugin"
  [ "$status" -eq 0 ]
  [ "$output" = "run /tcs-git-helpers:git-audit --cleanup" ]
}

#!/usr/bin/env bats
#
# tests/bats/sandbox_githooks_switch.bats
#
# SANDBOX_GITHOOKS_SWITCH (#322): with `.githooks` in sandbox.filesystem.denyWrite
# (the #303 template), a sandboxed `git checkout <b>` / `git switch <b>` between
# branches whose .githooks/ differ moves HEAD but cannot rewrite the hook files,
# and exits without a hard error. The guard denies the switch beforehand.
#
# Not in the command corpus: the rule depends on settings files and branch
# contents, which the corpus format cannot express.

bats_require_minimum_version 1.5.0

load 'lib/helpers'

RULE="SANDBOX_GITHOOKS_SWITCH"

setup() {
  PLUGIN_ROOT="$(cd "$BATS_TEST_DIRNAME/../.." && pwd)"
  HOOK="$PLUGIN_ROOT/scripts/block-bad-git-ops.sh"
  TEMPLATE="$PLUGIN_ROOT/templates/claude-settings/sandbox-git.json"
  export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
  export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.com
  export GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.com
  # No real gh, no real user settings, a private audit dir.
  mkdir -p "$BATS_TEST_TMPDIR/bin" "$BATS_TEST_TMPDIR/home"
  printf '#!/bin/sh\nexit 1\n' > "$BATS_TEST_TMPDIR/bin/gh"
  chmod +x "$BATS_TEST_TMPDIR/bin/gh"
  export PATH="$BATS_TEST_TMPDIR/bin:$PATH"
  export HOME="$BATS_TEST_TMPDIR/home"
  export CLAUDE_PLUGIN_DATA="$BATS_TEST_TMPDIR/data"
  unset CLAUDE_ALLOW_SANDBOX_GITHOOKS_SWITCH CLAUDE_ALLOW_GIT_BAD_OPS

  REPO="$BATS_TEST_TMPDIR/repo"
  git init -q "$REPO"
  git -C "$REPO" checkout -q -b main
  mkdir -p "$REPO/.githooks"
  printf 'v1\n' > "$REPO/.githooks/pre-commit"
  git -C "$REPO" add .githooks/pre-commit
  git -C "$REPO" commit -q -m init
  # same: other content, identical .githooks
  git -C "$REPO" branch -q same
  printf 'x\n' > "$REPO/README.md"
  git -C "$REPO" add README.md
  git -C "$REPO" commit -q -m readme
  # hooks: a hook update
  git -C "$REPO" checkout -q -b hooks
  printf 'v2\n' > "$REPO/.githooks/pre-commit"
  git -C "$REPO" commit -q -am "hook update"
  git -C "$REPO" checkout -q -b work main
  REPO="$(cd "$REPO" && pwd -P)"
  export CLAUDE_PROJECT_DIR="$REPO"
  cd "$REPO"
}

_template() {
  mkdir -p "$REPO/.claude"
  cp "$TEMPLATE" "$REPO/.claude/settings.json"
}

_settings() {
  mkdir -p "$REPO/.claude"
  printf '%s\n' "$1" > "$REPO/.claude/settings.json"
}

_hook() {
  run _run_hook_with_cmd "$1"
  [ "$status" -eq 0 ]
}

_hook_json() {
  run bash -c 'printf "%s" "$1" | bash "$2"' _ "$1" "$HOOK"
  [ "$status" -eq 0 ]
}

_denied() {
  _hook "$1"
  _has "$output" "[$RULE]"
}

_allowed() {
  _hook "$1"
  _lacks "$output" "[$RULE]"
}

# --- deny --------------------------------------------------------------------

@test "D1 switch to a branch whose .githooks differ is denied with the fix" {
  _template
  _denied 'git switch hooks'
  _has "$output" "! git switch hooks"
  _has "$output" "merge the hook PR"
  _has "$output" "CLAUDE_ALLOW_${RULE}=1"
}

@test "D2 checkout to a branch whose .githooks differ is denied" {
  _template
  _denied 'git checkout hooks'
  _has "$output" "! git checkout hooks"
}

@test "D3 git -C <repo> switch is judged in that repository" {
  _template
  cd "$BATS_TEST_TMPDIR"
  _denied "git -C $REPO switch hooks"
}

@test "D4 chained switch is denied too" {
  _template
  _denied 'git status && git switch hooks'
}

@test "D5 switching back from the hook branch is denied" {
  _template
  git -C "$REPO" checkout -q hooks
  _denied 'git switch main'
}

# --- allow -------------------------------------------------------------------

@test "A1 identical .githooks are allowed" {
  _template
  _allowed 'git switch same'
  _allowed 'git checkout same'
}

@test "A2 branch creation from HEAD is allowed" {
  _template
  _allowed 'git switch -c fresh'
  _allowed 'git checkout -b fresh'
}

@test "A3 path checkouts are allowed" {
  _template
  _allowed 'git checkout -- .githooks/pre-commit'
  _allowed 'git checkout hooks -- README.md'
}

@test "A4 the granular override allows the switch" {
  _template
  _allowed 'CLAUDE_ALLOW_SANDBOX_GITHOOKS_SWITCH=1 git switch hooks'
}

@test "A5 an unknown branch fails open" {
  _template
  _allowed 'git switch no-such-branch'
  _allowed 'git checkout no-such-branch'
}

# --- when the call is sandboxed ----------------------------------------------

@test "S1 no settings: not sandboxed, allowed" {
  _allowed 'git switch hooks'
}

@test "S2 sandbox.enabled false: allowed" {
  _settings '{"sandbox":{"enabled":false,"filesystem":{"denyWrite":["./.githooks"]}}}'
  _allowed 'git switch hooks'
}

@test "S3 sandbox without .githooks in denyWrite: allowed" {
  _settings '{"sandbox":{"enabled":true,"excludedCommands":["git push *"]}}'
  _allowed 'git switch hooks'
}

@test "S4 an excluded bare switch runs unsandboxed: allowed; chained it is denied" {
  _settings '{"sandbox":{"excludedCommands":["git switch *"],"filesystem":{"denyWrite":["./.githooks"]}}}'
  _allowed 'git switch hooks'
  _denied 'git switch hooks; echo done'
  _denied 'git checkout hooks'
}

@test "S5 dangerouslyDisableSandbox runs unsandboxed: allowed" {
  _template
  _hook_json '{"tool_name":"Bash","tool_input":{"command":"git switch hooks","dangerouslyDisableSandbox":true}}'
  _lacks "$output" "[$RULE]"
}

@test "S6 malformed settings fail open" {
  _settings '{ not json'
  _allowed 'git switch hooks'
}

# --- .githooks read-only for the hook process (#324) -------------------------
# A container can mount .githooks read-only; then no flag or excluded command
# can rewrite it, so the switch half-fails whatever the sandbox settings say.

_readonly_githooks() {
  [ "$(id -u)" -ne 0 ] || skip "root can write a read-only directory"
  chmod a-w "$REPO/.githooks"
}

teardown() {
  [ -d "$REPO/.githooks" ] && chmod u+w "$REPO/.githooks" 2>/dev/null || true
}

@test "R1 read-only .githooks: denied without any sandbox settings" {
  _readonly_githooks
  _denied 'git switch hooks'
  _has "$output" "read-only"
  _has "$output" "git branch -f main origin/main"
}

@test "R2 read-only .githooks: dangerouslyDisableSandbox does not help, denied" {
  _template
  _readonly_githooks
  _hook_json '{"tool_name":"Bash","tool_input":{"command":"git switch hooks","dangerouslyDisableSandbox":true}}'
  _has "$output" "[$RULE]"
}

@test "R3 read-only .githooks: an excluded bare switch is denied too" {
  _settings '{"sandbox":{"excludedCommands":["git switch *"]}}'
  _readonly_githooks
  _denied 'git switch hooks'
}

@test "R4 read-only .githooks: identical hooks and the override stay allowed" {
  _readonly_githooks
  _allowed 'git switch same'
  _allowed 'CLAUDE_ALLOW_SANDBOX_GITHOOKS_SWITCH=1 git switch hooks'
}

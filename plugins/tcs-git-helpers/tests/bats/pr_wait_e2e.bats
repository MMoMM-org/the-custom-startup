#!/usr/bin/env bats
#
# tests/bats/pr_wait_e2e.bats
#
# End-to-end check of the spec 032 wait path (#395): the advice nudge-hook.sh
# gives after `gh pr merge <n> --auto` and scripts/pr_wait.py agree on the
# script path and on the contract (argument form, OUTCOME line, exit status).
#
# Spec references:
#   - SDD §Cross-Component Boundaries — advice and script agree on path and contract
#   - plan/phase-3.md T3.3
#
# The unit suites cover each side alone (nudge-hook.bats, test_pr_wait.py).
# This file runs what the advice names, the way the advice says to run it.
#
# Constraints exercised:
#   - bash 3.2 compatible
#   - no network: `gh` is a fake on PATH that answers from the pr_wait fixtures

bats_require_minimum_version 1.5.0

load 'lib/helpers'

setup() {
  PLUGIN_ROOT="$(cd "${BATS_TEST_FILENAME%/*}/../.." && pwd)"
  HOOK="$PLUGIN_ROOT/scripts/nudge-hook.sh"
  FIXTURES="$PLUGIN_ROOT/tests/python/fixtures/pr_wait"

  export XDG_CONFIG_HOME="$BATS_TEST_TMPDIR/xdg"

  # Dedup sentinels of the hook stay inside the test's own directory.
  export CLAUDE_PLUGIN_DATA="$BATS_TEST_TMPDIR/plugin-data"
  mkdir -p "$CLAUDE_PLUGIN_DATA"
  export CLAUDE_PROJECT_DIR="$BATS_TEST_TMPDIR/fake-repo"
  export CLAUDE_PLUGIN_ROOT="$PLUGIN_ROOT"

  FAKE_BIN="$BATS_TEST_TMPDIR/bin"
  GH_CALLS="$BATS_TEST_TMPDIR/gh-calls.log"
  mkdir -p "$FAKE_BIN"
}

# Install a fake `gh` that answers `gh api graphql …` with fixture $1 and
# refuses every other call. Each call's arguments go to $GH_CALLS after a
# GH-CALL marker (the query argument spans several lines).
_install_fake_gh() {
  cat >"$FAKE_BIN/gh" <<EOF
#!/usr/bin/env bash
printf 'GH-CALL %s\n' "\$*" >>"$GH_CALLS"
if [ "\${1:-}" = "api" ] && [ "\${2:-}" = "graphql" ]; then
  cat "$FIXTURES/$1"
  exit 0
fi
echo "fake gh: unexpected call: \$*" >&2
exit 1
EOF
  chmod +x "$FAKE_BIN/gh"
}

# Print the script path the hook's advice names for `gh pr merge 7 --auto --squash`.
_advised_script() {
  local hook_out advice
  hook_out=$(jq -nc --arg c 'gh pr merge 7 --auto --squash' \
    '{tool_name:"Bash", tool_input:{command:$c}, exit_status:0}' | bash "$HOOK")
  _jq_ok "$hook_out" '.hookSpecificOutput.hookEventName == "PostToolUse"' || return 1
  advice=$(printf '%s' "$hook_out" | jq -r '.hookSpecificOutput.additionalContext')
  _has "$advice" 'python3 ' || return 1
  # The advice gives the command as: `python3 "<script>" 7`
  printf '%s\n' "$advice" | sed -n 's/.*`python3 "\(.*\)" 7`.*/\1/p'
}

# Copy the plugin's scripts under a root whose name has a space, and point the
# hook and CLAUDE_PLUGIN_ROOT at the copy.
_use_spaced_plugin_root() {
  local spaced="$BATS_TEST_TMPDIR/plug in"
  mkdir -p "$spaced"
  cp -R "$PLUGIN_ROOT/scripts" "$spaced/scripts"
  PLUGIN_ROOT="$spaced"
  HOOK="$PLUGIN_ROOT/scripts/nudge-hook.sh"
  export CLAUDE_PLUGIN_ROOT="$PLUGIN_ROOT"
}

# Print the command the advice gives, as written between the backticks.
_advised_command() {
  jq -nc --arg c 'gh pr merge 7 --auto --squash' \
    '{tool_name:"Bash", tool_input:{command:$c}, exit_status:0}' | bash "$HOOK" \
    | jq -r '.hookSpecificOutput.additionalContext' \
    | sed -n 's/.*Wait with `\(python3 [^`]*\)`.*/\1/p'
}

@test "e2e: the advice after arming auto-merge names an existing, executable script" {
  run _advised_script
  [ "$status" -eq 0 ]
  [ -n "$output" ]
  [ -f "$output" ]
  [ -x "$output" ]
  [ "$output" = "$PLUGIN_ROOT/scripts/pr_wait.py" ]
}

@test "e2e: the advised script reports OUTCOME=merged pr=7 and exits 0 for a merged PR" {
  local script
  script=$(_advised_script)
  [ -n "$script" ]
  _install_fake_gh merged.json

  PATH="$FAKE_BIN:$PATH" run --separate-stderr \
    python3 "$script" 7 --timeout 60 --interval 10

  [ "$status" -eq 0 ]
  _has "${lines[0]}" 'OUTCOME=merged pr=7 '
  [ "${lines[0]#OUTCOME=merged pr=7 }" != "${lines[0]}" ]
  [ "${#lines[@]}" -eq 1 ]

  # The number went to gh as given, and one read was enough.
  local calls
  calls=$(cat "$GH_CALLS")
  _has "$calls" 'api graphql'
  _has "$calls" 'n=7'
  [ "$(grep -c '^GH-CALL ' "$GH_CALLS")" -eq 1 ]
}

@test "e2e: the advised script reports OUTCOME=closed and exits 0 for a closed, unmerged PR" {
  local script
  script=$(_advised_script)
  [ -n "$script" ]
  _install_fake_gh closed_unmerged.json

  PATH="$FAKE_BIN:$PATH" run --separate-stderr \
    python3 "$script" 7 --timeout 60 --interval 10

  [ "$status" -eq 0 ]
  [ "${lines[0]#OUTCOME=closed pr=7 }" != "${lines[0]}" ]
}

@test "e2e: plugin root with a space — the advised command runs as pasted" {
  _use_spaced_plugin_root
  [ -f "$BATS_TEST_TMPDIR/plug in/scripts/pr_wait.py" ]

  # One hook call only: a second one within 60 s is deduplicated to silence.
  local cmd
  cmd=$(_advised_command)
  [ "$cmd" = "python3 \"$BATS_TEST_TMPDIR/plug in/scripts/pr_wait.py\" 7" ]
  _install_fake_gh merged.json

  # The shell parses the advised text itself, as it would a pasted command.
  PATH="$FAKE_BIN:$PATH" run --separate-stderr \
    bash -c "$cmd --timeout 60 --interval 10"

  [ "$status" -eq 0 ]
  [ "${lines[0]#OUTCOME=merged pr=7 }" != "${lines[0]}" ]
  [ "${#lines[@]}" -eq 1 ]
  [ "$(grep -c '^GH-CALL ' "$GH_CALLS")" -eq 1 ]
}

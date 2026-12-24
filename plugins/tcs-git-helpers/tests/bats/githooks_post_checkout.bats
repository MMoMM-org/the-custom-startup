#!/usr/bin/env bats
#
# tests/bats/githooks_post_checkout.bats
#
# Coverage for templates/githooks/post-checkout
#
# Spec references:
#   - spec 028 SDD ADR-1 (gate -> libs -> harness subshell), ADR-2 (range
#     rules), Example: Range resolution (traced), Error Handling
#   - spec 028 PRD AC-2.1, AC-2.2, AC-2.3, AC-2.4, AC-7.4
#
# The bundle is installed into $REPO/.githooks (untracked copies plus the
# manifest git-setup writes under the git common dir). core.hooksPath stays
# unset: a .git/hooks/post-checkout wrapper runs the installed hook with
# git's own arguments, so every scenario is a real git operation. The
# wrapper keeps the hook's stdout, stderr and exit status apart from git's
# output, in $CAP.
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
  # Host git excludes/attributes ($XDG_CONFIG_HOME/git/ignore, else
  # ~/.config/git/ignore) apply even with GIT_CONFIG_GLOBAL=/dev/null;
  # a nonexistent XDG dir keeps them out of fixture commits.
  export XDG_CONFIG_HOME="$BATS_TEST_TMPDIR/xdg"
  export GIT_AUTHOR_NAME="tcs-test"
  export GIT_AUTHOR_EMAIL="test@tcs.invalid"
  export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME"
  export GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
  export GIT_AUTHOR_DATE="2026-01-01T00:00:00+0000"
  export GIT_COMMITTER_DATE="$GIT_AUTHOR_DATE"
  # The audit stage (F9) writes under the plugin data dir; without this it
  # would derive one from the real $HOME.
  export CLAUDE_PLUGIN_DATA="$BATS_TEST_TMPDIR/plugin-data"

  SCRATCH="$(mktemp -d "${TMPDIR:-/tmp}/tcs-post-checkout.XXXXXX")"
  UP="$SCRATCH/upstream"
  REPO="$SCRATCH/clone"
  CAP="$SCRATCH/capture"
  mkdir -p "$CAP"
  export SCRATCH UP REPO CAP

  git -C "$SCRATCH" init -q -b main upstream
  _config_identity "$UP"
  printf 'initial\n' > "$UP/README.md"
  git -C "$UP" add README.md
  git -C "$UP" commit -q -m "feat: initial commit"
  BASE="$(git -C "$UP" rev-parse HEAD)"
  export BASE

  git -C "$SCRATCH" clone -q "$UP" clone
  _config_identity "$REPO"
}

teardown() {
  if [ -n "${SCRATCH:-}" ] && [ -d "$SCRATCH" ]; then
    chmod -R u+rwX "$SCRATCH" 2>/dev/null || true
    rm -rf "$SCRATCH"
  fi
}

# Install the bundle into $1/.githooks (default $REPO) and a .git/hooks
# wrapper that runs the installed post-checkout with git's arguments and
# captures its stdout, stderr and exit status in $CAP.
_install_bundle() {
  local repo="${1:-$REPO}"
  _stage_bundle "$repo"
  _write_manifest "$repo"
  _wrap_hook "$repo" post-checkout "$CAP"
  _reset_capture
}

_up_commit() {
  local path="$1" content="$2"
  mkdir -p "$UP/$(dirname "$path")"
  printf '%s\n' "$content" > "$UP/$path"
  git -C "$UP" add -- "$path"
  git -C "$UP" commit -q -m "chore: add $path"
}

_commit() {
  local path="$1" content="$2"
  mkdir -p "$REPO/$(dirname "$path")"
  printf '%s\n' "$content" > "$REPO/$path"
  git -C "$REPO" add -- "$path"
  git -C "$REPO" commit -q -m "chore: add $path"
}

# Upstream branch x adds .mcp.json; the clone fetches it.
_fetched_branch_with_mcp() {
  git -C "$UP" checkout -q -b x
  _up_commit ".mcp.json" '{"mcpServers":{}}'
  git -C "$UP" checkout -q main
  git -C "$REPO" fetch -q origin
}

@test "switch to fetched branch with changed .mcp.json warns critical" {
  _install_bundle
  _fetched_branch_with_mcp
  local prev
  prev="$(git -C "$REPO" rev-parse HEAD)"

  git -C "$REPO" checkout -q x

  _assert_ran_once_clean post-checkout
  _has "${hook_err_lines[0]}" "$_WARN agent harness changed by this checkout ($(_short "$BASE")..$(_short x))"
  _has "$hook_err" "critical: '.mcp.json'"
  _has "$hook_err" "undo:    git checkout $(_short "$prev")"
  _lacks "$hook_err" "git reset --hard $(_short "$BASE")"
}

@test "switch back from own feature branch is silent" {
  _install_bundle
  git -C "$REPO" checkout -q -b feat
  _commit "CLAUDE.md" '# mine'
  _commit ".claude/settings.json" '{}'
  _reset_capture

  git -C "$REPO" checkout -q main

  _assert_ran_once_clean post-checkout
  [ -z "$hook_err" ]
}

# Local branch feat commits .claude/settings.json; upstream main receives the
# same change as a squash commit (not a descendant of feat), and the clone
# moves its main there. Sets PREV to the feat tip.
_squash_merged_feat() {
  git -C "$REPO" checkout -q -b feat
  _commit ".claude/settings.json" '{"squashed":true}'
  PREV="$(git -C "$REPO" rev-parse HEAD)"
  # Own message: with the fixed fixture dates an identical message would
  # recreate the feat commit itself instead of a squash commit.
  mkdir -p "$UP/.claude"
  printf '%s\n' '{"squashed":true}' > "$UP/.claude/settings.json"
  git -C "$UP" add -- .claude/settings.json
  git -C "$UP" commit -q -m "chore: squash feat (#1)"
}

@test "switch to main after own branch was squash-merged is silent (#352)" {
  _install_bundle
  _squash_merged_feat
  git -C "$REPO" fetch -q origin
  git -C "$REPO" branch -f main origin/main
  _reset_capture

  git -C "$REPO" checkout -q main

  _assert_ran_once_clean post-checkout
  [ -z "$hook_err" ]
}

@test "after a squash merge only changes the checkout brings are listed (#352)" {
  _install_bundle
  _squash_merged_feat
  _up_commit "CLAUDE.md" '# teammate'
  git -C "$REPO" fetch -q origin
  git -C "$REPO" branch -f main origin/main
  _reset_capture

  git -C "$REPO" checkout -q main

  _assert_ran_once_clean post-checkout
  _has "$hook_err" "'CLAUDE.md'"
  _lacks "$hook_err" "settings.json"
}

@test "checkout -- file is silent" {
  _install_bundle
  printf 'edited\n' > "$REPO/README.md"

  git -C "$REPO" checkout -- README.md

  _assert_ran_once_clean post-checkout
  [ -z "$hook_err" ]
}

@test "checkout -b is silent" {
  _install_bundle
  _fetched_branch_with_mcp
  git -C "$REPO" checkout -q x
  _reset_capture

  git -C "$REPO" checkout -q -b y

  _assert_ran_once_clean post-checkout
  [ -z "$hook_err" ]
}

@test "rebase pull with local commits lists only upstream CLAUDE.md" {
  _install_bundle
  # Local commits touch harness files too: a range from the local tip
  # would list them as deleted.
  _commit "AGENTS.md" '# local'
  _commit ".claude/settings.json" '{}'
  _up_commit "CLAUDE.md" '# upstream'
  local up
  up="$(git -C "$UP" rev-parse HEAD)"

  git -C "$REPO" pull -q --rebase origin main

  _assert_ran_once_clean post-checkout
  [ "${#hook_err_lines[@]}" -eq 1 ]
  _has "$hook_err" "agent instruction files changed ($(_short "$BASE")..$(_short "$up")): 'CLAUDE.md'"
  _lacks "$hook_err" "AGENTS.md"
  _lacks "$hook_err" "settings.json"
}

@test "worktree add is silent" {
  _install_bundle
  _fetched_branch_with_mcp
  local wt="$SCRATCH/wt"

  git -C "$REPO" worktree add -q "$wt" -b wt-x origin/x

  _assert_ran_once_clean post-checkout
  [ -z "$hook_err" ]
}

@test "checkout --detach origin/x with changed .mcp.json warns critical" {
  _install_bundle
  _fetched_branch_with_mcp
  local prev
  prev="$(git -C "$REPO" rev-parse HEAD)"

  git -C "$REPO" checkout -q --detach origin/x

  _assert_ran_once_clean post-checkout
  _has "${hook_err_lines[0]}" "$_WARN agent harness changed by this checkout ($(_short "$BASE")..$(_short origin/x))"
  _has "$hook_err" "critical: '.mcp.json'"
  _has "$hook_err" "undo:    git checkout $(_short "$prev")"
}

@test "shallow clone without common ancestor prints one skip line" {
  # Upstream: main moves on after BASE, side branches off BASE.
  git -C "$UP" checkout -q -b side
  _up_commit ".mcp.json" '{"mcpServers":{}}'
  git -C "$UP" checkout -q main
  _up_commit "later.txt" 'later'
  local shallow="$SCRATCH/shallow"
  git -C "$SCRATCH" clone -q --depth 1 "file://$UP" shallow
  git -C "$shallow" fetch -q --depth 1 origin side:refs/remotes/origin/side
  [ "$(git -C "$shallow" rev-parse --is-shallow-repository)" = "true" ]
  _install_bundle "$shallow"

  git -C "$shallow" checkout -q --detach origin/side

  _assert_ran_once_clean post-checkout
  [ "$hook_err" = "tcs-git-helpers: harness check skipped $_EM shallow clone: common ancestor missing. Inspect the change manually with git log." ]
}

@test "tamper notice printed first as in post-merge" {
  _install_bundle
  printf '# planted\n' >> "$REPO/.githooks/lib-bundle.sh"
  _fetched_branch_with_mcp

  git -C "$REPO" checkout -q x

  _assert_ran_once_clean post-checkout
  [ "${hook_err_lines[0]}" = "$(_tamper_line lib-bundle.sh)" ]
  _has "${hook_err_lines[1]}" "$_WARN agent harness changed by this checkout"
  _has "$hook_err" "critical: '.mcp.json'"
}

@test "tamper notice for a file checkout too, missing manifest gives one unavailable line" {
  _install_bundle
  printf '# planted\n' >> "$REPO/.githooks/lib-harness.sh"
  printf 'edited\n' > "$REPO/README.md"

  git -C "$REPO" checkout -- README.md

  _assert_ran_once_clean post-checkout
  [ "$hook_err" = "$(_tamper_line lib-harness.sh)" ]

  rm "$REPO/.git/tcs-git-helpers/hooks.manifest"
  _reset_capture
  git -C "$REPO" checkout -q -b z

  _assert_ran_once_clean post-checkout
  [ "$hook_err" = "tcs-git-helpers: integrity check unavailable $_EM run /tcs-git-helpers:git-setup --update to enable it" ]
}

@test "lib-harness failure gives one skip line" {
  _install_bundle
  printf 'harness_check() { return 7; }\n' >> "$REPO/.githooks/lib-harness.sh"
  _write_manifest
  _fetched_branch_with_mcp

  git -C "$REPO" checkout -q x

  _assert_ran_once_clean post-checkout
  [ "$hook_err" = "tcs-git-helpers: harness check skipped $_EM internal error (exit 7). Inspect the change manually with git log." ]
}

@test "missing lib-harness.sh gives one skip line" {
  _install_bundle
  rm "$REPO/.githooks/lib-harness.sh"
  _fetched_branch_with_mcp

  git -C "$REPO" checkout -q x

  _assert_ran_once_clean post-checkout
  _has "$hook_err" "tcs-git-helpers: harness check skipped $_EM lib-harness.sh missing in .githooks/"
  [ "$(printf '%s\n' "$hook_err" | grep -c 'harness check skipped' || true)" -eq 1 ]
}

@test "stdout empty and exit 0 in every scenario" {
  _install_bundle
  _fetched_branch_with_mcp

  # Critical warning.
  git -C "$REPO" checkout -q x
  _assert_ran_once_clean post-checkout
  [ -n "$hook_err" ]

  # No-ops: branch back, -b, file checkout.
  _reset_capture
  git -C "$REPO" checkout -q main
  _assert_ran_once_clean post-checkout
  _reset_capture
  git -C "$REPO" checkout -q -b w
  _assert_ran_once_clean post-checkout
  _reset_capture
  git -C "$REPO" checkout -- README.md
  _assert_ran_once_clean post-checkout

  # Tamper notice plus unknown executable.
  printf '# planted\n' >> "$REPO/.githooks/lib-bundle.sh"
  printf '#!/bin/sh\n' > "$REPO/.githooks/post-commit"
  chmod +x "$REPO/.githooks/post-commit"
  _reset_capture
  git -C "$REPO" checkout -q --detach origin/x
  _assert_ran_once_clean post-checkout
  [ -n "$hook_err" ]

  # Internal error in the harness stage, with a stdout write.
  printf 'harness_check() { printf leak; return 3; }\n' >> "$REPO/.githooks/lib-harness.sh"
  _reset_capture
  git -C "$REPO" checkout -q main
  _assert_ran_once_clean post-checkout
  _has "$hook_err" "internal error (exit 3)"
  _has "$hook_err" "leak"

  # Invalid arguments and no arguments.
  run --separate-stderr bash -c 'cd "$1" && bash .githooks/post-checkout not-a-sha also-not 1' _ "$REPO"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  run --separate-stderr bash -c 'cd "$1" && bash .githooks/post-checkout' _ "$REPO"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ -z "$stderr" ]
}

@test "gate block byte-identical in post-merge and post-checkout" {
  local merge_gate checkout_gate
  merge_gate="$(sed -n '/^# >>> tcs-git-helpers integrity gate >>>$/,/^# <<< tcs-git-helpers integrity gate <<<$/p' "$TPL/post-merge")"
  checkout_gate="$(sed -n '/^# >>> tcs-git-helpers integrity gate >>>$/,/^# <<< tcs-git-helpers integrity gate <<<$/p' "$TPL/post-checkout")"

  [ -n "$merge_gate" ]
  _has "$merge_gate" "_tcs_integrity_gate() {"
  _has "$merge_gate" "# <<< tcs-git-helpers integrity gate <<<"
  [ "$merge_gate" = "$checkout_gate" ]
}

@test "_audit_stage byte-identical in post-merge and post-checkout" {
  local merge_stage checkout_stage
  merge_stage="$(sed -n '/^_audit_stage() {$/,/^}$/p' "$TPL/post-merge")"
  checkout_stage="$(sed -n '/^_audit_stage() {$/,/^}$/p' "$TPL/post-checkout")"

  [ -n "$merge_stage" ]
  _has "$merge_stage" "tcs_audit_record"
  [ "$(printf '%s\n' "$merge_stage" | tail -n 1)" = "}" ]
  [ "$merge_stage" = "$checkout_stage" ]
}

# ---------------------------------------------------------------------------
# Audit trail of harness warnings (spec 028 F9, #345; SDD ADR-11,
# Internal API Changes: TCS_AUDIT_TMP, _audit_stage). Records land in
# $CLAUDE_PLUGIN_DATA/audit/harness.jsonl (sandboxed by setup).
# ---------------------------------------------------------------------------

# Run the installed post-checkout by hand for the switch $BASE -> origin/x.
_run_switch_to_x() {
  run --separate-stderr bash -c 'cd "$1" && bash .githooks/post-checkout "$2" "$3" 1' \
    _ "$REPO" "$BASE" "$(git -C "$REPO" rev-parse origin/x)"
}

@test "audit: switch with a critical change writes one record with hook, op and range (AC-9.1)" {
  _install_bundle
  _fetched_branch_with_mcp
  export TCS_AUDIT_NOW="2026-12-23T10:15:02Z"

  git -C "$REPO" checkout -q x

  _assert_ran_once_clean post-checkout
  _has "$hook_err" "critical: '.mcp.json'"
  [ "$(_audit_count)" -eq 1 ]
  _audit_valid_json
  local rec
  rec="$(cat "$(_audit_log)")"
  _has "$rec" '"ts":"2026-12-23T10:15:02Z"'
  _has "$rec" '"branch":"x"'
  _has "$rec" "\"hook\":\"post-checkout\",\"op\":\"checkout\",\"range\":\"$(_short "$BASE")..$(_short x)\",\"gate\":\"ok\""
  _has "$rec" '"paths":[".mcp.json"],"paths_total":1'
}

@test "audit: lib tamper records the tamper entry, also with the harness check disabled (AC-9.2)" {
  _up_commit ".githooks/.config" 'TCS_ENABLE_HARNESS_CHECK=0'
  git -C "$REPO" pull -q --ff-only origin main
  _install_bundle
  printf '# planted\n' >> "$REPO/.githooks/lib-harness.sh"
  _fetched_branch_with_mcp

  git -C "$REPO" checkout -q x

  _assert_ran_once_clean post-checkout
  [ "${hook_err_lines[0]}" = "$(_tamper_line lib-harness.sh)" ]
  _has "$hook_err" "harness check disabled"
  _lacks "$hook_err" "critical:"
  [ "$(_audit_count)" -eq 1 ]
  _audit_valid_json
  local rec
  rec="$(cat "$(_audit_log)")"
  _has "$rec" '"op":"checkout","range":"","gate":"tamper","tamper":[{"file":"lib-harness.sh","reason":"differs"}],"tamper_total":1'
  _has "$rec" '"paths":[],"paths_total":0'
}

@test "audit: instruction-only switch writes no record (AC-9.4)" {
  _install_bundle
  git -C "$UP" checkout -q -b x
  _up_commit "CLAUDE.md" '# steer'
  git -C "$UP" checkout -q main
  git -C "$REPO" fetch -q origin

  git -C "$REPO" checkout -q x

  _assert_ran_once_clean post-checkout
  _has "$hook_err" "agent instruction files changed"
  [ "$(_audit_count)" -eq 0 ]
}

@test "audit: unwritable data dir and failing mktemp leave stderr and status unchanged (AC-9.7)" {
  _install_bundle
  _fetched_branch_with_mcp
  local base="$CLAUDE_PLUGIN_DATA" want_err

  # Recording works.
  _run_switch_to_x
  [ "$status" -eq 0 ]
  [ "$(_audit_count)" -eq 1 ]
  want_err="$stderr"
  _has "$want_err" "critical: '.mcp.json'"

  # Data dir not creatable: a file sits where the directory would go.
  export CLAUDE_PLUGIN_DATA="$BATS_TEST_TMPDIR/blocked"
  printf 'x\n' > "$CLAUDE_PLUGIN_DATA"
  _run_switch_to_x
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ "$stderr" = "$want_err" ]

  # The entry file's mktemp -d fails: no hand-off directory.
  export CLAUDE_PLUGIN_DATA="$base"
  _stub_mktemp_fail_once "$BATS_TEST_TMPDIR/stub"
  export PATH="$BATS_TEST_TMPDIR/stub:$PATH"
  _run_switch_to_x
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ "$stderr" = "$want_err" ]
  [ -e "$BATS_TEST_TMPDIR/stub/.failed" ]
  [ "$(_audit_count)" -eq 1 ]
}

@test "audit: a TCS_AUDIT_TMP from the environment is ignored and the own one removed" {
  _install_bundle
  _fetched_branch_with_mcp
  local planted="$BATS_TEST_TMPDIR/planted" hooktmp="$BATS_TEST_TMPDIR/hooktmp"
  mkdir -p "$planted" "$hooktmp"
  printf '1\t0\tforged..range\n.forged/path\n' > "$planted/paths"
  export TCS_AUDIT_TMP="$planted"
  export TMPDIR="$hooktmp"

  git -C "$REPO" checkout -q x

  _assert_ran_once_clean post-checkout
  [ "$(_audit_count)" -eq 1 ]
  local rec
  rec="$(cat "$(_audit_log)")"
  _lacks "$rec" "forged"
  _has "$rec" '"paths":[".mcp.json"]'
  [ -f "$planted/paths" ]
  [ -z "$(ls -A "$hooktmp")" ]
}

@test "audit: gate ok without a critical change does not start the audit subshell" {
  _install_bundle
  printf ': > "%s/audit-sourced"\n' "$BATS_TEST_TMPDIR" >> "$REPO/.githooks/lib-audit.sh"
  _write_manifest
  git -C "$REPO" checkout -q -b feat
  _commit "CLAUDE.md" '# mine'
  _reset_capture

  git -C "$REPO" checkout -q main

  _assert_ran_once_clean post-checkout
  [ ! -e "$BATS_TEST_TMPDIR/audit-sourced" ]

  # Control: a critical change does source lib-audit.sh.
  _fetched_branch_with_mcp
  git -C "$REPO" checkout -q x
  [ -e "$BATS_TEST_TMPDIR/audit-sourced" ]
}

@test "audit: file checkout and worktree add write no record" {
  _install_bundle
  _fetched_branch_with_mcp

  git -C "$REPO" checkout -q origin/x -- .mcp.json
  _assert_ran_once_clean post-checkout
  [ -f "$REPO/.mcp.json" ]

  _reset_capture
  git -C "$REPO" worktree add -q "$SCRATCH/wt" -b wt-x origin/x
  _assert_ran_once_clean post-checkout

  [ "$(_audit_count)" -eq 0 ]
}

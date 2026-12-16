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

setup_file() {
  TESTS_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")" && pwd)"
  PLUGIN_ROOT="$(cd "$TESTS_DIR/../.." && pwd)"
  TPL="$PLUGIN_ROOT/templates/githooks"
  export TESTS_DIR PLUGIN_ROOT TPL
}

setup() {
  export GIT_CONFIG_GLOBAL=/dev/null
  export GIT_CONFIG_SYSTEM=/dev/null
  export GIT_AUTHOR_NAME="tcs-test"
  export GIT_AUTHOR_EMAIL="test@tcs.invalid"
  export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME"
  export GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
  export GIT_AUTHOR_DATE="2026-01-01T00:00:00+0000"
  export GIT_COMMITTER_DATE="$GIT_AUTHOR_DATE"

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

_config_identity() {
  git -C "$1" config commit.gpgsign false
  git -C "$1" config user.name "$GIT_AUTHOR_NAME"
  git -C "$1" config user.email "$GIT_AUTHOR_EMAIL"
}

_BUNDLE_FILES="post-merge post-checkout pre-commit pre-push commit-msg lib-bundle.sh lib-config-parser.sh lib-harness.sh tcs-git-helpers-version"
_EM=$'\342\200\224'
_WARN=$'\342\232\240'

# Manifest of the files in $1/.githooks under $1's git common dir.
_write_manifest() {
  local repo="${1:-$REPO}" common dir f id
  common="$(git -C "$repo" rev-parse --path-format=absolute --git-common-dir)"
  dir="$common/tcs-git-helpers"
  mkdir -p "$dir"
  : > "$dir/hooks.manifest"
  for f in $_BUNDLE_FILES; do
    id="$(git -C "$repo" hash-object --no-filters ".githooks/$f")"
    printf '%s %s\n' "$id" "$f" >> "$dir/hooks.manifest"
  done
}

# Install the bundle into $1/.githooks and a .git/hooks wrapper that runs
# the installed post-checkout with git's arguments and captures its
# stdout, stderr and exit status in $CAP.
_install_bundle() {
  local repo="${1:-$REPO}" f wrapper
  mkdir -p "$repo/.githooks"
  for f in post-merge post-checkout pre-commit pre-push commit-msg; do
    cp "$TPL/$f" "$repo/.githooks/$f"
    chmod +x "$repo/.githooks/$f"
  done
  for f in lib-bundle.sh lib-config-parser.sh lib-harness.sh; do
    cp "$TPL/$f" "$repo/.githooks/$f"
  done
  printf 'h14\n' > "$repo/.githooks/tcs-git-helpers-version"
  _write_manifest "$repo"

  wrapper="$repo/.git/hooks/post-checkout"
  mkdir -p "$repo/.git/hooks"
  {
    printf '#!/bin/sh\n'
    printf '"%s/.githooks/post-checkout" "$@" >>"%s/out" 2>>"%s/err"\n' "$repo" "$CAP" "$CAP"
    printf 'printf "%%s\\n" "$?" >>"%s/status"\n' "$CAP"
    printf 'exit 0\n'
  } > "$wrapper"
  chmod +x "$wrapper"
  _reset_capture
}

_reset_capture() {
  : > "$CAP/out"
  : > "$CAP/err"
  : > "$CAP/status"
}

# Load the capture of the last operation: $hook_out, $hook_err,
# $hook_status and the array hook_err_lines.
_load_capture() {
  hook_out="$(cat "$CAP/out")"
  hook_err="$(cat "$CAP/err")"
  hook_status="$(cat "$CAP/status")"
  hook_err_lines=()
  local line
  while IFS= read -r line; do
    hook_err_lines+=("$line")
  done < "$CAP/err"
}

# The hook ran exactly once, exited 0 and wrote nothing on stdout.
_assert_ran_once_clean() {
  _load_capture
  [ "$hook_status" = "0" ] \
    || { printf 'hook status record: [%s]\n' "$hook_status" >&2; return 1; }
  [ -z "$hook_out" ] \
    || { printf 'hook stdout: [%s]\n' "$hook_out" >&2; return 1; }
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

_tamper_line() {
  printf 'tcs-git-helpers: %s installed hook file differs from setup: .githooks/%s %s review it, then re-run /tcs-git-helpers:git-setup --update' \
    "$_WARN" "$1" "$_EM"
}

_short() {
  git -C "$REPO" rev-parse --short "$1"
}

@test "switch to fetched branch with changed .mcp.json warns critical" {
  _install_bundle
  _fetched_branch_with_mcp
  local prev
  prev="$(git -C "$REPO" rev-parse HEAD)"

  git -C "$REPO" checkout -q x

  _assert_ran_once_clean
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

  _assert_ran_once_clean
  [ -z "$hook_err" ]
}

@test "checkout -- file is silent" {
  _install_bundle
  printf 'edited\n' > "$REPO/README.md"

  git -C "$REPO" checkout -- README.md

  _assert_ran_once_clean
  [ -z "$hook_err" ]
}

@test "checkout -b is silent" {
  _install_bundle
  _fetched_branch_with_mcp
  git -C "$REPO" checkout -q x
  _reset_capture

  git -C "$REPO" checkout -q -b y

  _assert_ran_once_clean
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

  _assert_ran_once_clean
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

  _assert_ran_once_clean
  [ -z "$hook_err" ]
}

@test "checkout --detach origin/x with changed .mcp.json warns critical" {
  _install_bundle
  _fetched_branch_with_mcp
  local prev
  prev="$(git -C "$REPO" rev-parse HEAD)"

  git -C "$REPO" checkout -q --detach origin/x

  _assert_ran_once_clean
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

  _assert_ran_once_clean
  [ "$hook_err" = "tcs-git-helpers: harness check skipped $_EM shallow clone: common ancestor missing. Inspect the change manually with git log." ]
}

@test "tamper notice printed first as in post-merge" {
  _install_bundle
  printf '# planted\n' >> "$REPO/.githooks/lib-bundle.sh"
  _fetched_branch_with_mcp

  git -C "$REPO" checkout -q x

  _assert_ran_once_clean
  [ "${hook_err_lines[0]}" = "$(_tamper_line lib-bundle.sh)" ]
  _has "${hook_err_lines[1]}" "$_WARN agent harness changed by this checkout"
  _has "$hook_err" "critical: '.mcp.json'"
}

@test "tamper notice for a file checkout too, missing manifest gives one unavailable line" {
  _install_bundle
  printf '# planted\n' >> "$REPO/.githooks/lib-harness.sh"
  printf 'edited\n' > "$REPO/README.md"

  git -C "$REPO" checkout -- README.md

  _assert_ran_once_clean
  [ "$hook_err" = "$(_tamper_line lib-harness.sh)" ]

  rm "$REPO/.git/tcs-git-helpers/hooks.manifest"
  _reset_capture
  git -C "$REPO" checkout -q -b z

  _assert_ran_once_clean
  [ "$hook_err" = "tcs-git-helpers: integrity check unavailable $_EM run /tcs-git-helpers:git-setup --update to enable it" ]
}

@test "lib-harness failure gives one skip line" {
  _install_bundle
  printf 'harness_check() { return 7; }\n' >> "$REPO/.githooks/lib-harness.sh"
  _write_manifest
  _fetched_branch_with_mcp

  git -C "$REPO" checkout -q x

  _assert_ran_once_clean
  [ "$hook_err" = "tcs-git-helpers: harness check skipped $_EM internal error (exit 7). Inspect the change manually with git log." ]
}

@test "missing lib-harness.sh gives one skip line" {
  _install_bundle
  rm "$REPO/.githooks/lib-harness.sh"
  _fetched_branch_with_mcp

  git -C "$REPO" checkout -q x

  _assert_ran_once_clean
  _has "$hook_err" "tcs-git-helpers: harness check skipped $_EM lib-harness.sh missing in .githooks/"
  [ "$(printf '%s\n' "$hook_err" | grep -c 'harness check skipped' || true)" -eq 1 ]
}

@test "stdout empty and exit 0 in every scenario" {
  _install_bundle
  _fetched_branch_with_mcp

  # Critical warning.
  git -C "$REPO" checkout -q x
  _assert_ran_once_clean
  [ -n "$hook_err" ]

  # No-ops: branch back, -b, file checkout.
  _reset_capture
  git -C "$REPO" checkout -q main
  _assert_ran_once_clean
  _reset_capture
  git -C "$REPO" checkout -q -b w
  _assert_ran_once_clean
  _reset_capture
  git -C "$REPO" checkout -- README.md
  _assert_ran_once_clean

  # Tamper notice plus unknown executable.
  printf '# planted\n' >> "$REPO/.githooks/lib-bundle.sh"
  printf '#!/bin/sh\n' > "$REPO/.githooks/post-commit"
  chmod +x "$REPO/.githooks/post-commit"
  _reset_capture
  git -C "$REPO" checkout -q --detach origin/x
  _assert_ran_once_clean
  [ -n "$hook_err" ]

  # Internal error in the harness stage, with a stdout write.
  printf 'harness_check() { printf leak; return 3; }\n' >> "$REPO/.githooks/lib-harness.sh"
  _reset_capture
  git -C "$REPO" checkout -q main
  _assert_ran_once_clean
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

#!/usr/bin/env bats
#
# tests/bats/install-files.bats
#
# Integration tests for skills/git-setup/lib/install_files.sh.
# Focuses on the T1.4 + T1.5 additions: lib-bundle.sh copy, lib-config-parser.sh
# copy, and tcs-git-helpers-version file write, alongside the existing hook-copy
# behaviour.
#
# Assertions:
#   IF1  After install, .githooks/ contains all four hooks + lib-bundle.sh +
#        lib-config-parser.sh + tcs-git-helpers-version
#   IF2  Every installed hook carries the substituted bundle-version banner
#        (no __HOOK_BUNDLE_VERSION__ placeholder remaining)
#   IF3  Installed .githooks/tcs-git-helpers-version equals plugin's
#        templates/githooks/tcs-git-helpers-version byte-for-byte (after trim)
#   IF4  lib-bundle.sh is copied byte-equal (no substitution applied)
#   IF5  lib-config-parser.sh is copied byte-equal to template source
#
# Spec refs:
#   - SDD §Directory Map — Repo install state (after /tcs-git-helpers:git-setup)
#   - SDD §ADR-2 — HOOK_BUNDLE_VERSION single-line version file
#   - plan/phase-1.md T1.4

bats_require_minimum_version 1.5.0

load 'lib/helpers'
load 'lib/harness_fixtures'

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

setup_file() {
  TESTS_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")" && pwd)"
  PLUGIN_ROOT="$(cd "$TESTS_DIR/../.." && pwd)"
  INSTALL_SCRIPT="$PLUGIN_ROOT/skills/git-setup/lib/install_files.sh"
  TEMPLATES="$PLUGIN_ROOT/templates/githooks"
  export TESTS_DIR PLUGIN_ROOT INSTALL_SCRIPT TEMPLATES
}

setup() {
  # Each test gets its own isolated scratch dir and git repo.
  if [ -n "${BATS_TEST_TMPDIR:-}" ] && [ -d "$BATS_TEST_TMPDIR" ]; then
    TEST_DIR="$BATS_TEST_TMPDIR"
  else
    mkdir -p "$PLUGIN_ROOT/tests/.scratch"
    TEST_DIR="$(mktemp -d "$PLUGIN_ROOT/tests/.scratch/install-files.XXXXXX")"
  fi
  export TEST_DIR

  # Isolate git identity.
  export GIT_CONFIG_GLOBAL=/dev/null
  export GIT_CONFIG_SYSTEM=/dev/null
  # Host git excludes/attributes ($XDG_CONFIG_HOME/git/ignore, else
  # ~/.config/git/ignore) apply even with GIT_CONFIG_GLOBAL=/dev/null;
  # a nonexistent XDG dir keeps them out of fixture commits.
  export XDG_CONFIG_HOME="$BATS_TEST_TMPDIR/xdg"
  export GIT_AUTHOR_NAME="tcs-test"
  export GIT_AUTHOR_EMAIL="test@tcs.invalid"
  export GIT_COMMITTER_NAME="tcs-test"
  export GIT_COMMITTER_EMAIL="test@tcs.invalid"
  export GIT_AUTHOR_DATE="2026-01-01T00:00:00+0000"
  export GIT_COMMITTER_DATE="$GIT_AUTHOR_DATE"

  # Build a minimal git repo for each test.
  local repo="$TEST_DIR/repo"
  mkdir -p "$repo"
  git -C "$repo" init -q -b main
  git -C "$repo" config user.name "tcs-test"
  git -C "$repo" config user.email "test@tcs.invalid"
  git -C "$repo" config commit.gpgsign false
  printf 'initial\n' > "$repo/README.md"
  git -C "$repo" add README.md
  git -C "$repo" commit -q -m "feat: initial"

  REPO="$repo"
  export REPO
}

teardown() {
  if [ -n "${TEST_DIR:-}" ] && [ -d "$TEST_DIR" ]; then
    chmod -R u+w "$TEST_DIR" 2>/dev/null || true
    rm -rf "$TEST_DIR"
  fi
}

# Run install_files.sh inside the test repo, pointing CLAUDE_PLUGIN_ROOT at the
# plugin root so the script can locate its templates.
_run_install() {
  run env CLAUDE_PLUGIN_ROOT="$PLUGIN_ROOT" \
    bash -c "cd '$REPO' && '$INSTALL_SCRIPT'"
}

# ---------------------------------------------------------------------------
# IF1: all expected files present after install
# ---------------------------------------------------------------------------

@test "IF1 install writes all four hooks into .githooks/" {
  _run_install
  [ "$status" -eq 0 ]
  [ -f "$REPO/.githooks/pre-commit"  ]
  [ -f "$REPO/.githooks/pre-push"    ]
  [ -f "$REPO/.githooks/commit-msg"  ]
  [ -f "$REPO/.githooks/post-merge"  ]
}

@test "IF1 install writes lib-bundle.sh into .githooks/" {
  _run_install
  [ "$status" -eq 0 ]
  [ -f "$REPO/.githooks/lib-bundle.sh" ]
}

@test "IF1 install writes tcs-git-helpers-version into .githooks/" {
  _run_install
  [ "$status" -eq 0 ]
  [ -f "$REPO/.githooks/tcs-git-helpers-version" ]
}

# ---------------------------------------------------------------------------
# IF2: every installed hook has bundle-version banner substituted
# ---------------------------------------------------------------------------

@test "IF2 installed pre-commit contains no __HOOK_BUNDLE_VERSION__ placeholder" {
  _run_install
  [ "$status" -eq 0 ]
  [ -f "$REPO/.githooks/pre-commit" ]
  run grep -c '__HOOK_BUNDLE_VERSION__' "$REPO/.githooks/pre-commit"
  # grep -c returns 0 lines matching; exit code 1 means no match (what we want)
  [ "$status" -ne 0 ] || [ "$output" = "0" ]
}

@test "IF2 installed pre-push contains no __HOOK_BUNDLE_VERSION__ placeholder" {
  _run_install
  [ "$status" -eq 0 ]
  [ -f "$REPO/.githooks/pre-push" ]
  run grep -c '__HOOK_BUNDLE_VERSION__' "$REPO/.githooks/pre-push"
  [ "$status" -ne 0 ] || [ "$output" = "0" ]
}

@test "IF2 installed commit-msg contains no __HOOK_BUNDLE_VERSION__ placeholder" {
  _run_install
  [ "$status" -eq 0 ]
  [ -f "$REPO/.githooks/commit-msg" ]
  run grep -c '__HOOK_BUNDLE_VERSION__' "$REPO/.githooks/commit-msg"
  [ "$status" -ne 0 ] || [ "$output" = "0" ]
}

@test "IF2 installed post-merge contains no __HOOK_BUNDLE_VERSION__ placeholder" {
  _run_install
  [ "$status" -eq 0 ]
  [ -f "$REPO/.githooks/post-merge" ]
  run grep -c '__HOOK_BUNDLE_VERSION__' "$REPO/.githooks/post-merge"
  [ "$status" -ne 0 ] || [ "$output" = "0" ]
}

@test "IF2 installed pre-commit carries tcs-git-helpers-bundle banner with real version" {
  _run_install
  # The banner line must exist and contain the version token from the version file.
  local bundle_ver
  bundle_ver="$(tr -d '[:space:]' < "$TEMPLATES/tcs-git-helpers-version")"
  run grep "tcs-git-helpers-bundle: ${bundle_ver}" "$REPO/.githooks/pre-commit"
  [ "$status" -eq 0 ]
}

@test "IF2 installed pre-push carries tcs-git-helpers-bundle banner with real version" {
  _run_install
  local bundle_ver
  bundle_ver="$(tr -d '[:space:]' < "$TEMPLATES/tcs-git-helpers-version")"
  run grep "tcs-git-helpers-bundle: ${bundle_ver}" "$REPO/.githooks/pre-push"
  [ "$status" -eq 0 ]
}

@test "IF2 installed commit-msg carries tcs-git-helpers-bundle banner with real version" {
  _run_install
  local bundle_ver
  bundle_ver="$(tr -d '[:space:]' < "$TEMPLATES/tcs-git-helpers-version")"
  run grep "tcs-git-helpers-bundle: ${bundle_ver}" "$REPO/.githooks/commit-msg"
  [ "$status" -eq 0 ]
}

@test "IF2 installed post-merge carries tcs-git-helpers-bundle banner with real version" {
  _run_install
  local bundle_ver
  bundle_ver="$(tr -d '[:space:]' < "$TEMPLATES/tcs-git-helpers-version")"
  run grep "tcs-git-helpers-bundle: ${bundle_ver}" "$REPO/.githooks/post-merge"
  [ "$status" -eq 0 ]
}

# ---------------------------------------------------------------------------
# IF3: installed tcs-git-helpers-version byte-equals template source (after trim)
# ---------------------------------------------------------------------------

@test "IF3 installed tcs-git-helpers-version content equals template source" {
  _run_install
  local expected actual
  expected="$(tr -d '[:space:]' < "$TEMPLATES/tcs-git-helpers-version")"
  actual="$(tr -d '[:space:]' < "$REPO/.githooks/tcs-git-helpers-version")"
  [ "$actual" = "$expected" ]
}

# ---------------------------------------------------------------------------
# IF4: lib-bundle.sh is copied byte-equal (no substitution)
# ---------------------------------------------------------------------------

@test "IF4 installed lib-bundle.sh is byte-equal to template source" {
  _run_install
  run diff "$TEMPLATES/lib-bundle.sh" "$REPO/.githooks/lib-bundle.sh"
  [ "$status" -eq 0 ]
}

# ---------------------------------------------------------------------------
# IF5: lib-config-parser.sh is copied byte-equal to scripts/lib/config_parser.sh
# ---------------------------------------------------------------------------

@test "IF5 install writes lib-config-parser.sh into .githooks/" {
  _run_install
  [ "$status" -eq 0 ]
  [ -f "$REPO/.githooks/lib-config-parser.sh" ]
}

@test "IF5 installed lib-config-parser.sh is byte-equal to template source" {
  _run_install
  run diff "$TEMPLATES/lib-config-parser.sh" "$REPO/.githooks/lib-config-parser.sh"
  [ "$status" -eq 0 ]
}

# ---------------------------------------------------------------------------
# IF-claude: .claude/settings.local.json is ignored by a rule the repo carries
# ---------------------------------------------------------------------------
# Claude Code only adds this path to the machine's global git excludes, which
# does not travel with the repository (Apiiro, 2026-11).

@test "IF-claude install writes .claude/.gitignore ignoring settings.local.json" {
  _run_install
  [ "$status" -eq 0 ]
  grep -qxF "settings.local.json" "$REPO/.claude/.gitignore"
  mkdir -p "$REPO/.claude" && printf '{}\n' > "$REPO/.claude/settings.local.json"
  git -C "$REPO" check-ignore -q .claude/settings.local.json
}

@test "IF-claude keeps an existing .claude/.gitignore and adds the rule once" {
  mkdir -p "$REPO/.claude"
  printf 'agent-memory-local/\n' > "$REPO/.claude/.gitignore"
  _run_install
  _run_install
  [ "$status" -eq 0 ]
  grep -qxF "agent-memory-local/" "$REPO/.claude/.gitignore"
  [ "$(grep -cxF "settings.local.json" "$REPO/.claude/.gitignore")" -eq 1 ]
}

# ---------------------------------------------------------------------------
# IF6: spec-028 T2.1 — post-checkout, lib-harness.sh, harness-paths.example
# and the integrity manifest (ADR-6)
# ---------------------------------------------------------------------------

_MANIFEST_ENTRIES="post-merge post-checkout pre-commit pre-push commit-msg lib-bundle.sh lib-config-parser.sh lib-harness.sh lib-audit.sh tcs-git-helpers-version"

@test "IF6 installs five hooks executable incl post-checkout" {
  _run_install
  [ "$status" -eq 0 ]
  local h
  for h in pre-commit pre-push commit-msg post-merge post-checkout; do
    [ -f "$REPO/.githooks/$h" ] || { echo "missing hook: $h"; return 1; }
    [ -x "$REPO/.githooks/$h" ] || { echo "not executable: $h"; return 1; }
  done
}

@test "IF6 lib-harness.sh is byte-equal to template" {
  _run_install
  [ "$status" -eq 0 ]
  run cmp "$TEMPLATES/lib-harness.sh" "$REPO/.githooks/lib-harness.sh"
  [ "$status" -eq 0 ]
}

@test "IF7 lib-audit.sh is byte-equal to template and in the manifest (spec 028 F9)" {
  _run_install
  [ "$status" -eq 0 ]
  run cmp "$TEMPLATES/lib-audit.sh" "$REPO/.githooks/lib-audit.sh"
  [ "$status" -eq 0 ]
  local manifest id
  manifest="$(_common_dir "$REPO")/tcs-git-helpers/hooks.manifest"
  id="$(git -C "$REPO" hash-object --no-filters .githooks/lib-audit.sh)"
  grep -qxF "$id lib-audit.sh" "$manifest"
}

@test "IF6 harness-paths.example installed" {
  _run_install
  [ "$status" -eq 0 ]
  [ -f "$REPO/.githooks/harness-paths.example" ]
  # Inert by default: only the example ships, the live file is never written.
  [ ! -e "$REPO/.githooks/harness-paths" ]
  _lacks "$(cat "$REPO/.githooks/harness-paths.example")" "__TCS_GIT_HELPERS_VERSION__"
}

@test "IF6 manifest written under git common dir with 10 entries" {
  _run_install
  [ "$status" -eq 0 ]
  local manifest
  manifest="$(_common_dir "$REPO")/tcs-git-helpers/hooks.manifest"
  [ -f "$manifest" ]
  [ "$(wc -l < "$manifest" | tr -d ' ')" -eq 10 ]
  # Every line is "<40-hex blob id> <name>", nothing else (no comments).
  [ "$(grep -cvE '^[0-9a-f]{40} [A-Za-z0-9._-]+$' "$manifest")" -eq 0 ]
  local names expected
  names="$(cut -d' ' -f2 "$manifest" | sort | tr '\n' ' ')"
  expected="$(printf '%s\n' $_MANIFEST_ENTRIES | sort | tr '\n' ' ')"
  [ "$names" = "$expected" ]
}

@test "IF6 manifest ids equal git hash-object --no-filters of installed bytes" {
  _run_install
  [ "$status" -eq 0 ]
  local manifest id name want
  manifest="$(_common_dir "$REPO")/tcs-git-helpers/hooks.manifest"
  [ -f "$manifest" ]
  while IFS=' ' read -r id name; do
    want="$(git -C "$REPO" hash-object --no-filters ".githooks/$name")"
    [ "$id" = "$want" ] || { echo "mismatch for $name: $id != $want"; return 1; }
  done < "$manifest"
}

@test "IF6 manifest written under common dir when run from a linked worktree" {
  local wt="$TEST_DIR/wt"
  git -C "$REPO" worktree add -q -b feat/wt "$wt"
  run env CLAUDE_PLUGIN_ROOT="$PLUGIN_ROOT" bash -c "cd '$wt' && '$INSTALL_SCRIPT'"
  [ "$status" -eq 0 ]
  local manifest
  manifest="$(_common_dir "$REPO")/tcs-git-helpers/hooks.manifest"
  [ -f "$manifest" ]
  [ "$(_common_dir "$wt")" = "$(_common_dir "$REPO")" ]
  # Nothing under the worktree's private git dir.
  [ ! -e "$(git -C "$wt" rev-parse --absolute-git-dir)/tcs-git-helpers" ]
  # Ids describe the bytes installed into the worktree.
  local id name
  while IFS=' ' read -r id name; do
    [ "$id" = "$(git -C "$wt" hash-object --no-filters ".githooks/$name")" ] \
      || { echo "mismatch for $name"; return 1; }
  done < "$manifest"
}

@test "IF6 re-run is idempotent (manifest unchanged, no .tmp left)" {
  _run_install
  [ "$status" -eq 0 ]
  local dir first
  dir="$(_common_dir "$REPO")/tcs-git-helpers"
  first="$(cat "$dir/hooks.manifest")"
  _run_install
  [ "$status" -eq 0 ]
  [ "$(cat "$dir/hooks.manifest")" = "$first" ]
  [ "$(find "$dir" -name '*.tmp' | wc -l | tr -d ' ')" -eq 0 ]
  [ "$(find "$REPO/.githooks" -name '*.tmp' | wc -l | tr -d ' ')" -eq 0 ]
}

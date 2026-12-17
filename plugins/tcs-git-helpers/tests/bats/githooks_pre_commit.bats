#!/usr/bin/env bats
#
# tests/bats/githooks_pre_commit.bats
#
# Coverage for templates/githooks/pre-commit
# Test count: 48
#
# Spec references:
#   - SDD §Repo-side .githooks/ Templates — pre-commit (generalized exclusion list)
#   - SDD §.githooks/.config schema (L679-L703)
#   - ADR-12 — single-coder branch-protection preset (protected-branches list)
#   - PRD M5/AC1 — pre-commit handles branch protection + secret detection
#   - PRD M11/AC1 — standalone mode (no CLAUDE_PLUGIN_ROOT needed)
#   - Quality Requirements — .githooks/pre-commit p99 ≤300ms
#
# Constraints exercised:
#   - bash 3.2 compatible (no associative arrays, no mapfile)
#   - POSIX patterns ([[:space:]]+, never \s+/\b)
#   - bats `! cmd` trap: use `run` + status checks, NOT bare `! cmd`
#   - mktemp: always use "${TMPDIR:-/tmp}/...XXXXXX" form
#   - git init in tempdir: set GIT_CONFIG_GLOBAL + GIT_CONFIG_SYSTEM

bats_require_minimum_version 1.5.0

load 'lib/helpers'

# ---------------------------------------------------------------------------
# Setup / teardown
# ---------------------------------------------------------------------------

setup_file() {
  TESTS_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")" && pwd)"
  PLUGIN_ROOT="$(cd "$TESTS_DIR/../.." && pwd)"
  export TESTS_DIR PLUGIN_ROOT

  HOOK="$PLUGIN_ROOT/templates/githooks/pre-commit"
  export HOOK
}

setup() {
  # Create a fresh temp repo for each test.
  REPO="$(mktemp -d "${TMPDIR:-/tmp}/tcs-pre-commit.XXXXXX")"
  export REPO

  # Isolate git identity + config.
  export GIT_CONFIG_GLOBAL=/dev/null
  export GIT_CONFIG_SYSTEM=/dev/null
  # Git still reads ~/.config/git/ignore without a global config; a host
  # ignore of .claude/settings.local.json would keep it out of the fixtures.
  export XDG_CONFIG_HOME="$BATS_TEST_TMPDIR/xdg"
  export GIT_AUTHOR_NAME="tcs-test"
  export GIT_AUTHOR_EMAIL="test@tcs.invalid"
  export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME"
  export GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
  export GIT_AUTHOR_DATE="2026-01-01T00:00:00+0000"
  export GIT_COMMITTER_DATE="$GIT_AUTHOR_DATE"

  # Init repo on main branch.
  git -C "$REPO" init -q -b main
  git -C "$REPO" config commit.gpgsign false
  git -C "$REPO" config tag.gpgsign false
  git -C "$REPO" config user.name "$GIT_AUTHOR_NAME"
  git -C "$REPO" config user.email "$GIT_AUTHOR_EMAIL"

  # Create an initial commit.
  printf 'initial\n' > "$REPO/README.md"
  git -C "$REPO" add README.md
  git -C "$REPO" commit -q -m "feat: initial commit"

  # Install our pre-commit hook (symlink to avoid copying on each test).
  mkdir -p "$REPO/.githooks"
  ln -sf "$HOOK" "$REPO/.githooks/pre-commit"
  chmod +x "$REPO/.githooks/pre-commit"
  git -C "$REPO" config core.hooksPath .githooks

  # Clear any TCS_* vars that might leak from harness.
  unset TCS_PROTECTED_BRANCHES TCS_HOOK_EXCLUDE_PATHS_FILE \
        TCS_ALLOWED_COMMIT_TYPES TCS_REQUIRE_SCOPE \
        TCS_MAX_SUBJECT_LENGTH TCS_ENABLE_CONVENTIONAL_CHECK \
        TCS_ENABLE_PR_PUSH_CHECK \
        CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
}

teardown() {
  if [ -n "${REPO:-}" ] && [ -d "$REPO" ]; then
    chmod -R u+rwX "$REPO" 2>/dev/null || true
    rm -rf "$REPO"
  fi
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Stage a file in the test repo.
# $1 = filename (relative to repo root); $2 = content (default "test content")
_stage_file() {
  local file="$1" content="${2:-test content}"
  printf '%s\n' "$content" > "$REPO/$file"
  git -C "$REPO" add "$file"
}

# ---------------------------------------------------------------------------
# 1. Block commits to main by default
# ---------------------------------------------------------------------------

@test "blocks commit to main by default" {
  # Already on main from setup; stage a normal file.
  _stage_file "safe.txt"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2"
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
  [[ "$output" == *"main"* ]] || [[ "$stderr" == *"main"* ]]
}

# ---------------------------------------------------------------------------
# 2. Block commits to master by default
# ---------------------------------------------------------------------------

@test "blocks commit to master by default" {
  git -C "$REPO" checkout -q -b master
  _stage_file "safe.txt"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2"
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
}

# ---------------------------------------------------------------------------
# 3. Block commits to production by default
# ---------------------------------------------------------------------------

@test "blocks commit to production by default" {
  git -C "$REPO" checkout -q -b production
  _stage_file "safe.txt"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2"
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
}

# ---------------------------------------------------------------------------
# 4. Block commits to release by default
# ---------------------------------------------------------------------------

@test "blocks commit to release by default" {
  git -C "$REPO" checkout -q -b release
  _stage_file "safe.txt"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2"
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
}

# ---------------------------------------------------------------------------
# 5. Allow commits to feature branches
# ---------------------------------------------------------------------------

@test "allows commit to feature branch" {
  git -C "$REPO" checkout -q -b feat/foo
  _stage_file "safe.txt"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2"
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 0 ]
}

# ---------------------------------------------------------------------------
# 6. Block staged .env file (even on feature branch)
# ---------------------------------------------------------------------------

@test "blocks staged .env file on feature branch" {
  git -C "$REPO" checkout -q -b feat/env-test
  _stage_file ".env" "SECRET=abc123"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2" 2>&1
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
  # stderr (combined via 2>&1) should mention the secret pattern.
  [[ "$output" == *".env"* ]] || [[ "$output" == *"env"* ]] || [[ "$output" == *"secret"* ]] || [[ "$output" == *"Secret"* ]]
}

# ---------------------------------------------------------------------------
# 7. Block staged credentials.json
# ---------------------------------------------------------------------------

@test "blocks staged credentials.json" {
  git -C "$REPO" checkout -q -b feat/creds-test
  _stage_file "credentials.json" '{"api_key":"secret"}'

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2" 2>&1
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
}

# ---------------------------------------------------------------------------
# 8. Block staged .pem key
# ---------------------------------------------------------------------------

@test "blocks staged .pem key" {
  git -C "$REPO" checkout -q -b feat/pem-test
  _stage_file "secret.pem" "-----BEGIN RSA PRIVATE KEY-----"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2" 2>&1
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
}

# ---------------------------------------------------------------------------
# 9. Block staged id_rsa (SSH key)
# ---------------------------------------------------------------------------

@test "blocks staged id_rsa" {
  git -C "$REPO" checkout -q -b feat/ssh-test
  _stage_file "id_rsa" "-----BEGIN OPENSSH PRIVATE KEY-----"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2" 2>&1
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
}

# ---------------------------------------------------------------------------
# 10. Exclusion list bypasses secret block
# ---------------------------------------------------------------------------

@test "exclude-paths bypasses secret block for matched file" {
  git -C "$REPO" checkout -q -b feat/exclude-test

  # Write the exclude-paths file with the pattern.
  printf 'tests/fixtures/.env\n' > "$REPO/.githooks/exclude-paths"

  # Stage the excluded .env file.
  mkdir -p "$REPO/tests/fixtures"
  _stage_file "tests/fixtures/.env" "TEST_ONLY=true"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2"
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 0 ]
}

# ---------------------------------------------------------------------------
# 11a. TCS_PROTECTED_BRANCHES config override — main NOT in custom list → allowed
# ---------------------------------------------------------------------------

@test "TCS_PROTECTED_BRANCHES config override: main not in custom list is allowed" {
  # Config says only staging|trunk are protected.
  mkdir -p "$REPO/.githooks"
  printf 'TCS_PROTECTED_BRANCHES=staging|trunk\n' > "$REPO/.githooks/.config"

  # On main (not in custom list) — should be allowed.
  _stage_file "safe.txt"

  # We need CLAUDE_PLUGIN_ROOT to point to our plugin so config_parser.sh is sourced.
  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    export CLAUDE_PLUGIN_ROOT="$3"
    unset GIT_REFLOG_ACTION
    bash "$2"
  ' _ "$REPO" "$HOOK" "$PLUGIN_ROOT"

  [ "$status" -eq 0 ]
}

# ---------------------------------------------------------------------------
# 11b. TCS_PROTECTED_BRANCHES config override — staging IS in custom list → blocked
# ---------------------------------------------------------------------------

@test "TCS_PROTECTED_BRANCHES config override: staging in custom list is blocked" {
  # Config says only staging|trunk are protected.
  mkdir -p "$REPO/.githooks"
  printf 'TCS_PROTECTED_BRANCHES=staging|trunk\n' > "$REPO/.githooks/.config"

  git -C "$REPO" checkout -q -b staging
  _stage_file "safe.txt"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    export CLAUDE_PLUGIN_ROOT="$3"
    unset GIT_REFLOG_ACTION
    bash "$2"
  ' _ "$REPO" "$HOOK" "$PLUGIN_ROOT"

  [ "$status" -eq 1 ]
}

# ---------------------------------------------------------------------------
# 12. Version marker present on line 2
# ---------------------------------------------------------------------------

@test "version marker present as first comment line (line 2)" {
  # Line 1 = shebang, line 2 = version marker.
  # Source templates carry the v__TCS_GIT_HELPERS_VERSION__ placeholder, which
  # install_files.sh substitutes with the concrete version at install time.
  # Accept either form (use ERE so it is portable to BSD grep on macOS).
  local marker='# tcs-git-helpers: v(__TCS_GIT_HELPERS_VERSION__|[0-9]+\.[0-9]+\.[0-9]+)'
  run grep -nE "$marker" "$HOOK"
  [ "$status" -eq 0 ]

  # The match must be on line 2.
  local line_num
  line_num="$(grep -nE "$marker" "$HOOK" | head -1 | cut -d: -f1)"
  [ "$line_num" -eq 2 ]
}

# ---------------------------------------------------------------------------
# 13. Performance: p99 ≤ 300ms over 100 invocations
# ---------------------------------------------------------------------------

@test "perf: p99 under 300ms over 100 invocations (passing case)" {
  git -C "$REPO" checkout -q -b feat/perf-test

  # Stage a safe file once; the hook exits 0 on this branch.
  _stage_file "safe.txt"

  local times_file
  times_file="$(mktemp "${TMPDIR:-/tmp}/tcs-pre-commit-perf.XXXXXX")"

  # Use python3 for millisecond timestamps (BSD date on macOS does not support %N).
  local ms_cmd='python3 -c "import time; print(int(time.time()*1000))"'

  local i
  for i in $(seq 1 100); do
    local t_start t_end elapsed
    t_start="$(eval "$ms_cmd")"
    bash -c '
      cd "$1"
      export GIT_DIR="$1/.git"
      unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
      bash "$2" >/dev/null 2>&1
      true
    ' _ "$REPO" "$HOOK"
    t_end="$(eval "$ms_cmd")"
    elapsed=$((t_end - t_start))
    printf '%d\n' "$elapsed" >> "$times_file"
  done

  # Sort and pick p99 (index 98 in 0-based; line 99 in 1-based sorted list).
  local p50 p99
  p50="$(sort -n "$times_file" | awk 'NR==50{print}')"
  p99="$(sort -n "$times_file" | awk 'NR==99{print}')"
  rm -f "$times_file"

  echo "# perf p50=${p50}ms p99=${p99}ms" >&3

  [ "$p99" -lt "$(_perf_budget 300)" ]
}

# ---------------------------------------------------------------------------
# 14. Standalone: works without CLAUDE_PLUGIN_ROOT (hard-coded defaults)
# ---------------------------------------------------------------------------

@test "standalone without CLAUDE_PLUGIN_ROOT: blocks main, allows feat branch" {
  # Test 14a: block on main (default protected).
  _stage_file "safe.txt"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION TCS_PROTECTED_BRANCHES
    bash "$2"
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]

  # Test 14b: allow on feat branch.
  git -C "$REPO" checkout -q -b feat/standalone-test
  _stage_file "safe2.txt"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION TCS_PROTECTED_BRANCHES
    bash "$2"
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 0 ]
}

# ---------------------------------------------------------------------------
# W1: SSH key coverage — id_ed25519, id_ecdsa, id_dsa
# ---------------------------------------------------------------------------

@test "blocks staged id_ed25519 SSH key" {
  git -C "$REPO" checkout -q -b feat/ssh-ed25519-test
  _stage_file "id_ed25519" "-----BEGIN OPENSSH PRIVATE KEY-----"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2" 2>&1
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
  [[ "$output" == *"id_ed25519"* ]]
}

@test "blocks staged id_ecdsa SSH key" {
  git -C "$REPO" checkout -q -b feat/ssh-ecdsa-test
  _stage_file "id_ecdsa" "-----BEGIN EC PRIVATE KEY-----"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2" 2>&1
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
  [[ "$output" == *"id_ecdsa"* ]]
}

@test "blocks staged id_dsa SSH key" {
  git -C "$REPO" checkout -q -b feat/ssh-dsa-test
  _stage_file "id_dsa" "-----BEGIN DSA PRIVATE KEY-----"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2" 2>&1
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
  [[ "$output" == *"id_dsa"* ]]
}

# ---------------------------------------------------------------------------
# W2: Secret-pattern coverage — .env.*, *.env, *.key, *.p12, *.pfx,
#     *.credentials.json
# ---------------------------------------------------------------------------

@test "blocks staged .env.local file (.env.* pattern)" {
  git -C "$REPO" checkout -q -b feat/env-local-test
  _stage_file ".env.local" "DB_PASS=hunter2"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2" 2>&1
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
  [[ "$output" == *".env.local"* ]]
}

@test "blocks staged app.env file (*.env pattern)" {
  git -C "$REPO" checkout -q -b feat/app-env-test
  _stage_file "app.env" "API_SECRET=abc"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2" 2>&1
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
  [[ "$output" == *"app.env"* ]]
}

@test "blocks staged server.key file (*.key pattern)" {
  git -C "$REPO" checkout -q -b feat/server-key-test
  _stage_file "server.key" "-----BEGIN PRIVATE KEY-----"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2" 2>&1
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
  [[ "$output" == *"server.key"* ]]
}

@test "blocks staged cert.p12 file (*.p12 pattern)" {
  git -C "$REPO" checkout -q -b feat/p12-test
  _stage_file "cert.p12" "binary-cert-data"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2" 2>&1
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
  [[ "$output" == *"cert.p12"* ]]
}

@test "blocks staged cert.pfx file (*.pfx pattern)" {
  git -C "$REPO" checkout -q -b feat/pfx-test
  _stage_file "cert.pfx" "binary-cert-data"

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2" 2>&1
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
  [[ "$output" == *"cert.pfx"* ]]
}

@test "blocks staged service.credentials.json file (*.credentials.json pattern)" {
  git -C "$REPO" checkout -q -b feat/credentials-test
  _stage_file "service.credentials.json" '{"token":"secret"}'

  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2" 2>&1
  ' _ "$REPO" "$HOOK"

  [ "$status" -eq 1 ]
  [[ "$output" == *"service.credentials.json"* ]]
}

# ---------------------------------------------------------------------------
# Claude Code approval files and credential content (Apiiro, 2026-11)
# ---------------------------------------------------------------------------
# "Yes, and don't ask again" writes the full approved command, token included,
# to .claude/settings.local.json. Fake tokens are assembled at run time so no
# token-shaped literal lives in this repository.

_fake() {
  local prefix="$1" len="$2" body=""
  while [ "${#body}" -lt "$len" ]; do body="${body}x"; done
  printf '%s%s' "$prefix" "$body"
}

_run_hook() {
  run bash -c '
    cd "$1"
    export GIT_DIR="$1/.git"
    unset CLAUDE_PLUGIN_ROOT GIT_REFLOG_ACTION
    bash "$2" 2>&1
  ' _ "$REPO" "$HOOK"
}

@test "blocks staged .claude/settings.local.json" {
  git -C "$REPO" checkout -q -b feat/local-settings
  mkdir -p "$REPO/.claude"
  _stage_file ".claude/settings.local.json" '{"permissions":{"allow":["Bash(ls)"]}}'
  _run_hook
  [ "$status" -eq 1 ]
  _has "$output" "settings.local.json"
}

@test "blocks a nested package's .claude/settings.local.json" {
  git -C "$REPO" checkout -q -b feat/nested-local-settings
  mkdir -p "$REPO/packages/app/.claude"
  _stage_file "packages/app/.claude/settings.local.json" '{}'
  _run_hook
  [ "$status" -eq 1 ]
}

@test "allows removing a tracked .claude/settings.local.json" {
  mkdir -p "$REPO/.claude"
  printf '{}\n' > "$REPO/.claude/settings.local.json"
  git -C "$REPO" add .claude/settings.local.json
  git -C "$REPO" -c core.hooksPath=/dev/null commit -q -m "chore: seed"
  git -C "$REPO" checkout -q -b fix/remove-local-settings
  git -C "$REPO" rm -q --cached .claude/settings.local.json
  _run_hook
  [ "$status" -eq 0 ]
}

@test "blocks a token inside a staged .claude/settings.json and never prints it" {
  git -C "$REPO" checkout -q -b feat/shared-settings
  mkdir -p "$REPO/.claude"
  token="$(_fake ghp_ 36)"
  _stage_file ".claude/settings.json" "{\"permissions\":{\"allow\":[\"Bash(curl -H 'Authorization: token ${token}' https://api.github.com)\"]}}"
  _run_hook
  [ "$status" -eq 1 ]
  _has "$output" ".claude/settings.json"
  _lacks "$output" "$token"
}

@test "blocks an Anthropic key in a staged .claude transcript" {
  git -C "$REPO" checkout -q -b feat/transcript
  mkdir -p "$REPO/.claude/sessions"
  _stage_file ".claude/sessions/run.jsonl" "{\"command\":\"export ANTHROPIC_API_KEY=$(_fake sk-ant-api03- 40)\"}"
  _run_hook
  [ "$status" -eq 1 ]
}

@test "blocks an AWS access key id in a staged .claude json" {
  git -C "$REPO" checkout -q -b feat/aws
  mkdir -p "$REPO/.claude"
  _stage_file ".claude/settings.json" "{\"env\":{\"AWS_ACCESS_KEY_ID\":\"AKIA$(_fake '' 16 | tr x Q)\"}}"
  _run_hook
  [ "$status" -eq 1 ]
}

# grep -q stops reading at the first match; under pipefail the writer it
# leaves behind dies of SIGPIPE and the pipeline reads as "no match". A
# credential on line one of a file larger than the pipe buffer exposes it.
@test "blocks a credential early in a staged .claude transcript larger than the pipe buffer" {
  git -C "$REPO" checkout -q -b feat/large-transcript
  mkdir -p "$REPO/.claude/sessions"
  {
    printf '{"command":"export GH_TOKEN=%s"}\n' "$(_fake ghp_ 36)"
    awk 'BEGIN { for (i = 0; i < 80000; i++) print "{\"note\":\"filler line for a transcript larger than any pipe buffer\"}" }'
  } > "$REPO/.claude/sessions/big.jsonl"
  git -C "$REPO" add .claude/sessions/big.jsonl
  _run_hook
  [ "$status" -eq 1 ]
  _has "$output" "credential-shaped value"
}

@test "allows a clean staged .claude/settings.json" {
  git -C "$REPO" checkout -q -b feat/clean-settings
  mkdir -p "$REPO/.claude"
  _stage_file ".claude/settings.json" '{"permissions":{"allow":["Bash(git status)","Bash(gh pr view:*)"]}}'
  _run_hook
  [ "$status" -eq 0 ]
}

@test "exclude-paths also bypasses the .claude content scan" {
  git -C "$REPO" checkout -q -b feat/excluded-settings
  mkdir -p "$REPO/.claude"
  printf '.claude/settings.json\n' > "$REPO/.githooks/exclude-paths"
  _stage_file ".claude/settings.json" "{\"x\":\"$(_fake ghp_ 36)\"}"
  _run_hook
  [ "$status" -eq 0 ]
}

# ---------------------------------------------------------------------------
# Credential-shaped values in any staged file (#294)
# ---------------------------------------------------------------------------
# Only lines the commit adds are scanned, so editing a file that already holds
# a fixture key, or removing a leaked key, stays possible.

@test "blocks a GitHub token added to a source file, names file and kind, never prints it" {
  git -C "$REPO" checkout -q -b feat/src-token
  mkdir -p "$REPO/src"
  token="$(_fake ghp_ 36)"
  _stage_file "src/config.ts" "export const token = \"${token}\";"
  _run_hook
  [ "$status" -eq 1 ]
  _has "$output" "src/config.ts"
  _has "$output" "GitHub token"
  _lacks "$output" "$token"
}

@test "blocks an Anthropic key added to a shell script" {
  git -C "$REPO" checkout -q -b feat/src-anthropic
  _stage_file "run.sh" "export ANTHROPIC_API_KEY=$(_fake sk-ant-api03- 40)"
  _run_hook
  [ "$status" -eq 1 ]
  _has "$output" "run.sh"
}

@test "blocks an AWS access key id added to a yaml file" {
  git -C "$REPO" checkout -q -b feat/src-aws
  _stage_file "deploy.yml" "aws_access_key_id: AKIA$(_fake '' 16 | tr x Q)"
  _run_hook
  [ "$status" -eq 1 ]
  _has "$output" "AWS access key"
}

@test "blocks a private key block pasted into a non-key file" {
  git -C "$REPO" checkout -q -b feat/src-pem
  _stage_file "notes.md" "$(printf -- '-----BEGIN RSA PRIVATE %s-----' KEY)"
  _run_hook
  [ "$status" -eq 1 ]
  _has "$output" "notes.md"
}

@test "allows a long kebab-case identifier that contains sk-" {
  git -C "$REPO" checkout -q -b feat/src-slug
  _stage_file "plan.md" "see task-implement-incremental-phase-two-of-the-observability-rollout"
  _run_hook
  [ "$status" -eq 0 ]
}

@test "allows editing a file that already holds a key on an untouched line" {
  printf 'a=%s\nb=1\n' "$(_fake ghp_ 36)" > "$REPO/fixture.txt"
  git -C "$REPO" add fixture.txt
  git -C "$REPO" -c core.hooksPath=/dev/null commit -q -m "chore: seed fixture"
  git -C "$REPO" checkout -q -b fix/edit-fixture
  printf 'a=%s\nb=2\n' "$(_fake ghp_ 36)" > "$REPO/fixture.txt"
  git -C "$REPO" add fixture.txt
  _run_hook
  [ "$status" -eq 0 ]
}

@test "allows a commit that removes a leaked key" {
  printf 'a=%s\n' "$(_fake ghp_ 36)" > "$REPO/leak.txt"
  git -C "$REPO" add leak.txt
  git -C "$REPO" -c core.hooksPath=/dev/null commit -q -m "chore: seed leak"
  git -C "$REPO" checkout -q -b fix/remove-leak
  printf 'a=REDACTED\n' > "$REPO/leak.txt"
  git -C "$REPO" add leak.txt
  _run_hook
  [ "$status" -eq 0 ]
}

@test "exclude-paths bypasses the content scan for a matched file" {
  git -C "$REPO" checkout -q -b feat/src-excluded
  mkdir -p "$REPO/tests/fixtures"
  printf 'tests/fixtures/*\n' > "$REPO/.githooks/exclude-paths"
  _stage_file "tests/fixtures/token.txt" "$(_fake ghp_ 36)"
  _run_hook
  [ "$status" -eq 0 ]
}

@test "skips binary files" {
  git -C "$REPO" checkout -q -b feat/src-binary
  printf 'x\000%s\n' "$(_fake ghp_ 36)" > "$REPO/blob.bin"
  git -C "$REPO" add blob.bin
  _run_hook
  [ "$status" -eq 0 ]
}

@test "names a file whose path contains a space" {
  git -C "$REPO" checkout -q -b feat/src-space
  mkdir -p "$REPO/my docs"
  _stage_file "my docs/setup notes.md" "token: $(_fake ghp_ 36)"
  _run_hook
  [ "$status" -eq 1 ]
  _has "$output" "my docs/setup notes.md"
}

# ---------------------------------------------------------------------------
# Mixed hook commits (#322): .githooks/* together with other paths
# ---------------------------------------------------------------------------
# A sandboxed branch switch that half-failed leaves the other branch's hook
# files in the worktree; a later `git commit -a` would ship them in an
# unrelated commit.

@test "refuses a commit that mixes .githooks/ with other paths" {
  git -C "$REPO" checkout -q -b feat/mixed
  _stage_file ".githooks/pre-push" "other branch hook"
  _stage_file "src.txt" "work"
  unset TCS_ALLOW_MIXED_HOOK_COMMIT TCS_GIT_HELPERS_SETUP_ACTIVE
  _run_hook
  [ "$status" -eq 1 ]
  _has "$output" ".githooks/pre-push"
  _has "$output" "own commit"
  _has "$output" "#322"
  _has "$output" "TCS_ALLOW_MIXED_HOOK_COMMIT=1"
}

@test "allows a hook-only commit" {
  git -C "$REPO" checkout -q -b chore/hooks-only
  _stage_file ".githooks/pre-push" "hook update"
  _stage_file ".githooks/tcs-git-helpers-version" "h99"
  unset TCS_ALLOW_MIXED_HOOK_COMMIT TCS_GIT_HELPERS_SETUP_ACTIVE
  _run_hook
  [ "$status" -eq 0 ]
}

@test "allows hook changes together with the files git-setup writes next to them" {
  git -C "$REPO" checkout -q -b chore/setup-output
  mkdir -p "$REPO/.claude" "$REPO/.github/workflows"
  _stage_file ".githooks/pre-push" "hook update"
  _stage_file ".claude/.gitignore" "settings.local.json"
  _stage_file ".claude/settings.json" "{}"
  _stage_file ".github/workflows/pr-title-check.yml" "name: pr-title"
  unset TCS_ALLOW_MIXED_HOOK_COMMIT TCS_GIT_HELPERS_SETUP_ACTIVE
  _run_hook
  [ "$status" -eq 0 ]
}

@test "still refuses a setup-shaped commit that also carries unrelated work" {
  git -C "$REPO" checkout -q -b feat/setup-plus-work
  mkdir -p "$REPO/.claude"
  _stage_file ".githooks/pre-push" "hook update"
  _stage_file ".claude/.gitignore" "settings.local.json"
  _stage_file "src.txt" "work"
  unset TCS_ALLOW_MIXED_HOOK_COMMIT TCS_GIT_HELPERS_SETUP_ACTIVE
  _run_hook
  [ "$status" -eq 1 ]
  _has "$output" "1 other path(s)"
}

@test "allows a commit without hook changes" {
  git -C "$REPO" checkout -q -b feat/no-hooks
  _stage_file "src.txt" "work"
  _stage_file "docs.md" "docs"
  unset TCS_ALLOW_MIXED_HOOK_COMMIT TCS_GIT_HELPERS_SETUP_ACTIVE
  _run_hook
  [ "$status" -eq 0 ]
}

@test "allows a mixed commit with TCS_ALLOW_MIXED_HOOK_COMMIT=1" {
  git -C "$REPO" checkout -q -b feat/mixed-override
  _stage_file ".githooks/pre-push" "hook"
  _stage_file "src.txt" "work"
  unset TCS_GIT_HELPERS_SETUP_ACTIVE
  TCS_ALLOW_MIXED_HOOK_COMMIT=1 _run_hook
  [ "$status" -eq 0 ]
}

@test "allows a mixed commit with the git-setup sentinel" {
  git -C "$REPO" checkout -q -b feat/mixed-sentinel
  _stage_file ".githooks/pre-push" "hook"
  _stage_file "notes.md" "setup notes"
  unset TCS_ALLOW_MIXED_HOOK_COMMIT
  TCS_GIT_HELPERS_SETUP_ACTIVE=1 _run_hook
  [ "$status" -eq 0 ]
}

@test "counts a staged .githooks/ deletion as a hook change" {
  git -C "$REPO" checkout -q -b feat/mixed-delete
  _stage_file ".githooks/old-hook" "old"
  git -C "$REPO" commit -q -m "chore: add old hook"
  git -C "$REPO" rm -q .githooks/old-hook
  _stage_file "src.txt" "work"
  unset TCS_ALLOW_MIXED_HOOK_COMMIT TCS_GIT_HELPERS_SETUP_ACTIVE
  _run_hook
  [ "$status" -eq 1 ]
  _has "$output" ".githooks/old-hook"
}

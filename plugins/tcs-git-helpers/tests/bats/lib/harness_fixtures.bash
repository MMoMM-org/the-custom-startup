#!/usr/bin/env bash
#
# tests/bats/lib/harness_fixtures.bash
#
# Shared fixtures for the suites that run the installed post-merge and
# post-checkout hooks (spec 028): bundle copies, the integrity manifest
# git-setup writes, .git/hooks wrappers that capture a hook's output, and
# the expected tamper-notice text. Load after lib/helpers:
#
#   load 'lib/harness_fixtures'
#
# Uses $TPL (templates/githooks; defaults to $PLUGIN_ROOT/templates/githooks),
# $REPO (default repository) and $CAP (default capture directory).
# bash 3.2 compatible (no associative arrays, no mapfile).

# Files the integrity manifest records, in manifest order.
_BUNDLE_FILES="post-merge post-checkout pre-commit pre-push commit-msg lib-bundle.sh lib-config-parser.sh lib-harness.sh lib-audit.sh tcs-git-helpers-version"
_EM=$'\342\200\224'
_WARN=$'\342\232\240'

_config_identity() {
  git -C "$1" config commit.gpgsign false
  git -C "$1" config user.name "$GIT_AUTHOR_NAME"
  git -C "$1" config user.email "$GIT_AUTHOR_EMAIL"
}

# Copy the bundle templates into $1/.githooks (hooks executable).
_stage_bundle() {
  local repo="$1" tpl="${TPL:-$PLUGIN_ROOT/templates/githooks}" f
  mkdir -p "$repo/.githooks"
  for f in post-merge post-checkout pre-commit pre-push commit-msg; do
    cp "$tpl/$f" "$repo/.githooks/$f"
    chmod +x "$repo/.githooks/$f"
  done
  for f in lib-bundle.sh lib-config-parser.sh lib-harness.sh lib-audit.sh; do
    cp "$tpl/$f" "$repo/.githooks/$f"
  done
  printf 'h14\n' > "$repo/.githooks/tcs-git-helpers-version"
}

# Absolute, symlink-free git common dir of the repo at $1 (no --path-format:
# git < 2.31). Physical, because git prints a linked worktree's common dir
# resolved (/private/var/...) but a main repo's as a relative .git that
# would join a symlinked $TMPDIR (/var/... on macOS).
_common_dir() {
  local d
  d="$(git -C "$1" rev-parse --git-common-dir)" || return 1
  (cd "$1" && cd "$d" && pwd -P)
}

# Manifest of the files in $1/.githooks (default $REPO) under its git
# common dir, as git-setup writes it.
_write_manifest() {
  local repo="${1:-$REPO}" common dir f id
  common="$(_common_dir "$repo")"
  dir="$common/tcs-git-helpers"
  mkdir -p "$dir"
  : > "$dir/hooks.manifest"
  for f in $_BUNDLE_FILES; do
    id="$(git -C "$repo" hash-object --no-filters ".githooks/$f")"
    printf '%s %s\n' "$id" "$f" >> "$dir/hooks.manifest"
  done
}

# .git/hooks/<hook> wrapper in repo $1 that runs .githooks/<hook> from the
# working tree with git's arguments, appends its stdout and stderr to
# $3/out and $3/err and "<hook> <exit status>" to $3/status.
_wrap_hook() {
  local repo="$1" hook="$2" cap="$3" w="$1/.git/hooks/$2"
  mkdir -p "$repo/.git/hooks"
  cat > "$w" <<EOF
#!/bin/sh
"$repo/.githooks/$hook" "\$@" >>"$cap/out" 2>>"$cap/err"
printf '%s %s\n' "$hook" "\$?" >>"$cap/status"
exit 0
EOF
  chmod +x "$w"
}

# Empty the capture files in $1 (default $CAP).
_reset_capture() {
  local cap="${1:-$CAP}"
  : > "$cap/out"
  : > "$cap/err"
  : > "$cap/status"
}

# Load the capture of dir $1 (default $CAP): $hook_out, $hook_err,
# $hook_status and the array hook_err_lines.
_load_capture() {
  local cap="${1:-$CAP}" line
  hook_out="$(cat "$cap/out")"
  hook_err="$(cat "$cap/err")"
  hook_status="$(cat "$cap/status")"
  hook_err_lines=()
  while IFS= read -r line; do
    hook_err_lines+=("$line")
  done < "$cap/err"
}

# Hook $1 ran exactly once (and no other wrapped hook ran), exited 0 and
# wrote nothing on stdout. $2 = capture dir (default $CAP).
_assert_ran_once_clean() {
  _load_capture "${2:-$CAP}"
  [ "$hook_status" = "$1 0" ] \
    || { printf 'hook status record: [%s]\n' "$hook_status" >&2; return 1; }
  [ -z "$hook_out" ] \
    || { printf 'hook stdout: [%s]\n' "$hook_out" >&2; return 1; }
}

# Short id of revision $1 in repo $2 (default $REPO).
_short() {
  git -C "${2:-$REPO}" rev-parse --short "$1"
}

# Expected integrity-gate notice for installed file $1.
_tamper_line() {
  printf 'tcs-git-helpers: %s installed hook file differs from setup: .githooks/%s %s review it, then re-run /tcs-git-helpers:git-setup --update' \
    "$_WARN" "$1" "$_EM"
}

# Audit log the hooks write under $CLAUDE_PLUGIN_DATA (spec 028 F9).
_audit_log() {
  printf '%s/audit/harness.jsonl' "$CLAUDE_PLUGIN_DATA"
}

# Number of records in the audit log; 0 when it does not exist.
_audit_count() {
  local log
  log="$(_audit_log)"
  if [ -f "$log" ]; then
    grep -c '' "$log" || true
  else
    printf '0\n'
  fi
}

# Every line of the audit log is one JSON object.
_audit_valid_json() {
  python3 -c 'import json, sys
for line in open(sys.argv[1]):
    assert isinstance(json.loads(line), dict)' "$(_audit_log)"
}

# Directory $1 with a mktemp that fails its first `mktemp -d` call (the
# entry file's TCS_AUDIT_TMP) and runs the real mktemp for every other one.
_stub_mktemp_fail_once() {
  local bin="$1" real
  real="$(command -v mktemp)"
  mkdir -p "$bin"
  cat > "$bin/mktemp" <<EOF
#!/bin/sh
if [ "\$#" -eq 1 ] && [ "\$1" = "-d" ] && [ ! -e "$bin/.failed" ]; then
  : > "$bin/.failed"
  exit 1
fi
exec "$real" "\$@"
EOF
  chmod +x "$bin/mktemp"
}

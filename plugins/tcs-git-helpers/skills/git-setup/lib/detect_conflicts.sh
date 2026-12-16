#!/usr/bin/env bash
# tcs-git-helpers: v2.0.1
# skills/git-setup/lib/detect_conflicts.sh — Conflict detection for setup.
#
# Examines the current repo (cwd or git toplevel) for hook-tooling collisions
# and prints a human-readable summary. Exit code signals the action the skill
# should take next:
#
#   0  No conflicts; safe to install (clean repo OR existing matching version)
#   2  ABORT — Husky/lefthook/pre-commit/simple-git-hooks/custom-hooksPath
#   3  CONFLICT — existing .githooks/ without a tcs-git-helpers marker, or
#      older marker (skill should run per-file diff / --update flow), or
#      NEWER marker (plugin is stale; skill must not install — #221)
#   4  WARN — non-.sample files in .git/hooks/, submodules, or other soft
#      conditions; setup may proceed after user confirmation
#
# Spec refs:
#   - integration §5 Conflict-Detection Signatures
#   - PRD M10 AC2 (Husky/lefthook/pre-commit/simple-git-hooks abort)
#   - PRD M10 AC3 (.git/hooks/ non-.sample warn+confirm)
#   - PRD M10 AC6 (submodules listed; not recursed)
#   - ADR-10 (abort policy)
#
# Constraints:
#   - bash 3.2 (no associative arrays; no \s\b regex)
#   - shellcheck-clean
#   - No network; reads only from filesystem and `git config`

set -euo pipefail

_repo_root() {
  if git rev-parse --show-toplevel 2>/dev/null; then
    return 0
  fi
  printf '%s' "$PWD"
}

_emit() {
  # $1 = severity tag, $2 = message
  printf '[tcs-git-helpers:git-setup] %s: %s\n' "$1" "$2"
}

ROOT="$(_repo_root)"
cd "$ROOT" 2>/dev/null || true

# Read the expected version from .claude-plugin/plugin.json so the detector
# stays in sync with the plugin's own version when minor/major bumps happen.
# Falls back to a literal if the manifest can't be read.
_read_plugin_version() {
  local manifest="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)}/.claude-plugin/plugin.json"
  if [ ! -f "$manifest" ]; then
    printf '0.0.0'
    return 0
  fi
  grep -E '"version"[[:space:]]*:' "$manifest" \
    | head -1 \
    | sed -E 's/.*"version"[[:space:]]*:[[:space:]]*"([^"]+)".*/\1/'
}
WANT_VERSION="v$(_read_plugin_version)"

# Version ordering, shared with the SessionStart drift hint (#221). Fail-open:
# without the lib, every mismatch reads as OUTDATED, as before.
_VERSION_LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)/scripts/lib/version.sh"
if [ -f "$_VERSION_LIB" ]; then
  # shellcheck disable=SC1090
  . "$_VERSION_LIB"
else
  _version_newer() { return 1; }
fi

# Most severe exit so far. The exit codes are NOT ordered by severity
# (ABORT=2 < CONFLICT=3 < WARN=4), so a numeric max let a later CONFLICT or
# WARN mask an ABORT (#181). Rank explicitly: ABORT > CONFLICT > WARN > OK.
STATUS=0
_severity_rank() {
  case "$1" in
    2) printf '3' ;;
    3) printf '2' ;;
    4) printf '1' ;;
    *) printf '0' ;;
  esac
}
_bump() {
  # $1 = candidate exit code; we keep the more severe one
  if [ "$(_severity_rank "$1")" -gt "$(_severity_rank "$STATUS")" ]; then
    STATUS="$1"
  fi
}

# --- 1. Husky --------------------------------------------------------------
if [ -d ".husky" ]; then
  # v8/v9 ships a .husky/_/ runtime; check for non-_ files too.
  _emit "ABORT" "Husky detected (.husky/ directory present)."
  _emit "REF"   "See plugins/tcs-git-helpers/references/migrating-from-husky.md"
  _bump 2
fi

if [ -f "package.json" ]; then
  # v8/v9: "husky" key OR "prepare":"husky install"
  # v4:    "husky": {"hooks": {…}}
  if grep -qE '"husky"[[:space:]]*:' package.json; then
    _emit "ABORT" "Husky detected (package.json \"husky\" key)."
    _emit "REF"   "See plugins/tcs-git-helpers/references/migrating-from-husky.md"
    _bump 2
  elif grep -qE '"prepare"[[:space:]]*:[[:space:]]*"husky' package.json; then
    _emit "ABORT" "Husky detected (package.json \"prepare\":\"husky install\")."
    _emit "REF"   "See plugins/tcs-git-helpers/references/migrating-from-husky.md"
    _bump 2
  fi

  # simple-git-hooks: "simple-git-hooks" key
  if grep -qE '"simple-git-hooks"[[:space:]]*:' package.json; then
    _emit "ABORT" "simple-git-hooks detected (package.json key)."
    _emit "REF"   "See plugins/tcs-git-helpers/references/migrating-from-husky.md"
    _bump 2
  fi
fi

# --- 2. lefthook -----------------------------------------------------------
for f in lefthook.yml lefthook.yaml .lefthook.yml; do
  if [ -f "$f" ]; then
    _emit "ABORT" "lefthook detected ($f)."
    _emit "REF"   "See plugins/tcs-git-helpers/references/migrating-from-husky.md"
    _bump 2
    break
  fi
done

# --- 3. pre-commit (Python framework) -------------------------------------
PCF=""
[ -f ".pre-commit-config.yaml" ] && PCF=".pre-commit-config.yaml"
[ -z "$PCF" ] && [ -f ".pre-commit-config.yml" ] && PCF=".pre-commit-config.yml"
if [ -n "$PCF" ]; then
  _emit "ABORT" "pre-commit framework detected ($PCF)."
  _emit "REF"   "See plugins/tcs-git-helpers/references/migrating-from-husky.md"
  _bump 2
fi

# --- 4. Custom core.hooksPath (≠ .githooks) -------------------------------
HOOKS_PATH="$(git config --get core.hooksPath 2>/dev/null || true)"
if [ -n "$HOOKS_PATH" ] && [ "$HOOKS_PATH" != ".githooks" ]; then
  # Normalize: VS Code (and other tools) may set hooksPath to the absolute
  # path of git's own default hooks directory (e.g. /repo/.git/hooks), which
  # is functionally equivalent to unset. Detect this by canonicalizing both
  # HOOKS_PATH and <repo-root>/.git/hooks via python3 realpath (bash 3.2-safe;
  # avoids GNU coreutils dep; python3 is ubiquitous on macOS/Linux).
  # The same canonicalisation also accepts any spelling of the repo's own
  # .githooks (absolute, ./.githooks, via a symlink) as equivalent to the
  # relative '.githooks' that install_files.sh writes (#181). The cwd is $ROOT
  # here, which is where git resolves a relative hooksPath from.
  if command -v python3 >/dev/null 2>&1; then
    _resolved_hooks="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$HOOKS_PATH" 2>/dev/null || true)"
    _git_default_hooks="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$ROOT/.git/hooks" 2>/dev/null || true)"
    _own_githooks="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$ROOT/.githooks" 2>/dev/null || true)"
    if [ -n "$_resolved_hooks" ] && [ "$_resolved_hooks" = "$_git_default_hooks" ]; then
      _emit "INFO" "custom hooksPath resolves to git default (.git/hooks); treating as default-equivalent"
      HOOKS_PATH=""
    elif [ -n "$_resolved_hooks" ] && [ "$_resolved_hooks" = "$_own_githooks" ]; then
      _emit "INFO" "core.hooksPath '$HOOKS_PATH' resolves to this repo's .githooks; treating as '.githooks' (setup rewrites it to the relative form)"
      HOOKS_PATH=""
    fi
    unset _resolved_hooks _git_default_hooks _own_githooks
  fi
  if [ -n "$HOOKS_PATH" ]; then
    _emit "ABORT" "core.hooksPath is set to '$HOOKS_PATH' (not '.githooks')."
    _emit "REF"   "See plugins/tcs-git-helpers/references/migrating-from-husky.md"
    _bump 2
  fi
fi

# --- 5. Existing .githooks/ marker check ----------------------------------
# Ignore a .githooks/ that holds nothing but the skill's own .setup.lock (or is
# otherwise empty). Step 1 of the workflow (lock.sh acquire) runs `mkdir -p
# .githooks` and writes .githooks/.setup.lock BEFORE this detector runs, so on a
# fresh repo .githooks/ always exists with just the lock file. Treating that as
# an existing-install conflict false-positives every first-time setup.
_githooks_has_real_content=""
if [ -d ".githooks" ]; then
  for _entry in .githooks/* .githooks/.[!.]* .githooks/..?*; do
    [ -e "$_entry" ] || continue
    case "$_entry" in
      */.setup.lock) continue ;;
    esac
    _githooks_has_real_content="yes"
    break
  done
fi
if [ -n "$_githooks_has_real_content" ]; then
  # Look for the version banner on line 1-3 of any standard hook file.
  # Accept both `v<semver>` (canonical, install_files.sh from v2.2.2 onward)
  # and bare `<semver>` (legacy banners written by v2.0.0..v2.2.1 installs).
  # Comparison below normalizes the leading v? before equality.
  marker_line=""
  for h in .githooks/pre-commit .githooks/commit-msg .githooks/pre-push .githooks/post-merge .githooks/post-checkout; do
    if [ -f "$h" ]; then
      marker_line="$(head -3 "$h" 2>/dev/null | grep -E '^#[[:space:]]*tcs-git-helpers:[[:space:]]*v?[0-9]' | head -1 || true)"
      [ -n "$marker_line" ] && break
    fi
  done

  if [ -z "$marker_line" ]; then
    # Existing .githooks/ without marker → CONFLICT (per-file diff prompt).
    _emit "CONFLICT" "Existing .githooks/ found with no tcs-git-helpers version marker."
    _emit "INFO"     "Skill will switch to per-file diff mode; no overwrite without confirmation."
    _bump 3
  else
    # Extract raw banner value, then normalize by stripping whitespace and a
    # single leading 'v'. WANT_VERSION carries the 'v' prefix for display, so
    # we strip it on both sides to compare like-for-like.
    found_version_raw="${marker_line##*:}"
    found_version_raw="$(printf '%s' "$found_version_raw" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
    found_version_norm="${found_version_raw#v}"
    want_version_norm="${WANT_VERSION#v}"
    if [ "$found_version_norm" = "$want_version_norm" ]; then
      _emit "OK" "Existing .githooks/ already at matching version $WANT_VERSION (up to date)."
      # status stays 0 (or whatever was set by other checks)
    elif _version_newer "$found_version_norm" "$want_version_norm"; then
      # The plugin is the stale side; --update would downgrade the hooks (#221).
      _emit "NEWER" "Existing .githooks/ at $found_version_raw is newer than this plugin ($WANT_VERSION); update the tcs-git-helpers plugin instead of running --update."
      _bump 3
    else
      _emit "OUTDATED" "Existing .githooks/ at $found_version_raw (does not match expected $WANT_VERSION); update mode recommended."
      _bump 3
    fi
  fi
fi
unset _githooks_has_real_content _entry 2>/dev/null || true

# --- 6. Non-.sample files in .git/hooks/ ----------------------------------
if [ -d ".git/hooks" ]; then
  non_sample=""
  for f in .git/hooks/*; do
    [ -e "$f" ] || continue
    case "$f" in
      *.sample) continue ;;
    esac
    if [ -f "$f" ]; then
      non_sample="$non_sample $f"
    fi
  done
  if [ -n "$non_sample" ]; then
    _emit "WARN" "Non-.sample hook files in .git/hooks/ (won't fire under core.hooksPath but will linger):${non_sample}"
    _bump 4
  fi
fi

# --- 7. Submodules ---------------------------------------------------------
if [ -f ".gitmodules" ]; then
  _emit "INFO" "Submodules detected (.gitmodules present); setup does NOT recurse into them."
  while IFS= read -r line; do
    case "$line" in
      *"path = "*)
        sub="${line##*path = }"
        _emit "INFO" "  submodule: $sub"
        ;;
    esac
  done < .gitmodules
  # Submodules alone aren't a hard-warn; only bump if user wants explicit warn.
fi

exit "$STATUS"

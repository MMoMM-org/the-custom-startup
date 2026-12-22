#!/usr/bin/env bash
# scripts/lib/cleanup_hint.sh — the next step for removing stale-merged branches
#
# /tcs-git-helpers:git-audit --cleanup refuses to run while the repo's hook
# bundle marker differs from the one this plugin ships (git_status_audit.py
# _drift_gate). A hint that only says "run git-audit --cleanup" then sends the
# user into that refusal (#341). cleanup_hint names the step that has to come
# first, using the same comparison as the gate.
#
# Requires: drift_check.sh (drift_check_hook_bundle), sourced by the caller or
# found next to this file. Bash 3.2: no [[ =~ ]], no arithmetic on non-digits.
#
# cleanup_hint <repo_top> <plugin_root>
#   Prints one line, always ending in "run /tcs-git-helpers:git-audit --cleanup":
#     hooks current        → run /tcs-git-helpers:git-audit --cleanup
#     hooks older          → update the hooks first (/tcs-git-helpers:git-setup --update), then …
#     hooks newer          → update the tcs-git-helpers plugin first (/plugin, then /reload-plugins), then …
#     hooks not installed  → install the hooks first (/tcs-git-helpers:git-setup), then …
#   Fails open to the bare hint when the plugin's marker cannot be read.
#   Exit code: 0 always.

if ! command -v drift_check_hook_bundle >/dev/null 2>&1; then
  # shellcheck source=./drift_check.sh disable=SC1091
  . "$(dirname "${BASH_SOURCE[0]}")/drift_check.sh" 2>/dev/null || true
fi

_CLEANUP_CMD="run /tcs-git-helpers:git-audit --cleanup"

# True when hook bundle marker $1 (e.g. h17) is newer than $2 (h16). Anything
# not of the form h<digits> is not newer — the git-setup advice applies.
_bundle_marker_newer() {
  local a="${1#h}" b="${2#h}"
  case "$1" in h[0-9]*) ;; *) return 1 ;; esac
  case "$2" in h[0-9]*) ;; *) return 1 ;; esac
  case "$a$b" in *[!0-9]*) return 1 ;; esac
  [ "$((10#$a))" -gt "$((10#$b))" ]
}

cleanup_hint() {
  local repo_top="$1" plugin_root="$2" want state have
  want="$(head -n 1 "$plugin_root/templates/githooks/tcs-git-helpers-version" 2>/dev/null \
    | LC_ALL=C tr -d '[:space:]')" || want=""
  if [ -z "$want" ] || [ -z "$repo_top" ] \
     || ! command -v drift_check_hook_bundle >/dev/null 2>&1; then
    printf '%s\n' "$_CLEANUP_CMD"
    return 0
  fi
  state="$(drift_check_hook_bundle "$repo_top" "$want")" || state="OK"
  case "$state" in
    MISSING)
      printf 'install the hooks first (/tcs-git-helpers:git-setup), then %s\n' "$_CLEANUP_CMD" ;;
    DRIFT:*)
      have="${state#DRIFT:}"
      if _bundle_marker_newer "$have" "$want"; then
        printf 'update the tcs-git-helpers plugin first (/plugin, then /reload-plugins), then %s\n' \
          "$_CLEANUP_CMD"
      else
        printf 'update the hooks first (/tcs-git-helpers:git-setup --update), then %s\n' \
          "$_CLEANUP_CMD"
      fi ;;
    *)
      printf '%s\n' "$_CLEANUP_CMD" ;;
  esac
  return 0
}

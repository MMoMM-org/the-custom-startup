#!/usr/bin/env bash
# scripts/nudge-hook.sh — PostToolUse:Bash success-only soft nudges
#
# Fires advisory nudges after key git/gh operations succeed, as a PostToolUse
# additionalContext envelope on stdout (the channel the model reads; #395).
# Never blocks (always exit 0). Pure bash — ZERO git or gh invocations.
#
# Spec refs:
#   - PRD §Feature M9 (AC1-AC7) — trigger map + suppression rules
#   - SDD §Building Block View — nudge-hook component
#   - PRD OQ9  — 60s same-nudge dedup per repo
#   - PRD OQ10 — exit_status field availability + fallback
#
# Constraints (CON-1, CON-9):
#   - bash 3.2 macOS-compat (no declare -A, no mapfile, no ${var,,})
#   - POSIX ERE only: [[:space:]]+ for whitespace, ([^[:alnum:]_]|$) for a
#     trailing word boundary. NEVER \s/\b (PCRE) and NEVER the BSD-only
#     [[:<:]]/[[:>:]] — glibc rejects those, [[ =~ ]] returns 2, and the
#     nudge silently never fires. See scripts/lib/pattern_match.sh.
#   - NO git, NO gh subprocess invocations
#   - JSON stdin parsed with bash regex (NOT jq) for hot-path performance.
#     jq was replaced to meet the ≤50ms p99 budget (deviation D1 resolved).
#
# Repo-hash strategy — Option A (no git call):
#   lib/cache.sh's _repo_hash() calls `git rev-parse --show-toplevel`
#   when invoked with no argument. To keep this hook git-free, we pass
#   $CLAUDE_PROJECT_DIR directly to _repo_hash() as its first argument;
#   the function accepts a path arg and hashes it without shelling to git.
#   $CLAUDE_PROJECT_DIR is always populated in Claude Code hook contexts
#   (per docs/ai/external/claude/hooks.md L55).
#
# Tie-break: at most ONE rule fires per invocation. The trigger map is
# evaluated top-to-bottom (verify-base first); the first match wins and
# we exit immediately after emitting. This is both predictable and cheap.

set -uo pipefail
# NOT set -e: pattern-match functions return 1 on no-match, which would
# abort the script under -e. Same rationale as block-bad-git-ops.sh.

# ---------------------------------------------------------------------------
# Read hook envelope (stdin JSON) — bash regex parsing (fail-open)
# ---------------------------------------------------------------------------
#
# We parse stdin with bash [[ =~ ]] rather than jq to avoid 3 subprocess
# forks (~30ms). The JSON emitted by Claude Code hooks is compact and
# machine-generated; the patterns below are robust for that canonical form.
# Fail-open: if a regex does not match, we leave the variable empty and
# proceed (suppress the nudge or fire without exit-status check).

INPUT=$(cat)

# Extract tool_name
TOOL=""
if [[ "$INPUT" =~ \"tool_name\"[[:space:]]*:[[:space:]]*\"([^\"]*)\" ]]; then
  TOOL="${BASH_REMATCH[1]}"
fi
[ "$TOOL" = "Bash" ] || exit 0

# Extract tool_input.command — match through the tool_input block
# W1 fix: single alternation [^"]|\\\" is a superset of [^"]*; the second
# branch was dead (POSIX ERE leftmost-wins). BASH_REMATCH[1] handles both
# plain and escaped-quote cases correctly.
CMD=""
if [[ "$INPUT" =~ \"command\"[[:space:]]*:[[:space:]]*\"(([^\"]|\\\")*)\" ]]; then
  CMD="${BASH_REMATCH[1]}"
fi
[ -z "$CMD" ] && exit 0

# ---------------------------------------------------------------------------
# Exit-status suppression (PRD M9 AC6, PRD OQ10)
# ---------------------------------------------------------------------------
#
# Probe several field names; the exact name is unconfirmed at write-time
# (PRD OQ10). If the field is found AND non-zero → suppress nudge.
# If the field is missing entirely → fire anyway (per OQ10 fallback).

EXIT_STATUS=""
# Try exit_status top-level first (most common)
if [[ "$INPUT" =~ \"exit_status\"[[:space:]]*:[[:space:]]*([0-9]+) ]]; then
  EXIT_STATUS="${BASH_REMATCH[1]}"
# Then try tool_response.exit_code
elif [[ "$INPUT" =~ \"exit_code\"[[:space:]]*:[[:space:]]*([0-9]+) ]]; then
  EXIT_STATUS="${BASH_REMATCH[1]}"
fi
# W3 fix: bare "status" field dropped — a tool_response.status with an HTTP
# 200 code would match and suppress the nudge, inverting OQ10 fail-open.
# The three arms above cover all known authoritatively-named exit-code fields.
# Missing field → fire anyway (OQ10 fail-open).

if [ -n "$EXIT_STATUS" ] && [ "$EXIT_STATUS" != "0" ]; then
  exit 0  # failed command — suppress nudge (M9 AC6)
fi

# ---------------------------------------------------------------------------
# Source libs
# ---------------------------------------------------------------------------

_LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/lib" && pwd)" || exit 0
# shellcheck source=./lib/pattern_match.sh disable=SC1091
. "$_LIB_DIR/pattern_match.sh"
# shellcheck source=./lib/cache.sh disable=SC1091
. "$_LIB_DIR/cache.sh"

# ---------------------------------------------------------------------------
# Repo-hash derivation (Option A — no git call)
# ---------------------------------------------------------------------------
#
# Pass $CLAUDE_PROJECT_DIR directly to _repo_hash so it hashes the path
# string without invoking `git rev-parse`. Falls back to $HOME if the env
# var is unset (edge-case in tests without CLAUDE_PROJECT_DIR).

_REPO_DIR="${CLAUDE_PROJECT_DIR:-${HOME}}"
_REPO_HASH=$(_repo_hash "$_REPO_DIR" 2>/dev/null || echo "unknown")
# _cache_dir fails only outside a git repository, where there is no repo cache
# to dedup against. Suppress the nudge rather than writing sentinels somewhere
# nothing will ever read them.
_CACHE_DIR=$(_cache_dir 2>/dev/null) || exit 0

# ---------------------------------------------------------------------------
# Dedup helper
# ---------------------------------------------------------------------------
#
# _check_and_update_dedup <rule_key>
#   Returns 0 if the nudge should fire (either no prior sentinel or sentinel
#   is older than 60 seconds). As a side-effect, writes/refreshes the sentinel.
#   Returns 1 if the nudge was already fired within the last 60 seconds.
#
# Sentinel file: ${_CACHE_DIR}/<repo-hash>-nudge-<rule_key>
# Content: unix epoch (seconds) of last fire.

_check_and_update_dedup() {
  local rule="$1"
  local sentinel="${_CACHE_DIR}/${_REPO_HASH}-nudge-${rule}"
  local now
  now=$(date +%s)

  if [ -f "$sentinel" ]; then
    local last
    last=$(cat "$sentinel" 2>/dev/null || echo "0")
    # Validate: must be all digits.
    case "$last" in
      ''|*[!0-9]*) last=0 ;;
    esac
    if [ $((now - last)) -lt 60 ]; then
      return 1  # within 60s window — suppress (M9 AC7)
    fi
  fi

  # Write (or refresh) sentinel — create parent dir if needed.
  mkdir -p "$_CACHE_DIR" 2>/dev/null || true
  printf '%s\n' "$now" > "$sentinel" 2>/dev/null || true
  return 0
}

# ---------------------------------------------------------------------------
# Nudge emitter
# ---------------------------------------------------------------------------
#
# _emit_nudge <rule_key> <text> [<ref_doc>]
#   Checks dedup, then prints the nudge as a PostToolUse additionalContext
#   envelope on stdout if the dedup window has passed. Nothing goes to stderr:
#   Claude Code does not show the stderr of an exit-0 PostToolUse hook to the
#   model, so a nudge written there is never read (#395).
#   If <ref_doc> is empty or omitted, no reference suffix is appended.
#   PRD M9 AC3 (gh pr merge) now cites stale-branch-cleanup.md (T5.5 spec compliance fix).
#
#   The text is JSON-escaped in bash, no external process: _json_escape from
#   lib/cache.sh covers backslash, quote, newline, CR and tab; any control
#   character left after that becomes a space, because a raw one makes the
#   envelope invalid JSON and the plugin root path is interpolated. LC_ALL=C
#   keeps [[:cntrl:]] to ASCII: in a Latin-1 locale it would also match bytes
#   0x80-0x9F and cut the UTF-8 dash in the text apart.

_emit_nudge() {
  local rule="$1"
  local text="$2"
  local ref_doc="${3:-}"
  local plugin_root="${CLAUDE_PLUGIN_ROOT:-}"
  local message

  _check_and_update_dedup "$rule" || return 0

  message="tcs-git-helpers: $text"
  if [ -n "$ref_doc" ]; then
    if [ -n "$plugin_root" ]; then
      message="$message — see $plugin_root/references/$ref_doc"
    else
      message="$message — see references/$ref_doc"
    fi
  fi

  message=$(_json_escape "$message")
  local LC_ALL=C
  message=${message//[[:cntrl:]]/ }
  printf '{"hookSpecificOutput":{"hookEventName":"PostToolUse","additionalContext":"%s"}}\n' \
    "$message"
  return 0
}

# ---------------------------------------------------------------------------
# Trigger map (PRD §Feature M9, 5 rules, first-match wins)
# ---------------------------------------------------------------------------
#
# Patterns use POSIX ERE only (_match_clauses from lib/pattern_match.sh).
# $CMD is clausified once and each pattern is matched per clause, so compound
# forms like `cd foo && git checkout -b x` are caught without tokenization,
# while a git-op literal quoted inside another command's argument — or sitting
# in a heredoc body — does not fire a spurious nudge (issue #23).
#
# Rule ordering (tie-break comment):
#   verify-base is checked before verify-pr-title because `git push -u` and
#   `git checkout -b` could theoretically appear in the same compound
#   command; the new-branch signal is higher priority (user just created a
#   branch — verify base is the most urgent nudge). All other rules are
#   mutually exclusive in practice.

_CMD_CLAUSES="$(_clausify "$CMD")"

# AC1: git checkout -b <name> | git switch -c <name>
if _match_clauses "$_CMD_CLAUSES" "$_GIT_CMD"'(checkout[[:space:]]+-b|switch[[:space:]]+-c)[[:space:]]+[^[:space:]]+'; then
  _emit_nudge "verify-base" \
    "new branch — verify the base is up-to-date before working" \
    "branch-lifecycle.md"
  exit 0
fi

# AC2a: gh pr create
# S1 fix: ([[:space:]]|$) instead of [[:>:]] — avoids matching gh pr create-draft
# (hypothetical non-standard subcommand); [[:>:]] matches before any non-word char
# including '-', which would be a false positive.
if _match_clauses "$_CMD_CLAUSES" 'gh[[:space:]]+pr[[:space:]]+create([[:space:]]|$)'; then
  _emit_nudge "verify-pr-title" \
    "confirm the PR title matches Conventional Commits (squash-merge implication)" \
    "pr-vs-commit-messages.md"
  exit 0
fi

# AC2b: git push -u <remote> <branch>  (first push — new PR signal)
if _match_clauses "$_CMD_CLAUSES" "$_GIT_CMD"'push[[:space:]]+(.*[[:space:]]+)?-u[[:space:]]+[^[:space:]]+[[:space:]]+[^[:space:]]+'; then
  _emit_nudge "verify-pr-title" \
    "confirm the PR title matches Conventional Commits (squash-merge implication)" \
    "pr-vs-commit-messages.md"
  exit 0
fi

# AC3: gh pr merge — cleanup-after-merge nudge with stale-branch-cleanup.md ref
# S1 fix: ([[:space:]]|$) instead of [[:>:]] — avoids matching gh pr merge-queue.
if _match_clauses "$_CMD_CLAUSES" 'gh[[:space:]]+pr[[:space:]]+merge([[:space:]]|$)'; then
  # #341: git-audit --cleanup refuses while the hook bundle is out of date,
  # so the hint names that update first. Loaded here only, fail-open.
  _cleanup_step="run /tcs-git-helpers:git-audit --cleanup"
  # shellcheck source=./lib/cleanup_hint.sh disable=SC1091
  if . "$_LIB_DIR/cleanup_hint.sh" 2>/dev/null; then
    _cleanup_step="$(cleanup_hint "$(git rev-parse --show-toplevel 2>/dev/null || true)" \
      "$_LIB_DIR/../..")" || _cleanup_step="run /tcs-git-helpers:git-audit --cleanup"
  fi
  _emit_nudge "cleanup-after-merge" \
    "PR merged — ${_cleanup_step} to surface stale branches" \
    "stale-branch-cleanup.md"
  exit 0
fi

# AC4: git rebase (any variant)
if _match_clauses "$_CMD_CLAUSES" "$_GIT_CMD"'rebase([^[:alnum:]_]|$)'; then
  _emit_nudge "verify-history" \
    "rebase complete — verify history with git log --oneline -10" \
    "rebase-vs-merge.md"
  exit 0
fi

# AC5: git stash pop
if _match_clauses "$_CMD_CLAUSES" "$_GIT_CMD"'stash[[:space:]]+pop([^[:alnum:]_]|$)'; then
  _emit_nudge "verify-orig-cleanup" \
    "stash pop — verify .orig file cleanup" \
    "working-tree-hygiene.md"
  exit 0
fi

# No rule matched — silent exit (AC6 unrecognized command path).
exit 0

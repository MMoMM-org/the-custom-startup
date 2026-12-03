#!/bin/bash
#
# The Custom Startup — Statusline Shared Library
#
# Sourced by all statusline scripts. Provides:
#   - Color constants
#   - TOML parser
#   - Unified config loading (global + per-repo)
#   - Cache helpers
#   - Plan data (token limits + cost thresholds)
#
# Usage: source "$(dirname "${BASH_SOURCE[0]}")/statusline-lib.sh"

# Guard against double-sourcing
[[ "${_TCS_STATUSLINE_LIB_LOADED:-}" == "1" ]] && return 0
readonly _TCS_STATUSLINE_LIB_LOADED=1

# ==============================================================================
# Colors
# ==============================================================================

readonly TCS_COLOR_DEFAULT="\033[38;2;250;250;250m"
readonly TCS_COLOR_MUTED="\033[38;2;96;96;96m"
readonly TCS_COLOR_SUCCESS="\033[0;32m"
readonly TCS_COLOR_WARNING="\033[0;33m"
readonly TCS_COLOR_DANGER="\033[0;31m"
readonly TCS_COLOR_CYAN="\033[0;36m"
readonly TCS_COLOR_BRIGHT_GREEN="\033[1;32m"
readonly TCS_STYLE_DIM="\033[2m"
readonly TCS_STYLE_RESET="\033[0m"

# Shorter aliases for use in output formatters
GREEN="$TCS_COLOR_SUCCESS"
YELLOW="$TCS_COLOR_WARNING"
RED="$TCS_COLOR_DANGER"
CYAN="$TCS_COLOR_CYAN"
DIM="$TCS_STYLE_DIM"
RESET="$TCS_STYLE_RESET"

# ==============================================================================
# Logging (used by configurator and scripts alike)
# ==============================================================================

tcs_info()    { printf "${TCS_STYLE_DIM}→${TCS_STYLE_RESET} %s\n" "$*"; }
tcs_warn()    { printf "${TCS_COLOR_WARNING}!${TCS_STYLE_RESET} %s\n" "$*" >&2; }
tcs_error()   { printf "${TCS_COLOR_DANGER}✗${TCS_STYLE_RESET} %s\n" "$*" >&2; }
tcs_success() { printf "${TCS_COLOR_SUCCESS}✓${TCS_STYLE_RESET} %s\n" "$*"; }
tcs_header()  { printf "\n${TCS_COLOR_BRIGHT_GREEN}── %s${TCS_STYLE_RESET}\n" "$*"; }
tcs_ask()     { printf "${TCS_COLOR_CYAN}?${TCS_STYLE_RESET} %s " "$*"; }

# ==============================================================================
# Plan data
# ==============================================================================

# Token limits per 5h billing window (inputTokens + outputTokens, no cache reads)
# Pro limit calibrated from measurement: 9388 tokens = 33% → 28,450 limit.
# Max 5x / Max 20x extrapolated proportionally (unverified).
# Using case functions instead of declare -A for bash 3.2 compatibility.
_tcs_plan_token_limit() {
  case "${1:-pro}" in
    max20x) echo 142500 ;;
    max5x)  echo 57000  ;;
    api)    echo 28450  ;;
    *)      echo 28450  ;;  # pro + unknown → calibrated default
  esac
}

# Cost thresholds per session (warn / danger in USD)
_tcs_plan_cost_warn() {
  case "${1:-pro}" in
    max20x) echo 10.00 ;;
    max5x)  echo 5.00  ;;
    api)    echo 2.00  ;;
    *)      echo 1.50  ;;  # pro
  esac
}

_tcs_plan_cost_danger() {
  case "${1:-pro}" in
    max20x) echo 30.00 ;;
    max5x)  echo 15.00 ;;
    api)    echo 10.00 ;;
    *)      echo 5.00  ;;  # pro
  esac
}

# ==============================================================================
# TOML parser
# ==============================================================================

# tcs_toml_get <file> <key> [section]
# Returns the value of a key, optionally scoped to a section.
# Strips quotes and inline comments.
tcs_toml_get() {
  local file="$1" key="$2" section="${3:-}"
  [[ ! -f "$file" ]] && return 1

  local in_section=""

  while IFS= read -r line || [[ -n "$line" ]]; do
    # Skip blank lines and comments
    [[ -z "$line" || "$line" =~ ^[[:space:]]*# ]] && continue

    # Section header
    if [[ "$line" =~ ^\[([a-zA-Z0-9_.]+)\] ]]; then
      in_section="${BASH_REMATCH[1]}"
      continue
    fi

    # Key = value
    if [[ "$line" =~ ^[[:space:]]*([a-zA-Z_][a-zA-Z0-9_]*)[[:space:]]*=[[:space:]]*(.+)$ ]]; then
      local k="${BASH_REMATCH[1]}" v="${BASH_REMATCH[2]}"

      local scope_match=0
      [[ -z "$section" && -z "$in_section" ]] && scope_match=1
      [[ -n "$section" && "$in_section" == "$section" ]] && scope_match=1

      if [[ "$scope_match" == "1" && "$k" == "$key" ]]; then
        v="${v%%#*}"                       # strip inline comment
        v="${v%"${v##*[![:space:]]}"}"     # rtrim
        v="${v#\"}" v="${v%\"}"            # strip quotes
        echo "$v"
        return 0
      fi
    fi
  done < "$file"
  return 1
}

# ==============================================================================
# Config paths
# ==============================================================================

readonly TCS_GLOBAL_CONFIG_DIR="$HOME/.config/the-custom-startup"
readonly TCS_GLOBAL_CONFIG_FILE="$TCS_GLOBAL_CONFIG_DIR/statusline.toml"
readonly TCS_CLAUDE_SETTINGS="$HOME/.claude/settings.json"

# Find per-repo config by walking up from current dir
tcs_find_repo_config() {
  local dir
  dir=$(pwd)
  while [[ "$dir" != "/" ]]; do
    if [[ -f "$dir/.claude/statusline.toml" ]]; then
      echo "$dir/.claude/statusline.toml"
      return 0
    fi
    dir="$(dirname "$dir")"
  done
  return 1
}

# ==============================================================================
# Config defaults
# ==============================================================================

tcs_cfg_plan="pro"
tcs_cfg_fallback_plan="pro"
tcs_cfg_budget_mode="cost"          # "cost" | "token" — which bar to show
tcs_cfg_token_limit=""              # resolved after load
tcs_cfg_token_limit_manual=""       # explicit TOML override
tcs_cfg_cost_warn=""                # resolved after load
tcs_cfg_cost_danger=""              # resolved after load

tcs_cfg_context_warn=70
tcs_cfg_context_danger=90
tcs_cfg_budget_warn=70
tcs_cfg_budget_danger=90

tcs_cfg_ccusage_cache_ttl=60
tcs_cfg_git_cache_ttl=15
tcs_cfg_usage_cache_ttl=300         # OAuth usage API: response TTL and failure backoff

tcs_cfg_show_budget_bar=true
tcs_cfg_show_context_bar=true
tcs_cfg_show_duration=true
tcs_cfg_show_git=true
tcs_cfg_show_remote_url=true
tcs_cfg_show_extra_usage=false      # opt-in: the only segment that leaves the machine

# Standard statusline format (placeholder-based)
tcs_cfg_format="<path> <branch>  <model>  <context>  <session>  <help>"

# ==============================================================================
# Config loading
# ==============================================================================

# Load a single config file into tcs_cfg_* variables
_tcs_load_config_file() {
  local file="$1"
  [[ ! -f "$file" ]] && return

  local v
  v=$(tcs_toml_get "$file" "plan")               && tcs_cfg_plan="$v"
  v=$(tcs_toml_get "$file" "fallback_plan")      && tcs_cfg_fallback_plan="$v"
  v=$(tcs_toml_get "$file" "budget_mode")        && tcs_cfg_budget_mode="$v"
  v=$(tcs_toml_get "$file" "token_limit")        && tcs_cfg_token_limit_manual="$v"
  v=$(tcs_toml_get "$file" "ccusage_cache_ttl")  && tcs_cfg_ccusage_cache_ttl="$v"
  v=$(tcs_toml_get "$file" "git_cache_ttl")      && tcs_cfg_git_cache_ttl="$v"
  v=$(tcs_toml_get "$file" "usage_cache_ttl")    && tcs_cfg_usage_cache_ttl="$v"
  v=$(tcs_toml_get "$file" "show_budget_bar")    && tcs_cfg_show_budget_bar="$v"
  v=$(tcs_toml_get "$file" "show_extra_usage")   && tcs_cfg_show_extra_usage="$v"
  v=$(tcs_toml_get "$file" "show_context_bar")   && tcs_cfg_show_context_bar="$v"
  v=$(tcs_toml_get "$file" "show_duration")      && tcs_cfg_show_duration="$v"
  v=$(tcs_toml_get "$file" "show_git")           && tcs_cfg_show_git="$v"
  v=$(tcs_toml_get "$file" "show_remote_url")    && tcs_cfg_show_remote_url="$v"
  v=$(tcs_toml_get "$file" "format")             && tcs_cfg_format="$v"

  v=$(tcs_toml_get "$file" "warn"   "thresholds.context") && tcs_cfg_context_warn="$v"
  v=$(tcs_toml_get "$file" "danger" "thresholds.context") && tcs_cfg_context_danger="$v"
  v=$(tcs_toml_get "$file" "warn"   "thresholds.budget")  && tcs_cfg_budget_warn="$v"
  v=$(tcs_toml_get "$file" "danger" "thresholds.budget")  && tcs_cfg_budget_danger="$v"

  # Legacy compat: thresholds.cost and thresholds.token map to thresholds.budget
  v=$(tcs_toml_get "$file" "warn"   "thresholds.cost")    && tcs_cfg_budget_warn="$v"
  v=$(tcs_toml_get "$file" "danger" "thresholds.cost")    && tcs_cfg_budget_danger="$v"
  v=$(tcs_toml_get "$file" "warn"   "thresholds.token")   && tcs_cfg_budget_warn="$v"
  v=$(tcs_toml_get "$file" "danger" "thresholds.token")   && tcs_cfg_budget_danger="$v"

  # Explicit cost threshold overrides
  v=$(tcs_toml_get "$file" "warn"   "thresholds.cost") && tcs_cfg_cost_warn="$v"
  v=$(tcs_toml_get "$file" "danger" "thresholds.cost") && tcs_cfg_cost_danger="$v"
}

# Load global config, then per-repo overlay
tcs_load_config() {
  _tcs_load_config_file "$TCS_GLOBAL_CONFIG_FILE"

  local repo_config
  repo_config=$(tcs_find_repo_config 2>/dev/null) && \
    _tcs_load_config_file "$repo_config"

  # Resolve effective plan (auto-detect falls back to fallback_plan)
  local effective_plan="$tcs_cfg_plan"
  if [[ "$effective_plan" == "auto" ]]; then
    effective_plan=$(_tcs_detect_plan)
  fi

  # Resolve token limit: manual override → plan default
  if [[ -n "$tcs_cfg_token_limit_manual" ]]; then
    tcs_cfg_token_limit="$tcs_cfg_token_limit_manual"
  else
    tcs_cfg_token_limit="$(_tcs_plan_token_limit "$effective_plan")"
  fi

  # Resolve cost thresholds: explicit → plan default
  [[ -z "$tcs_cfg_cost_warn" ]]   && tcs_cfg_cost_warn="$(_tcs_plan_cost_warn "$effective_plan")"
  [[ -z "$tcs_cfg_cost_danger" ]] && tcs_cfg_cost_danger="$(_tcs_plan_cost_danger "$effective_plan")"

  # Housekeeping: remove stale /tmp cache files (throttled to once per day)
  tcs_cleanup_tmp_cache
}

_tcs_detect_plan() {
  if [[ -f "$TCS_CLAUDE_SETTINGS" ]] && command -v jq &>/dev/null; then
    local plan_info
    plan_info=$(jq -r '.subscription.plan // .plan // empty' "$TCS_CLAUDE_SETTINGS" 2>/dev/null)
    case "$plan_info" in
      *max*20*|*20x*) echo "max20x"; return ;;
      *max*5*|*5x*)   echo "max5x";  return ;;
      *pro*)          echo "pro";    return ;;
      *api*)          echo "api";    return ;;
    esac
  fi
  echo "$tcs_cfg_fallback_plan"
}

# ==============================================================================
# Portable value helpers
# ==============================================================================
#
# Both helpers exist to keep a fallback from being *appended* to output a failing
# command has already written. `x=$(cmd || echo 0)` concatenates in exactly that
# case, and both conversions below have a partial-output failure mode:
#
#   - `printf '%.0f'` parses through strtod and therefore honours LC_NUMERIC. In
#     a comma-decimal locale (de, fr, es, it, nl) it stops at the ".", prints
#     "23" for 23.5, warns, and exits 1 — so `|| echo 0` produced "230".
#   - GNU `stat -f` means "file system status", not "format". It does not fail;
#     it prints a filesystem report to stdout, which then lands in front of the
#     fallback and breaks the arithmetic consuming it.
#
# Each helper writes exactly one token and assigns whole values, never chaining
# a fallback inside the same command substitution.

# Round a decimal to the nearest integer, identically under any LC_NUMERIC.
# Prints the rounded value; prints a bare "0" and returns 1 for unusable input.
# Usage: tcs_round_int <value>
tcs_round_int() {
  local value="${1:-}" rounded
  rounded=$(LC_ALL=C awk -v v="$value" 'BEGIN {
    if (v ~ /^[ \t]*[-+]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][-+]?[0-9]+)?[ \t]*$/) {
      printf "%.0f", v
      exit 0
    }
    exit 1
  }') || { printf '0'; return 1; }
  printf '%s' "$rounded"
}

# Which stat dialect this machine speaks, resolved once per shell. The probe
# runs against "." so it cannot be misled by a missing file, and asks the GNU
# form first because that is the one with no clean failure mode. Resolving it
# here rather than inside the function matters: tcs_file_mtime is called from a
# command substitution, so anything it memoised would die with the subshell and
# the probe would run on every single lookup.
if stat -c %Y . > /dev/null 2>&1; then
  _TCS_STAT_MTIME_FLAG='-c%Y'   # GNU coreutils
else
  _TCS_STAT_MTIME_FLAG='-f%m'   # BSD / macOS
fi

# Modification time of a file in epoch seconds, on both stat dialects.
# Prints the timestamp; prints a bare "0" and returns 1 when unavailable.
# Usage: tcs_file_mtime <path>
tcs_file_mtime() {
  local file="${1:-}" mtime
  mtime=$(stat "$_TCS_STAT_MTIME_FLAG" "$file" 2>/dev/null) || { printf '0'; return 1; }
  [[ "$mtime" =~ ^[0-9]+$ ]] || { printf '0'; return 1; }
  printf '%s' "$mtime"
}

# ==============================================================================
# Cache directory
# ==============================================================================
#
# Caches used to be loose files directly in /tmp, named from a cksum of the repo
# path — a predictable name in a world-writable directory, which anyone sharing
# the machine can pre-create as a symlink and have the statusline write through.
#
# They now live in a per-uid directory created mode 700. When that directory
# cannot be trusted — it is a symlink, or owned by someone else — caching is
# switched off rather than redirected somewhere else.

# Print the cache directory, creating it if needed.
# Returns 1 and prints nothing when no trustworthy directory is available;
# callers must then run uncached rather than fall back to a guessed path.
tcs_cache_dir() {
  local base dir
  base="${XDG_RUNTIME_DIR:-${TMPDIR:-/tmp}}"
  while [ "$base" != "/" ] && [ "${base%/}" != "$base" ]; do base="${base%/}"; done
  dir="${base}/tcs-statusline-$(id -u)"

  mkdir -m 700 -p "$dir" 2>/dev/null
  [ -d "$dir" ] || return 1
  [ -L "$dir" ] && return 1
  [ -O "$dir" ] || return 1
  chmod 700 "$dir" 2>/dev/null

  printf '%s' "$dir"
}

# ==============================================================================
# Cache helpers
# ==============================================================================

tcs_cache_is_stale() {
  local file="$1" max_age="$2"
  [[ ! -f "$file" ]] && return 0
  local mtime
  mtime=$(tcs_file_mtime "$file") || mtime=0
  [[ $(( $(date +%s) - mtime )) -gt "$max_age" ]]
}

tcs_cache_key() {
  echo "$1" | cksum | cut -d' ' -f1
}

# Remove /tmp cache files older than 14 days — throttled to once per day.
tcs_cleanup_tmp_cache() {
  local dir stamp
  dir=$(tcs_cache_dir) || return 0
  stamp="${dir}/cleanup-stamp"
  tcs_cache_is_stale "$stamp" 86400 || return 0
  # Scoped to the directory we own — the old glob swept all of /tmp.
  find "$dir" -maxdepth 1 -type f -mtime +14 -delete 2>/dev/null || true
  touch "$stamp"
}

# ==============================================================================
# Shared formatters
# ==============================================================================

# Block bar: always exactly 10 cells, █ filled / ░ empty, coloured by percentage.
#
# The bar is built by appending whole characters rather than `printf %Ns | tr`:
# `tr` maps byte to byte, and █ is three bytes (e2 96 88), so that form emitted a
# run of bare e2 bytes — invalid UTF-8 that renders as replacement glyphs.
#
# The drawn value is clamped to 0..100 while the caller keeps reporting the true
# percentage. rate_limits.spend_limit is documented as able to exceed 100, and an
# unclamped value drew a wider bar and broke the fixed-width layout around it.
#
# Accepts a fractional percentage: rate_limits reports floats.
#
# Usage: tcs_block_bar <pct> <warn_pct> <danger_pct>
tcs_block_bar() {
  local pct warn danger
  pct=$(tcs_round_int "${1:-0}")    || pct=0
  warn=$(tcs_round_int "${2:-70}")  || warn=70
  danger=$(tcs_round_int "${3:-90}") || danger=90

  local color="$GREEN"
  [[ "$pct" -ge "$warn" ]]   && color="$YELLOW"
  [[ "$pct" -ge "$danger" ]] && color="$RED"

  local drawn="$pct"
  [[ "$drawn" -lt 0   ]] && drawn=0
  [[ "$drawn" -gt 100 ]] && drawn=100

  local filled=$(( drawn / 10 ))
  local empty=$(( 10 - filled ))
  local bar="" i
  for (( i = 0; i < filled; i++ )); do bar+='█'; done
  for (( i = 0; i < empty;  i++ )); do bar+='░'; done
  printf '%b%s%b' "$color" "$bar" "$RESET"
}

# Context use as a percent of the auto-compact point (spec 027, ADR-2).
#
# The resolver lives in one place, the Python provider; this only runs the copy
# the configurator installs next to this lib and keeps the first field of its
# "<percent> <source>" answer. Prints an integer (may exceed 100), or nothing
# when the copy or python3 is missing or the provider cannot tell — e.g. right
# after /compact, when current_usage is null. Callers then fall back to the
# payload's used_percentage. Never writes to stderr.
#
# Usage: tcs_context_status "<statusline payload json>"
tcs_context_status() {
  local lib_path="${BASH_SOURCE[0]}" lib_dir provider out pct
  lib_dir="${lib_path%/*}"
  [[ "$lib_dir" == "$lib_path" ]] && lib_dir="."
  provider="${lib_dir}/the-custom-startup-context-status.py"
  [[ -f "$provider" ]] || return 0
  command -v python3 > /dev/null 2>&1 || return 0
  out=$(printf '%s' "${1:-}" | python3 "$provider" --statusline --format percent 2>/dev/null) || return 0
  pct="${out%% *}"
  [[ "$pct" =~ ^[0-9]+$ ]] || return 0
  printf '%s' "$pct"
}

# Duration: ms → human-readable
tcs_format_duration() {
  local ms="$1"
  [[ -z "$ms" || "$ms" == "null" || "$ms" -eq 0 ]] && return
  local total_s=$(( ms / 1000 ))
  local h=$(( total_s / 3600 ))
  local m=$(( (total_s % 3600) / 60 ))
  local s=$(( total_s % 60 ))
  if   [[ "$h" -gt 0 && "$m" -gt 0 ]]; then echo "${h}h ${m}m"
  elif [[ "$h" -gt 0 ]];               then echo "${h}h"
  elif [[ "$m" -gt 0 ]];               then echo "${m}m ${s}s"
  else                                       echo "${s}s"
  fi
}

# Decimal comparison: returns 0 if $1 >= $2
tcs_decimal_gte() {
  awk -v a="$1" -v b="$2" 'BEGIN { exit !(a >= b) }'
}

# ==============================================================================
# Shared data loaders
# ==============================================================================

# Load git info into TCS_GIT_* variables (cached)
# Sets: TCS_GIT_BRANCH, TCS_GIT_STAGED, TCS_GIT_MODIFIED, TCS_GIT_REMOTEURL
tcs_load_git_info() {
  TCS_GIT_BRANCH="" TCS_GIT_STAGED=0 TCS_GIT_MODIFIED=0 TCS_GIT_REMOTEURL=""

  [[ "$tcs_cfg_show_git" != "true" ]] && return

  local dir="${1:-$(pwd)}"
  local cache_dir cache_file
  cache_dir=$(tcs_cache_dir) || cache_dir=""
  cache_file="${cache_dir:+${cache_dir}/git-$(tcs_cache_key "$dir")}"

  if tcs_cache_is_stale "$cache_file" "$tcs_cfg_git_cache_ttl"; then
    if git -C "$dir" rev-parse --git-dir > /dev/null 2>&1; then
      local branch staged modified remote repo_name osc_link=""

      branch=$(git -C "$dir" branch --show-current 2>/dev/null || echo "HEAD")
      staged=$(git -C "$dir" diff --cached --numstat 2>/dev/null | wc -l | tr -d ' ')
      modified=$(git -C "$dir" diff --numstat 2>/dev/null | wc -l | tr -d ' ')

      remote=$(git -C "$dir" remote get-url origin 2>/dev/null \
        | sed 's/git@github.com:/https:\/\/github.com\//' \
        | sed 's/\.git$//' || echo "")
      repo_name=$(basename "$remote" 2>/dev/null || echo "")

      if [[ -n "$remote" && "$tcs_cfg_show_remote_url" == "true" ]]; then
        # OSC 8 hyperlink: \e]8;;URL\aTEXT\e]8;;\a
        osc_link=$(printf '\e]8;;%s\a%s\e]8;;\a' "$remote" "$repo_name")
      fi

      printf '%s|%s|%s|%s\n' "$branch" "$staged" "$modified" "$osc_link" > "$cache_file"
    else
      printf '|||' > "$cache_file"
    fi
  fi

  IFS='|' read -r TCS_GIT_BRANCH TCS_GIT_STAGED TCS_GIT_MODIFIED TCS_GIT_REMOTEURL \
    < "$cache_file"
}

# Load ccusage block data into TCS_BLOCK_* variables (cached)
# Sets: TCS_BLOCK_INPUT_TOKENS, TCS_BLOCK_OUTPUT_TOKENS, TCS_BLOCK_TOKENS,
#       TCS_BLOCK_COST, TCS_BLOCK_TIME_LEFT, TCS_BLOCK_TOKEN_PCT
tcs_load_ccusage() {
  TCS_BLOCK_INPUT_TOKENS=0 TCS_BLOCK_OUTPUT_TOKENS=0 TCS_BLOCK_TOKENS=0
  TCS_BLOCK_COST="0" TCS_BLOCK_TIME_LEFT="" TCS_BLOCK_TOKEN_PCT=0

  local dir="${1:-$(pwd)}"
  local cache_dir cache_file
  cache_dir=$(tcs_cache_dir) || cache_dir=""
  cache_file="${cache_dir:+${cache_dir}/ccusage-$(tcs_cache_key "$dir")}"
  # No trustworthy cache directory: skip the whole loader rather than write
  # somewhere unchecked. The bar simply does not render this cycle.
  [ -n "$cache_file" ] || return 0

  if tcs_cache_is_stale "$cache_file" "$tcs_cfg_ccusage_cache_ttl"; then
    local timeout_cmd=""
    command -v gtimeout > /dev/null 2>&1 && timeout_cmd="gtimeout 5"
    command -v timeout  > /dev/null 2>&1 && timeout_cmd="timeout 5"

    local blocks_json
    blocks_json=$($timeout_cmd bun x ccusage blocks --json 2>/dev/null || echo "")

    if [[ -n "$blocks_json" ]]; then
      local active
      active=$(echo "$blocks_json" | jq -r \
        '[.blocks[] | select(.isActive == true and .isGap == false)] | .[0]' 2>/dev/null)

      if [[ -n "$active" && "$active" != "null" ]]; then
        local in_tok out_tok cost remaining_mins
        in_tok=$(echo "$active"  | jq -r '.tokenCounts.inputTokens  // 0')
        out_tok=$(echo "$active" | jq -r '.tokenCounts.outputTokens // 0')
        cost=$(echo "$active"    | jq -r '.costUSD // 0')
        remaining_mins=$(echo "$active" | jq -r '.projection.remainingMinutes // empty')

        local time_left=""
        if [[ -n "$remaining_mins" && "$remaining_mins" != "null" ]]; then
          local m
          m=$(tcs_round_int "$remaining_mins") || m=0
          if [[ "$m" -ge 60 ]]; then
            time_left="$(( m / 60 ))h $(( m % 60 ))m left"
          else
            time_left="${m}m left"
          fi
        fi

        printf '%s|%s|%s|%s\n' \
          "$(( in_tok + out_tok ))" "$cost" "$time_left" "$in_tok" \
          > "$cache_file"
      fi
    fi

    # Write empty cache on failure to avoid hammering ccusage
    [[ ! -f "$cache_file" ]] && printf '0|0||0' > "$cache_file"
  fi

  local raw_in_tok
  IFS='|' read -r TCS_BLOCK_TOKENS TCS_BLOCK_COST TCS_BLOCK_TIME_LEFT raw_in_tok \
    < "$cache_file"

  # Token percentage vs plan limit
  TCS_BLOCK_TOKEN_PCT=0
  if [[ "${tcs_cfg_token_limit:-0}" -gt 0 && "${TCS_BLOCK_TOKENS:-0}" -gt 0 ]]; then
    TCS_BLOCK_TOKEN_PCT=$(( TCS_BLOCK_TOKENS * 100 / tcs_cfg_token_limit ))
    [[ "$TCS_BLOCK_TOKEN_PCT" -gt 100 ]] && TCS_BLOCK_TOKEN_PCT=100
  fi
}

# ==============================================================================
# Bounded execution
# ==============================================================================

# Run a command under a wall-clock ceiling, and return whatever it wrote.
#
# Stock macOS ships neither `timeout` nor `gtimeout`, and the one caller that
# needs this — the keychain lookup in _tcs_oauth_token — is exactly the command
# that can sit indefinitely waiting for someone to answer an access dialog. The
# statusline is rendered synchronously and the client waits on it, so an
# unbounded call there is a hung prompt, not a slow one.
#
# Usage: tcs_bounded <seconds> <command> [args...]
tcs_bounded() {
  local secs="${1:-2}"
  shift || return 1

  if command -v timeout > /dev/null 2>&1; then
    timeout "$secs" "$@" 2>/dev/null
    return $?
  fi
  if command -v gtimeout > /dev/null 2>&1; then
    gtimeout "$secs" "$@" 2>/dev/null
    return $?
  fi

  # No timeout(1): run the command in the background and kill it from a
  # watchdog. Waiting on both children is what keeps the kill from being
  # reported on stderr, which the statusline shares with the client.
  "$@" 2>/dev/null &
  local cmd_pid=$!
  ( sleep "$secs"; kill "$cmd_pid" ) > /dev/null 2>&1 &
  local watchdog_pid=$!
  wait "$cmd_pid" 2>/dev/null
  local rc=$?
  kill "$watchdog_pid" > /dev/null 2>&1
  wait "$watchdog_pid" 2>/dev/null
  return "$rc"
}

# ==============================================================================
# OAuth usage API — extra-usage credits (opt-in)
# ==============================================================================
#
# rate_limits in the statusline payload covers the 5-hour and 7-day windows and
# says nothing about credit consumption: the spend that accrues once a plan's
# included usage is exhausted and extra-usage credits take over. Nothing else
# reports it either — ccusage prices tokens at API list rates against a
# subscription profile, which is not the credit balance and reads reassuringly
# low while credits drain.
#
# This is the only part of the statusline that leaves the machine or reads a
# credential, so it does nothing unless show_extra_usage is set, and every path
# below returns early when it is not.
#
# The endpoint is undocumented. Every field is read behind a guard and the whole
# segment being absent is unremarkable, not an error worth reporting.

readonly TCS_USAGE_API_URL="https://api.anthropic.com/api/oauth/usage"

# Print an OAuth token, or nothing. Environment, then the credentials file,
# then the system keychain.
#
# Only ever called from the fetch path. A render served from cache resolves no
# credential at all — which is what keeps the macOS keychain dialog off the
# path every render takes.
_tcs_oauth_token() {
  local token="" blob=""

  token="${CLAUDE_CODE_OAUTH_TOKEN:-}"

  if [[ -z "$token" && -f "$HOME/.claude/.credentials.json" ]]; then
    token=$(jq -r '.claudeAiOauth.accessToken // empty' \
      "$HOME/.claude/.credentials.json" 2>/dev/null) || token=""
  fi

  if [[ -z "$token" ]] && command -v secret-tool > /dev/null 2>&1; then
    blob=$(tcs_bounded 2 secret-tool lookup service "Claude Code-credentials") || blob=""
    if [[ -n "$blob" ]]; then
      token=$(printf '%s' "$blob" \
        | jq -r '.claudeAiOauth.accessToken // empty' 2>/dev/null) || token=""
    fi
  fi

  if [[ -z "$token" ]] && command -v security > /dev/null 2>&1; then
    blob=$(tcs_bounded 2 security find-generic-password \
      -s "Claude Code-credentials" -w) || blob=""
    if [[ -n "$blob" ]]; then
      token=$(printf '%s' "$blob" \
        | jq -r '.claudeAiOauth.accessToken // empty' 2>/dev/null) || token=""
    fi
  fi

  [[ -n "$token" && "$token" != "null" ]] || return 1

  # The token is interpolated into a curl config file, where a quote or a
  # newline would open a directive of the writer's choosing — including one
  # that redirects the request or writes to disk. OAuth tokens are URL-safe
  # strings, so anything else is refused rather than escaped.
  case "$token" in
    *[!A-Za-z0-9._~+/=-]*) return 1 ;;
  esac

  printf '%s' "$token"
}

# Minor units → a displayable amount, identically under any LC_NUMERIC.
# The endpoint states its own exponent per amount rather than assuming cents.
# Prints nothing and returns 1 for an unusable value.
_tcs_minor_to_amount() {
  local minor="${1:-}" exponent="${2:-2}" amount
  amount=$(LC_ALL=C awk -v v="$minor" -v e="$exponent" 'BEGIN {
    if (v ~ /^[ \t]*[-+]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][-+]?[0-9]+)?[ \t]*$/ \
        && e ~ /^[0-9]+$/ && e <= 8) {
      printf "%.*f", e, v / (10 ^ e)
      exit 0
    }
    exit 1
  }') || return 1
  printf '%s' "$amount"
}

# Currency code → symbol. An unrecognised code is printed as itself rather than
# guessed at: showing the wrong currency is worse than showing an ugly one.
_tcs_currency_symbol() {
  case "${1:-}" in
    USD) printf '$' ;;
    EUR) printf '€' ;;
    GBP) printf '£' ;;
    JPY) printf '¥' ;;
    "")  printf '$' ;;
    *)   printf '%s ' "$1" ;;
  esac
}

# A cached response is usable only if it is small enough to have plausibly come
# from the endpoint and still carries the shape we read. This is what stops a
# truncated write, an error page or an HTML redirect from being rendered as a
# credit figure.
_tcs_usage_is_usable() {
  local file="$1" size
  [[ -f "$file" ]] || return 1
  size=$(wc -c < "$file" 2>/dev/null | tr -d '[:space:]') || return 1
  [[ "$size" =~ ^[0-9]+$ ]] || return 1
  [[ "$size" -le 1048576 ]] || return 1
  jq -e 'type == "object"
         and (has("spend") or has("extra_usage") or has("five_hour"))' \
    "$file" > /dev/null 2>&1
}

# Refresh the cached usage response. Writes the cache; prints nothing.
_tcs_usage_fetch() {
  local cache_file="$1" fail_marker="$2" lock_dir="$3"
  local token="" response="" lock_mtime

  # Negative cache: after a failure, back off for one TTL rather than paying
  # token resolution plus a curl timeout on every single render.
  tcs_cache_is_stale "$fail_marker" "$tcs_cfg_usage_cache_ttl" || return 0

  # Single-flight. Concurrent sessions share this cache and must not stampede
  # the endpoint the moment it expires. mkdir is the atomic primitive here; a
  # lock older than 30s is treated as abandoned. tcs_cache_is_stale cannot be
  # used for that check — it tests -f, and this is a directory.
  if ! mkdir "$lock_dir" 2>/dev/null; then
    lock_mtime=$(tcs_file_mtime "$lock_dir") || lock_mtime=0
    [[ $(( $(date +%s) - lock_mtime )) -gt 30 ]] || return 0
    rm -rf "$lock_dir" 2>/dev/null
    mkdir "$lock_dir" 2>/dev/null || return 0
  fi

  token=$(_tcs_oauth_token) || token=""

  if [[ -n "$token" ]]; then
    # The token reaches curl through a config file on stdin, never on argv,
    # where every process on the machine can read it out of the process list.
    response=$(printf 'header = "Authorization: Bearer %s"\n' "$token" \
      | curl -s --config - \
          --connect-timeout 2 --max-time 5 --max-filesize 1048576 \
          -H 'Accept: application/json' \
          -H 'anthropic-beta: oauth-2025-04-20' \
          "$TCS_USAGE_API_URL" 2>/dev/null) || response=""
  fi

  if [[ -n "$response" ]] && printf '%s' "$response" \
      | jq -e 'type == "object"
               and (has("spend") or has("extra_usage") or has("five_hour"))' \
        > /dev/null 2>&1; then
    # Replaced atomically, so a concurrent reader never sees a half-written
    # file — the check above would reject it, but only after a wasted parse.
    if printf '%s\n' "$response" > "${cache_file}.$$" 2>/dev/null; then
      chmod 600 "${cache_file}.$$" 2>/dev/null
      mv -f "${cache_file}.$$" "$cache_file" 2>/dev/null
    fi
    rm -f "${cache_file}.$$" "$fail_marker" 2>/dev/null
  else
    touch "$fail_marker" 2>/dev/null
  fi

  rmdir "$lock_dir" 2>/dev/null
}

# Load extra-usage credit consumption into TCS_EXTRA_* variables (cached).
# Sets: TCS_EXTRA_ENABLED, TCS_EXTRA_PCT, TCS_EXTRA_USED, TCS_EXTRA_LIMIT,
#       TCS_EXTRA_SYMBOL
#
# TCS_EXTRA_ENABLED stays false unless the account actually has extra usage
# switched on, so callers can render the segment on that alone.
#
# Two shapes carry the same figure and both are read, `spend` first:
#
#   spend.{enabled, percent, used.amount_minor, limit.amount_minor,
#          used.currency, used.exponent}
#   extra_usage.{is_enabled, utilization, used_credits, monthly_limit,
#                currency, decimal_places}
#
# `spend` is the better source and the reason this is not a straight port of the
# reference implementation, which reads only `extra_usage`. On a live account
# `extra_usage.utilization` came back **null** while `spend.percent` carried the
# real figure, and `spend` states currency and exponent per amount instead of
# leaving both to be assumed — that account bills in EUR, so a hardcoded `$` and
# a hardcoded divide-by-100 would each have been wrong.
tcs_load_extra_usage() {
  TCS_EXTRA_ENABLED=false TCS_EXTRA_PCT=0 TCS_EXTRA_USED="" TCS_EXTRA_LIMIT=""
  TCS_EXTRA_SYMBOL=""

  [[ "${tcs_cfg_show_extra_usage:-false}" == "true" ]] || return 0
  command -v jq   > /dev/null 2>&1 || return 0
  command -v curl > /dev/null 2>&1 || return 0

  local cache_dir cache_file fail_marker lock_dir usage=""

  # No trustworthy cache directory means no fetch at all. Uncached, this would
  # resolve a credential and cross the network on every render — the cost the
  # TTL and the negative cache exist to bound.
  cache_dir=$(tcs_cache_dir) || return 0
  cache_file="${cache_dir}/usage.json"
  fail_marker="${cache_dir}/usage-fail"
  lock_dir="${cache_dir}/usage.lock"

  if tcs_cache_is_stale "$cache_file" "$tcs_cfg_usage_cache_ttl" \
      || ! _tcs_usage_is_usable "$cache_file"; then
    _tcs_usage_fetch "$cache_file" "$fail_marker" "$lock_dir"
  fi

  # One read covers both outcomes: a cache just refreshed is fresh, and one left
  # behind by a failed refresh is served anyway — a credit figure a few hours
  # old is still the signal this exists for. The 24h ceiling is what stops a
  # revoked token or a retired endpoint from reporting last month's number
  # forever.
  if _tcs_usage_is_usable "$cache_file" \
      && ! tcs_cache_is_stale "$cache_file" 86400; then
    usage=$(cat "$cache_file" 2>/dev/null) || usage=""
  fi
  [[ -n "$usage" ]] || return 0

  # `enabled` is picked with an explicit null test rather than `//`, because in
  # jq `false // x` yields x — so a chain would let a disabled `spend` be
  # overridden by a stale `extra_usage.is_enabled`. The numeric fields are safe
  # in a `//` chain: only null and false are falsy there, so a real 0 survives.
  local extra
  extra=$(printf '%s' "$usage" | jq -r '[
      ((if (.spend.enabled)? != null then .spend.enabled
        else ((.extra_usage.is_enabled)? // false) end) | tostring),
      (((.spend.percent)?           // (.extra_usage.utilization)?    // 0)
        | tostring),
      (((.spend.used.amount_minor)? // (.extra_usage.used_credits)?   // 0)
        | tostring),
      (((.spend.limit.amount_minor)? // (.extra_usage.monthly_limit)? // 0)
        | tostring),
      (((.spend.used.currency)?     // (.extra_usage.currency)?       // "")
        | tostring),
      (((.spend.used.exponent)?     // (.extra_usage.decimal_places)? // 2)
        | tostring)
    ] | map(if . == "" or . == "null" then "-" else . end) | @tsv' 2>/dev/null) \
    || extra=""
  [[ -n "$extra" ]] || return 0

  local enabled pct used limit currency exponent
  IFS=$'\t' read -r enabled pct used limit currency exponent <<< "$extra"

  [[ "$enabled" == "true" ]] || return 0

  [[ "$currency" == "-" ]] && currency=""
  [[ "$exponent" == "-" ]] && exponent=2

  TCS_EXTRA_PCT=$(tcs_round_int "$pct") || TCS_EXTRA_PCT=0
  TCS_EXTRA_USED=$(_tcs_minor_to_amount "$used" "$exponent")
  TCS_EXTRA_SYMBOL=$(_tcs_currency_symbol "$currency")

  # A zero or missing limit is left empty so the caller can omit "/limit"
  # entirely — "€34.10/€0.00" would read as an exhausted budget.
  if [[ "$limit" != "0" && "$limit" != "-" ]]; then
    TCS_EXTRA_LIMIT=$(_tcs_minor_to_amount "$limit" "$exponent")
  fi

  TCS_EXTRA_ENABLED=true
}

#!/bin/bash
# scripts/block-bad-git-ops.sh — PreToolUse:Bash dispatcher
#
# Reads the PreToolUse:Bash hook envelope from stdin, regex-matches the
# tool_input.command against the 19 destructive / state-sensitive patterns
# from PRD §M7 + M1 (push-to-closed-PR) + M2 (branch-from-unfinished) +
# M3 (resume-squash-merged), and emits a single cascading-denial
# permissionDecision JSON to stdout when one or more rules fire.
#
# Spec refs:
#   - SDD §Implementation Examples — block-bad-git-ops dispatcher skeleton
#                                    (this file is a faithful adaptation,
#                                    with two intentional deviations
#                                    documented in the team-lead report)
#   - SDD §Runtime View Primary Flow — push-to-closed-PR sequence
#   - SDD §Quality Requirements — denial ≤15 lines (EC1); non-push p99 ≤80ms;
#                                 push p99 ≤5000ms with timeout
#   - PRD M1 / M2 / M3 / M7 / M12 acceptance criteria
#   - PRD EC2 — cascading denial (ALL matched rules in one response)
#
# Constraints (CON-1, CON-3, CON-4, CON-9):
#   - bash 3.2 macOS-compat (no `declare -A`, no `mapfile`, no `${var,,}`)
#   - POSIX ERE only: `[[:space:]]+` not `\s+`; `([^[:alnum:]_]|$)` for a
#     trailing word boundary — not `\b`, and not the BSD-only `[[:>:]]`
#   - No coreutils-timeout dep — gh fail-open relies on `_get_pr_state`'s
#     internal timeout (Phase 1 lib; degrades gracefully if `timeout(1)`
#     missing — see report finding)
#   - gh fail-open: any non-OPEN/CLOSED/MERGED/NO_PR state allows the push
#                   with stderr warning (CON-4)
#
# Field-of-fire deviations from SDD skeleton:
#   1. Drop `set -e` (kept `set -uo pipefail`): the dispatcher runs many
#      pattern matchers that intentionally return 1 on no-match. Under
#      `set -e`, the trailing test in `cmd1 && cmd2` would abort. We rely
#      on every helper returning 0 and the script reaching the aggregate
#      check at the bottom.
#   2. Lazy state init: SDD calls `_get_branch_state` upfront (which calls
#      `gh` via `_get_pr_state`). That breaks the ≤80ms p99 budget for
#      non-push patterns (CON-2 / Quality Requirements). We do a
#      lightweight inline `.git/*` bypass check at the top, and defer
#      `_get_branch_state` until an M1/M2 path actually fires.

set -uo pipefail

# ---------------------------------------------------------------------------
# Read hook envelope (stdin JSON) — fail-open on malformed input
# ---------------------------------------------------------------------------
#
# `|| true` on each jq pipeline keeps a malformed-stdin parse error from
# tripping the assignment's command-substitution exit status. Defense-in-
# depth on top of `set -uo pipefail` (we deliberately drop -e), and mirrors
# the T2.3 / T2.2 review-fix pattern (`fix(tcs-git-helpers): T2.3 jq
# fail-open on malformed stdin`). A non-zero hook exit would unconditionally
# block every Bash tool call — that's a fail-CLOSED bug, the opposite of
# what we want for a defensive matcher.

INPUT=$(cat)

# Fast path (spec 021 F7, ADR-6): every PATTERN_* needs `git` or `gh`, so a
# command containing neither cannot match. Test everything after the first
# `"command":"` through the END of the payload, never up to the next `"`: an
# escaped quote (`echo \"x\" && git reset --hard`) would end the value early and
# wave a destructive command through. Later fields (description, tool_use_id)
# only cost speed, never safety. No `"command":"` match (e.g. a space after the
# colon) leaves the whole payload, which falls through to the full path.
_cmd_tail="${INPUT#*\"command\":\"}"
case "$_cmd_tail" in *git*|*gh*) ;; *) exit 0 ;; esac

TOOL=$(printf '%s' "$INPUT" | jq -r '.tool_name // ""' 2>/dev/null || true)
[ "$TOOL" = "Bash" ] || exit 0

CMD=$(printf '%s' "$INPUT" | jq -r '.tool_input.command // ""' 2>/dev/null || true)
[ -z "$CMD" ] && exit 0

# ---------------------------------------------------------------------------
# Source libs (Phase 1 deliverables)
# ---------------------------------------------------------------------------

_LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/lib" && pwd)" || exit 0
# shellcheck source=./lib/git_state.sh disable=SC1091
. "$_LIB_DIR/git_state.sh"
# shellcheck source=./lib/pattern_match.sh disable=SC1091
. "$_LIB_DIR/pattern_match.sh"
# shellcheck source=./lib/cache.sh disable=SC1091
. "$_LIB_DIR/cache.sh"
# shellcheck source=./lib/audit_log.sh disable=SC1091
. "$_LIB_DIR/audit_log.sh"
# shellcheck source=./lib/override.sh disable=SC1091
. "$_LIB_DIR/override.sh"
# shellcheck source=./lib/merge_findings.sh disable=SC1091
. "$_LIB_DIR/merge_findings.sh"
# shellcheck source=./lib/sandbox_chain.sh disable=SC1091
. "$_LIB_DIR/sandbox_chain.sh"

# Hook identity. NOTE: not currently emitted into the audit JSONL because
# override.sh's internal `_audit_log` call only sets env_var/master and
# does not accept a hook= override (Phase 1 lib design). Surfaced as a
# finding to team-lead; if/when the lib gains a richer signature, this
# constant becomes a `_audit_log hook=$_HOOK_NAME …` argument here.
# shellcheck disable=SC2034  # reserved for richer audit (see comment)
_HOOK_NAME="block-bad-git-ops"

# ---------------------------------------------------------------------------
# Lightweight bypass check (no gh — performance-critical path)
# ---------------------------------------------------------------------------
#
# CON-7 / SDD §Hook Decision Matrix: skip ALL hook checks while a multi-step
# git operation is mid-flight. Direct `.git/*` file probes only — far cheaper
# than `_get_branch_state` (which also queries gh).

_check_bypass_state() {
  local git_dir bypass_msg=""
  git_dir=$(git -C "$PWD" rev-parse --git-dir 2>/dev/null) || return 1
  case "$git_dir" in
    /*) ;;
    *)  git_dir="$PWD/$git_dir" ;;
  esac

  if [ -d "$git_dir/rebase-merge" ] || [ -d "$git_dir/rebase-apply" ]; then
    bypass_msg="rebase-in-progress"
  elif [ -f "$git_dir/MERGE_HEAD" ]; then
    bypass_msg="merge-in-progress"
  elif [ -f "$git_dir/CHERRY_PICK_HEAD" ]; then
    bypass_msg="cherry-pick-in-progress"
  elif [ -f "$git_dir/BISECT_LOG" ]; then
    bypass_msg="bisect-in-progress"
  elif ! git -C "$PWD" symbolic-ref --quiet --short HEAD >/dev/null 2>&1; then
    bypass_msg="detached-HEAD"
  fi

  if [ -n "$bypass_msg" ]; then
    printf 'tcs-git-helpers: bypass: %s\n' "$bypass_msg" >&2
    return 0
  fi
  return 1
}

if _check_bypass_state; then
  exit 0
fi

# ---------------------------------------------------------------------------
# Cascading-denial accumulator + helpers
# ---------------------------------------------------------------------------

DENY_REASONS=()
_STATE_INITIALIZED=0

# Lazily populate BRANCH_NAME / BRANCH_STATE / BRANCH_AHEAD / PR_STATE etc.
# Only the M1 push and M2 branch-create paths need this; M7 destructive
# patterns and M3 resume-merged use cheaper helpers.
_ensure_branch_state() {
  if [ "${_STATE_INITIALIZED:-0}" = "1" ]; then
    return 0
  fi
  _get_branch_state 2>/dev/null || true
  _STATE_INITIALIZED=1
  return 0
}

# Override advice that is true for the rule that fired (spec 031, F2). In a
# sandboxed session a prefix keeps SANDBOX_CHAINED_GIT's command sandboxed, so
# its advice names when the override helps and what works instead.
_override_advice() {
  case "$1" in
    SANDBOX_CHAINED_GIT)
      printf '%s' "(a prefix keeps it sandboxed: use CLAUDE_ALLOW_SANDBOX_CHAINED_GIT=1 only if this session runs unsandboxed. Run the bare command alone from a shell already in the repo; from another dir push without -u, or put --no-track after -c <branch>)" ;;
    *)
      printf '%s' "(override: prefix the command with CLAUDE_ALLOW_${1}=1)" ;;
  esac
}

# The reference file under references/ that explains a rule (spec 031, F4).
# Prints nothing for a rule without its own reference.
_reference_for() {
  case "$1" in
    SANDBOX_*|HOOKSPATH_OVERRIDE)
      printf '%s' "sandbox-and-git-config.md" ;;
    FORCE_PUSH)
      printf '%s' "force-push-safety.md" ;;
    PUSH_TO_CLOSED_PR|RESUME_MERGED_BRANCH)
      printf '%s' "squash-merge-trap.md" ;;
    BRANCH_FROM_UNFINISHED)
      printf '%s' "branch-lifecycle.md" ;;
    RESET_HARD|CLEAN_FORCE|DESTRUCTIVE_*|STASH_DESTROY|REFLOG_EXPIRE|FORCE_BRANCH_DELETE|REMOTE_BRANCH_DELETE|NO_VERIFY)
      printf '%s' "destructive-ops.md" ;;
    MERGE_WITH_FINDINGS)
      printf '%s' "INDEX.md" ;;
  esac
}

# Append a denial reason to the cascading-denial accumulator. Always 0.
_record_deny() {
  local rule="$1" msg="$2" advice
  advice="$(_override_advice "$rule")"
  DENY_REASONS+=("[${rule}] ${msg} ${advice}")
  return 0
}

# Pattern-match dispatcher entry: if no override is set, accumulate the
# denial; if an override is set, override.sh consumes it (audit + sentinel)
# and we silently allow. ALWAYS returns 0 so set -e wouldn't abort even if
# the pattern dispatch chain were rewritten to use it.
#
# Several patterns can name one rule (`git restore --staged .` matches two
# DESTRUCTIVE_RESTORE patterns; `git checkout . && git checkout -- x` matches
# twice). The override is consumed once per command: a second consume inside
# the 5 s double-tap window is refused, which used to deny a command its
# override had just allowed. A rule already overridden in this invocation is
# therefore allowed again without consuming.
_OVERRIDDEN_RULES=" "
_maybe_deny() {
  local rule="$1" msg="$2"
  case "$_OVERRIDDEN_RULES" in *" $rule "*) return 0 ;; esac
  if _check_and_consume_override "$rule"; then
    _OVERRIDDEN_RULES="${_OVERRIDDEN_RULES}${rule} "
    return 0
  fi
  _record_deny "$rule" "$msg"
  return 0
}

# Variant for git config core.hooksPath: allowed silently when the
# /tcs-git-helpers:git-setup skill has set the sentinel env-var; otherwise
# fall through to standard override / deny semantics.
_maybe_check_setup_sentinel() {
  local rule="$1" msg="$2"
  if [ "${TCS_GIT_HELPERS_SETUP_ACTIVE:-0}" = "1" ]; then
    return 0
  fi
  if _check_and_consume_override "$rule"; then
    return 0
  fi
  _record_deny "$rule" "$msg"
  return 0
}

# Emit the final cascading-denial JSON to stdout. Uses jq when available
# for safe escaping; falls back to manual escape otherwise.
_emit_permission_decision_deny() {
  local n=${#DENY_REASONS[@]} i body
  body="tcs-git-helpers DENIED: ${n} rule(s) matched — compliant forms: /tcs-git-helpers:git"
  for ((i = 0; i < n; i++)); do
    body="${body}"$'\n'"  - ${DENY_REASONS[$i]}"
  done
  local plugin_root="${CLAUDE_PLUGIN_ROOT:-tcs-git-helpers}"
  # The matched rules' own references, each once, first-matched first; the
  # three defaults only when none of them has one (spec 031, F4).
  local rule ref refs="" seen=" "
  for ((i = 0; i < n; i++)); do
    rule="${DENY_REASONS[$i]#\[}"
    rule="${rule%%\]*}"
    ref="$(_reference_for "$rule")"
    [ -n "$ref" ] || continue
    case "$seen" in *" $ref "*) continue ;; esac
    seen="${seen}${ref} "
    refs="${refs:+${refs}, }${plugin_root}/references/${ref}"
  done
  if [ -z "$refs" ]; then
    refs="${plugin_root}/references/destructive-ops.md, ${plugin_root}/references/force-push-safety.md, ${plugin_root}/references/sandbox-and-git-config.md"
  fi
  body="${body}"$'\n'"References: ${refs}"
  body="${body}"$'\n'"Master override: CLAUDE_ALLOW_GIT_BAD_OPS=1 (loud warn; granular preferred)"

  # #42 near-miss hint: an override token is present in the command but was not
  # applied — almost always because it sits mid-command instead of first.
  # A leading cd keeps SANDBOX_CHAINED_GIT's command chained, so its hint
  # must not call that form fine (spec 031, F2).
  if [[ "${CMD:-}" =~ CLAUDE_ALLOW_[A-Z_]+=1 ]]; then
    local sandbox_chained=0
    for ((i = 0; i < n; i++)); do
      case "${DENY_REASONS[$i]}" in "[SANDBOX_CHAINED_GIT]"*) sandbox_chained=1 ;; esac
    done
    if [ "$sandbox_chained" -eq 1 ]; then
      body="${body}"$'\n'"⚠ Override token present but not applied — put CLAUDE_ALLOW_<RULE>=1 as the command's first token, not mid-command; for SANDBOX_CHAINED_GIT, in a sandboxed session neither a prefix nor a leading cd works for this command: run it alone."
    else
      body="${body}"$'\n'"⚠ Override token present but not applied — put CLAUDE_ALLOW_<RULE>=1 as the command's first token (a leading 'cd <path> &&' is fine), not mid-command."
    fi
  fi

  # Cap at 15 lines per SDD §Quality Requirements / EC1.
  body=$(printf '%s\n' "$body" | head -n 15)

  if command -v jq >/dev/null 2>&1; then
    printf '%s' "$body" | jq -Rsc '
      {hookSpecificOutput:
        {hookEventName:"PreToolUse",
         permissionDecision:"deny",
         permissionDecisionReason:.}}'
    return 0
  fi

  # Fallback: hand-escape JSON string. Order matters: backslashes first.
  local esc="${body//\\/\\\\}"
  esc="${esc//\"/\\\"}"
  esc="${esc//$'\n'/\\n}"
  esc="${esc//$'\r'/\\r}"
  esc="${esc//$'\t'/\\t}"
  printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"%s"}}\n' "$esc"
  return 0
}

# ---------------------------------------------------------------------------
# M1 helper: _is_ahead_of_merged — 4-path ancestor check (ADR-1 / ADR-8)
# ---------------------------------------------------------------------------
#
# Determines whether the current HEAD has diverged past a known merged SHA
# (e.g., the merge_commit recorded in the PR-state cache from T1.1).
#
# Arguments: <branch> <merged_sha>
#   <branch>     — informational; not used by git calls (HEAD is the test subject)
#   <merged_sha> — SHA of the commit at which the PR was merged into the base branch
#
# Return values (per SDD §Interface Specifications):
#   0 — HEAD is strictly ahead of merged_sha (allow push; emits ADR-8 stderr note)
#   1 — deny: HEAD == merged_sha (ghost-branch), merged_sha not ancestor, or
#             merged_sha absent from local object store (conservative fallback)
#   2 — SHA argument was empty; caller treats this as deny
#
# Constraints:
#   - bash 3.2 / CON-1: no associative arrays, no ${var,,}, no mapfile
#   - Only uses: git rev-parse HEAD, git merge-base --is-ancestor, string compare
#   - ADR-1: git merge-base --is-ancestor is the canonical ancestor test
#   - ADR-8: stderr note wording is locked; do NOT paraphrase
#   - Stdout: NEVER written — would corrupt the permissionDecision JSON caller emits
_is_ahead_of_merged() {
  local merged_sha="$2"

  if [ -z "$merged_sha" ]; then
    return 2
  fi

  local head_sha
  head_sha=$(git -C "$PWD" rev-parse HEAD 2>/dev/null) || return 1

  if [ "$head_sha" = "$merged_sha" ]; then
    return 1
  fi

  if git -C "$PWD" merge-base --is-ancestor "$merged_sha" HEAD 2>/dev/null; then
    printf 'tcs-git-helpers: PR was merged; HEAD is ahead by new commits. A new PR will be required for this push.\n' >&2
    return 0
  fi

  return 1
}

# ---------------------------------------------------------------------------
# M1: push-to-closed-PR — gh fail-open, 60s cache (CON-4)
# ---------------------------------------------------------------------------

_check_push_to_closed_pr() {
  local rule="PUSH_TO_CLOSED_PR"
  local branch state pr_out number

  _ensure_branch_state
  branch="${BRANCH_NAME:-}"
  if [ -z "$branch" ] || [ "$branch" = "<detached>" ]; then
    return 0
  fi

  # Try the 60s push-state cache before going to gh.
  # _read_pr_state_cache emits two stdout lines when merge_commit is cached:
  #   line 1 — state (MERGED/CLOSED/OPEN/etc.)
  #   line 2 — merge_commit SHA (only present when cached)
  # Extract line 1 for the case dispatch; line 2 for the ahead-check.
  local _raw merged_sha
  _raw=$(_read_pr_state_cache "$branch" 2>/dev/null) || _raw=""
  state=$(printf '%s\n' "$_raw" | sed -n '1p')
  merged_sha=$(printf '%s\n' "$_raw" | sed -n '2p')

  if [ -z "$state" ]; then
    # _get_branch_state already populated PR_STATE via _get_pr_state.
    # Reuse that to avoid a second gh call.
    if [ -n "${PR_STATE:-}" ] && [ "${PR_STATE}" != "UNKNOWN" ]; then
      state="$PR_STATE"
      number="${PR_NUMBER:-0}"
    else
      if ! command -v gh >/dev/null 2>&1; then
        printf 'tcs-git-helpers: gh missing — push allowed (fail-open)\n' >&2
        return 0
      fi
      pr_out=$(_get_pr_state "$branch" 2>/dev/null)
      state=$(printf '%s\n' "$pr_out" | sed -n '1p')
      number=$(printf '%s\n' "$pr_out" | sed -n '2p')
      [ -z "$state" ] && state="UNKNOWN"
      [ -z "$number" ] && number=0
    fi
    _write_pr_state_cache "$branch" "$state" "$number" 2>/dev/null || true
  fi

  case "$state" in
    CLOSED|MERGED)
      # M1: attempt ahead-check before override or deny (ADR-8).
      # Resolve merge_commit SHA if not already cached.
      if [ -z "$merged_sha" ] && [ "$state" = "MERGED" ]; then
        if command -v gh >/dev/null 2>&1; then
          merged_sha=$(gh pr view "$branch" \
            --json mergeCommit \
            --jq '.mergeCommit.oid // empty' 2>/dev/null) || merged_sha=""
          if [ -n "$merged_sha" ]; then
            # Preserve any existing pr_number on this entry — _write_pr_state_cache
            # replaces .branch_state[$branch] wholesale, so passing "0" here would
            # silently drop the `number` field a prior write captured (the typical
            # cache-hit reentry into this branch hits exactly that condition).
            local _existing_number=0
            local _pr_state_file
            _pr_state_file="$(_pr_state_path 2>/dev/null)" || _pr_state_file=""
            if [ -n "$_pr_state_file" ] && [ -r "$_pr_state_file" ] \
                && command -v jq >/dev/null 2>&1; then
              _existing_number=$(jq -r --arg b "$branch" \
                '.branch_state[$b].number // 0' \
                "$_pr_state_file" 2>/dev/null) || _existing_number=0
            fi
            _write_pr_state_cache "$branch" "$state" "$_existing_number" "$merged_sha" \
              2>/dev/null || true
          fi
        fi
      fi

      # Ahead-check: return 0 (allow) when HEAD has new commits past the merge.
      # _is_ahead_of_merged emits the ADR-8 stderr note on return 0.
      # Return 2 (empty SHA) or 1 (not-ahead) → fall through to override/deny.
      if _is_ahead_of_merged "$branch" "$merged_sha"; then
        return 0
      fi

      # Not ahead, or SHA unavailable — fall through to override then deny.
      if _check_and_consume_override "$rule"; then
        return 0
      fi
      _record_deny "$rule" \
        "PR for branch '${branch}' is ${state}. See ${CLAUDE_PLUGIN_ROOT:-tcs-git-helpers}/references/squash-merge-trap.md"
      ;;
    UNKNOWN)
      printf 'tcs-git-helpers: gh state UNKNOWN — push allowed (fail-open)\n' >&2
      ;;
    OPEN|DRAFT|NO_PR|*)
      :
      ;;
  esac
  return 0
}

# ---------------------------------------------------------------------------
# M2: branch-from-unfinished-work guard
# ---------------------------------------------------------------------------

_check_branch_creation_from_unfinished() {
  local rule="BRANCH_FROM_UNFINISHED"
  local default conditions="" ahead

  _ensure_branch_state
  default=$(_detect_default_branch 2>/dev/null) || default="main"

  # M2 Rule 6: branching off the default branch (clean tree) is the desired
  # pattern. Allow silently.
  if [ "${BRANCH_NAME:-}" = "$default" ] && [ "${BRANCH_STATE:-}" != "dirty" ]; then
    return 0
  fi

  # Compute ahead count vs origin/<default> directly. The lib's BRANCH_AHEAD
  # is computed against `@{u}` (upstream), which is unset for never-pushed
  # branches — and M2 spec is "ahead of origin/<default>", not "ahead of
  # upstream". Fall through to 0 if origin/<default> is missing locally.
  ahead=$(git -C "$PWD" rev-list --count "origin/${default}..HEAD" 2>/dev/null) || ahead=0
  case "$ahead" in
    ''|*[!0-9]*) ahead=0 ;;
  esac

  if [ "${BRANCH_STATE:-}" = "dirty" ]; then
    conditions="${conditions}working tree dirty; "
  fi
  if [ "$ahead" -gt 0 ] && [ "${PR_STATE:-}" = "NO_PR" ]; then
    conditions="${conditions}branch '${BRANCH_NAME:-?}' is ${ahead} commit(s) ahead of origin/${default} with no PR; "
  fi

  if [ -z "$conditions" ]; then
    return 0
  fi

  if _check_and_consume_override "$rule"; then
    return 0
  fi
  _record_deny "$rule" "Refuse to create new branch: ${conditions}"
  return 0
}

# ---------------------------------------------------------------------------
# M3: resume squash-merged branch (cherry primary + ancestor cross-check)
# ---------------------------------------------------------------------------

_check_resume_squash_merged() {
  local rule="RESUME_MERGED_BRANCH"
  local target="" default

  # Re-extract the target branch from the clause that matched, in its
  # normalised form: raw $CMD would hide the target behind `git -C <dir>`
  # (#171). Groups: 1 = anchor, 2 = checkout|switch, 3 = target.
  local clause
  clause="$(_matching_normalized_clause "$PATTERN_BRANCH_RESUME")"
  if [[ "$clause" =~ $PATTERN_BRANCH_RESUME ]]; then
    target="${BASH_REMATCH[3]}"
  fi
  [ -z "$target" ] && return 0

  default=$(_detect_default_branch 2>/dev/null) || default="main"
  if [ "$target" = "$default" ]; then
    return 0
  fi

  # Branch must exist locally for `git cherry`/`merge-base` to evaluate;
  # if not (typo, remote-only ref), let git itself report the error.
  if ! git -C "$PWD" rev-parse --verify --quiet "$target" >/dev/null 2>&1; then
    return 0
  fi

  # _is_branch_dangerously_merged: 0 → DANGEROUS (squash-merged orphan);
  # 1 → safe (merge-commit ancestor or unmerged); 2 → git error → bail.
  if _is_branch_dangerously_merged "$target" "$default" 2>/dev/null; then
    if _check_and_consume_override "$rule"; then
      return 0
    fi
    _record_deny "$rule" \
      "Branch '${target}' was squash-merged. See ${CLAUDE_PLUGIN_ROOT:-tcs-git-helpers}/references/squash-merge-trap.md"
  fi
  return 0
}

# ---------------------------------------------------------------------------
# Stateful rules run in the repository `git -C <dir>` names (#171)
# ---------------------------------------------------------------------------
#
# The three stateful handlers read state from $PWD -- directly, through
# git_state.sh and cache.sh, and through `gh`, which resolves the repository
# from its working directory. Once `git -C <dir> push` matches at all, checking
# $PWD would judge the wrong repository: a closed PR or dirty tree HERE would
# deny a push or branch THERE. One `cd` covers every state source.
# The `cd X && git …` form still checks $PWD, as it always has.

# _matching_normalized_clause <pattern>
#   The normalised form of the first clause of _CMD_CLAUSES that matches.
_matching_normalized_clause() {
  local clause norm
  while IFS= read -r clause; do
    _normalize_git_clause_into "$clause"
    norm="$_GIT_NORM"
    if _match_command "$norm" "$1"; then
      printf '%s' "$norm"
      return 0
    fi
  done <<< "$_CMD_CLAUSES"
  return 1
}

# _clause_target_dir <pattern>
#   The `git -C` directory of the first clause whose normalised form matches
#   <pattern>; empty when that clause has no -C. Raw clauses precede their
#   normalised copies in _CMD_CLAUSES, so the -C path is read from the raw one.
_clause_target_dir() {
  local clause
  while IFS= read -r clause; do
    _normalize_git_clause_into "$clause"
    if _match_command "$_GIT_NORM" "$1"; then
      _git_dash_c_dir "$clause"
      return 0
    fi
  done <<< "$_CMD_CLAUSES"
}

# _enter_git_target_dir <pattern> / _leave_git_target_dir
#   Bracket a stateful handler so it runs with $PWD at the matching clause's
#   `git -C` directory (relative to $PWD). No -C: nothing changes. A directory
#   that cannot be entered returns 1, so the handler is skipped -- fail open,
#   git itself reports the bad -C path. Same shell, so DENY_REASONS survives.
#   Branch state is cached per invocation and is invalidated on both sides.
#   Called directly from the dispatch table (not through a "$handler"
#   indirection) so shellcheck can still see every handler being used.
_GIT_TARGET_HOME=""
_enter_git_target_dir() {
  local dir
  _GIT_TARGET_HOME="$PWD"
  dir="$(_clause_target_dir "$1")"
  [ -z "$dir" ] && return 0
  case "$dir" in
    /*) ;;
    *) dir="$_GIT_TARGET_HOME/$dir" ;;
  esac
  cd "$dir" 2>/dev/null || return 1
  _STATE_INITIALIZED=0
  return 0
}
_leave_git_target_dir() {
  if [ -n "$_GIT_TARGET_HOME" ] && [ "$PWD" != "$_GIT_TARGET_HOME" ]; then
    cd "$_GIT_TARGET_HOME" 2>/dev/null || true
    _STATE_INITIALIZED=0
  fi
  return 0
}

# ---------------------------------------------------------------------------
# MERGE_WITH_FINDINGS: a PR merge while review findings are open (#292)
# ---------------------------------------------------------------------------
#
# Claude merged MMoMM-org/obsidian-dynbedded#50 25 s after CodeQL had posted
# two review threads; every check was green. This rule asks GitHub what is
# still open on the PR (scripts/lib/merge_findings.sh) and denies the merge
# while anything is. gh runs only when a merge clause matched; every lookup
# fails open.

# _merge_target
#   Finds the first merge clause and sets _MF_CLAUSE, _MF_API (1 for the
#   `gh api … PUT` form) and _MF_DIR: the directory of the last `cd <dir>`
#   clause before it, else $PWD. gh resolves a PR selector -- and the current
#   branch when there is none -- from its working directory, so
#   `cd ~/other && gh pr merge 5` must not look up #5 of this repository.
_merge_target() {
  local clause dir="$PWD" d
  _MF_CLAUSE="" _MF_API=0 _MF_DIR=""
  case "$_CMD_CLAUSES" in *merge*) ;; *) return 1 ;; esac
  while IFS= read -r clause; do
    if [[ "$clause" =~ ^[[:space:]]*cd[[:space:]]+([^[:space:]]+)[[:space:]]*$ ]]; then
      d="${BASH_REMATCH[1]}"
      case "$d" in
        "~") d="$HOME" ;;
        "~/"*) d="$HOME/${d#"~/"}" ;;
        /*) ;;
        *) d="$dir/$d" ;;
      esac
      [ -d "$d" ] && dir="$d"
      continue
    fi
    if _match_command "$clause" "$PATTERN_GH_PR_MERGE"; then
      case " $clause " in *" --disable-auto "*) continue ;; esac
      _MF_CLAUSE="$clause" _MF_DIR="$dir"
      return 0
    fi
    if _match_command "$clause" "$PATTERN_GH_API_PR_MERGE_A" \
        || _match_command "$clause" "$PATTERN_GH_API_PR_MERGE_B"; then
      _MF_CLAUSE="$clause" _MF_API=1 _MF_DIR="$dir"
      return 0
    fi
  done <<< "$_CMD_CLAUSES"
  return 1
}

# _merge_selector_and_repo
#   Sets _MF_SELECTOR (PR number, URL or branch; empty = current branch) and
#   _MF_REPO (OWNER/NAME; empty = the working directory's repository) from
#   _MF_CLAUSE. Quoted values are blanked in clauses, so a value flag can end
#   up followed by the selector: a number or URL counts as the selector even
#   there, a bare word only when no value flag precedes it. A blanked -R value
#   is read back from the raw command.
_MF_RAW_REPO_RE='(-R|--repo)[[:space:]=]+["'"'"']?([^"'"'"'[:space:]]+)'
_merge_selector_and_repo() {
  local t expect="" seen_gh=0 seen_merge=0
  local -a toks
  _MF_SELECTOR="" _MF_REPO=""
  read -ra toks <<< "$_MF_CLAUSE"

  if [ "$_MF_API" = "1" ]; then
    for t in "${toks[@]}"; do
      if [[ "$t" =~ ^/?repos/([^/]+)/([^/]+)/pulls/([0-9]+)/merge$ ]]; then
        _MF_SELECTOR="${BASH_REMATCH[3]}"
        case "${BASH_REMATCH[1]}" in
          "{owner}"|":owner") ;;
          *) _MF_REPO="${BASH_REMATCH[1]}/${BASH_REMATCH[2]}" ;;
        esac
        return 0
      fi
    done
    return 0
  fi

  for t in "${toks[@]}"; do
    if [ "$seen_gh" = 0 ]; then
      case "$t" in gh|*/gh) seen_gh=1 ;; esac
      continue
    fi
    if [ -n "$expect" ]; then
      if [ "$expect" = "repo" ] && [ "${t#-}" = "$t" ]; then
        _MF_REPO="$t"; expect=""; continue
      fi
      expect=""
      case "$t" in
        -*) ;;
        [0-9]*|https://*) [ "$seen_merge" = 1 ] && [ -z "$_MF_SELECTOR" ] && _MF_SELECTOR="$t"; continue ;;
        *) continue ;;
      esac
    fi
    case "$t" in
      -R|--repo) expect="repo" ;;
      --repo=*) _MF_REPO="${t#--repo=}" ;;
      -b|--body|-F|--body-file|-t|--subject|-A|--author-email|--match-head-commit) expect="value" ;;
      -*) ;;
      pr) ;;
      merge) seen_merge=1 ;;
      *) [ "$seen_merge" = 1 ] && [ -z "$_MF_SELECTOR" ] && _MF_SELECTOR="$t" ;;
    esac
  done

  if [ -z "$_MF_REPO" ] && [[ "${CMD:-}" =~ $_MF_RAW_REPO_RE ]]; then
    _MF_REPO="${BASH_REMATCH[2]}"
  fi
  return 0
}

_check_merge_with_findings() {
  local rule="MERGE_WITH_FINDINGS" json findings summary number msg n=0 line more
  _merge_target || return 0
  if ! command -v gh >/dev/null 2>&1 || ! command -v jq >/dev/null 2>&1; then
    printf 'tcs-git-helpers: gh or jq missing — merge allowed without the findings check (fail-open)\n' >&2
    return 0
  fi
  _merge_selector_and_repo

  json=$(cd "$_MF_DIR" 2>/dev/null && _merge_findings_collect "$_MF_SELECTOR" "$_MF_REPO") || json=""
  if [ -z "$json" ]; then
    printf 'tcs-git-helpers: PR lookup failed — merge allowed without the findings check (fail-open)\n' >&2
    return 0
  fi
  findings=$(printf '%s' "$json" | _merge_findings_render)
  [ -z "$findings" ] && return 0

  if _check_and_consume_override "$rule"; then
    return 0
  fi

  number=$(printf '%s' "$json" | jq -r '.pr.number // "?"' 2>/dev/null) || number="?"
  summary="${findings%%$'\n'*}"
  msg="[${rule}] PR #${number} is not ready: ${summary}. Read and address them first"
  case "$summary" in
    *"running check"*) msg="${msg}; wait for the checks with gh pr checks ${number} --watch" ;;
  esac
  msg="${msg} $(_override_advice "$rule")"
  more=0
  while IFS= read -r line; do
    if [ "$n" -lt 5 ]; then
      msg="${msg}"$'\n'"      · ${line}"
    else
      more=$((more + 1))
    fi
    n=$((n + 1))
  done <<< "${findings#*$'\n'}"
  if [ "$more" -gt 0 ]; then
    msg="${msg}"$'\n'"      · … and ${more} more (gh pr view ${number} --comments)"
  fi
  DENY_REASONS+=("$msg")
  return 0
}

# ---------------------------------------------------------------------------
# git restore <directory> -- a filesystem check, not a pattern
# ---------------------------------------------------------------------------
#
# `git restore src` discards every change under src/ exactly like `git restore
# src/`, but only the filesystem can tell a directory from a file. Each restore
# clause's pathspecs are tested with -d, relative to that clause's `git -C`
# directory when it has one. Options are skipped; `-s`/`--source` take the
# next token as their value. A path that does not exist is not a directory,
# so this fails open.
_check_restore_directory() {
  local clause norm dir t skip
  local -a toks
  while IFS= read -r clause; do
    _normalize_git_clause_into "$clause"
    norm="$_GIT_NORM"
    _match_command "$norm" "$PATTERN_RESTORE_ANY" || continue
    dir="$(_git_dash_c_dir "$clause")"
    case "$dir" in
      "") dir="$PWD" ;;
      /*) ;;
      *) dir="$PWD/$dir" ;;
    esac
    read -ra toks <<< "${norm#*restore}"
    skip=0
    for t in "${toks[@]}"; do
      if [ "$skip" = 1 ]; then skip=0; continue; fi
      case "$t" in
        -s|--source) skip=1 ;;
        --) ;;
        -*) ;;
        *)
          if [ -d "$dir/$t" ] || { case "$t" in /*) [ -d "$t" ] ;; *) false ;; esac; }; then
            return 0
          fi ;;
      esac
    done
  done <<< "$_CMD_CLAUSES"
  return 1
}

# ---------------------------------------------------------------------------
# SANDBOX_CHAINED_GIT: a .git/config write that would stay sandboxed (#311)
# ---------------------------------------------------------------------------
#
# Seen on macOS: `git push -u origin x; echo "rc=$?"` pushed, failed on
# .git/config, set no upstream, and exited 0. With the #303 template the
# command leaves the sandbox only as the whole call (lib/sandbox_chain.sh).
# Cheapest test first: a config-writing clause (regex), then the shape of the
# call (string), then the settings files (jq) -- the common call stops at the
# first.
_check_sandbox_chained_git() {
  local clause wants="" norm
  case "$CMD" in
    *push*|*branch*|*remote*|*checkout*|*switch*) ;;
    *) return 0 ;;
  esac
  while IFS= read -r clause; do
    if _match_command "$clause" "$PATTERN_PUSH_UPSTREAM"; then
      wants="${wants} push"
    elif _match_command "$clause" "$PATTERN_BRANCH_UPSTREAM"; then
      wants="${wants} branch"
    elif _match_command "$clause" "$PATTERN_REMOTE_WRITE"; then
      wants="${wants} remote"
    elif _match_command "$clause" "$PATTERN_BRANCH_CREATE"; then
      _normalize_git_clause_into "$clause"
      norm="$_GIT_NORM"
      if _enter_git_target_dir "$PATTERN_BRANCH_CREATE"; then
        if _sc_branch_create_tracks "$norm"; then
          case "$norm" in
            *switch*) wants="${wants} switch" ;;
            *) wants="${wants} checkout" ;;
          esac
        fi
      fi
      _leave_git_target_dir
    fi
  done <<< "$_CMD_CLAUSES"
  [ -n "$wants" ] || return 0
  _sc_is_bare_git "$CMD" && return 0

  local -a excl=()
  case "$wants" in *push*)     excl+=("git push *") ;; esac
  case "$wants" in *branch*)   excl+=("git branch *") ;; esac
  case "$wants" in *remote*)   excl+=("git remote *") ;; esac
  case "$wants" in *checkout*) excl+=("git checkout -b *") ;; esac
  case "$wants" in *switch*)   excl+=("git switch -c *") ;; esac
  _sc_sandbox_excludes "${excl[@]}" || return 0

  _maybe_deny SANDBOX_CHAINED_GIT "this git command writes .git/config and leaves the sandbox only as the whole Bash call; chained (; && | cd, git -C, redirect, VAR=1 prefix) it stays sandboxed and exits 0 half-done. Run it alone, check the result in the next call"
  return 0
}

# ---------------------------------------------------------------------------
# SANDBOX_GITHOOKS_SWITCH: a branch switch that cannot rewrite .githooks (#322)
# ---------------------------------------------------------------------------
#
# The #303 template puts .githooks in sandbox.filesystem.denyWrite. A sandboxed
# `git switch <b>` / `git checkout <b>` to a branch whose .githooks/ differs
# moves HEAD, fails to unlink the hook files, and exits without a hard error;
# a later `git commit -a` ships the other branch's hooks. Only the
# PATTERN_BRANCH_RESUME shape counts: `-b`/`-c` create from HEAD, and a
# pathspec form (`-- <path>`, `<commit> -- <path>`) does not match it.
#
# "Sandboxed" is decided like SANDBOX_CHAINED_GIT, from the settings files:
# .githooks is in denyWrite and the most specific sandbox.enabled is not false
# -- unless the call asked for dangerouslyDisableSandbox, or is the bare git
# command and the settings exclude `git switch *` / `git checkout *`. Cheapest
# test first: branch resolution and the .githooks diff (git), then settings
# (jq). Anything unresolvable allows. Runs with $PWD at the `git -C` target.
#
# A .githooks/ that this hook process cannot write (a read-only container
# mount, #324) is denied before any of that: no flag or excluded command can
# lift a mount, so the switch half-fails whatever the settings say.
_check_sandbox_githooks_switch() {
  local clause sub target rc
  clause="$(_matching_normalized_clause "$PATTERN_BRANCH_RESUME")"
  [[ "$clause" =~ $PATTERN_BRANCH_RESUME ]] || return 0
  sub="${BASH_REMATCH[2]}"
  target="${BASH_REMATCH[3]}"
  git rev-parse --verify --quiet "${target}^{commit}" >/dev/null 2>&1 || return 0
  git diff --quiet --no-ext-diff HEAD "${target}^{commit}" -- ':(top).githooks' >/dev/null 2>&1
  rc=$?
  [ "$rc" -eq 1 ] || return 0
  local hooks_dir
  hooks_dir="$(git rev-parse --show-toplevel 2>/dev/null)/.githooks"
  if [ -d "$hooks_dir" ] && [ ! -w "$hooks_dir" ]; then
    _maybe_deny SANDBOX_GITHOOKS_SWITCH ".githooks/ differs between HEAD and '${target}', and .githooks/ is read-only here (a read-only mount, so no sandbox flag helps): the ${sub} would move HEAD and leave the old hook files behind. Run it from a terminal where .githooks/ is writable, or merge the hook PR first; to return to main after the merge, stay on this branch, run git fetch and git branch -f main origin/main, then switch"
    return 0
  fi
  _sc_githooks_write_denied || return 0
  case "$INPUT" in
    *dangerouslyDisableSandbox*)
      [ "$(printf '%s' "$INPUT" | jq -r '.tool_input.dangerouslyDisableSandbox // false' 2>/dev/null || true)" = "true" ] \
        && return 0 ;;
  esac
  if _sc_is_bare_git "$CMD" && _sc_sandbox_excludes "git ${sub} *"; then
    return 0
  fi
  _maybe_deny SANDBOX_GITHOOKS_SWITCH ".githooks/ differs between HEAD and '${target}', and the sandbox cannot rewrite it: the ${sub} would move HEAD and leave the old hook files behind. Run it outside the sandbox (! git ${sub} ${target}), or merge the hook PR first"
  return 0
}

# ---------------------------------------------------------------------------
# Pattern dispatch table
# ---------------------------------------------------------------------------
# Each line is `_match_clauses "$_CMD_CLAUSES" "$PATTERN" && _<handler> ARGS`.
# Returning 0 from the handler is required so set -uo doesn't blow up on
# the next line (and so cascading-denial accumulation continues).
#
# _CMD_CLAUSES is $CMD with quoted content blanked and shell separators turned
# into newlines (computed once — see _clausify). Matching against it instead of
# raw $CMD means a git-op literal quoted inside another command's argument
# (commit/PR bodies, echo/printf payloads, heredocs) no longer trips a false
# denial (#42 sibling fix).
_CMD_CLAUSES="$(_clausify "$CMD")"

# === M7 destructive ops ===
_match_clauses "$_CMD_CLAUSES" "$PATTERN_RESET_HARD"          && _maybe_deny RESET_HARD            "git reset --hard destroys working tree + index"
# A dry run (`-n`, `--dry-run`) deletes nothing, so its own clause is exempt (#268).
_match_clauses_unless "$_CMD_CLAUSES" "$PATTERN_CLEAN_FORCE" "$PATTERN_CLEAN_DRY_RUN" \
  && _maybe_deny CLEAN_FORCE "git clean -f deletes untracked files (use -n to dry-run first)"
_match_clauses "$_CMD_CLAUSES" "$PATTERN_CHECKOUT_DOT"        && _maybe_deny DESTRUCTIVE_CHECKOUT  "git checkout . discards working-tree changes silently"
_match_clauses "$_CMD_CLAUSES" "$PATTERN_CHECKOUT_PATH"       && _maybe_deny DESTRUCTIVE_CHECKOUT  "git checkout -- <path> discards path changes"
# One DESTRUCTIVE_RESTORE decision, first matching reason wins. A single named
# file stays allowed; a directory, glob or pathspec file covers many files.
if _match_clauses "$_CMD_CLAUSES" "$PATTERN_RESTORE_DESTRUCTIVE"; then
  _maybe_deny DESTRUCTIVE_RESTORE "git restore --worktree --source / --staged destroys changes"
elif _match_clauses "$_CMD_CLAUSES" "$PATTERN_RESTORE_ALL"; then
  _maybe_deny DESTRUCTIVE_RESTORE "git restore . discards every working-tree change"
elif _match_clauses "$_CMD_CLAUSES" "$PATTERN_RESTORE_MULTI" \
    || { _match_clauses "$_CMD_CLAUSES" "$PATTERN_RESTORE_ANY" && _check_restore_directory; }; then
  _maybe_deny DESTRUCTIVE_RESTORE "git restore <dir>/<glob> discards changes in many files; restore the files one by one"
fi
_match_clauses "$_CMD_CLAUSES" "$PATTERN_BRANCH_FORCE_DELETE" && _maybe_deny FORCE_BRANCH_DELETE   "git branch -D force-deletes; use -d (safe) or recover via reflog"
_match_clauses "$_CMD_CLAUSES" "$PATTERN_STASH_DESTROY"       && _maybe_deny STASH_DESTROY         "git stash drop/clear destroys stash; use pop"
_match_clauses "$_CMD_CLAUSES" "$PATTERN_REFLOG_EXPIRE"       && _maybe_deny REFLOG_EXPIRE         "git reflog expire kills the recovery net"
# NO_VERIFY matches per clause (like every pattern now) so the unbounded `.*`
# cannot bridge into a sibling command's `-n` flag (e.g. `git commit && echo -n
# ok`) — spec-015 sibling-isolation fix, preserved by _CMD_CLAUSES.
_match_clauses "$_CMD_CLAUSES" "$PATTERN_NO_VERIFY"                              && _maybe_deny NO_VERIFY             "--no-verify (commit, push, merge) bypasses .githooks/ — defeats the purpose"

# === Push variants (M1 closed-PR + M7 destructive push forms) ===
_match_clauses "$_CMD_CLAUSES" "$PATTERN_PUSH"                && { _enter_git_target_dir "$PATTERN_PUSH" && _check_push_to_closed_pr; _leave_git_target_dir; }
_match_clauses "$_CMD_CLAUSES" "$PATTERN_PUSH_FORCE"          && _maybe_deny FORCE_PUSH            "use --force-with-lease, not --force / -f / +<refspec>"
_match_clauses "$_CMD_CLAUSES" "$PATTERN_PUSH_DELETE_FLAG"    && _maybe_deny REMOTE_BRANCH_DELETE  "git push --delete removes remote branch"
_match_clauses "$_CMD_CLAUSES" "$PATTERN_PUSH_COLON_DELETE"   && _maybe_deny REMOTE_BRANCH_DELETE  "git push <remote> :<branch> deletes remote branch"
_match_clauses "$_CMD_CLAUSES" "$PATTERN_GH_REF_DELETE_A"     && _maybe_deny REMOTE_BRANCH_DELETE  "gh api DELETE on git/refs removes remote ref"
_match_clauses "$_CMD_CLAUSES" "$PATTERN_GH_REF_DELETE_B"     && _maybe_deny REMOTE_BRANCH_DELETE  "gh api DELETE on git/refs removes remote ref"

# === PR merge with open review findings (#292) ===
_check_merge_with_findings

# === Branch creation / resume (M2, M3) ===
_match_clauses "$_CMD_CLAUSES" "$PATTERN_BRANCH_CREATE"       && { _enter_git_target_dir "$PATTERN_BRANCH_CREATE" && _check_branch_creation_from_unfinished; _leave_git_target_dir; }
_match_clauses "$_CMD_CLAUSES" "$PATTERN_BRANCH_RESUME"       && { _enter_git_target_dir "$PATTERN_BRANCH_RESUME" && _check_resume_squash_merged; _leave_git_target_dir; }
_match_clauses "$_CMD_CLAUSES" "$PATTERN_BRANCH_RESUME"       && { _enter_git_target_dir "$PATTERN_BRANCH_RESUME" && _check_sandbox_githooks_switch; _leave_git_target_dir; }

# === Sandbox: .git/config writes must be the whole call (#311) ===
_check_sandbox_chained_git

# === core.hooksPath subversion ===
_match_clauses "$_CMD_CLAUSES" "$PATTERN_HOOKSPATH_INLINE"    && _maybe_deny HOOKSPATH_OVERRIDE    "git -c core.hooksPath=… disables .githooks/"
# Read-only forms (--get/--get-all/--get-regexp/get, and the implicit
# `git config [<opts>] core.hooksPath` with the key last and no write flag,
# #280) mutate nothing and never trigger the sentinel-gated denial -- but only
# for their own clause (#192).
# The exemption used to apply to the whole command, so
# `git config --get core.hooksPath && git config core.hooksPath /dev/null`
# waved the write through.
_match_hookspath_config_write "$_CMD_CLAUSES" \
  && _maybe_check_setup_sentinel HOOKSPATH_OVERRIDE  "git config core.hooksPath only allowed during /tcs-git-helpers:git-setup (set TCS_GIT_HELPERS_SETUP_ACTIVE=1)"

# ---------------------------------------------------------------------------
# Aggregate decision — emit cascading denial if anything matched
# ---------------------------------------------------------------------------

if [ "${#DENY_REASONS[@]}" -gt 0 ]; then
  _emit_permission_decision_deny
fi

exit 0

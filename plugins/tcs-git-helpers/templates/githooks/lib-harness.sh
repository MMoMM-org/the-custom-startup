#!/usr/bin/env bash
#
# lib-harness.sh — agent harness change detection for post-merge/post-checkout
# (spec 028). Sourced, never executed; defines functions only.
#
# bash 3.2 compatible: no associative arrays, no mapfile, no regex matching.
# Byte handling runs under LC_ALL=C. File names are never used as a printf
# format.
#
# ChangeRecord layout (NUL-terminated, TAB-separated):
#   collect output / classify input:
#     <status>\t<new_mode>\t<path>\t<target>
#   classify output:
#     <status>\t<new_mode>\t<path>\t<target>\t<tier>\t<flags>
#   status : A | M | D | T
#   new_mode: 100644 | 100755 | 120000 (symlink) | 160000 (gitlink) | 000000
#   target : raw symlink target, empty for anything else
#   tier   : critical | instructions
#   flags  : comma-separated subset of symlink, deleted, ref,
#            suspicious(<note>); empty when none
# The path is taken between the second and the last TAB, so a path may
# contain a TAB; a symlink target containing a TAB is split wrongly (accepted
# limitation, the tier is still critical whenever the link's path matches).

# Printable ASCII 0x20-0x7e, indexed by byte value - 32.
_HARNESS_PRINTABLE=' !"#$%&'"'"'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\]^_`abcdefghijklmnopqrstuvwxyz{|}~'

_harness_lower() {
  printf '%s' "$1" | LC_ALL=C tr '[:upper:]' '[:lower:]'
}

# Built-in table (SDD ADR-4). $1 = lower-cased path with a leading "/".
# Sets _harness_tier to critical | instructions | "" (critical checked first:
# the highest tier wins). .githooks/ is anchored at the root, all else
# matches at any depth.
_harness_table_tier() {
  case "$1" in
    */.claude/settings.json|*/.claude/settings.local.json|*/.mcp.json|\
    */.gemini/settings.json|*/.cursor/mcp.json|*/.vscode/tasks.json|\
    */.claude/hooks/*|/.githooks/*)
      _harness_tier=critical ;;
    */claude.md|*/agents.md|*/gemini.md|*/.cursorrules|*/.windsurfrules|\
    */.claude/commands/*|*/.claude/agents/*|*/.claude/skills/*|*/.claude/rules/*|\
    */.cursor/rules/*|*/.github/copilot-instructions.md|*/.github/instructions/*|\
    */.vscode/settings.json|*/.vscode/extensions.json|*/.gemini/*|*/.cursor/*)
      _harness_tier=instructions ;;
    *)
      _harness_tier="" ;;
  esac
}

# Tier of a lower-cased repo-relative path; for links ($2 = dir) the path is
# also tried as a directory, so a link that replaces a harness directory
# (e.g. a symlink or gitlink AT .claude/hooks) counts as inside it.
_harness_path_tier() {
  _harness_table_tier "/$1"
  if [ -z "$_harness_tier" ] && [ "${2:-}" = "dir" ]; then
    _harness_table_tier "/$1/"
  fi
}

# Return 0 when the lower-cased path $1 matches any glob in the newline
# list $2. Globs are lower-cased and anchored at the repository root
# (no leading "/"; in a case pattern "*" also crosses "/").
_harness_glob_any() {
  local lp="$1" list g
  [ -n "$2" ] || return 1
  list=$(_harness_lower "$2")
  while [ -n "$list" ]; do
    g=${list%%$'\n'*}
    case "$list" in
      *$'\n'*) list=${list#*$'\n'} ;;
      *) list="" ;;
    esac
    [ -n "$g" ] || continue
    # shellcheck disable=SC2254  # unquoted on purpose: $g is a glob
    case "$lp" in $g) return 0 ;; esac
  done
  return 1
}

# Resolve symlink target $2 relative to the directory of link path $1
# (both lower-cased). Prints the normalised repo-relative path; returns 1
# when the target is absolute or climbs above the repository root.
_harness_resolve_target() {
  local link="$1" target="$2" joined part out="" IFS='/'
  case "$target" in /*) return 1 ;; esac
  case "$link" in
    */*) joined="${link%/*}/$target" ;;
    *) joined="$target" ;;
  esac
  set -f
  # shellcheck disable=SC2086  # split on "/" on purpose
  set -- $joined
  set +f
  for part in "$@"; do
    case "$part" in
      ''|.) ;;
      ..)
        [ -n "$out" ] || return 1
        case "$out" in
          */*) out=${out%/*} ;;
          *) out="" ;;
        esac ;;
      *) out="${out:+$out/}$part" ;;
    esac
  done
  printf '%s' "$out"
}

# stdin: NUL-terminated collect records. stdout: classified records (see
# layout above); records outside every harness location are dropped.
# Reads HARNESS_EXTEND / HARNESS_EXCLUDE (newline glob lists, harness-paths
# "+" and "-" rules): extensions promote to critical, exclusions drop
# instruction records only.
harness_classify() {
  local rec rest status mode path target lp tier flags resolved kind
  while IFS= read -r -d '' rec; do
    case "$rec" in *$'\t'*$'\t'*$'\t'*) ;; *) continue ;; esac
    status=${rec%%$'\t'*}; rest=${rec#*$'\t'}
    mode=${rest%%$'\t'*}; rest=${rest#*$'\t'}
    target=${rest##*$'\t'}; path=${rest%$'\t'*}
    lp=$(_harness_lower "$path")
    flags=""
    kind=""
    case "$mode" in 120000|160000) kind=dir ;; esac

    _harness_path_tier "$lp" "$kind"
    tier=$_harness_tier

    if [ "$mode" = "120000" ]; then
      flags=symlink
      [ -z "$tier" ] || tier=critical
      if resolved=$(_harness_resolve_target "$lp" "$(_harness_lower "$target")"); then
        _harness_path_tier "$resolved" dir
        [ -z "$_harness_tier" ] || tier=critical
      else
        tier=critical
      fi
    fi

    if _harness_glob_any "$lp" "${HARNESS_EXTEND:-}"; then
      tier=critical
    fi
    if [ "$tier" = "instructions" ] && _harness_glob_any "$lp" "${HARNESS_EXCLUDE:-}"; then
      tier=""
    fi
    [ -n "$tier" ] || continue

    if [ "$status" = "D" ]; then
      flags="${flags:+$flags,}deleted"
    else
      case "/$lp" in
        */.claude/settings.local.json)
          flags="${flags:+$flags,}suspicious(normally untracked)" ;;
      esac
    fi
    printf '%s\t%s\t%s\t%s\t%s\t%s\0' "$status" "$mode" "$path" "$target" "$tier" "$flags"
  done
}

# Print $1 with every byte outside 0x20-0x7e as \ooo. The output is at most
# 200 characters including a trailing "..." that marks a cut; an escape
# sequence is never split.
harness_sanitize() {
  local b unit out="" cut="" IFS=$' \t\n'
  for b in $(printf '%s' "$1" | LC_ALL=C od -An -v -tu1); do
    if [ "$b" -ge 32 ] && [ "$b" -le 126 ]; then
      unit=${_HARNESS_PRINTABLE:$((b - 32)):1}
    else
      printf -v unit '\\%03o' "$b"
    fi
    out="$out$unit"
    if [ "${#out}" -le 197 ]; then
      cut=$out
    elif [ "${#out}" -gt 200 ]; then
      printf '%s...' "$cut"
      return 0
    fi
  done
  printf '%s' "$out"
}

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
#   status : A | M | D | T | U (unmerged index entry, mode 000000)
#   new_mode: 100644 | 100755 | 120000 (symlink) | 160000 (gitlink) | 000000
#   target : raw symlink target, empty for anything else
#   tier   : critical | instructions
#   flags  : comma-separated subset of symlink, deleted, ref,
#            suspicious(<note>); empty when none
# The path is taken between the second and the last TAB, so a path may
# contain a TAB; a symlink target containing a TAB is split wrongly (accepted
# limitation, the tier is still critical whenever the link's path matches).
#
# Internal helpers return results through global out-parameters instead of
# command substitution, so classifying a record spawns no process unless the
# path or target contains an upper-case letter:
#   _harness_tier     set by _harness_table_tier / _harness_path_tier
#   _harness_lc       set by _harness_lower_into
#   _harness_resolved set by _harness_resolve_target

# Printable ASCII 0x20-0x7e, indexed by byte value - 32.
_HARNESS_PRINTABLE=' !"#$%&'"'"'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\]^_`abcdefghijklmnopqrstuvwxyz{|}~'

_harness_lower() {
  printf '%s' "$1" | LC_ALL=C tr '[:upper:]' '[:lower:]'
}

# Lower-case $1 into _harness_lc; only spawns tr when an ASCII upper-case
# letter is present (letters listed explicitly: ranges depend on locale).
_harness_lower_into() {
  case "$1" in
    *[ABCDEFGHIJKLMNOPQRSTUVWXYZ]*) _harness_lc=$(_harness_lower "$1") ;;
    *) _harness_lc=$1 ;;
  esac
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

# Return 0 when the lower-cased path $1 names a harness directory itself or
# a directory that contains a harness location (any depth; .githooks only at
# the root). A symlink or gitlink there replaces the whole directory.
_harness_is_harness_dir() {
  case "/$1" in
    */.claude|*/.claude/hooks|*/.claude/commands|*/.claude/agents|\
    */.claude/skills|*/.claude/rules|*/.vscode|*/.github|\
    */.github/instructions|*/.cursor|*/.cursor/rules|*/.gemini|/.githooks)
      return 0 ;;
  esac
  return 1
}

# Tier of a lower-cased repo-relative path into _harness_tier. With $2 =
# link, a path that is (or contains) a harness directory is critical.
_harness_path_tier() {
  _harness_table_tier "/$1"
  if [ "${2:-}" = "link" ] && _harness_is_harness_dir "$1"; then
    _harness_tier=critical
  fi
}

# Return 0 when the lower-cased path $1 matches any glob in the lower-cased
# newline list $2. Globs are anchored at the repository root (no leading
# "/"; in a case pattern "*" also crosses "/").
_harness_glob_any() {
  local lp="$1" list="$2" g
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
# (both lower-cased) into _harness_resolved (normalised, repo-relative,
# "" for the root); returns 1 when the target is absolute or climbs above
# the repository root.
_harness_resolve_target() {
  local link="$1" target="$2" joined part out="" noglob="" IFS='/'
  _harness_resolved=""
  case "$target" in /*) return 1 ;; esac
  case "$link" in
    */*) joined="${link%/*}/$target" ;;
    *) joined="$target" ;;
  esac
  case "$-" in *f*) noglob=1 ;; esac
  set -f
  # shellcheck disable=SC2086  # split on "/" on purpose
  set -- $joined
  [ -n "$noglob" ] || set +f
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
  _harness_resolved=$out
}

# stdin: NUL-terminated collect records. stdout: classified records (see
# layout above); records outside every harness location are dropped.
# Reads HARNESS_EXTEND / HARNESS_EXCLUDE (newline glob lists, harness-paths
# "+" and "-" rules): extensions promote to critical, exclusions drop
# instruction records only.
harness_classify() {
  local rec rest status mode path target lp tier flags kind extend exclude
  extend=$(_harness_lower "${HARNESS_EXTEND:-}")
  exclude=$(_harness_lower "${HARNESS_EXCLUDE:-}")
  while IFS= read -r -d '' rec; do
    case "$rec" in *$'\t'*$'\t'*$'\t'*) ;; *) continue ;; esac
    status=${rec%%$'\t'*}; rest=${rec#*$'\t'}
    mode=${rest%%$'\t'*}; rest=${rest#*$'\t'}
    target=${rest##*$'\t'}; path=${rest%$'\t'*}
    _harness_lower_into "$path"; lp=$_harness_lc
    flags=""
    kind=""
    case "$mode" in 120000|160000) kind=link ;; esac

    _harness_path_tier "$lp" "$kind"
    tier=$_harness_tier

    if [ "$mode" = "120000" ]; then
      flags=symlink
      [ -z "$tier" ] || tier=critical
      _harness_lower_into "$target"
      if _harness_resolve_target "$lp" "$_harness_lc"; then
        _harness_path_tier "$_harness_resolved" link
        [ -z "$_harness_tier" ] || tier=critical
      else
        tier=critical
      fi
    fi

    if _harness_glob_any "$lp" "$extend"; then
      tier=critical
    fi
    if [ "$tier" = "instructions" ] && _harness_glob_any "$lp" "$exclude"; then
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

# stdin: raw "-z" output of diff-tree / diff-index, i.e. per change
# ":<old_mode> <new_mode> <old_id> <new_id> <status>\0<path>\0".
# stdout: collect records (see layout above) for statuses A, M, D, T and U
# (U is kept so a conflicted harness path is still reported); any other
# status is skipped with one stderr note per record.
# A symlink's target is read with cat-file; gitlinks have no blob and are
# never read. An unreadable target becomes "/" (absolute, so classify
# treats the link as critical) with one note on stderr.
_harness_parse_raw() {
  local hdr path new_mode new_id change target
  while IFS= read -r -d '' hdr && IFS= read -r -d '' path; do
    hdr=${hdr#:}; hdr=${hdr#* }        # drop old_mode
    new_mode=${hdr%% *}; hdr=${hdr#* }
    hdr=${hdr#* }                      # drop old_id
    new_id=${hdr%% *}
    change=${hdr#* }
    change=${change:0:1}
    case "$change" in
      A|M|D|T|U) ;;
      *)
        printf 'tcs-git-helpers: harness check \342\200\224 unknown diff status %s for %s\n' \
          "$(harness_sanitize "$change")" "$(harness_sanitize "$path")" >&2
        continue ;;
    esac
    target=""
    if [ "$new_mode" = "120000" ] && [ "$change" != "D" ]; then
      # One cat-file per symlink (not --batch): symlinks are rare in a pull.
      if target=$(GIT_NO_LAZY_FETCH=1 git cat-file -p "$new_id" 2>/dev/null && printf x); then
        target=${target%x}
      else
        target=/
        printf 'tcs-git-helpers: harness check \342\200\224 symlink target unreadable: %s\n' \
          "$(harness_sanitize "$path")" >&2
      fi
    fi
    printf '%s\t%s\t%s\t%s\0' "$change" "$new_mode" "$path" "$target"
  done
}

# harness_collect RANGE <a> <b> | INDEX <head>
# stdout: NUL-terminated collect records of the changes a..b (RANGE) or of
# the staged changes against <head> (INDEX). Renames appear as D plus A.
# Returns git's status, or 2 on a usage error.
harness_collect() {
  local LC_ALL=C
  case "${1:-}:${2:-}:${3:-}" in
    RANGE:?*:?*)
      GIT_NO_LAZY_FETCH=1 git diff-tree -r -z --no-renames --raw "$2" "$3" \
        | _harness_parse_raw
      return "${PIPESTATUS[0]}" ;;
    INDEX:?*:*)
      GIT_NO_LAZY_FETCH=1 git diff-index --cached -z --no-renames --raw "$2" \
        | _harness_parse_raw
      return "${PIPESTATUS[0]}" ;;
  esac
  printf 'usage: harness_collect RANGE <a> <b> | INDEX <head>\n' >&2
  return 2
}

# Print $1 with every byte outside 0x20-0x7e as \ooo. The output is at most
# 200 characters including a trailing "..." that marks a cut; an escape
# sequence is never split.
harness_sanitize() {
  local LC_ALL=C b unit out="" cut="" IFS=$' \t\n'
  # Fast path: short, printable ASCII only - no od process. The set is listed
  # explicitly: a range such as " -~" collates by locale under bash 3.2 and
  # could let non-ASCII or control bytes through raw.
  if [ "${#1}" -le 200 ]; then
    case "$1" in
      *[!\ \!\"\#\$\%\&\'\(\)\*\+\,\-\.\/0123456789\:\;\<\=\>\?\@ABCDEFGHIJKLMNOPQRSTUVWXYZ\[\\\]\^\_\`abcdefghijklmnopqrstuvwxyz\{\|\}\~]*) ;;
      *) printf '%s' "$1"; return 0 ;;
    esac
  fi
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

# Resolve $1 to a commit id in _harness_rev; empty when it does not resolve.
_harness_rev_into() {
  _harness_rev=$(GIT_NO_LAZY_FETCH=1 git rev-parse -q --verify "$1^{commit}" 2>/dev/null) \
    || _harness_rev=""
}

# Exit 0 when $1 is a full hex object id (SHA-1: 40, SHA-256: 64 chars).
_harness_is_oid() {
  case "${#1}" in 40|64) ;; *) return 1 ;; esac
  case "$1" in *[!0123456789abcdefABCDEF]*) return 1 ;; esac
  return 0
}

# Exit 0 when commit $1 is an ancestor of commit $2.
_harness_is_ancestor() {
  GIT_NO_LAZY_FETCH=1 git merge-base --is-ancestor "$1" "$2" 2>/dev/null
}

# harness_range_from_merge <squash_flag>   (post-merge, SDD ADR-2)
# stdout: one line "RANGE <before> <after>" | "INDEX HEAD" | "SKIP <reason>",
# or nothing when ORIG_HEAD equals HEAD (nothing arrived; no fallback).
# Before = ORIG_HEAD if it is an ancestor of HEAD, else HEAD@{1} under the
# same condition. Always returns 0.
harness_range_from_merge() {
  local head orig
  if [ "${1:-}" = "1" ]; then printf 'INDEX HEAD\n'; return 0; fi
  _harness_rev_into HEAD; head=$_harness_rev
  if [ -z "$head" ]; then printf 'SKIP no HEAD\n'; return 0; fi
  _harness_rev_into ORIG_HEAD; orig=$_harness_rev
  [ "$orig" = "$head" ] && return 0
  if [ -n "$orig" ] && _harness_is_ancestor "$orig" "$head"; then
    printf 'RANGE %s %s\n' "$orig" "$head"; return 0
  fi
  _harness_rev_into 'HEAD@{1}'
  if [ -n "$_harness_rev" ] && [ "$_harness_rev" != "$head" ] \
     && _harness_is_ancestor "$_harness_rev" "$head"; then
    printf 'RANGE %s %s\n' "$_harness_rev" "$head"; return 0
  fi
  printf 'SKIP state before the merge is unknown\n'
}

# harness_range_from_checkout <prev> <new> <branch_flag>   (post-checkout,
# SDD ADR-2). stdout: one line "RANGE <merge-base> <new>" | "SKIP <reason>",
# or nothing for a file checkout, an unchanged HEAD or an all-zero <prev>
# (clone / worktree add, ADR-10), and for an argument that is not a full hex
# object id (never handed to git as an option or revision). Unrelated
# histories give "RANGE <prev> <new>"; a shallow clone missing the common
# ancestor gives a SKIP.
# Always returns 0.
harness_range_from_checkout() {
  local prev="${1:-}" new="${2:-}" base
  [ "${3:-}" = "1" ] || return 0
  [ "$prev" != "$new" ] || return 0
  case "$prev" in *[!0]*) ;; *) return 0 ;; esac
  _harness_is_oid "$prev" && _harness_is_oid "$new" || return 0
  if ! base=$(GIT_NO_LAZY_FETCH=1 git merge-base "$prev" "$new" 2>/dev/null) \
     || [ -z "$base" ]; then
    if [ "$(GIT_NO_LAZY_FETCH=1 git rev-parse --is-shallow-repository \
            2>/dev/null)" = "true" ]; then
      printf 'SKIP shallow clone: common ancestor missing\n'; return 0
    fi
    base=$prev
  fi
  printf 'RANGE %s %s\n' "$base" "$new"
}

# Directory this lib was sourced from; lib-config-parser.sh sits beside it.
case "${BASH_SOURCE[0]}" in
  */*) _HARNESS_LIB_DIR=${BASH_SOURCE[0]%/*} ;;
  *) _HARNESS_LIB_DIR=. ;;
esac

# Config files above this size are not read (a hostile before-tree file
# must not stall the hook); lines above this length are not parsed.
_HARNESS_CFG_MAX_BYTES=65536
_HARNESS_CFG_MAX_LINE=320

# One ADR-6 skip line for the config loader (format of lib-bundle.sh
# _emit_skip, which is not guaranteed to be sourced here).
_harness_cfg_skip() {
  printf 'tcs-git-helpers: harness config skipped — %s. %s.\n' "$1" "$2" >&2
}

# Write blob <rev>:<path> to file <tmp>. Returns 0 when written. A path
# missing in <rev> returns 1 silently (defaults, not an error); a blob over
# _HARNESS_CFG_MAX_BYTES or a failed read returns 1 after one skip line.
# `cat-file blob` instead of `git show`: no textconv, no pager.
_harness_cfg_read() {
  local size
  GIT_NO_LAZY_FETCH=1 git cat-file -e "$1:$2" 2>/dev/null || return 1
  size=$(GIT_NO_LAZY_FETCH=1 git cat-file -s "$1:$2" 2>/dev/null) || size=""
  case "$size" in
    ''|*[!0123456789]*) ;;
    *)
      if [ "$size" -gt "$_HARNESS_CFG_MAX_BYTES" ]; then
        _harness_cfg_skip "$2 is larger than 64 KiB" "Defaults apply"
        return 1
      fi
      GIT_NO_LAZY_FETCH=1 git cat-file blob "$1:$2" > "$3" 2>/dev/null \
        && return 0 ;;
  esac
  _harness_cfg_skip "could not read $2" "Defaults apply"
  return 1
}

# Strip a trailing CR and surrounding whitespace from $1 into _harness_trim.
# Two pattern removals, not a loop: linear in the length of $1.
_harness_trim_into() {
  local s=${1%$'\r'} lead trail
  lead=${s%%[![:space:]]*}; s=${s#"$lead"}
  trail=${s##*[![:space:]]}; _harness_trim=${s%"$trail"}
}

# Read TCS_ENABLE_HARNESS_CHECK from the .config copy in file $1 into
# HARNESS_ENABLED. The parser runs in a subshell so the before-tree TCS_*
# keys never reach the caller, and the environment never overrides the
# file. Its per-line warnings are dropped: the hook's own parse of the same
# file reports them; only a rejected harness value gets one skip line.
# Lines over _HARNESS_CFG_MAX_LINE characters are dropped first: the parser
# strips leading blanks one character at a time before its own length cap.
_harness_cfg_enabled() {
  local val raw kept="" nl='
'
  while IFS= read -r raw || [ -n "$raw" ]; do
    [ "${#raw}" -gt "$_HARNESS_CFG_MAX_LINE" ] || kept=$kept$raw$nl
  done < "$1"
  printf '%s' "$kept" > "$1" || return 0
  val=$( unset TCS_ENABLE_HARNESS_CHECK
         command -v parse_tcs_config >/dev/null 2>&1 \
           || . "$_HARNESS_LIB_DIR/lib-config-parser.sh"
         parse_tcs_config "$1" 2>/dev/null
         printf '%s' "${TCS_ENABLE_HARNESS_CHECK-}" ) || val=""
  case "$val" in
    0|1) HARNESS_ENABLED=$val; return 0 ;;
  esac
  while IFS= read -r raw || [ -n "$raw" ]; do
    _harness_trim_into "$raw"
    case "$_harness_trim" in
      TCS_ENABLE_HARNESS_CHECK=*)
        _harness_cfg_skip "invalid TCS_ENABLE_HARNESS_CHECK in .githooks/.config" \
          "Using the default 1"
        return 0 ;;
    esac
  done < "$1"
}

# Read +glob / -glob rules from the harness-paths copy in file $1 into
# HARNESS_EXTEND / HARNESS_EXCLUDE. Comments and blank lines are ignored;
# all other lines, and any line over _HARNESS_CFG_MAX_LINE characters, are
# counted and reported in one skip line.
_harness_cfg_rules() {
  local raw line glob unknown=0 nl='
'
  while IFS= read -r raw || [ -n "$raw" ]; do
    if [ "${#raw}" -gt "$_HARNESS_CFG_MAX_LINE" ]; then
      unknown=$((unknown + 1)); continue
    fi
    _harness_trim_into "$raw"
    line=$_harness_trim
    case "$line" in
      ''|\#*) continue ;;
    esac
    _harness_trim_into "${line#[+-]}"
    glob=$_harness_trim
    if [ -n "$glob" ]; then
      case "$line" in
        +*) HARNESS_EXTEND=${HARNESS_EXTEND:+$HARNESS_EXTEND$nl}$glob; continue ;;
        -*) HARNESS_EXCLUDE=${HARNESS_EXCLUDE:+$HARNESS_EXCLUDE$nl}$glob; continue ;;
      esac
    fi
    unknown=$((unknown + 1))
  done < "$1"
  [ "$unknown" -eq 0 ] && return 0
  _harness_cfg_skip "$unknown unrecognised line(s) in .githooks/harness-paths" \
    "Use +<glob> or -<glob>"
}

# harness_load_config <before>   (SDD Data Storage Changes, ADR-7)
# Sets HARNESS_ENABLED (0|1, default 1), HARNESS_EXTEND and HARNESS_EXCLUDE
# (newline-separated globs, default empty) from .githooks/.config and
# .githooks/harness-paths in commit <before> (a commit id, or HEAD in INDEX
# mode). Never reads the working tree or the index, so a pull cannot change
# the config of its own check. A missing file means defaults; any failure
# means defaults plus one skip line. Prints nothing to stdout; returns 0.
# Cleans up its temp file itself: a trap here would replace the hook's.
harness_load_config() {
  local rev tmp
  HARNESS_ENABLED=1 HARNESS_EXTEND="" HARNESS_EXCLUDE=""
  case "${1:-}" in
    ''|-*) _harness_cfg_skip "state before the operation is not a commit" \
             "Defaults apply"; return 0 ;;
  esac
  _harness_rev_into "$1"; rev=$_harness_rev
  if [ -z "$rev" ]; then
    _harness_cfg_skip "state before the operation is not a commit" "Defaults apply"
    return 0
  fi
  tmp=$(mktemp 2>/dev/null) || tmp=""
  if [ -z "$tmp" ]; then
    _harness_cfg_skip "could not create a temp file" "Defaults apply"
    return 0
  fi
  if _harness_cfg_read "$rev" .githooks/.config "$tmp"; then
    _harness_cfg_enabled "$tmp"
  fi
  if _harness_cfg_read "$rev" .githooks/harness-paths "$tmp"; then
    _harness_cfg_rules "$tmp"
  fi
  rm -f "$tmp"
  return 0
}

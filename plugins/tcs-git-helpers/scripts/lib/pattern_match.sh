#!/usr/bin/env bash
# scripts/lib/pattern_match.sh — POSIX ERE patterns for destructive git ops
#
# CONSTRAINTS (CON-1, CON-9 from SDD):
#   - bash 3.2 compatible (macOS default `/bin/bash` 3.2.57).
#   - Patterns MUST compile on both regex engines bash is built against:
#     BSD/libc (macOS) and GNU/glibc (Linux, Docker). A pattern that fails to
#     compile makes `[[ =~ ]]` return 2, which every caller here reads as
#     "no match" — the guard then fails OPEN and silently allows the command.
#   - Whitespace: [[:space:]]+ — NEVER \s. `\s` is a PCRE extension: glibc
#     accepts it, BSD does not, so it silently stops matching on macOS.
#   - Word boundaries: ([^[:alnum:]_]|$) — NEVER \b, and NEVER the BSD-only
#     [[:<:]] / [[:>:]]. glibc rejects [[:<:]]/[[:>:]] outright
#     ("Invalid character class name"), which is the fail-open case above.
#     ([^[:alnum:]_]|$) is equivalent for a *trailing* boundary in a substring
#     match: it requires the next character to be a non-word char, or the end
#     of the string. It consumes that character, so only use it pattern-final.
#   - Non-space runs: [^[:space:]]+.
#
# PURPOSE:
#   Source of truth for the regex constants used by the PreToolUse:Bash
#   dispatcher (`scripts/block-bad-git-ops.sh`) and any other hook that
#   needs to recognise destructive or stateful git command shapes.
#
# DESIGN:
#   Each canonical destructive pattern from PRD §Feature M7 has its own
#   exported PATTERN_<NAME> constant so it can be re-used across hooks
#   without duplication. The single helper `_match_command` runs a bash
#   `[[ =~ ]]` regex match (substring, not anchored) so compound forms
#   like `cd foo && git ...` match too.
#
# COVERAGE (PRD §Feature M7 destructive list — 14+ canonical patterns):
#     1. git reset --hard                    -> PATTERN_RESET_HARD
#     2. git clean -f / -fx / --force        -> PATTERN_CLEAN_FORCE
#     3. git checkout .                      -> PATTERN_CHECKOUT_DOT
#     4. git checkout -- <path>              -> PATTERN_CHECKOUT_PATH
#     5. git restore --worktree --source / --staged -> PATTERN_RESTORE_DESTRUCTIVE
#     6. git branch -D                       -> PATTERN_BRANCH_FORCE_DELETE
#     7. git stash drop / clear              -> PATTERN_STASH_DESTROY
#     8. git reflog expire                   -> PATTERN_REFLOG_EXPIRE
#     9. git commit --no-verify / -n         -> PATTERN_NO_VERIFY
#    10. git push (any)                      -> PATTERN_PUSH         [M1]
#    11. git push --force (NOT --force-with-lease) -> PATTERN_PUSH_FORCE
#    12. git push --delete <branch>          -> PATTERN_PUSH_DELETE_FLAG
#    13. git push <remote> :<branch>         -> PATTERN_PUSH_COLON_DELETE
#    14. gh api ... git/refs ... DELETE       -> PATTERN_GH_REF_DELETE_A/B
#    15. git checkout -b / git switch -c     -> PATTERN_BRANCH_CREATE  [M2]
#    16. git checkout / git switch <branch>  -> PATTERN_BRANCH_RESUME  [M3]
#    17. git -c core.hooksPath=...           -> PATTERN_HOOKSPATH_INLINE
#    18. git config core.hooksPath ...       -> PATTERN_HOOKSPATH_CONFIG
#    19. gh pr merge / gh api PUT .../merge  -> PATTERN_GH_PR_MERGE, PATTERN_GH_API_PR_MERGE_A/B [#292]

# ---------------------------------------------------------------------------
# Destructive operation patterns (PRD §Feature M7)
# ---------------------------------------------------------------------------

# Shared anchor for every git pattern (#171). `git` must be a command word:
# preceded by the start of the clause or by a character that cannot belong to
# a path segment's NAME -- so `/usr/bin/git`, `(git`, `'git` and `"git` count,
# while `/r/.git reset` and `my-git reset` do not. The old anchor,
# `git[[:space:]]+`, matched any substring, so a path ending in `.git`
# satisfied it for the wrong reason.
#
# Global options between `git` and the subcommand (`-C <path>`, `-c k=v`,
# `--no-pager`, `--git-dir=…`) are NOT handled here: _clausify adds a
# normalised copy of each clause with them removed (see _normalize_git_clause),
# so every pattern below stays written against the plain form.
_GIT_CMD='(^|[^[:alnum:]_.-])git[[:space:]]+'

# git reset --hard [<ref>]
PATTERN_RESET_HARD="$_GIT_CMD"'reset[[:space:]]+--hard([^[:alnum:]_]|$)'

# git clean -f / -fx / -fX / -Xf / -dfx / --force  (any bundle containing f or x, --force)
# `-[a-zA-Z]*[fx]` allows uppercase neighbours (e.g. `-fX`, `-Xf`) — `-X` removes
# only ignored files which is destructive when combined with `-f`. Substring-match
# means trailing `X` after a matched `-f` does not block the match.
PATTERN_CLEAN_FORCE="$_GIT_CMD"'clean[[:space:]]+(-[a-zA-Z]*[fx]|--force)'

# git clean -n / --dry-run: removes nothing, whatever else is bundled with it
# (`-ndx`, `-n -f`). A clause matching this is exempt from CLEAN_FORCE (#268).
# The flag must start a token, so a path such as `src/x-node` is not `-n`.
PATTERN_CLEAN_DRY_RUN="$_GIT_CMD"'clean[[:space:]](.*[[:space:]])?(-[a-zA-Z]*n[a-zA-Z]*|--dry-run)([[:space:]]|$)'

# git checkout .   (require . to be its own argument: end-of-string or whitespace next)
PATTERN_CHECKOUT_DOT="$_GIT_CMD"'checkout[[:space:]]+\.([[:space:]]|$)'

# git checkout -- <path>
PATTERN_CHECKOUT_PATH="$_GIT_CMD"'checkout[[:space:]]+--[[:space:]]+[^[:space:]]+'

# git restore --worktree --source=<ref> ...   OR   --source=<ref> --worktree ...   OR   --staged ...
# Both flag orderings of --worktree + --source are equally valid git invocations
# and equally destructive — match either.
PATTERN_RESTORE_DESTRUCTIVE="$_GIT_CMD"'restore[[:space:]]+(.*--worktree.*--source.*|.*--source.*--worktree.*|.*--staged.*)'

# git restore .   |   git restore :/   (the whole working tree, like `git checkout .`)
# A whole-tree pathspec as its own argument, anywhere after `restore` (#268).
PATTERN_RESTORE_ALL="$_GIT_CMD"'restore([[:space:]]+[^[:space:]]+)*[[:space:]]+(\.|:/)([[:space:]]|$)'

# git restore <dir>/ | <glob> | :(magic)… | --pathspec-from-file=…
# A pathspec that can cover many files, so it reads like `git restore .`. A
# single named file stays allowed: discarding its own edit is routine for an
# agent, and the override it would need every time teaches overriding.
# A directory named without its trailing `/` is caught by the dispatcher's
# filesystem check (_check_restore_directory), not by this pattern. A QUOTED
# pathspec is blanked by _clausify and is not seen at all (see _match_clauses).
PATTERN_RESTORE_MULTI="$_GIT_CMD"'restore([[:space:]]+[^[:space:]]+)*[[:space:]]+([^-[:space:]][^[:space:]]*/|[^-[:space:]]*[][*?][^[:space:]]*|:\([^[:space:]]*|--pathspec-from-file[^[:space:]]*)([[:space:]]|$)'

# Any `git restore` with arguments -- selects the clauses the directory check reads.
PATTERN_RESTORE_ANY="$_GIT_CMD"'restore[[:space:]]+[^[:space:]]'

# git branch -D <name>   (capital D = force delete; lowercase -d is the safe form)
PATTERN_BRANCH_FORCE_DELETE="$_GIT_CMD"'branch[[:space:]]+-D([^[:alnum:]_]|$)'

# git stash drop / git stash clear
PATTERN_STASH_DESTROY="$_GIT_CMD"'stash[[:space:]]+(drop|clear)([^[:alnum:]_]|$)'

# git reflog expire ...   (kills the recovery net)
PATTERN_REFLOG_EXPIRE="$_GIT_CMD"'reflog[[:space:]]+expire([^[:alnum:]_]|$)'

# git commit ... --no-verify   |   git commit ... -n
# Caveat: bundled-flag forms like `-nm "msg"` (shell-parsed as -n + -m) are NOT
# detected — the trailing boundary requires a word→non-word transition, and
# `n` followed by another word char (`m`) has none. Accepted trade-off: PRD M7 lists `-n` as the
# canonical form. Widening to `-[a-zA-Z]*n` would also flag the discrete flag
# bundle `-an` (= -a + -n) which is correct in spirit, but the design choice in
# v1.0 is to stay specific to the canonical forms documented in the PRD.
#
# NOTE: Dispatchers must call _match_no_verify instead of _match_command
# directly so that compound commands like `git commit && echo -n` do not
# produce a false-positive. See _match_no_verify below.
#
# `git push --no-verify` and `git merge --no-verify` skip the pre-push and
# pre-merge-commit hooks the same way (#268). Long form only: for push, `-n`
# is --dry-run.
PATTERN_NO_VERIFY="$_GIT_CMD"'(commit.*(--no-verify|-n([^[:alnum:]_]|$))|(push|merge)[[:space:]](.*[[:space:]])?--no-verify([[:space:]]|$))'

# ---------------------------------------------------------------------------
# Push patterns (M1 closed-PR check + M7 destructive push variants)
# ---------------------------------------------------------------------------

# git push (any form) — used by M1 closed-PR check; not destructive on its own
PATTERN_PUSH="$_GIT_CMD"'push([^[:alnum:]_]|$)'

# git push ... --force | -f | -uf | +<refspec>   (NEGATIVE: must NOT match --force-with-lease)
#
# The flag must start a token, so a branch named `feat/foo-fix` is not `-f`.
# Why not the usual ([^[:alnum:]_]|$) boundary after it? Because `-` is
# non-word, so it DOES match between `e` and `-` in `--force-with-lease`. The
# boundary here excludes `-` and accepts anything else: whitespace, end of
# string, and the `"`/`'`/`)` that close a `bash -c "…"` payload or a
# `( … )` subshell (#268: those used to slip through).
# A `+<refspec>` forces that one ref, like --force.
PATTERN_PUSH_FORCE="$_GIT_CMD"'push[[:space:]](.*[[:space:]])?(--force|-[a-zA-Z]*f[a-zA-Z]*|\+[^[:space:]]+)([^[:alnum:]_-]|$)'

# git push ... --delete <branch>   (long-form remote branch delete)
PATTERN_PUSH_DELETE_FLAG="$_GIT_CMD"'push[[:space:]]+(.+[[:space:]]+)?--delete([^[:alnum:]_]|$)'

# git push <remote> :<branch>   (refspec-form remote branch delete)
PATTERN_PUSH_COLON_DELETE="$_GIT_CMD"'push[[:space:]]+[^[:space:]]+[[:space:]]+:[^[:space:]]+'

# ---------------------------------------------------------------------------
# Branch create / resume (M2 / M3)
# ---------------------------------------------------------------------------

# git checkout -b <name>   |   git switch -c <name>
PATTERN_BRANCH_CREATE="$_GIT_CMD"'(checkout[[:space:]]+-b|switch[[:space:]]+-c)[[:space:]]+[^[:space:]]+'

# git checkout <branch>   |   git switch <branch>   (bare; not a flag, not a path)
# Anchored with $ so trailing args are not allowed (avoids matching pathspec forms).
# The capture excludes leading `-` (so `-b`/`-c` flag forms do NOT match) and
# leading `.` (so `git checkout .` and `git checkout .githooks` do NOT match —
# those are pathspecs, handled by PATTERN_CHECKOUT_DOT / PATTERN_CHECKOUT_PATH).
PATTERN_BRANCH_RESUME="$_GIT_CMD"'(checkout|switch)[[:space:]]+([^-.[:space:]][^[:space:]]*)$'

# ---------------------------------------------------------------------------
# Git commands that write .git/config (SANDBOX_CHAINED_GIT, #311)
# ---------------------------------------------------------------------------
# Under the Bash sandbox these half-complete unless the call is the bare
# command (see scripts/lib/sandbox_chain.sh). Branch creation reuses
# PATTERN_BRANCH_CREATE plus a tracking check in the hook.

# git push … -u | --set-upstream   (-u alone or in a short-option bundle)
PATTERN_PUSH_UPSTREAM="$_GIT_CMD"'push([[:space:]]+[^[:space:]]+)*[[:space:]]+(-[a-zA-Z]*u[a-zA-Z]*|--set-upstream)([[:space:]]|$)'

# git branch … --set-upstream-to | -u | --unset-upstream | --track | -t
PATTERN_BRANCH_UPSTREAM="$_GIT_CMD"'branch([[:space:]]+[^[:space:]]+)*[[:space:]]+(-u|-t|--set-upstream-to(=[^[:space:]]*)?|--unset-upstream|--track(=[^[:space:]]*)?)([[:space:]]|$)'

# git remote add | set-url | remove | rm | rename   (options before the verb allowed)
PATTERN_REMOTE_WRITE="$_GIT_CMD"'remote([[:space:]]+-[^[:space:]]+)*[[:space:]]+(add|set-url|remove|rm|rename)([[:space:]]|$)'

# ---------------------------------------------------------------------------
# core.hooksPath subversion (defeats .githooks/)
# ---------------------------------------------------------------------------

# The key, in any letter case: git config keys are case-insensitive, so
# `core.hookspath` and `CORE.HOOKSPATH` set the same key (#192). POSIX ERE has
# no case-insensitive flag, hence the bracket pairs.
_HOOKSPATH_KEY='[Cc][Oo][Rr][Ee]\.[Hh][Oo][Oo][Kk][Ss][Pp][Aa][Tt][Hh]'

# git -c core.hooksPath=... <subcommand>
PATTERN_HOOKSPATH_INLINE="$_GIT_CMD"'-c[[:space:]]+'"$_HOOKSPATH_KEY"

# git config <any options, with or without values, or a set/unset subcommand> core.hooksPath ...
# Any run of tokens may sit between `config` and the key (#192): `--file <f>`,
# `--local --replace-all`, git 2.46's `config set`. The key must end at a
# space, `=` or the clause end, so `core.hooksPathology` is not it.
PATTERN_HOOKSPATH_CONFIG="$_GIT_CMD"'config([[:space:]]+[^[:space:]]+)*[[:space:]]+'"$_HOOKSPATH_KEY"'([[:space:]=]|$)'

# ---------------------------------------------------------------------------
# gh API bypass patterns (remote ref deletion via GitHub REST API)
# ---------------------------------------------------------------------------

# gh api repos/OWNER/REPO/git/refs/heads/BRANCH -X DELETE
# gh api repos/OWNER/REPO/git/refs/heads/BRANCH --method DELETE
# (method flag AFTER the URL path)
PATTERN_GH_REF_DELETE_A='gh[[:space:]]+api[[:space:]].*git/refs/.*(-X|--method)[[:space:]]+DELETE'

# gh api -X DELETE repos/OWNER/REPO/git/refs/heads/BRANCH
# gh api --method DELETE repos/OWNER/REPO/git/refs/heads/BRANCH
# (method flag BEFORE the URL path)
PATTERN_GH_REF_DELETE_B='gh[[:space:]]+api[[:space:]].*(-X|--method)[[:space:]]+DELETE.*git/refs/'

# gh pr merge [<n>|<url>|<branch>] [flags] -- also behind an env prefix, a
# path (`/opt/homebrew/bin/gh`) or a repo flag (`gh -R o/r pr merge`) (#292).
# `--disable-auto` merges nothing; the handler skips that clause.
PATTERN_GH_PR_MERGE='(^|[^[:alnum:]_.-])gh[[:space:]]+((-R|--repo)[[:space:]]+[^[:space:]]+[[:space:]]+|--repo=[^[:space:]]+[[:space:]]+)?pr[[:space:]]+merge([[:space:]]|$)'

# gh api repos/OWNER/REPO/pulls/N/merge -X PUT   (method after the path)
# gh api -X PUT repos/OWNER/REPO/pulls/N/merge   (method before the path)
# GET on the same endpoint only asks whether the PR is merged.
PATTERN_GH_API_PR_MERGE_A='gh[[:space:]]+api[[:space:]].*pulls/[0-9]+/merge([^[:alnum:]_/]|$).*(-X|--method)[[:space:]=]*PUT'
PATTERN_GH_API_PR_MERGE_B='gh[[:space:]]+api[[:space:]].*(-X|--method)[[:space:]=]*PUT.*pulls/[0-9]+/merge([^[:alnum:]_/]|$)'

# Read-only forms (--get, --get-all, --get-regexp, git 2.46's `get`). These
# never mutate state, so a clause matching this is exempt from the
# HOOKSPATH_OVERRIDE check -- debugging like `git config --get core.hooksPath`
# needs no TCS_GIT_HELPERS_SETUP_ACTIVE. The exemption is per clause (#192): a
# read elsewhere in the command does not exempt a write.
PATTERN_HOOKSPATH_CONFIG_READ="$_GIT_CMD"'config([[:space:]]+[^[:space:]]+)*[[:space:]]+(--get|--get-all|--get-regexp|get)([[:space:]]+-[^[:space:]]+)*[[:space:]]+'"$_HOOKSPATH_KEY"'([[:space:]]|$)'

# The implicit read form: `git config [<options>] core.hooksPath` with the key
# as the clause's last token prints the value and changes nothing (#280).
# Only a read when no write flag sits in the same clause -- see
# PATTERN_HOOKSPATH_CONFIG_WRITE_FLAG; `git config --unset core.hooksPath`
# also ends with the key.
PATTERN_HOOKSPATH_CONFIG_IMPLICIT_READ="$_GIT_CMD"'config([[:space:]]+[^[:space:]]+)*[[:space:]]+'"$_HOOKSPATH_KEY"'[[:space:]]*$'

# A `git config` option or subcommand that writes: the flags and git 2.46
# subcommands that change a key while naming it last. Matching one turns an
# implicit read back into a write.
PATTERN_HOOKSPATH_CONFIG_WRITE_FLAG="$_GIT_CMD"'config([[:space:]]+[^[:space:]]+)*[[:space:]]+(--unset|--unset-all|--replace-all|--add|--edit|-e|--rename-section|--remove-section|set|unset|edit|rename-section|remove-section)([[:space:]]|$)'

# Export pattern constants so child shells (e.g. when sourced from a hook
# script that re-execs in a subshell) see them too.
export \
  PATTERN_RESET_HARD \
  PATTERN_CLEAN_FORCE \
  PATTERN_CLEAN_DRY_RUN \
  PATTERN_CHECKOUT_DOT \
  PATTERN_CHECKOUT_PATH \
  PATTERN_RESTORE_DESTRUCTIVE \
  PATTERN_RESTORE_ALL \
  PATTERN_RESTORE_MULTI \
  PATTERN_RESTORE_ANY \
  PATTERN_BRANCH_FORCE_DELETE \
  PATTERN_STASH_DESTROY \
  PATTERN_REFLOG_EXPIRE \
  PATTERN_NO_VERIFY \
  PATTERN_PUSH \
  PATTERN_PUSH_FORCE \
  PATTERN_PUSH_DELETE_FLAG \
  PATTERN_PUSH_COLON_DELETE \
  PATTERN_GH_REF_DELETE_A \
  PATTERN_GH_REF_DELETE_B \
  PATTERN_GH_PR_MERGE \
  PATTERN_GH_API_PR_MERGE_A \
  PATTERN_GH_API_PR_MERGE_B \
  PATTERN_BRANCH_CREATE \
  PATTERN_BRANCH_RESUME \
  PATTERN_HOOKSPATH_INLINE \
  PATTERN_HOOKSPATH_CONFIG \
  PATTERN_HOOKSPATH_CONFIG_READ \
  PATTERN_HOOKSPATH_CONFIG_IMPLICIT_READ \
  PATTERN_HOOKSPATH_CONFIG_WRITE_FLAG

# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

# _match_command <command> <pattern>
#   Returns 0 if <command> matches <pattern> (POSIX ERE substring match), 1 otherwise.
#   <pattern> MUST be a POSIX ERE — never PCRE. See CON-9.
#
#   The right-hand side of [[ =~ ]] is intentionally unquoted so bash treats
#   it as a regex (quoting forces literal-string match in bash 3.2+).
_match_command() {
  local cmd="$1"
  local pattern="$2"
  [[ "$cmd" =~ $pattern ]]
}

# _is_git_token <token>
#   True iff <token> names the git binary: `git` or `<path>/git`, optionally
#   behind the opening quote of a `bash -c '…'` payload or a `$(`/backtick.
_is_git_token() {
  local t="$1"
  t="${t#\$(}"
  t="${t#[\'\"\`(]}"
  case "$t" in
    git|*/git) return 0 ;;
  esac
  return 1
}

# _hookspath_config_arg <name=value>
#   True iff the `-c`/`--config-env` argument sets core.hooksPath. git config
#   keys are case-insensitive, so `core.hookspath` counts too. bash 3.2 has no
#   ${v,,}; nocasematch is 3.1+ and is restored before returning.
_hookspath_config_arg() {
  local key="${1%%=*}" rc=1 restore=""
  shopt -q nocasematch || restore=1
  shopt -s nocasematch
  case "$key" in
    core.hookspath) rc=0 ;;
  esac
  [ -n "$restore" ] && shopt -u nocasematch
  return "$rc"
}

# _normalize_git_clause <clause>
#   Returns <clause> with git's global options removed from every git
#   invocation in it (#171): `git -C /r -c k=v --no-pager reset --hard` →
#   `git reset --hard`. The destructive patterns are written against the plain
#   form; without this, any global option in between disarmed 18 of them.
#
#   Options taking the NEXT token as their value: -C, -c, --git-dir,
#   --work-tree, --namespace, --config-env, --super-prefix. Every other
#   leading `-…` token (`--no-pager`, `-P`, `--bare`, the `=` forms) is
#   dropped alone. An unknown option is dropped too: that direction exposes
#   the subcommand, so the guard matches more, never less.
#
#   One exception: a -c/--config-env that sets core.hooksPath is re-emitted
#   as `-c core.hooksPath=…` so PATTERN_HOOKSPATH_INLINE still sees it, in
#   canonical case.
#
#   Tokens are rejoined with single spaces; patterns use [[:space:]]+, so that
#   loses nothing they look at. bash 3.2: `read -ra` and builtins only.
#
#   The result is left in _GIT_NORM rather than printed: a hot-path caller
#   (_with_normalized_clauses, once per clause on every Bash tool call) would
#   otherwise pay a `$(…)` subshell fork per clause. _normalize_git_clause
#   wraps it for callers that want stdout.
_GIT_NORM=""
_normalize_git_clause_into() {
  local -a toks
  local out="" i=0 n t v
  # Fast path: nothing to strip unless a dash token follows a git. No
  # here-string (a temp file in bash 3.2) for the common case.
  case "$1" in
    *git[[:space:]]*-*) ;;
    *) _GIT_NORM="$1"; return 0 ;;
  esac
  read -ra toks <<< "$1"
  n=${#toks[@]}
  while [ "$i" -lt "$n" ]; do
    t="${toks[$i]}"
    out="${out}${out:+ }${t}"
    i=$((i + 1))
    _is_git_token "$t" || continue
    while [ "$i" -lt "$n" ]; do
      t="${toks[$i]}"
      case "$t" in
        -C|--git-dir|--work-tree|--namespace|--super-prefix)
          i=$((i + 2)) ;;
        -c|--config-env)
          v="${toks[$((i + 1))]:-}"
          if _hookspath_config_arg "$v"; then
            out="${out} -c core.hooksPath=${v#*=}"
          fi
          i=$((i + 2)) ;;
        --config-env=*)
          v="${t#--config-env=}"
          if _hookspath_config_arg "$v"; then
            out="${out} -c core.hooksPath=${v#*=}"
          fi
          i=$((i + 1)) ;;
        -*)
          i=$((i + 1)) ;;
        *)
          break ;;
      esac
    done
  done
  _GIT_NORM="$out"
}

_normalize_git_clause() {
  _normalize_git_clause_into "$1"
  printf "%s" "$_GIT_NORM"
}

# _git_dash_c_dir <clause>
#   The directory the clause's first git invocation runs in, as named by its
#   `-C` options; empty when there are none. Successive -C values combine the
#   way git combines them: a relative one is joined onto the previous, an
#   absolute one resets. Relative results stay relative -- the caller resolves
#   them against its own working directory.
_git_dash_c_dir() {
  local -a toks
  local dir="" i=0 n t v
  read -ra toks <<< "$1"
  n=${#toks[@]}
  while [ "$i" -lt "$n" ]; do
    t="${toks[$i]}"
    i=$((i + 1))
    _is_git_token "$t" || continue
    while [ "$i" -lt "$n" ]; do
      t="${toks[$i]}"
      case "$t" in
        -C)
          v="${toks[$((i + 1))]:-}"
          case "$v" in
            /*) dir="$v" ;;
            "") ;;
            *) dir="${dir:+$dir/}$v" ;;
          esac
          i=$((i + 2)) ;;
        -c|--git-dir|--work-tree|--namespace|--config-env|--super-prefix)
          i=$((i + 2)) ;;
        -*)
          i=$((i + 1)) ;;
        *)
          break ;;
      esac
    done
    break
  done
  printf '%s' "$dir"
}

# _strip_quoted <command>
#   Returns <command> with content inside single- and double-quoted segments
#   replaced by spaces (token boundaries preserved). Used to prevent regex
#   patterns whose `.*` would otherwise bridge from the real argv into a
#   quoted message body (e.g. NO_VERIFY matching `-n,` inside `-m "...-n,..."`).
#
#   Scope: applied ONLY where a verb commonly carries a quoted message body
#   (currently just NO_VERIFY's `git commit -m "..."`). Other patterns must
#   keep using raw $CMD — see block-bad-git-ops.sh dispatcher.
#
#   Known limitations (documented; users hit them rarely and have the v2.2.0
#   `CLAUDE_ALLOW_NO_VERIFY=1` inline-override path as escape hatch):
#     - Nested quotes inside command substitution (e.g. "$(printf "x")") may
#       confuse the scanner: the inner `"` is read as closing the outer dq.
#       The heredoc form `"$(cat <<'EOF' …EOF)"` is NOT affected because the
#       outer `"..."` contains no inner `"` characters.
#     - Backslash-escaping inside double quotes is honored (`\"` does not
#       close the dq). Single quotes follow POSIX — no escapes inside.
#       Only the ONE character before the `"` is looked at: `"\\"` stays open.
#
#   Linear (spec 021 T1.5). The scanner used to step one character at a time
#   with `${cmd:$i:1}`, which re-walks the string from its start on every
#   step (character offsets, in a UTF-8 locale), and appended to a growing
#   result: quadratic, 3.2 s at 10 KB. It now cuts the command at the four
#   characters that can change state — ' " $ ) — with four nested word
#   splits (one linear pass each; never a per-step re-slice, never `${s//}`,
#   which is quadratic in bash 3.2), and handles each run between two cuts
#   as one step, printed as soon as it is decided: kept verbatim in code,
#   one space per character inside quotes. Character for character the same
#   as the stepping scanner, in any locale (tests/bats/lib_strip_linear.bats
#   holds it to a frozen copy of it).
#
#   One step is <cut> <run>: the cut character before the run ("" at the
#   start) and the text up to the next cut, which contains none of the four.
#     S: everything is blanked; `'` returns to N.
#     D: everything is blanked; `"` returns to N unless the character before
#        it is `\`.
#        $( ... ) inside a double-quoted string is still CODE. Enter it in
#        normal state so its command is matched, and remember to come back
#        to D — otherwise the substitution's own quotes desync the outer one.
#     N: runs are kept; `'` and `"` open a quote; `$(` opens a substitution
#        (saving the state to return to); `)` closes the innermost one, or
#        is kept when none is open. Quote and substitution characters are
#        blanked; a `$` without `(` is kept.
#   Whether a cut `$` is `$(` is read off the run after it.
#   `for p in $text$cut` (cut appended, unquoted) yields exactly one piece
#   more than <text> has cuts: word splitting drops one trailing empty field,
#   and this way that field is the appended one. The pieces are expanded
#   before the loop runs, so an inner loop's IFS does not disturb an outer
#   one.
#
#   bash 3.2 compatible: word splitting and parameter expansion, no
#   associative arrays, no mapfile, no function call per step (each one
#   costs more than the step). Globbing is off while it splits and restored
#   afterwards.
_strip_quoted() {
  local state="N"        # N=normal (code), S=single-quoted, D=double-quoted
  local stack=""         # one saved state char per open $( — innermost first
  local bs=0             # 1: the last run ended in `\`
  local c1="'" c2='"' c3='$' c4=')' p1 p2 p3 run d1 d2 d3 d cut
  local noglob=1 IFS
  case "$-" in *f*) ;; *) noglob=0; set -f ;; esac
  IFS="$c1"; d1=""
  for p1 in $1$c1; do
    IFS="$c2"; d2="$d1"
    for p2 in $p1$c2; do
      IFS="$c3"; d3="$d2"
      for p3 in $p2$c3; do
        IFS="$c4"; d="$d3"
        for run in $p3$c4; do
          cut=" "
          case "$state$d" in
            N|S|D) cut="" ;;
            S\') state="N" ;;
            D\") [ "$bs" -eq 1 ] || state="N" ;;
            N\') state="S" ;;
            N\") state="D" ;;
            N\$|D\$)
              case "$run" in
                "("*)
                  stack="${state}${stack}"
                  state="N"
                  cut="  "
                  run="${run#?}"
                  ;;
                *) [ "$state" = "D" ] || cut='$' ;;
              esac
              ;;
            N\))
              if [ -n "$stack" ]; then
                state="${stack:0:1}"
                stack="${stack:1}"
              else
                cut=")"
              fi
              ;;
          esac
          if [ "$state" = "N" ]; then
            printf '%s%s' "$cut" "$run"
          else
            printf '%s%*s' "$cut" "${#run}" ''
          fi
          case "$run" in *\\) bs=1 ;; *) bs=0 ;; esac
          d="$c4"
        done
        d3="$c3"
      done
      d2="$c2"
    done
    d1="$c1"
  done
  [ "$noglob" -eq 1 ] || set +f
}

# _strip_heredocs <command>
#   Blanks heredoc BODIES, keeping the line that opens them.
#
#   A heredoc body is data on stdin — `git commit -F - <<EOF … EOF` carries a
#   commit message, and a destructive literal described in it is prose, not an
#   instruction. Must run BEFORE _strip_quoted: a quoted delimiter (<<'EOF')
#   would otherwise be blanked, leaving a `<<` with nothing to match the
#   terminator against, and the body still in scope.
#
#   Exception, same principle as _clausify's shell-executor guard: when the
#   heredoc feeds a shell (`bash <<EOF`), the body is CODE. Left intact.
#
#   Not stripped: `<<<` here-strings — those are single-line and _strip_quoted
#   already handles their quoting.
#
#   Linear (spec 021 T1.5): each line is printed as it is read instead of
#   being appended to a growing result, which copied the whole result on
#   every line.
#
#   bash 3.2 compatible: read loop, no mapfile.
_strip_heredocs() {
  local line rest delim="" trimmed
  while IFS= read -r line; do
    if [ -n "$delim" ]; then
      trimmed="${line#"${line%%[![:space:]]*}"}"
      if [ "$line" = "$delim" ] || [ "$trimmed" = "$delim" ]; then
        delim=""
      fi
      printf '\n'
      continue
    fi
    printf '%s\n' "$line"
    case "$line" in
      *"<<"*)
        rest="${line#*<<}"
        # `<<<` is a here-string, not a heredoc.
        case "$rest" in
          "<"*) continue ;;
        esac
        # A heredoc feeding an interpreter carries code; leave it in scope.
        if _heredoc_feeds_interpreter "$line"; then
          continue
        fi
        rest="${rest#-}"
        rest="${rest#"${rest%%[![:space:]]*}"}"
        delim="${rest%%[[:space:]]*}"
        delim="${delim%%[<>|;&]*}"
        delim="${delim//\'/}"
        delim="${delim//\"/}"
        ;;
    esac
  done <<< "$1"
}

# _heredoc_feeds_interpreter <opener-line>
#   True (0) iff the first heredoc opened on <opener-line> may feed an
#   interpreter, so its body is code (#385).
#
#   The one narrowing against the whole-line check that came before #385:
#   commands before the last `;`, `&&` or `||` ahead of `<<` do not count, so
#   a `sed -i … &&` earlier on the line no longer keeps a
#   `cat >> file <<'EOF'` body in scope. Only when none of them can leave a
#   reader running that takes the body later through a file or FIFO
#   (`setsid -f bash f; cat > f <<EOF`): an `&` anywhere before `<<`, quoted
#   or not, a launcher (`setsid`, `coproc`, `screen`, `tmux`, `nohup`, …), or
#   an interpreter other than sed, awk, source or `.` in a dropped command
#   keeps the whole-line check.
#
#   Everything else is checked as before #385, on the raw text: the receiving
#   command, a `.sh` name in it included (`cat > s.sh <<EOF` may be run on a
#   later line); the rest of the line after the delimiter (`| bash`,
#   `&& ./s.sh`); and an interpreter named inside quotes
#   (`ssh host 'bash -s' <<EOF`), because only the separators in quoted text
#   are neutralised, never the names.
#   A line that cannot be split safely falls back to the whole-line check: a
#   quote left open (`x "$(bash <<EOF`), any `( ) { }`, backtick or backslash
#   outside quotes before `<<` (`bash <(cat <<EOF`, `{ bash; } <<EOF`,
#   `bash x\; <<EOF`), a `$` in the receiving command (`s=bash; $s <<EOF`),
#   or a receiving `done`, `fi` or `esac`.
#
#   Interpreters are named explicitly, not as [a-z]*sh — that also matches the
#   "sh" in `git stash`, which would leave a stash command's heredoc in scope.
#   `source` and `.` count in command position (`source /dev/stdin <<EOF`
#   runs the body).
#
#   bash 3.2 compatible.
_heredoc_feeds_interpreter() {
  local line="$1" pre rest word post s chunk run out="" q=""
  # The name ends at a space or an operator: `{ bash; }` and `(sh)` run it
  # too. Not at a quote: `--title "run under bash"` names no interpreter.
  local names='(sh|bash|zsh|ksh|dash|csh|tcsh|fish|python[0-9.]*|perl|ruby|node|awk|sed|eval)([[:space:];|&)}]|$)'
  # `source` and `.` count only in command position: `jq .`, `git add .`
  # and `--title "open source"` are arguments.
  local wide="(^|[^[:alnum:]_])${names}|(^|[;&|({\`])[[:space:]]*(source|\.)([[:space:]]|$)"
  local bg
  # The interpreters without sed, awk, source and `.`: those do not start a
  # background process in practice (`source .venv/bin/activate; …`).
  local runner='(^|[^[:alnum:]_])(sh|bash|zsh|ksh|dash|csh|tcsh|fish|python[0-9.]*|perl|ruby|node|eval)([[:space:];|&)}]|$)'
  local launch='(^|[^[:alnum:]_-])(coproc|setsid|screen|tmux|nohup|disown|at|batch|systemd-run|daemonize|start-stop-daemon)([[:space:];|&)}]|$)'
  pre="${line%%<<*}"
  rest="${line#*<<}"
  rest="${rest#-}"
  rest="${rest#"${rest%%[![:space:]]*}"}"
  word="${rest%%[[:space:]<>|;&\)]*}"
  post="${rest#"$word"}"
  if [[ "$post" =~ $wide ]]; then
    return 0
  fi
  # Neutralise the separators inside quoted text, keeping its words, so a
  # quoted `;` is no cut and a quoted `bash` still counts. Consumes whole
  # runs, never one character per step: `${s:i:1}` rescans from the start and
  # made the old _strip_quoted quadratic (spec 021 T1.5).
  s="$pre"
  while :; do
    chunk="${s%%[\"\']*}"
    out="${out}${chunk}"
    [ "$chunk" = "$s" ] && break
    s="${s#"$chunk"}"
    q="${s:0:1}"
    s="${s:1}"
    case "$s" in
      *"$q"*)
        run="${s%%"$q"*}"
        s="${s#*"$q"}"
        out="${out}${q}${run//[;&|(){\}\`\\]/ }${q}"
        q=""
        ;;
      *) break ;;
    esac
  done
  if [ -n "$q" ]; then
    [[ "$line" =~ $wide ]]
    return
  fi
  case "$out" in
    *[\(\)\{\}\`\\]*)
      [[ "$line" =~ $wide ]]
      return
      ;;
  esac
  # An earlier clause may start a reader that keeps running and reads the
  # body later through a file or FIFO (`setsid -f bash f; cat > f <<EOF`):
  # then no cut. Checked on the raw text, quotes included, because
  # `bash -c 'bash f &'` hides its `&` there. A redirect's `&` (`2>&1`,
  # `<&3`, `&>f`) starts nothing.
  bg="${pre//>&/}"
  bg="${bg//<&/}"
  bg="${bg//&>/}"
  bg="${bg//&&/}"
  case "$bg" in
    *"&"*)
      [[ "$line" =~ $wide ]]
      return
      ;;
  esac
  if [[ "$pre" =~ $launch ]]; then
    [[ "$line" =~ $wide ]]
    return
  fi
  out="${out//&&/;}"
  out="${out//||/;}"
  # A dropped clause that runs an interpreter other than sed or awk can start
  # such a reader without `&` (`python3 -c '…Popen…'`).
  case "$out" in
    *";"*)
      if [[ "${out%;*}" =~ $runner ]]; then
        [[ "$line" =~ $wide ]]
        return
      fi
      ;;
  esac
  out="${out##*;}"
  # A `$` may name the receiving command (`s=bash; $s <<EOF`).
  case "${out#"${out%%[![:space:]]*}"}" in
    done* | fi* | esac* | *"$"*)
      [[ "$line" =~ $wide ]]
      return
      ;;
  esac
  [[ "$out" =~ $wide ]]
}

# _has_shell_executor <stripped-command>
#   True (0) iff the command, already reduced by _strip_heredocs and
#   _strip_quoted, invokes a shell on a payload (`bash -c`, `sh -c`) or `eval`.
#   Called on STRIPPED text only (#213). Copied into the observability bundle
#   as _git_ops_has_shell_executor; keep the two equal (parity test:
#   plugins/tcs-helper/tests/bats/observability-git-parity.bats).
_has_shell_executor() {
  # `-c` may be bundled (`-lc`, `-ec`) or follow other options (`-e -c`,
  # `--norc -c`) (#268): every one of those still runs the payload.
  local re='(^|[^[:alnum:]_])[a-z]*sh([[:space:]]+-[-[:alnum:]]+)*[[:space:]]+-[[:alnum:]]*c[[:alnum:]]*([[:space:]]|$)'
  [[ "$1" =~ $re ]] \
    || [[ "$1" =~ (^|[^[:alnum:]_])eval([[:space:]]|$) ]]
}

# _dequote_option_values_into <command>
#   Leaves <command> in _DEQUOTED with the quotes removed from the value of a
#   git global option that takes one (`-C`, `-c`, `--git-dir`, `--work-tree`,
#   `--namespace`, `--config-env`, `--super-prefix`) (#268).
#
#   Why: _strip_quoted blanks quoted content to spaces, so `git -C "/r" reset
#   --hard` became `git -C <spaces> reset --hard`, and _normalize_git_clause
#   then took `reset` for the -C value and dropped `--hard` with it -- the
#   destructive subcommand vanished. Unquoted, the value survives stripping as
#   one token, and _git_dash_c_dir still reads the real directory from it.
#   A path value (-C, --git-dir, --work-tree) containing whitespace cannot
#   become one token by unquoting; its content is replaced with `_` instead,
#   so it still occupies exactly one argument (the stateful -C checks then fail
#   open on a path that does not exist, as with any bad -C path). Any other
#   value with whitespace is left quoted: `-c` is also `bash -c`, whose payload
#   must stay recognisable as code.
#
#   The value may not contain a quote, `$`, a backtick, a backslash, a newline
#   or a shell operator (`;&|()<>`). The regex cannot see quote state, so a
#   `"…"` it finds may really be the END of one quoted string and the START of
#   the next, with code in between: `echo 'x -c "y' && git reset --hard && echo
#   "z"`, or `echo "x -c "$(git reset --hard)" y"`. Rewriting that span would
#   hide the code. With those characters excluded, anything such a span can
#   hold is plain words of the same simple command -- arguments, never a
#   separate command.
#
#   Matched anywhere, not only after `git`: a short option name such as `-c`
#   is common elsewhere. Unquoting a single argument of another command can
#   only expose a token -- a match the guard would make anyway if that command
#   had been written unquoted -- so the direction is safe.
#
#   bash 3.2: [[ =~ ]] + parameter expansion, no subshell. Cheap glob test first.
_DEQUOTED=""
_dequote_option_values_into() {
  local s="$1" out="" m val pre
  local plain="[^\"'\$\`\\\\;&|()<>"$'\n'"]*"
  local re="[[:space:]](-C|-c|--git-dir|--work-tree|--namespace|--config-env|--super-prefix)[[:space:]]+(\"${plain}\"|'${plain}')"
  case "$s" in
    *-[Cc]*[\"\']*|*--*[\"\']*) ;;
    *) _DEQUOTED="$s"; return 0 ;;
  esac
  while [[ "$s" =~ $re ]]; do
    m="${BASH_REMATCH[0]}"
    val="${BASH_REMATCH[2]}"
    val="${val:1:${#val}-2}"
    case "$val" in
      *[[:space:]]*)
        case "${BASH_REMATCH[1]}" in
          -C|--git-dir|--work-tree) val="${val//?/_}" ;;
          # `-c` is also `bash -c`: a payload with spaces is CODE, and must
          # stay quoted for the shell-executor guard to see it as such.
          *) val="${BASH_REMATCH[2]}" ;;
        esac ;;
      "") val="_" ;;
    esac
    pre="${s%%"$m"*}"
    out="${out}${pre}${m%"${BASH_REMATCH[2]}"}${val}"
    s="${s#*"$m"}"
  done
  _DEQUOTED="${out}${s}"
}

# _clausify <command>
#   Returns <command> reduced to its real command clauses, one per line:
#     1. heredoc bodies blanked (via _strip_heredocs), then quoted content
#        blanked (via _strip_quoted), so git-op literals inside commit/PR
#        bodies, echo/printf payloads and heredocs disappear. Order matters:
#        a quoted delimiter (<<'EOF') must survive long enough to match its
#        own terminator. Command substitutions are NOT blanked — they execute,
#        so their content stays in scope and only their quoting is stripped;
#     2. shell separators (&&, ||, |, ;, &) normalized to newlines so an
#        unbounded `.*` in a pattern cannot bridge across into a sibling command.
#   Compute ONCE per hook invocation and reuse across patterns (the stripping is the
#   only step that walks the whole command; do it once, not per pattern — CON-2).
#
#   Separator order matters: two-char operators (&&, ||) FIRST, else `&`/`|`
#   would half-consume them. bash 3.2 compatible.
_clausify() {
  local s NL
  NL=$'\n'
  local stripped
  _dequote_option_values_into "$1"
  s="$_DEQUOTED"
  stripped="$(_strip_heredocs "$s")"
  stripped="$(_strip_quoted "$stripped")"
  # Shell-executor guard: when the command invokes a shell on a quoted payload
  # (`bash -c '…'`, `sh -c "…"`, `eval '…'`), that payload is CODE, not data —
  # a destructive op hidden in a subshell must still be caught. Leave it intact
  # (raw whole-command match) rather than blanking the quotes. Conservative: an
  # ambiguous executor falls back to the original substring behaviour.
  # Detected on the STRIPPED text (#213): a `bash -c` that a heredoc body or a
  # commit message merely mentions executes nothing, and must not switch off
  # stripping for the whole command. Executors that do run survive stripping —
  # `$( … )` stays code inside double quotes, and a heredoc feeding a shell
  # keeps its body.
  if _has_shell_executor "$stripped"; then
    _with_normalized_clauses "$s"
    return 0
  fi
  s="$stripped"
  s="${s//&&/$NL}"
  s="${s//||/$NL}"
  s="${s//|/$NL}"
  s="${s//;/$NL}"
  s="${s//&/$NL}"
  _with_normalized_clauses "$s"
}

# _with_normalized_clauses <clauses>
#   Prints each clause, followed -- when it differs -- by its
#   _normalize_git_clause form (#171). The raw clause stays first and in
#   place: a caller that maps a match back to its clause (_clause_target_dir)
#   reads the -C path from it, and no existing match is lost.
_with_normalized_clauses() {
  local clause norm out="" NL
  NL=$'\n'
  # Fast path: most Bash tool calls have no git with an option at all; they
  # pay nothing beyond this one glob test, as before #171.
  case "$1" in
    *git[[:space:]]*-*) ;;
    *) printf "%s" "$1"; return 0 ;;
  esac
  while IFS= read -r clause; do
    out="${out}${clause}${NL}"
    _normalize_git_clause_into "$clause"
    norm="$_GIT_NORM"
    if [ -n "$norm" ] && [ "$norm" != "$clause" ]; then
      out="${out}${norm}${NL}"
    fi
  done <<< "$1"
  printf '%s' "${out%"$NL"}"
}

# _match_clauses <clausified> <pattern>
#   True (0) iff <pattern> matches any clause of <clausified> (output of
#   _clausify). Use this — not raw _match_command against $CMD — for every
#   dispatch pattern, so a git-op literal quoted inside another command's
#   argument does not trip a false denial (#42 sibling fix).
#
#   Trade-off: a dangerous token that is itself a quoted required argument
#   (e.g. `git checkout -b "name with spaces"`, `git push o ":br"`) is blanked
#   and will not match. Such quoted forms are vanishingly rare and the inline
#   `CLAUDE_ALLOW_<RULE>=1` override remains available.
#
#   bash 3.2 compatible: here-string + read loop, no mapfile.
_match_clauses() {
  local clause
  while IFS= read -r clause; do
    _match_command "$clause" "$2" && return 0
  done <<< "$1"
  return 1
}

# _match_clauses_unless <clausified> <pattern> <exempt-pattern>
#   True (0) iff some clause matches <pattern> and does NOT match
#   <exempt-pattern>. The exemption is judged per clause: a read-only clause
#   elsewhere in the command must not exempt a write in a sibling (#192).
_match_clauses_unless() {
  local clause
  while IFS= read -r clause; do
    _match_command "$clause" "$3" && continue
    _match_command "$clause" "$2" && return 0
  done <<< "$1"
  return 1
}

# _match_hookspath_config_write <clausified>
#   True (0) iff some clause writes core.hooksPath via `git config`. Judged per
#   clause (#192). A clause is a read, and skipped, when it uses an explicit
#   read flag, or names the key last with no write flag in it (#280).
_match_hookspath_config_write() {
  local clause
  while IFS= read -r clause; do
    _match_command "$clause" "$PATTERN_HOOKSPATH_CONFIG_READ" && continue
    if _match_command "$clause" "$PATTERN_HOOKSPATH_CONFIG_IMPLICIT_READ" \
      && ! _match_command "$clause" "$PATTERN_HOOKSPATH_CONFIG_WRITE_FLAG"; then
      continue
    fi
    _match_command "$clause" "$PATTERN_HOOKSPATH_CONFIG" && return 0
  done <<< "$1"
  return 1
}

# _match_no_verify <command>
#   True (0) iff a genuine --no-verify / -n flag belongs to a `git commit` clause.
#   Splits on shell separators so PATTERN_NO_VERIFY's `.*` cannot bridge from
#   `git commit` into a sibling command's `-n` (e.g. `git commit && echo -n`).
#
#   Separator normalization order: two-char operators FIRST (&&, ||), then
#   single-char (|, ;, &), so `&&`/`||` are not half-consumed by `&`/`|`.
#   The here-string `<<<` appends a trailing newline which produces an empty
#   final clause; empty clauses cannot match PATTERN_NO_VERIFY.
#
#   bash 3.2 compatible: `${var//pat/repl}` and `<<<` are both available in
#   bash 3.2.57 (macOS default). `$'\n'` in parameter-substitution replacement
#   is handled via a NL variable to ensure compatibility.
_match_no_verify() {
  _match_clauses "$(_clausify "$1")" "$PATTERN_NO_VERIFY"
}

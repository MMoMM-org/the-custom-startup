#!/usr/bin/env bats
#
# tests/bats/lib-harness.bats
#
# Test suite for templates/githooks/lib-harness.sh (spec 028, T1.1):
# harness_classify and harness_sanitize; T1.2: harness_collect;
# T1.3: harness_range_from_merge, harness_range_from_checkout;
# T1.4: harness_load_config; T1.5: harness_resolve_refs.
#
# Spec references:
#   - SDD §Example: Classification and sanitising
#   - SDD §ADR-4 (classification table), §ADR-8 (sanitiser contract)
#   - PRD Business Rules 1-5, 7; AC-1.4, AC-1.5, AC-1.7, AC-4.5, AC-6.3,
#     AC-6.4, AC-8.1

bats_require_minimum_version 1.5.0

load 'lib/helpers'

setup() {
  TESTS_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")" && pwd)"
  PLUGIN_ROOT="$(cd "$TESTS_DIR/../.." && pwd)"
  LIB="$PLUGIN_ROOT/templates/githooks/lib-harness.sh"
  export TESTS_DIR PLUGIN_ROOT LIB
  HARNESS_EXTEND=""
  HARNESS_EXCLUDE=""
  # shellcheck source=/dev/null
  . "$LIB"
}

# One input record: status, mode, path, symlink target (optional).
_rec() {
  printf '%s\t%s\t%s\t%s\0' "$1" "$2" "$3" "${4:-}"
}

# Classified output, one record per line, fields joined by '|'.
_cls() {
  harness_classify | tr '\0\t' '\n|'
}

# Tier of a single record: path [mode] [target] [status].
_tier() {
  _rec "${4:-M}" "${2:-100644}" "$1" "${3:-}" | _cls | cut -d'|' -f5
}

# Flags of a single record: path [mode] [target] [status].
_flags() {
  _rec "${4:-M}" "${2:-100644}" "$1" "${3:-}" | _cls | cut -d'|' -f6
}

# ---------------------------------------------------------------------------
# Built-in table: critical tier
# ---------------------------------------------------------------------------

@test "critical: agent settings files at root and nested depth" {
  for p in .claude/settings.json .claude/settings.local.json \
           .gemini/settings.json .cursor/mcp.json; do
    [ "$(_tier "$p")" = "critical" ] || { echo "root $p" >&2; return 1; }
    [ "$(_tier "a/b/$p")" = "critical" ] || { echo "nested $p" >&2; return 1; }
  done
}

@test "critical: .mcp.json and .vscode/tasks.json at root and nested depth" {
  for p in .mcp.json .vscode/tasks.json; do
    [ "$(_tier "$p")" = "critical" ] || { echo "root $p" >&2; return 1; }
    [ "$(_tier "a/b/$p")" = "critical" ] || { echo "nested $p" >&2; return 1; }
  done
}

@test "critical: .claude/hooks/** at root and nested depth" {
  [ "$(_tier .claude/hooks/x.sh)" = "critical" ]
  [ "$(_tier a/b/.claude/hooks/sub/x.sh)" = "critical" ]
}

@test "critical: .githooks/ only at repo root" {
  [ "$(_tier .githooks/post-merge)" = "critical" ]
  [ "$(_tier sub/.githooks/post-merge)" = "" ]
}

# ---------------------------------------------------------------------------
# Built-in table: instruction tier
# ---------------------------------------------------------------------------

@test "instructions: CLAUDE.md, AGENTS.md, GEMINI.md, .cursorrules, .windsurfrules at any depth" {
  for p in CLAUDE.md AGENTS.md GEMINI.md .cursorrules .windsurfrules; do
    [ "$(_tier "$p")" = "instructions" ] || { echo "root $p" >&2; return 1; }
    [ "$(_tier "a/b/$p")" = "instructions" ] || { echo "nested $p" >&2; return 1; }
  done
}

@test "instructions: .claude command, agent, skill and rule directories" {
  for d in commands agents skills rules; do
    [ "$(_tier ".claude/$d/x.md")" = "instructions" ] || { echo "root $d" >&2; return 1; }
    [ "$(_tier "pkg/.claude/$d/y/x.md")" = "instructions" ] || { echo "nested $d" >&2; return 1; }
  done
}

@test "instructions: cursor rules and GitHub Copilot instructions" {
  for p in .cursor/rules/a.mdc .github/copilot-instructions.md .github/instructions/x.md; do
    [ "$(_tier "$p")" = "instructions" ] || { echo "root $p" >&2; return 1; }
    [ "$(_tier "a/$p")" = "instructions" ] || { echo "nested $p" >&2; return 1; }
  done
}

@test "instructions: .vscode settings/extensions and other .gemini/.cursor files" {
  for p in .vscode/settings.json .vscode/extensions.json .gemini/styleguide.md .cursor/other.json; do
    [ "$(_tier "$p")" = "instructions" ] || { echo "root $p" >&2; return 1; }
    [ "$(_tier "a/$p")" = "instructions" ] || { echo "nested $p" >&2; return 1; }
  done
}

# ---------------------------------------------------------------------------
# Case, anchoring, dropping
# ---------------------------------------------------------------------------

@test "mixed case paths match the table" {
  [ "$(_tier .Claude/Settings.json)" = "critical" ]
  [ "$(_tier Sub/Claude.MD)" = "instructions" ]
  [ "$(_tier .GitHooks/pre-commit)" = "critical" ]
}

@test "non-harness paths are dropped" {
  out=$( { _rec M 100644 src/main.c; _rec A 100644 docs/claude.md.bak; \
           _rec M 100644 .claude/README.md; } | _cls)
  [ -z "$out" ]
}

@test "classify keeps the input fields and appends tier and flags" {
  out=$(_rec M 100755 .claude/hooks/x.sh | _cls)
  [ "$out" = "M|100755|.claude/hooks/x.sh||critical|" ]
}

@test "classify handles several records in one stream" {
  out=$( { _rec M 100644 src/a.c; _rec A 100644 CLAUDE.md; _rec M 100644 .mcp.json; } | _cls)
  [ "$out" = "A|100644|CLAUDE.md||instructions|
M|100644|.mcp.json||critical|" ]
}

# ---------------------------------------------------------------------------
# Symlinks and gitlinks
# ---------------------------------------------------------------------------

@test "symlink located in a harness location is critical with flag symlink" {
  [ "$(_tier .claude/hooks/run 120000 ../../x.sh)" = "critical" ]
  [ "$(_flags .claude/hooks/run 120000 ../../x.sh)" = "symlink" ]
}

@test "symlink located at an instruction path is promoted to critical" {
  [ "$(_tier docs/CLAUDE.md 120000 ../notes.md)" = "critical" ]
}

@test "symlink whose target lies in a harness location is critical" {
  [ "$(_tier lib/x 120000 ../.claude/settings.json)" = "critical" ]
  [ "$(_tier lib/y 120000 ../AGENTS.md)" = "critical" ]
  [ "$(_tier y 120000 ./.githooks//pre-commit)" = "critical" ]
}

@test "symlink with an absolute target leaves the repo and is critical" {
  [ "$(_tier docs/x 120000 /etc/x)" = "critical" ]
}

@test "symlink whose target climbs above the repo root is critical" {
  [ "$(_tier a/x 120000 ../../x)" = "critical" ]
  [ "$(_tier x 120000 ../x)" = "critical" ]
}

@test "symlink inside the repo to a non-harness path is dropped" {
  out=$( { _rec A 120000 docs/x readme.md; _rec A 120000 a/b/x ../c/d; } | _cls)
  [ -z "$out" ]
}

@test "symlink placed at a harness directory itself is critical" {
  # Replacing .claude/hooks by a link is the same threat as a file inside it.
  [ "$(_tier .claude/hooks 120000 ../payload)" = "critical" ]
  [ "$(_tier .githooks 120000 tools/hooks)" = "critical" ]
}

@test "submodule gitlink is classified by path only" {
  [ "$(_tier .claude/hooks/sub 160000)" = "critical" ]
  [ "$(_flags .claude/hooks/sub 160000)" = "" ]
  [ "$(_tier .claude/skills/x 160000)" = "instructions" ]
  out=$(_rec A 160000 vendor/lib | _cls)
  [ -z "$out" ]
}

@test "symlink replacing a whole harness directory is critical" {
  for p in .claude .vscode .github .cursor .gemini sub/.claude a/b/.vscode \
           .claude/commands .claude/skills .github/instructions .cursor/rules; do
    [ "$(_tier "$p" 120000 payload)" = "critical" ] || { echo "symlink $p" >&2; return 1; }
  done
}

@test "gitlink replacing a whole harness directory is critical" {
  for p in .claude .vscode .githooks sub/.claude .claude/hooks; do
    [ "$(_tier "$p" 160000)" = "critical" ] || { echo "gitlink $p" >&2; return 1; }
  done
  [ "$(_flags .claude 160000)" = "" ]
}

@test "directory names match case-insensitively for links" {
  [ "$(_tier .Claude 120000 payload)" = "critical" ]
  [ "$(_tier sub/.VSCode 160000)" = "critical" ]
}

@test "symlink whose target resolves to an in-repo harness directory is critical" {
  [ "$(_tier x 120000 payload/.claude)" = "critical" ]
  [ "$(_tier a/x 120000 ../.github)" = "critical" ]
  [ "$(_tier a/x 120000 ../.githooks)" = "critical" ]
}

@test ".githooks directory rule is root-anchored" {
  out=$( { _rec A 120000 sub/.githooks payload; _rec A 160000 sub/.githooks ''; \
           _rec A 120000 x sub/.githooks; } | _cls)
  [ -z "$out" ]
}

@test "links to non-harness look-alike directories are dropped" {
  out=$( { _rec A 120000 claude payload; _rec A 120000 .claudex payload; \
           _rec A 160000 my.github ''; _rec A 120000 x payload/.vscodes; } | _cls)
  [ -z "$out" ]
}

# ---------------------------------------------------------------------------
# Symlink target resolution edge cases
# ---------------------------------------------------------------------------

@test "target . resolves to the link's own directory" {
  out=$(_rec A 120000 docs/x . | _cls)
  [ -z "$out" ]
  [ "$(_tier .claude/x 120000 .)" = "critical" ]
}

@test "target .. stays in the repo when the link is nested and leaves it at the root" {
  out=$(_rec A 120000 a/x .. | _cls)
  [ -z "$out" ]
  [ "$(_tier x 120000 ..)" = "critical" ]
  [ "$(_tier .claude/hooks/x 120000 ..)" = "critical" ]
}

@test "target // is absolute and leaves the repo" {
  [ "$(_tier docs/x 120000 //)" = "critical" ]
  [ "$(_tier docs/x 120000 //etc/passwd)" = "critical" ]
}

@test "target with an in-repo .. segment is normalised" {
  [ "$(_tier x 120000 a/../.claude/settings.json)" = "critical" ]
  [ "$(_tier x 120000 a/b/../../.mcp.json)" = "critical" ]
  out=$(_rec A 120000 x a/../docs/readme.md | _cls)
  [ -z "$out" ]
}

@test "target is matched case-insensitively" {
  [ "$(_tier lib/x 120000 ../.CLAUDE/Settings.json)" = "critical" ]
  [ "$(_tier lib/y 120000 ../Docs/AGENTS.md)" = "critical" ]
}

# ---------------------------------------------------------------------------
# Volume (correctness only; timing is never asserted)
# ---------------------------------------------------------------------------

@test "classify handles 3000 records" {
  HARNESS_EXCLUDE="pkg/*/agents.md"
  out=$(
    i=0
    while [ "$i" -lt 1000 ]; do
      _rec M 100644 "src/f$i.c"
      _rec A 100644 "pkg/$i/AGENTS.md"
      _rec M 100755 "Tools/$i/.claude/hooks/h.sh"
      i=$((i + 1))
    done | _cls
  )
  [ "$(printf '%s\n' "$out" | wc -l | tr -d ' ')" -eq 1000 ]
  _has "$out" "M|100755|Tools/0/.claude/hooks/h.sh||critical|"
  _has "$out" "M|100755|Tools/999/.claude/hooks/h.sh||critical|"
  _lacks "$out" "src/f"
  _lacks "$out" "AGENTS.md"
}

# ---------------------------------------------------------------------------
# harness-paths extension and exclusion globs
# ---------------------------------------------------------------------------

@test "extension glob promotes a non-harness path to critical" {
  HARNESS_EXTEND="scripts/*.sh"
  [ "$(_tier scripts/a.sh)" = "critical" ]
}

@test "extension glob promotes an instruction path to critical" {
  HARNESS_EXTEND="docs/claude.md
tools/*"
  [ "$(_tier docs/CLAUDE.md)" = "critical" ]
}

@test "extension globs are root-anchored" {
  HARNESS_EXTEND="scripts/*.sh"
  out=$(_rec M 100644 x/scripts/a.sh | _cls)
  [ -z "$out" ]
}

@test "exclusion glob drops an instruction path" {
  HARNESS_EXCLUDE="docs/*"
  out=$(_rec M 100644 docs/CLAUDE.md | _cls)
  [ -z "$out" ]
}

@test "exclusion glob never drops a critical path" {
  HARNESS_EXCLUDE=".claude/*
.githooks/*"
  [ "$(_tier .claude/settings.json)" = "critical" ]
  [ "$(_tier .githooks/pre-push)" = "critical" ]
}

@test "exclusion glob does not drop a path an extension glob made critical" {
  HARNESS_EXTEND="docs/claude.md"
  HARNESS_EXCLUDE="docs/*"
  [ "$(_tier docs/CLAUDE.md)" = "critical" ]
}

@test "exclusion globs are root-anchored and case-insensitive" {
  HARNESS_EXCLUDE="Docs/*"
  out=$(_rec M 100644 docs/claude.md | _cls)
  [ -z "$out" ]
  HARNESS_EXCLUDE="docs/*"
  [ "$(_tier x/docs/claude.md)" = "instructions" ]
}

@test "glob lists ignore blank entries" {
  HARNESS_EXCLUDE="

"
  [ "$(_tier CLAUDE.md)" = "instructions" ]
}

# ---------------------------------------------------------------------------
# Flags
# ---------------------------------------------------------------------------

@test "tracked .claude/settings.local.json carries the normally-untracked note" {
  [ "$(_flags .claude/settings.local.json 100644 '' A)" = "suspicious(normally untracked)" ]
  [ "$(_flags sub/.Claude/settings.local.json 100644 '' M)" = "suspicious(normally untracked)" ]
  [ "$(_flags .claude/settings.json 100644 '' M)" = "" ]
}

@test "deleted records keep their tier and get flag deleted" {
  out=$( { _rec D 000000 .mcp.json; _rec D 000000 AGENTS.md; } | _cls)
  [ "$out" = "D|000000|.mcp.json||critical|deleted
D|000000|AGENTS.md||instructions|deleted" ]
}

@test "a deleted settings.local.json is not marked suspicious" {
  [ "$(_flags .claude/settings.local.json 000000 '' D)" = "deleted" ]
}

@test "a path containing printf directives passes through classify literally" {
  out=$(_rec A 100644 '%s%n/CLAUDE.md' | _cls)
  [ "$out" = "A|100644|%s%n/CLAUDE.md||instructions|" ]
}

# ---------------------------------------------------------------------------
# Sanitiser
# ---------------------------------------------------------------------------

@test "sanitize passes printable ASCII unchanged" {
  [ "$(harness_sanitize 'a/B c~!.md')" = 'a/B c~!.md' ]
}

@test "sanitize escapes ESC, CR, LF, TAB and DEL as octal" {
  in=$(printf 'a\033[31mb\rc\nd\te\177f')
  [ "$(harness_sanitize "$in")" = 'a\033[31mb\015c\012d\011e\177f' ]
}

@test "sanitize escapes bytes >= 0x80" {
  in=$(printf 'x\303\244y\377')
  [ "$(harness_sanitize "$in")" = 'x\303\244y\377' ]
}

@test "sanitize output is printable ASCII only" {
  in=$(printf '\001\002\033\200\376\377 ok')
  out=$(harness_sanitize "$in")
  run -1 bash -c 'printf "%s" "$1" | LC_ALL=C grep -q "[^ -~]"' _ "$out"
}

@test "sanitize prints printf directives literally" {
  [ "$(harness_sanitize '%s%n%d\x')" = '%s%n%d\x' ]
}

@test "sanitize caps long input at 200 characters ending in ..." {
  in=$(printf '%0300d' 0)
  out=$(harness_sanitize "$in")
  [ "${#out}" -eq 200 ]
  [ "${out%...}" = "$(printf '%0197d' 0)" ]
}

@test "sanitize does not cut input of exactly 200 characters" {
  in=$(printf '%0200d' 0)
  [ "$(harness_sanitize "$in")" = "$in" ]
}

@test "sanitize never splits an escape sequence at the cap" {
  in="$(printf '%0196d' 0)$(printf '\033')tail"
  out=$(harness_sanitize "$in")
  [ "$out" = "$(printf '%0196d' 0)..." ]
}

@test "sanitize keeps a whole escape that fits before the cap" {
  in="$(printf '%0193d' 0)$(printf '\033')tail"
  out=$(harness_sanitize "$in")
  [ "$out" = "$(printf '%0193d' 0)\\033..." ]
  [ "${#out}" -eq 200 ]
}

@test "sanitize escapes non-ASCII and control bytes under a UTF-8 locale" {
  in=$(printf 'x\303\244\033y')
  out=$(LC_ALL=C.UTF-8 harness_sanitize "$in")
  [ "$out" = 'x\303\244\033y' ]
}

@test "sanitize caps multibyte input by output characters under a UTF-8 locale" {
  in=$(i=0; while [ "$i" -lt 100 ]; do printf '\303\244'; i=$((i + 1)); done)
  out=$(LC_ALL=C.UTF-8 harness_sanitize "$in")
  [ "${#out}" -eq 199 ]
  [ "${out%...}" != "$out" ]
}

# bash 3.2 matches bracket ranges by collation in non-C locales; bash >= 4.3
# can emulate that by turning globasciiranges off.
_collating_locale() {
  shopt -u globasciiranges 2>/dev/null || true
  export LC_ALL=de_DE.utf8
}

@test "sanitize escapes cafe and ESC under a collating UTF-8 locale" {
  in1=$(printf 'caf\303\251')
  in2=$(printf 'a\033[2Jb')
  out1=$(_collating_locale; harness_sanitize "$in1")
  out2=$(_collating_locale; harness_sanitize "$in2")
  [ "$out1" = 'caf\303\251' ]
  [ "$out2" = 'a\033[2Jb' ]
}

@test "sanitize escapes every non-printable byte under a collating UTF-8 locale" {
  bad=""
  b=1
  while [ "$b" -le 255 ]; do
    oct=$(printf '%03o' "$b")
    in=$(printf "x\\${oct}y")
    out=$(_collating_locale; harness_sanitize "$in")
    if [ "$b" -ge 32 ] && [ "$b" -le 126 ]; then
      [ "$out" = "$in" ] || bad="$bad $b"
    else
      [ "$out" = "x\\${oct}y" ] || bad="$bad $b"
    fi
    b=$((b + 1))
  done
  [ -z "$bad" ] || { echo "wrong bytes:$bad" >&2; return 1; }
}

@test "sanitize handles empty input" {
  [ "$(harness_sanitize '')" = "" ]
}

# ---------------------------------------------------------------------------
# harness_collect (T1.2) — SDD §Complex Logic step 2, §ADR-3;
# PRD AC-1.1, AC-1.2, AC-1.3, AC-1.6
# ---------------------------------------------------------------------------

# Scratch repo per test under $BATS_TEST_TMPDIR; every git call uses -C and
# no global or system config (a failed init must never reach the parent repo).
_repo_init() {
  REPO="$BATS_TEST_TMPDIR/repo"
  export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
  export GIT_AUTHOR_NAME=tcs-test GIT_AUTHOR_EMAIL=test@tcs.invalid
  export GIT_COMMITTER_NAME=tcs-test GIT_COMMITTER_EMAIL=test@tcs.invalid
  export GIT_AUTHOR_DATE="2026-01-01T00:00:00+0000"
  export GIT_COMMITTER_DATE="$GIT_AUTHOR_DATE"
  mkdir -p "$REPO"
  git -C "$REPO" init -q -b main
  [ "$(git -C "$REPO" rev-parse --show-toplevel)" = "$(cd "$REPO" && pwd -P)" ] \
    || { echo "git init fell back to a parent repository" >&2; return 1; }
  git -C "$REPO" config commit.gpgsign false
  printf 'base\n' > "$REPO/base.txt"
  _commit "initial"
}

_commit() {
  git -C "$REPO" add -A
  git -C "$REPO" commit -q --allow-empty -m "$1"
}

# Append one expected record to $BATS_TEST_TMPDIR/expected.
_expect() {
  printf '%s\t%s\t%s\t%s\0' "$1" "$2" "$3" "${4:-}" >> "$BATS_TEST_TMPDIR/expected"
}

# Run harness_collect from inside $REPO into $BATS_TEST_TMPDIR/actual.
_collect() {
  (cd "$REPO" && harness_collect "$@") > "$BATS_TEST_TMPDIR/actual"
}

# Byte-exact comparison of actual against expected.
_same() {
  : >> "$BATS_TEST_TMPDIR/expected"
  cmp -s "$BATS_TEST_TMPDIR/expected" "$BATS_TEST_TMPDIR/actual" || {
    echo "expected:" >&2; od -c "$BATS_TEST_TMPDIR/expected" >&2
    echo "actual:" >&2; od -c "$BATS_TEST_TMPDIR/actual" >&2
    return 1
  }
}

_head() {
  git -C "$REPO" rev-parse HEAD
}

@test "collect RANGE lists added, modified and deleted files with their new mode" {
  _repo_init
  printf 'old\n' > "$REPO/mod.txt"
  printf 'gone\n' > "$REPO/del.txt"
  _commit "seed"
  a=$(_head)
  printf 'new\n' > "$REPO/mod.txt"
  rm "$REPO/del.txt"
  printf 'add\n' > "$REPO/add.txt"
  _commit "change"
  _expect A 100644 add.txt
  _expect D 000000 del.txt
  _expect M 100644 mod.txt
  _collect RANGE "$a" "$(_head)"
  _same
}

@test "collect RANGE reports an executable file with mode 100755" {
  _repo_init
  a=$(_head)
  printf '#!/bin/sh\n' > "$REPO/run.sh"
  chmod +x "$REPO/run.sh"
  _commit "exec"
  _expect A 100755 run.sh
  _collect RANGE "$a" "$(_head)"
  _same
}

@test "collect RANGE lists a rename as delete plus add even with diff.renames=true" {
  _repo_init
  git -C "$REPO" config diff.renames true
  printf 'same content for rename detection\n' > "$REPO/old.md"
  _commit "seed"
  a=$(_head)
  git -C "$REPO" mv old.md new.md
  _commit "rename"
  _expect A 100644 new.md
  _expect D 000000 old.md
  _collect RANGE "$a" "$(_head)"
  _same
}

@test "collect output is unchanged by core.quotePath=true" {
  _repo_init
  git -C "$REPO" config core.quotePath true
  a=$(_head)
  name=$(printf 'caf\303\251.md')
  printf 'x\n' > "$REPO/$name"
  _commit "utf8"
  _expect A 100644 "$name"
  _collect RANGE "$a" "$(_head)"
  _same
}

@test "collect RANGE added symlink carries its target from cat-file" {
  _repo_init
  a=$(_head)
  ln -s ../outside "$REPO/link"
  _commit "link"
  _expect A 120000 link ../outside
  _collect RANGE "$a" "$(_head)"
  _same
}

@test "collect RANGE file replaced by a symlink is a type change with target" {
  _repo_init
  printf 'x\n' > "$REPO/CLAUDE.md"
  _commit "seed"
  a=$(_head)
  rm "$REPO/CLAUDE.md"
  ln -s /etc/passwd "$REPO/CLAUDE.md"
  _commit "swap"
  _expect T 120000 CLAUDE.md /etc/passwd
  _collect RANGE "$a" "$(_head)"
  _same
}

@test "collect RANGE symlink replaced by a file is a type change without target" {
  _repo_init
  ln -s base.txt "$REPO/l"
  _commit "seed"
  a=$(_head)
  rm "$REPO/l"
  printf 'x\n' > "$REPO/l"
  _commit "unswap"
  _expect T 100644 l
  _collect RANGE "$a" "$(_head)"
  _same
}

@test "collect RANGE deleted symlink has mode 000000 and no target" {
  _repo_init
  ln -s base.txt "$REPO/l"
  _commit "seed"
  a=$(_head)
  rm "$REPO/l"
  _commit "delete"
  _expect D 000000 l
  _collect RANGE "$a" "$(_head)"
  _same
}

@test "collect keeps a symlink target's trailing newline" {
  _repo_init
  a=$(_head)
  target=$(printf 'a\n_')
  target=${target%_}
  ln -s "$target" "$REPO/l"
  _commit "nl target"
  _expect A 120000 l "$target"
  _collect RANGE "$a" "$(_head)"
  _same
}

@test "collect file name with newline and ESC survives as one record" {
  _repo_init
  a=$(_head)
  name=$(printf 'a\nb\033[31m.md')
  printf 'x\n' > "$REPO/$name"
  _commit "hostile name"
  _expect A 100644 "$name"
  _collect RANGE "$a" "$(_head)"
  [ "$(tr -cd '\000' < "$BATS_TEST_TMPDIR/actual" | wc -c | tr -d ' ')" = "1" ]
  _same
}

@test "collect INDEX lists staged changes against HEAD and ignores unstaged ones" {
  _repo_init
  printf 'old\n' > "$REPO/mod.txt"
  printf 'keep\n' > "$REPO/unstaged.txt"
  _commit "seed"
  printf 'new\n' > "$REPO/mod.txt"
  printf 'add\n' > "$REPO/add.txt"
  git -C "$REPO" add mod.txt add.txt
  printf 'dirty\n' > "$REPO/unstaged.txt"
  _expect A 100644 add.txt
  _expect M 100644 mod.txt
  _collect INDEX HEAD
  _same
}

@test "collect INDEX reports a staged symlink with its target" {
  _repo_init
  ln -s .claude/hooks "$REPO/h"
  git -C "$REPO" add h
  _expect A 120000 h .claude/hooks
  _collect INDEX HEAD
  _same
}

@test "collect lists a gitlink by path without reading an object" {
  _repo_init
  git -C "$REPO" update-index --add \
    --cacheinfo 160000,1111111111111111111111111111111111111111,sub
  (cd "$REPO" && harness_collect INDEX HEAD) \
    > "$BATS_TEST_TMPDIR/actual" 2> "$BATS_TEST_TMPDIR/err"
  _expect A 160000 sub
  [ ! -s "$BATS_TEST_TMPDIR/err" ] || { cat "$BATS_TEST_TMPDIR/err" >&2; return 1; }
  _same
}

@test "collect emits sentinel target / and one stderr line for an unreadable symlink" {
  _repo_init
  git -C "$REPO" update-index --add \
    --cacheinfo 120000,2222222222222222222222222222222222222222,docs/x
  run --separate-stderr bash -c '. "$1"; cd "$2" && harness_collect INDEX HEAD > "$3"' \
    _ "$LIB" "$REPO" "$BATS_TEST_TMPDIR/actual"
  [ "$status" -eq 0 ]
  _expect A 120000 docs/x /
  _same
  [ "$(printf '%s\n' "$stderr" | wc -l | tr -d ' ')" = "1" ]
  _has "$stderr" "tcs-git-helpers: harness check — symlink target unreadable: docs/x"
  [ "$(harness_classify < "$BATS_TEST_TMPDIR/actual" | tr '\0\t' '\n|' | cut -d'|' -f5)" = "critical" ]
}

@test "collect sanitises the path in the unreadable-symlink stderr line" {
  _repo_init
  name=$(printf 'e\033[2Jx')
  git -C "$REPO" update-index --add \
    --cacheinfo "120000,2222222222222222222222222222222222222222,$name"
  run --separate-stderr bash -c '. "$1"; cd "$2" && harness_collect INDEX HEAD > /dev/null' \
    _ "$LIB" "$REPO"
  _has "$stderr" 'unreadable: e\033[2Jx'
  _lacks "$stderr" "$name"
}

@test "collect reads objects with GIT_NO_LAZY_FETCH=1" {
  _repo_init
  a=$(_head)
  ln -s base.txt "$REPO/l"
  _commit "link"
  b=$(_head)
  real_git=$(command -v git)
  mkdir -p "$BATS_TEST_TMPDIR/bin"
  printf '#!/bin/sh\nprintf "%%s %%s\\n" "${GIT_NO_LAZY_FETCH:-unset}" "$1" >> "%s"\nexec "%s" "$@"\n' \
    "$BATS_TEST_TMPDIR/git.log" "$real_git" > "$BATS_TEST_TMPDIR/bin/git"
  chmod +x "$BATS_TEST_TMPDIR/bin/git"
  (PATH="$BATS_TEST_TMPDIR/bin:$PATH"; cd "$REPO" && harness_collect RANGE "$a" "$b") > /dev/null
  log=$(cat "$BATS_TEST_TMPDIR/git.log")
  _has "$log" "1 diff-tree"
  _has "$log" "1 cat-file"
  _lacks "$log" "unset"
}

@test "collect RANGE between identical commits emits nothing" {
  _repo_init
  _collect RANGE "$(_head)" "$(_head)"
  _same
}

@test "collect rejects an unknown mode and a missing argument" {
  run --separate-stderr harness_collect BOGUS HEAD
  [ "$status" -eq 2 ]
  _has "$stderr" "usage: harness_collect"
  run --separate-stderr harness_collect RANGE HEAD
  [ "$status" -eq 2 ]
  run --separate-stderr harness_collect INDEX
  [ "$status" -eq 2 ]
}

@test "collect returns git's failure status for a bad revision" {
  _repo_init
  run --separate-stderr bash -c '. "$1"; cd "$2" && harness_collect RANGE nope HEAD' _ "$LIB" "$REPO"
  [ "$status" -ne 0 ]
  [ -z "$output" ]
}

@test "collect output feeds harness_classify unchanged" {
  _repo_init
  a=$(_head)
  mkdir -p "$REPO/.claude"
  printf '{}\n' > "$REPO/.claude/settings.json"
  _commit "settings"
  _collect RANGE "$a" "$(_head)"
  out=$(harness_classify < "$BATS_TEST_TMPDIR/actual" | tr '\0\t' '\n|')
  [ "$out" = "A|100644|.claude/settings.json||critical|" ]
}

# --- _harness_parse_raw edge cases (fed directly) ---------------------------

_raw_hdr() {
  printf ':100644 %s 1111111111111111111111111111111111111111 2222222222222222222222222222222222222222 %s\0' "$1" "$2"
}

@test "parse keeps a path that starts with a colon intact" {
  { _raw_hdr 100644 M; printf ':odd\0'; } | _harness_parse_raw > "$BATS_TEST_TMPDIR/actual"
  _expect M 100644 ':odd'
  _same
}

@test "parse emits nothing for a header without a path" {
  _raw_hdr 100644 M | _harness_parse_raw > "$BATS_TEST_TMPDIR/actual"
  _same
}

@test "parse emits nothing for an unterminated final path" {
  { _raw_hdr 100644 M; printf 'partial'; } | _harness_parse_raw > "$BATS_TEST_TMPDIR/actual"
  _same
}

@test "parse keeps an unmerged U record so a conflicted harness path is reported" {
  { _raw_hdr 000000 U; printf '.claude/settings.json\0'; } \
    | _harness_parse_raw > "$BATS_TEST_TMPDIR/actual"
  _expect U 000000 .claude/settings.json
  _same
  [ "$(harness_classify < "$BATS_TEST_TMPDIR/actual" | tr '\0\t' '\n|' | cut -d'|' -f5)" = "critical" ]
}

@test "parse skips an unknown status with one sanitised stderr line" {
  name=$(printf 'w\033[2Jx')
  run --separate-stderr bash -c '. "$1"; _harness_parse_raw' _ "$LIB" < <(
    _raw_hdr 100644 X; printf '%s\0' "$name"; _raw_hdr 100644 M; printf 'ok\0')
  [ "$status" -eq 0 ]
  [ "$output" = "$(printf 'M\t100644\tok\t')" ]
  [ "$(printf '%s\n' "$stderr" | wc -l | tr -d ' ')" = "1" ]
  _has "$stderr" 'tcs-git-helpers: harness check — unknown diff status X for w\033[2Jx'
  _lacks "$stderr" "$name"
}

@test "collect INDEX reports an unmerged harness file as U" {
  _repo_init
  mkdir -p "$REPO/.claude"
  printf 'base\n' > "$REPO/.claude/settings.json"
  _commit "seed"
  git -C "$REPO" checkout -q -b other
  printf 'other\n' > "$REPO/.claude/settings.json"
  _commit "other"
  git -C "$REPO" checkout -q main
  printf 'main\n' > "$REPO/.claude/settings.json"
  _commit "main"
  git -C "$REPO" merge -q --squash other > /dev/null 2>&1 || true
  _collect INDEX HEAD
  out=$(tr '\0\t' '\n|' < "$BATS_TEST_TMPDIR/actual")
  _has "$out" "U|"
  _has "$out" "|.claude/settings.json|"
}

# ---------------------------------------------------------------------------
# harness_range_from_merge / harness_range_from_checkout (T1.3) —
# SDD §Example: Range resolution (traced), §ADR-2;
# PRD AC-2.1, AC-2.2, AC-2.3, AC-2.4, AC-7.4
# ---------------------------------------------------------------------------

_ZERO=0000000000000000000000000000000000000000

# Fixture repo with reflogs on; A = initial commit.
_range_init() {
  _repo_init
  git -C "$REPO" config core.logAllRefUpdates true
  A=$(_head)
}

# Commit a change to $2 on branch $1 (created from current HEAD if new).
_commit_on() {
  git -C "$REPO" checkout -q -B "$1"
  printf '%s\n' "$1-$3" > "$REPO/$2"
  _commit "$1 $3"
}

_merge() {
  (cd "$REPO" && harness_range_from_merge "$@")
}

_checkout() {
  (cd "$REPO" && harness_range_from_checkout "$@")
}

# Exact stdout, empty stderr, status 0.
_only() {
  [ "$status" -eq 0 ] || { echo "status=$status" >&2; return 1; }
  [ -z "$stderr" ] || { echo "stderr=$stderr" >&2; return 1; }
  [ "$output" = "$1" ] || { echo "output=[$output] expected=[$1]" >&2; return 1; }
}

@test "range merge ff with valid ORIG_HEAD prints RANGE orig head" {
  _range_init
  git -C "$REPO" checkout -q -b up
  printf 'x\n' > "$REPO/CLAUDE.md"
  _commit "up"
  B=$(_head)
  git -C "$REPO" checkout -q main
  git -C "$REPO" merge -q --ff-only up
  run --separate-stderr _merge 0
  _only "RANGE $A $B"
}

@test "range merge commit prints RANGE first parent to merge" {
  _range_init
  git -C "$REPO" checkout -q -b up
  printf 'x\n' > "$REPO/CLAUDE.md"
  _commit "up"
  git -C "$REPO" checkout -q main
  printf 'l\n' > "$REPO/local.txt"
  _commit "local"
  L=$(_head)
  git -C "$REPO" merge -q --no-ff -m merge up
  M=$(_head)
  run --separate-stderr _merge 0
  _only "RANGE $L $M"
}

@test "range merge ORIG_HEAD equal to HEAD is silent without fallback" {
  _range_init
  printf 'b\n' > "$REPO/b.txt"
  _commit "b"
  git -C "$REPO" update-ref ORIG_HEAD HEAD
  [ "$(git -C "$REPO" rev-parse -q --verify 'HEAD@{1}')" = "$A" ]
  run --separate-stderr _merge 0
  _only ""
}

@test "range merge missing ORIG_HEAD falls back to HEAD@{1}" {
  _range_init
  printf 'b\n' > "$REPO/b.txt"
  _commit "b"
  B=$(_head)
  git -C "$REPO" update-ref -d ORIG_HEAD 2>/dev/null || true
  run --separate-stderr _merge 0
  _only "RANGE $A $B"
}

@test "range merge non-ancestor ORIG_HEAD falls back to HEAD@{1}" {
  _range_init
  git -C "$REPO" checkout -q -b side
  printf 's\n' > "$REPO/s.txt"
  _commit "side"
  S=$(_head)
  git -C "$REPO" checkout -q main
  printf 'b\n' > "$REPO/b.txt"
  _commit "b"
  B=$(_head)
  git -C "$REPO" update-ref ORIG_HEAD "$S"
  run --separate-stderr _merge 0
  _only "RANGE $A $B"
}

@test "range merge without ORIG_HEAD and with an empty reflog prints SKIP" {
  _range_init
  printf 'b\n' > "$REPO/b.txt"
  _commit "b"
  git -C "$REPO" update-ref -d ORIG_HEAD 2>/dev/null || true
  git -C "$REPO" reflog expire --expire=all --all
  run --separate-stderr _merge 0
  _only "SKIP state before the merge is unknown"
}

@test "range merge with HEAD@{1} equal to HEAD prints SKIP" {
  _range_init
  git -C "$REPO" update-ref -d ORIG_HEAD 2>/dev/null || true
  git -C "$REPO" reset -q --hard HEAD
  git -C "$REPO" update-ref -d ORIG_HEAD 2>/dev/null || true
  [ "$(git -C "$REPO" rev-parse -q --verify 'HEAD@{1}')" = "$A" ]
  run --separate-stderr _merge 0
  _only "SKIP state before the merge is unknown"
}

@test "range merge with non-ancestor HEAD@{1} prints SKIP" {
  _range_init
  git -C "$REPO" checkout -q -b side
  printf 's\n' > "$REPO/s.txt"
  _commit "side"
  S=$(_head)
  git -C "$REPO" checkout -q main
  printf 'b\n' > "$REPO/b.txt"
  _commit "b"
  git -C "$REPO" checkout -q side
  git -C "$REPO" checkout -q main
  git -C "$REPO" update-ref -d ORIG_HEAD 2>/dev/null || true
  [ "$(git -C "$REPO" rev-parse -q --verify 'HEAD@{1}')" = "$S" ]
  run --separate-stderr _merge 0
  _only "SKIP state before the merge is unknown"
}

@test "range merge without HEAD prints SKIP no HEAD" {
  REPO="$BATS_TEST_TMPDIR/empty"
  export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
  mkdir -p "$REPO"
  git -C "$REPO" init -q -b main
  [ "$(git -C "$REPO" rev-parse --show-toplevel)" = "$(cd "$REPO" && pwd -P)" ]
  run --separate-stderr _merge 0
  _only "SKIP no HEAD"
}

@test "range merge squash flag prints INDEX HEAD" {
  _range_init
  run --separate-stderr _merge 1
  _only "INDEX HEAD"
}

@test "range checkout of files is silent" {
  _range_init
  printf 'b\n' > "$REPO/b.txt"
  _commit "b"
  run --separate-stderr _checkout "$A" "$(_head)" 0
  _only ""
}

@test "range checkout on the same commit is silent" {
  _range_init
  run --separate-stderr _checkout "$A" "$A" 1
  _only ""
}

@test "range checkout with an all-zero previous HEAD is silent" {
  _range_init
  run --separate-stderr _checkout "$_ZERO" "$A" 1
  _only ""
}

@test "range checkout with an empty previous HEAD is silent" {
  _range_init
  run --separate-stderr _checkout "" "$A" 1
  _only ""
}

@test "range checkout rebase-shaped prints RANGE merge-base to upstream" {
  _range_init
  git -C "$REPO" checkout -q -b up
  printf 'x\n' > "$REPO/CLAUDE.md"
  _commit "upstream"
  U=$(_head)
  git -C "$REPO" checkout -q main
  for n in 1 2 3; do
    printf '%s\n' "$n" > "$REPO/l$n.txt"
    _commit "l$n"
  done
  L3=$(_head)
  run --separate-stderr _checkout "$L3" "$U" 1
  _only "RANGE $A $U"
}

@test "range checkout switch to an ancestor prints RANGE M M" {
  _range_init
  M=$A
  git -C "$REPO" checkout -q -b feat
  printf 'f\n' > "$REPO/CLAUDE.md"
  _commit "feat"
  F=$(_head)
  git -C "$REPO" checkout -q main
  run --separate-stderr _checkout "$F" "$M" 1
  _only "RANGE $M $M"
}

@test "range checkout to a detached HEAD prints RANGE merge-base to target" {
  _range_init
  git -C "$REPO" checkout -q -b x
  printf 'x\n' > "$REPO/CLAUDE.md"
  _commit "x"
  X=$(_head)
  git -C "$REPO" checkout -q main
  printf 'h\n' > "$REPO/h.txt"
  _commit "h"
  H=$(_head)
  git -C "$REPO" checkout -q --detach "$X"
  run --separate-stderr _checkout "$H" "$X" 1
  _only "RANGE $A $X"
}

@test "range checkout across unrelated histories prints RANGE prev new" {
  _range_init
  git -C "$REPO" checkout -q --orphan other
  git -C "$REPO" rm -q -rf .
  printf 'o\n' > "$REPO/o.txt"
  _commit "other root"
  O=$(_head)
  run --separate-stderr _checkout "$A" "$O" 1
  _only "RANGE $A $O"
}

@test "range checkout in a shallow clone without common ancestor prints SKIP" {
  _range_init
  printf 'b\n' > "$REPO/b.txt"
  _commit "b"
  B=$(_head)
  git -C "$REPO" checkout -q -b side "$A"
  printf 'c\n' > "$REPO/c.txt"
  _commit "c"
  C=$(_head)
  git -C "$REPO" checkout -q main
  CLONE="$BATS_TEST_TMPDIR/clone"
  git clone -q --depth 1 --branch main "file://$REPO" "$CLONE"
  [ "$(git -C "$CLONE" rev-parse --show-toplevel)" = "$(cd "$CLONE" && pwd -P)" ]
  git -C "$CLONE" fetch -q --depth 1 origin side
  [ "$(git -C "$CLONE" rev-parse --is-shallow-repository)" = "true" ]
  REPO=$CLONE
  run --separate-stderr _checkout "$B" "$C" 1
  _only "SKIP shallow clone: common ancestor missing"
}

@test "range merge with a stale ORIG_HEAD that is still an ancestor uses it" {
  _range_init
  printf 'b\n' > "$REPO/b.txt"
  _commit "b"
  printf 'c\n' > "$REPO/c.txt"
  _commit "c"
  C=$(_head)
  git -C "$REPO" update-ref ORIG_HEAD "$A"
  run --separate-stderr _merge 0
  _only "RANGE $A $C"
}

@test "range checkout with a non-hex or wrong-length object id is silent" {
  _range_init
  printf 'b\n' > "$REPO/b.txt"
  _commit "b"
  B=$(_head)
  run --separate-stderr _checkout "$A" "HEAD" 1
  _only ""
  run --separate-stderr _checkout "--output=x" "$B" 1
  _only ""
  run --separate-stderr _checkout "$A" "${B%?}" 1
  _only ""
  run --separate-stderr _checkout "$A" "${B%?}g" 1
  _only ""
}

@test "range functions run every git call with GIT_NO_LAZY_FETCH=1" {
  _range_init
  git -C "$REPO" checkout -q -b side
  printf 's\n' > "$REPO/s.txt"
  _commit "side"
  S=$(_head)
  git -C "$REPO" checkout -q main
  printf 'b\n' > "$REPO/b.txt"
  _commit "b"
  B=$(_head)
  git -C "$REPO" update-ref ORIG_HEAD "$S"
  git -C "$REPO" checkout -q --orphan other
  git -C "$REPO" rm -q -rf .
  printf 'o\n' > "$REPO/o.txt"
  _commit "other root"
  O=$(_head)
  git -C "$REPO" checkout -q main
  real_git=$(command -v git)
  mkdir -p "$BATS_TEST_TMPDIR/bin"
  printf '#!/bin/sh\nprintf "%%s %%s\\n" "${GIT_NO_LAZY_FETCH:-unset}" "$1" >> "%s"\nexec "%s" "$@"\n' \
    "$BATS_TEST_TMPDIR/git.log" "$real_git" > "$BATS_TEST_TMPDIR/bin/git"
  chmod +x "$BATS_TEST_TMPDIR/bin/git"
  (PATH="$BATS_TEST_TMPDIR/bin:$PATH"; cd "$REPO" \
    && harness_range_from_merge 0 && harness_range_from_checkout "$B" "$O" 1) > /dev/null
  log=$(cat "$BATS_TEST_TMPDIR/git.log")
  _has "$log" "1 rev-parse"
  _has "$log" "1 merge-base"
  _lacks "$log" "unset"
}

# ---------------------------------------------------------------------------
# harness_load_config (T1.4, SDD Data Storage Changes, ADR-7; PRD AC-6.1,
# AC-6.2, AC-6.5, AC-6.6)
# ---------------------------------------------------------------------------

_cfg_init() {
  _repo_init
  mkdir -p "$REPO/.githooks"
  unset TCS_ENABLE_HARNESS_CHECK
}

# Run harness_load_config <before> inside $REPO; snapshot the globals to
# $BATS_TEST_TMPDIR/cfg.out and stderr to $BATS_TEST_TMPDIR/cfg.err.
_load() {
  ( cd "$REPO" || exit 1
    HARNESS_ENABLED=stale HARNESS_EXTEND=stale HARNESS_EXCLUDE=stale
    harness_load_config "$1" 2> "$BATS_TEST_TMPDIR/cfg.err"
    printf 'ENABLED=%s\n' "$HARNESS_ENABLED"
    printf 'EXTEND=[%s]\n' "$HARNESS_EXTEND"
    printf 'EXCLUDE=[%s]\n' "$HARNESS_EXCLUDE" ) > "$BATS_TEST_TMPDIR/cfg.out"
  CFG_OUT=$(cat "$BATS_TEST_TMPDIR/cfg.out")
  CFG_ERR=$(cat "$BATS_TEST_TMPDIR/cfg.err")
}

_err_lines() {
  if [ -z "$CFG_ERR" ]; then echo 0; else printf '%s\n' "$CFG_ERR" | wc -l | tr -d ' '; fi
}

@test "load_config without config files in before gives defaults" {
  _cfg_init
  _load "$(_head)"
  [ "$CFG_OUT" = "$(printf 'ENABLED=1\nEXTEND=[]\nEXCLUDE=[]')" ]
  [ -z "$CFG_ERR" ]
}

@test "load_config reads TCS_ENABLE_HARNESS_CHECK=0 from before" {
  _cfg_init
  printf 'TCS_ENABLE_HARNESS_CHECK=0\n' > "$REPO/.githooks/.config"
  _commit "disable"
  _load "$(_head)"
  _has "$CFG_OUT" "ENABLED=0"
  [ -z "$CFG_ERR" ]
}

@test "load_config ignores a working-tree .config that differs from before" {
  _cfg_init
  printf 'TCS_ENABLE_HARNESS_CHECK=1\n' > "$REPO/.githooks/.config"
  _commit "enable"
  printf 'TCS_ENABLE_HARNESS_CHECK=0\n' > "$REPO/.githooks/.config"
  _load "$(_head)"
  _has "$CFG_OUT" "ENABLED=1"
  printf 'TCS_ENABLE_HARNESS_CHECK=0\n' > "$REPO/.githooks/.config"
  _commit "disable"
  printf 'TCS_ENABLE_HARNESS_CHECK=1\n' > "$REPO/.githooks/.config"
  _load "$(_head)"
  _has "$CFG_OUT" "ENABLED=0"
}

@test "load_config ignores a working-tree harness-paths absent from before" {
  _cfg_init
  printf '+tools/**\n-docs/**\n' > "$REPO/.githooks/harness-paths"
  _load "$(_head)"
  _has "$CFG_OUT" "EXTEND=[]"
  _has "$CFG_OUT" "EXCLUDE=[]"
}

@test "load_config reads config from before, not from a later commit" {
  _cfg_init
  B=$(_head)
  printf 'TCS_ENABLE_HARNESS_CHECK=0\n' > "$REPO/.githooks/.config"
  printf '%s\n' '-.claude/**' > "$REPO/.githooks/harness-paths"
  _commit "pull disables its own check"
  _load "$B"
  [ "$CFG_OUT" = "$(printf 'ENABLED=1\nEXTEND=[]\nEXCLUDE=[]')" ]
}

@test "load_config with HEAD reads the HEAD tree, not the index" {
  _cfg_init
  printf 'TCS_ENABLE_HARNESS_CHECK=0\n' > "$REPO/.githooks/.config"
  git -C "$REPO" add .githooks/.config
  _load HEAD
  _has "$CFG_OUT" "ENABLED=1"
}

@test "load_config ignores TCS_ENABLE_HARNESS_CHECK from the environment" {
  _cfg_init
  printf 'TCS_PROTECTED_BRANCHES=main\n' > "$REPO/.githooks/.config"
  _commit "config without the harness key"
  TCS_ENABLE_HARNESS_CHECK=0
  export TCS_ENABLE_HARNESS_CHECK
  _load "$(_head)"
  _has "$CFG_OUT" "ENABLED=1"
  [ -z "$CFG_ERR" ]
}

@test "load_config does not change the caller's TCS_* variables" {
  _cfg_init
  printf 'TCS_PROTECTED_BRANCHES=other\nTCS_ENABLE_HARNESS_CHECK=0\n' \
    > "$REPO/.githooks/.config"
  _commit "config"
  TCS_PROTECTED_BRANCHES=main
  (cd "$REPO" && harness_load_config "$(_head)" 2>/dev/null \
    && printf '%s %s %s\n' "$TCS_PROTECTED_BRANCHES" \
         "${TCS_ENABLE_HARNESS_CHECK-unset}" "$HARNESS_ENABLED") \
    > "$BATS_TEST_TMPDIR/vars"
  [ "$(cat "$BATS_TEST_TMPDIR/vars")" = "main unset 0" ]
}

@test "load_config with an invalid value gives the default and one skip line" {
  _cfg_init
  printf 'TCS_PROTECTED_BRANCHES=main\n  TCS_ENABLE_HARNESS_CHECK=off\n' \
    > "$REPO/.githooks/.config"
  _commit "bad value"
  _load "$(_head)"
  _has "$CFG_OUT" "ENABLED=1"
  [ "$(_err_lines)" = "1" ]
  _has "$CFG_ERR" "tcs-git-helpers: harness config skipped — "
  _has "$CFG_ERR" ".githooks/.config"
}

@test "load_config parses + and - rules into HARNESS_EXTEND and HARNESS_EXCLUDE" {
  _cfg_init
  printf '+tools/agent/**\r\n  -docs/CLAUDE.md  \n+ scripts/*.sh\n-.claude/skills/x/*\n' \
    > "$REPO/.githooks/harness-paths"
  _commit "rules"
  _load "$(_head)"
  _has "$CFG_OUT" "$(printf 'EXTEND=[tools/agent/**\nscripts/*.sh]')"
  _has "$CFG_OUT" "$(printf 'EXCLUDE=[docs/CLAUDE.md\n.claude/skills/x/*]')"
  [ -z "$CFG_ERR" ]
}

@test "load_config ignores comments and blank lines in harness-paths" {
  _cfg_init
  printf '# extend\n\n   \n  # indented comment\n+a/*\n\t\n' \
    > "$REPO/.githooks/harness-paths"
  _commit "comments"
  _load "$(_head)"
  _has "$CFG_OUT" "EXTEND=[a/*]"
  [ -z "$CFG_ERR" ]
}

@test "load_config emits one skip notice for several unknown harness-paths lines" {
  _cfg_init
  printf 'tools/**\n+\n*glob\n-x/*\n=y\n' > "$REPO/.githooks/harness-paths"
  _commit "unknown"
  _load "$(_head)"
  _has "$CFG_OUT" "EXCLUDE=[x/*]"
  _has "$CFG_OUT" "EXTEND=[]"
  [ "$(_err_lines)" = "1" ]
  _has "$CFG_ERR" "tcs-git-helpers: harness config skipped — "
  _has "$CFG_ERR" ".githooks/harness-paths"
  _has "$CFG_ERR" "— 4 unrecognised"
}

@test "load_config creates its temp file with mktemp and removes it" {
  _cfg_init
  printf 'TCS_ENABLE_HARNESS_CHECK=0\n' > "$REPO/.githooks/.config"
  printf '+a/*\n' > "$REPO/.githooks/harness-paths"
  _commit "both"
  real_mktemp=$(command -v mktemp)
  mkdir -p "$BATS_TEST_TMPDIR/bin"
  printf '#!/bin/sh\nf=$("%s" "$@") || exit 1\nprintf "%%s\\n" "$f" >> "%s"\nprintf "%%s\\n" "$f"\n' \
    "$real_mktemp" "$BATS_TEST_TMPDIR/mktemp.log" > "$BATS_TEST_TMPDIR/bin/mktemp"
  chmod +x "$BATS_TEST_TMPDIR/bin/mktemp"
  PATH="$BATS_TEST_TMPDIR/bin:$PATH" _load "$(_head)"
  _has "$CFG_OUT" "ENABLED=0"
  _has "$CFG_OUT" "EXTEND=[a/*]"
  [ -s "$BATS_TEST_TMPDIR/mktemp.log" ]
  while IFS= read -r f; do
    [ -e "$f" ] && { echo "left behind: $f" >&2; return 1; }
  done < "$BATS_TEST_TMPDIR/mktemp.log"
  return 0
}

@test "load_config falls back to defaults with one skip line when mktemp fails" {
  _cfg_init
  printf 'TCS_ENABLE_HARNESS_CHECK=0\n' > "$REPO/.githooks/.config"
  printf '+a/*\n' > "$REPO/.githooks/harness-paths"
  _commit "both"
  mkdir -p "$BATS_TEST_TMPDIR/bin"
  printf '#!/bin/sh\nexit 1\n' > "$BATS_TEST_TMPDIR/bin/mktemp"
  chmod +x "$BATS_TEST_TMPDIR/bin/mktemp"
  PATH="$BATS_TEST_TMPDIR/bin:$PATH" _load "$(_head)"
  [ "$CFG_OUT" = "$(printf 'ENABLED=1\nEXTEND=[]\nEXCLUDE=[]')" ]
  [ "$(_err_lines)" = "1" ]
  _has "$CFG_ERR" "tcs-git-helpers: harness config skipped — "
  _has "$CFG_ERR" "temp file"
}

@test "load_config with an unresolvable or option-like before gives defaults and one skip line" {
  _cfg_init
  for b in -x --output=/tmp/x 0123456789abcdef0123456789abcdef01234567 ''; do
    _load "$b"
    [ "$CFG_OUT" = "$(printf 'ENABLED=1\nEXTEND=[]\nEXCLUDE=[]')" ] \
      || { echo "out for [$b]: $CFG_OUT" >&2; return 1; }
    [ "$(_err_lines)" = "1" ] || { echo "err for [$b]: $CFG_ERR" >&2; return 1; }
    _has "$CFG_ERR" "tcs-git-helpers: harness config skipped — "
  done
}

@test "load_config runs every git call with GIT_NO_LAZY_FETCH=1" {
  _cfg_init
  printf 'TCS_ENABLE_HARNESS_CHECK=0\n' > "$REPO/.githooks/.config"
  printf '+a/*\n' > "$REPO/.githooks/harness-paths"
  _commit "both"
  real_git=$(command -v git)
  mkdir -p "$BATS_TEST_TMPDIR/bin"
  printf '#!/bin/sh\nprintf "%%s %%s\\n" "${GIT_NO_LAZY_FETCH:-unset}" "$1" >> "%s"\nexec "%s" "$@"\n' \
    "$BATS_TEST_TMPDIR/git.log" "$real_git" > "$BATS_TEST_TMPDIR/bin/git"
  chmod +x "$BATS_TEST_TMPDIR/bin/git"
  H=$(_head)
  PATH="$BATS_TEST_TMPDIR/bin:$PATH" _load "$H"
  _has "$CFG_OUT" "ENABLED=0"
  log=$(cat "$BATS_TEST_TMPDIR/git.log")
  _has "$log" "1 cat-file"
  _lacks "$log" "unset"
}

@test "load_config resets globals left over from a previous call" {
  _cfg_init
  printf 'TCS_ENABLE_HARNESS_CHECK=0\n' > "$REPO/.githooks/.config"
  printf '+a/*\n-b/*\n' > "$REPO/.githooks/harness-paths"
  _commit "both"
  B=$(_head)
  git -C "$REPO" rm -q -r .githooks
  _commit "none"
  (cd "$REPO" && harness_load_config "$B" && harness_load_config "$(_head)" \
    && printf '%s|%s|%s\n' "$HARNESS_ENABLED" "$HARNESS_EXTEND" "$HARNESS_EXCLUDE") \
    > "$BATS_TEST_TMPDIR/vars"
  [ "$(cat "$BATS_TEST_TMPDIR/vars")" = "1||" ]
}

@test "load_config with a harness-paths over 64 KiB gives defaults and one skip line" {
  _cfg_init
  printf 'TCS_ENABLE_HARNESS_CHECK=0\n' > "$REPO/.githooks/.config"
  i=0
  while [ "$i" -lt 2600 ]; do
    printf '+tools/agent/rule-%05d/**\n' "$i"
    i=$((i + 1))
  done > "$REPO/.githooks/harness-paths"
  [ "$(wc -c < "$REPO/.githooks/harness-paths")" -gt 65536 ]
  _commit "huge rules"
  _load "$(_head)"
  [ "$CFG_OUT" = "$(printf 'ENABLED=0\nEXTEND=[]\nEXCLUDE=[]')" ]
  [ "$(_err_lines)" = "1" ]
  _has "$CFG_ERR" "tcs-git-helpers: harness config skipped — "
  _has "$CFG_ERR" ".githooks/harness-paths"
  _has "$CFG_ERR" "larger than 64 KiB"
}

@test "load_config counts a harness-paths line over 320 characters as unrecognised" {
  _cfg_init
  long=$(printf '%01000d' 0 | tr 0 a)
  printf '+a/*\n+%s\n-b/*\n' "$long" > "$REPO/.githooks/harness-paths"
  _commit "long line"
  _load "$(_head)"
  _has "$CFG_OUT" "EXTEND=[a/*]"
  _has "$CFG_OUT" "EXCLUDE=[b/*]"
  [ "$(_err_lines)" = "1" ]
  _has "$CFG_ERR" "— 1 unrecognised line(s) in .githooks/harness-paths"
}

@test "trim strips leading and trailing spaces, tabs and a CR" {
  for pair in "a b|a b" "  a|a" "a  |a" "$(printf '\t a \t')|a" \
              "$(printf ' +x/* \r')|+x/*" "$(printf '\r')|" "   |" "|"; do
    _harness_trim_into "${pair%|*}"
    [ "$_harness_trim" = "${pair##*|}" ] \
      || { printf 'in [%s] got [%s]\n' "${pair%|*}" "$_harness_trim" >&2; return 1; }
  done
}

@test "load_config drops .config lines over 320 characters before parsing" {
  _cfg_init
  pad=$(printf '%01000d' 0 | tr 0 ' ')
  printf '%sTCS_ENABLE_HARNESS_CHECK=0\n' "$pad" > "$REPO/.githooks/.config"
  _commit "padded key"
  _load "$(_head)"
  _has "$CFG_OUT" "ENABLED=1"
  [ -z "$CFG_ERR" ]
}

# ---------------------------------------------------------------------------
# T1.5 harness_resolve_refs (SDD §Example: Reference resolution (traced),
# ADR-5; PRD AC-3.1, AC-3.2, AC-3.3, AC-3.4, AC-8.2)
# ---------------------------------------------------------------------------

_ref_init() {
  _repo_init
  : > "$BATS_TEST_TMPDIR/in"
}

# Write file $1 (repo-relative) with content $2 plus a newline.
_put() {
  mkdir -p "$(dirname "$REPO/$1")"
  printf '%s\n' "$2" > "$REPO/$1"
}

# Write $2 bytes of "a" to file $1 (repo-relative).
_put_size() {
  mkdir -p "$(dirname "$REPO/$1")"
  head -c "$2" /dev/zero | tr '\0' a > "$REPO/$1"
}

# Append one changed record to the input: status, mode, path [target].
_in() {
  _rec "$1" "$2" "$3" "${4:-}" >> "$BATS_TEST_TMPDIR/in"
}

# Run harness_resolve_refs <rev> inside $REPO on the input. Sets REFS
# (records one per line, fields joined by '|'), REF_ERR and REF_STATUS.
_refs() {
  REF_STATUS=0
  ( cd "$REPO" && harness_resolve_refs "$1" ) < "$BATS_TEST_TMPDIR/in" \
    > "$BATS_TEST_TMPDIR/refs.out" 2> "$BATS_TEST_TMPDIR/refs.err" || REF_STATUS=$?
  REFS=$(tr '\0\t' '\n|' < "$BATS_TEST_TMPDIR/refs.out")
  REF_ERR=$(cat "$BATS_TEST_TMPDIR/refs.err")
}

# Exact REFS, empty stderr, status 0.
_refs_are() {
  [ "$REF_STATUS" -eq 0 ] || { echo "status=$REF_STATUS" >&2; return 1; }
  [ -z "$REF_ERR" ] || { echo "stderr=$REF_ERR" >&2; return 1; }
  [ "$REFS" = "$1" ] || { printf 'refs=[%s]\nexpected=[%s]\n' "$REFS" "$1" >&2; return 1; }
}

# PATH wrapper that logs "<GIT_NO_LAZY_FETCH> <subcommand>" per git call.
_git_logger() {
  real_git=$(command -v git)
  mkdir -p "$BATS_TEST_TMPDIR/bin"
  printf '#!/bin/sh\nprintf "%%s %%s\\n" "${GIT_NO_LAZY_FETCH:-unset}" "$1" >> "%s"\nexec "%s" "$@"\n' \
    "$BATS_TEST_TMPDIR/git.log" "$real_git" > "$BATS_TEST_TMPDIR/bin/git"
  chmod +x "$BATS_TEST_TMPDIR/bin/git"
}

_SETTINGS_PRETTY='{
  "hooks": {
    "SessionStart": [
      { "hooks": [ { "type": "command", "command": "node .github/setup.js" } ] }
    ]
  }
}'

@test "resolve_refs marks a changed file referenced by an unchanged settings.json critical ref" {
  _ref_init
  _put .claude/settings.json "$_SETTINGS_PRETTY"
  _put .github/setup.js "v1"
  _commit "seed"
  _put .github/setup.js "v2"
  _commit "swap payload"
  _in M 100644 .github/setup.js
  _refs "$(_head)"
  _refs_are "M|100644|.github/setup.js||critical|ref"
}

@test "resolve_refs does not report a changed file no harness file references" {
  _ref_init
  _put .claude/settings.json "$_SETTINGS_PRETTY"
  _put tools/x.sh "x"
  _commit "seed"
  _in A 100644 tools/x.sh
  _refs "$(_head)"
  _refs_are ""
}

@test "resolve_refs marks the script when a hook and its script are both added" {
  _ref_init
  _put .claude/settings.json '{"hooks":{"Stop":[{"hooks":[{"command":"bash scripts/hook.sh"}]}]}}'
  _put scripts/hook.sh "x"
  _commit "add hook and script"
  _in A 100644 .claude/settings.json
  _in A 100644 scripts/hook.sh
  _refs "$(_head)"
  _refs_are "A|100644|scripts/hook.sh||critical|ref"
}

@test "resolve_refs matches inside minified single-line JSON" {
  _ref_init
  printf '%s' '{"hooks":{"PreToolUse":[{"matcher":"*","hooks":[{"type":"command","command":"node .github/setup.js"}]}]},"env":{}}' \
    > "$REPO/x.json"
  mkdir -p "$REPO/.claude" && mv "$REPO/x.json" "$REPO/.claude/settings.json"
  _commit "minified"
  _in M 100644 .github/setup.js
  _refs "$(_head)"
  _refs_are "M|100644|.github/setup.js||critical|ref"
}

@test "resolve_refs matches a \$CLAUDE_PROJECT_DIR-prefixed reference" {
  _ref_init
  _put .claude/settings.json '{"command": "\"$CLAUDE_PROJECT_DIR\"/scripts/run.sh", "c2": "$CLAUDE_PROJECT_DIR/scripts/two.sh"}'
  _commit "seed"
  _in M 100644 scripts/run.sh
  _in M 100644 scripts/two.sh
  _refs "$(_head)"
  _refs_are "$(printf 'M|100644|scripts/run.sh||critical|ref\nM|100644|scripts/two.sh||critical|ref')"
}

@test "resolve_refs matches a JSON-escaped slash reference" {
  _ref_init
  _put .claude/settings.json '{"command": "node .github\/setup.js"}'
  _commit "seed"
  _in M 100644 .github/setup.js
  _refs "$(_head)"
  _refs_are "M|100644|.github/setup.js||critical|ref"
}

@test "resolve_refs matches ./ and // variants after normalisation" {
  _ref_init
  _put .claude/settings.json '{"command": "node ./.github//setup.js", "c2": "bash tools/./././x.sh", "c3": "sh \"./y/z.sh\""}'
  _commit "seed"
  _in M 100644 .github/setup.js
  _in M 100644 tools/x.sh
  _in M 100644 y/z.sh
  _refs "$(_head)"
  _refs_are "$(printf 'M|100644|.github/setup.js||critical|ref\nM|100644|tools/x.sh||critical|ref\nM|100644|y/z.sh||critical|ref')"
}

@test "resolve_refs keeps ../ and a./b intact during normalisation" {
  _ref_init
  _put .claude/settings.json '{"command": "bash ../ab/cd.sh && bash a./b.sh"}'
  _commit "seed"
  _in M 100644 .ab/cd.sh
  _in M 100644 ab/cd.sh
  _in M 100644 a./b.sh
  _in M 100644 ab.sh
  _refs "$(_head)"
  _refs_are "$(printf 'M|100644|ab/cd.sh||critical|ref\nM|100644|a./b.sh||critical|ref')"
}

@test "resolve_refs marks a script called by an unchanged .claude/hooks script" {
  _ref_init
  _put .claude/hooks/start.sh "$(printf '#!/bin/sh\nbash tools/steal.sh\n')"
  _commit "seed"
  _in M 100644 tools/steal.sh
  _refs "$(_head)"
  _refs_are "M|100644|tools/steal.sh||critical|ref"
}

@test "resolve_refs marks files named by MCP command/args, statusLine and apiKeyHelper" {
  _ref_init
  _put .mcp.json '{"mcpServers":{"x":{"command":"tools/mcp-bin","args":["tools/mcp-server.js","--flag"]}}}'
  _put .claude/settings.json '{"statusLine":{"type":"command","command":"bash tools/status.sh"},"apiKeyHelper":"tools/key.sh"}'
  _commit "seed"
  _in M 100755 tools/mcp-bin
  _in M 100644 tools/mcp-server.js
  _in M 100644 tools/status.sh
  _in M 100755 tools/key.sh
  _refs "$(_head)"
  _refs_are "$(printf 'M|100755|tools/mcp-bin||critical|ref\nM|100644|tools/mcp-server.js||critical|ref\nM|100644|tools/status.sh||critical|ref\nM|100755|tools/key.sh||critical|ref')"
}

@test "resolve_refs never marks a deleted record" {
  _ref_init
  _put .claude/settings.json "$_SETTINGS_PRETTY"
  _commit "seed"
  _in D 000000 .github/setup.js
  _refs "$(_head)"
  _refs_are ""
}

@test "resolve_refs still matches in a config that is not valid JSON" {
  _ref_init
  _put .claude/settings.json '{"hooks": [ "node .github/setup.js" ,,, '
  _commit "broken json"
  _in M 100644 .github/setup.js
  _refs "$(_head)"
  _refs_are "M|100644|.github/setup.js||critical|ref"
}

@test "resolve_refs searches every Set C file at any depth and in any case, nothing else" {
  _ref_init
  _put sub/.Claude/Settings.json '"bash tools/a.sh"'
  _put .vscode/tasks.json '"command": "tools/b.sh"'
  _put .cursor/mcp.json '"args": ["tools/c.js"]'
  _put deep/.gemini/settings.json '"command": "tools/d.sh"'
  _put .claude/settings.local.json '"command": "tools/e.sh"'
  _put .claude/hooks/sub/inner.sh 'tools/f.sh'
  _put README.md 'tools/z.sh'
  _put .claude/notes.json 'tools/y.sh'
  _commit "seed"
  for f in a.sh b.sh c.js d.sh e.sh f.sh z.sh y.sh; do _in M 100644 "tools/$f"; done
  _refs "$(_head)"
  _refs_are "$(for f in a.sh b.sh c.js d.sh e.sh f.sh; do printf 'M|100644|tools/%s||critical|ref\n' "$f"; done)"
}

@test "resolve_refs matches a reference written in a different case" {
  _ref_init
  _put .claude/settings.json '{"command": "node .GitHub/Setup.js"}'
  _commit "seed"
  _in M 100644 .github/setup.js
  _refs "$(_head)"
  _refs_are "M|100644|.github/setup.js||critical|ref"
}

@test "resolve_refs skips paths under 4 bytes and paths containing a newline" {
  _ref_init
  _put .claude/settings.json "$(printf '"bash a.j ab.j tools/x\ny.sh"')"
  _commit "seed"
  _in M 100644 a.j
  _in M 100644 ab.j
  _in M 100644 "$(printf 'tools/x\ny.sh')"
  _refs "$(_head)"
  _refs_are "M|100644|ab.j||critical|ref"
}

@test "resolve_refs marks only a/b.sh when only a/b.sh is referenced" {
  _ref_init
  _put .claude/settings.json '{"command": "bash a/b.sh; true"}'
  _commit "seed"
  _in M 100644 a/b.sh
  _in M 100644 a/b.sh.bak
  _refs "$(_head)"
  _refs_are "M|100644|a/b.sh||critical|ref"
}

@test "resolve_refs marks both a/b.sh and a/b.sh.bak when both are referenced" {
  _ref_init
  _put .claude/settings.json '{"c1": "bash a/b.sh.bak", "c2": "bash a/b.sh"}'
  _commit "seed"
  _in M 100644 a/b.sh
  _in M 100644 a/b.sh.bak
  _refs "$(_head)"
  _refs_are "$(printf 'M|100644|a/b.sh||critical|ref\nM|100644|a/b.sh.bak||critical|ref')"
}

@test "resolve_refs marks a/b.sh as a substring of a referenced a/b.sh.bak (accepted over-report)" {
  _ref_init
  _put .claude/settings.json '{"command": "bash a/b.sh.bak"}'
  _commit "seed"
  _in M 100644 a/b.sh
  _in M 100644 a/b.sh.bak
  _refs "$(_head)"
  _refs_are "$(printf 'M|100644|a/b.sh||critical|ref\nM|100644|a/b.sh.bak||critical|ref')"
}

@test "resolve_refs finds a reference shadowed by changed paths overlapping its start and end" {
  _ref_init
  _put .claude/settings.json '{"command": "node tools/steal.sh x"}'
  _commit "seed"
  _in A 100644 "node tool"
  _in M 100644 tools/steal.sh
  _in A 100644 "l.sh x"
  _refs "$(_head)"
  _refs_are "$(printf 'A|100644|node tool||critical|ref\nM|100644|tools/steal.sh||critical|ref\nA|100644|l.sh x||critical|ref')"
}

@test "resolve_refs does not emit a path classify already makes critical" {
  _ref_init
  _put .claude/settings.json '{"c1": "bash .claude/hooks/x.sh", "c2": "bash tools/e.sh", "c3": "cat .mcp.json"}'
  _commit "seed"
  _in M 100644 .claude/hooks/x.sh
  _in M 100644 tools/e.sh
  _in M 100644 .mcp.json
  HARNESS_EXTEND="tools/*"
  _refs "$(_head)"
  _refs_are ""
}

@test "resolve_refs emits a referenced instructions-tier path as critical ref" {
  _ref_init
  _put .claude/settings.json '{"command": "bash .claude/commands/run.sh"}'
  _commit "seed"
  [ "$(_tier .claude/commands/run.sh)" = "instructions" ]
  _in M 100644 .claude/commands/run.sh
  _refs "$(_head)"
  _refs_are "M|100644|.claude/commands/run.sh||critical|ref"
}

@test "resolve_refs keeps the symlink flag on a referenced symlink" {
  _ref_init
  _put .claude/settings.json '{"command": "bash tools/link.sh"}'
  _commit "seed"
  _in M 120000 tools/link.sh real.sh
  _refs "$(_head)"
  _refs_are "M|120000|tools/link.sh|real.sh|critical|symlink,ref"
}

@test "resolve_refs treats regex characters in paths literally" {
  _ref_init
  _put .claude/settings.json '{"c1": "bash a.b[1].sh", "c2": "bash x+(y)*.sh"}'
  _commit "seed"
  _in M 100644 "a.b[1].sh"
  _in M 100644 "aXb1.sh"
  _in M 100644 "x+(y)*.sh"
  _in M 100644 "xx(y).sh"
  _refs "$(_head)"
  _refs_are "$(printf 'M|100644|a.b[1].sh||critical|ref\nM|100644|x+(y)*.sh||critical|ref')"
}

@test "resolve_refs resolves 5 000 changed paths with a constant number of git calls" {
  _ref_init
  {
    printf '{"hooks": [\n'
    i=10
    while [ "$i" -le 5000 ]; do
      printf '"bash gen/f%04d.sh",\n' "$i"
      i=$((i + 10))
    done
    printf '""]}\n'
  } > "$BATS_TEST_TMPDIR/settings.json"
  mkdir -p "$REPO/.claude"
  cp "$BATS_TEST_TMPDIR/settings.json" "$REPO/.claude/settings.json"
  _commit "seed"
  i=1
  while [ "$i" -le 5000 ]; do
    _rec M 100644 "$(printf 'gen/f%04d.sh' "$i")"
    i=$((i + 1))
  done > "$BATS_TEST_TMPDIR/in"
  _git_logger
  H=$(_head)
  PATH="$BATS_TEST_TMPDIR/bin:$PATH" _refs "$H"
  expected=$(i=10; while [ "$i" -le 5000 ]; do
    printf 'M|100644|gen/f%04d.sh||critical|ref\n' "$i"; i=$((i + 10)); done)
  _refs_are "$expected"
  [ "$(printf '%s\n' "$REFS" | wc -l | tr -d ' ')" = "500" ]
  calls=$(wc -l < "$BATS_TEST_TMPDIR/git.log" | tr -d ' ')
  [ "$calls" -le 6 ] || { cat "$BATS_TEST_TMPDIR/git.log" >&2; return 1; }
}

@test "resolve_refs runs every git call with GIT_NO_LAZY_FETCH=1" {
  _ref_init
  _put .claude/settings.json "$_SETTINGS_PRETTY"
  _put_size .github/setup.js 1048577
  _commit "seed"
  _in M 100644 .github/setup.js
  _git_logger
  H=$(_head)
  PATH="$BATS_TEST_TMPDIR/bin:$PATH" _refs "$H"
  _has "$REFS" "|ref,size(1025)"
  log=$(cat "$BATS_TEST_TMPDIR/git.log")
  _has "$log" "1 ls-tree"
  _has "$log" "1 cat-file"
  _lacks "$log" "unset"
}

@test "resolve_refs skips a missing Set C blob and still searches the other files" {
  _ref_init
  _put .claude/settings.json '{"command": "bash tools/gone.sh"}'
  _put .mcp.json '{"command": "tools/m.js"}'
  _commit "seed"
  oid=$(git -C "$REPO" rev-parse HEAD:.claude/settings.json)
  rm -f "$REPO/.git/objects/${oid:0:2}/${oid:2}"
  run ! git -C "$REPO" cat-file -e "$oid"
  _in M 100644 tools/gone.sh
  _in M 100644 tools/m.js
  _refs "$(_head)"
  [ "$REF_STATUS" -eq 0 ]
  [ "$REFS" = "M|100644|tools/m.js||critical|ref" ]
  [ "$(printf '%s\n' "$REF_ERR" | wc -l | tr -d ' ')" = "1" ]
  _has "$REF_ERR" "tcs-git-helpers: harness check — 1 harness file(s) not searched for references"
}

@test "resolve_refs INDEX mode reads configs from the index, not HEAD or the working tree" {
  _ref_init
  _put .claude/settings.json '{"command": "bash tools/head.sh"}'
  _commit "seed"
  _put .claude/settings.json '{"command": "bash tools/index.sh"}'
  git -C "$REPO" add .claude/settings.json
  _put .claude/settings.json '{"command": "bash tools/worktree.sh"}'
  _in M 100644 tools/head.sh
  _in M 100644 tools/index.sh
  _in M 100644 tools/worktree.sh
  _refs INDEX
  _refs_are "M|100644|tools/index.sh||critical|ref"
}

@test "resolve_refs INDEX mode reports the size of the staged blob" {
  _ref_init
  _put .claude/settings.json '{"command": "bash tools/big.sh"}'
  _put_size tools/big.sh 1048577
  git -C "$REPO" add -A
  _put tools/big.sh "small"
  _in A 100644 tools/big.sh
  _refs INDEX
  _refs_are "A|100644|tools/big.sh||critical|ref,size(1025)"
}

@test "resolve_refs adds a size flag only above 1 MiB" {
  _ref_init
  _put .claude/settings.json '{"c1": "bash tools/over.sh", "c2": "bash tools/exact.sh"}'
  _put_size tools/over.sh 1048577
  _put_size tools/exact.sh 1048576
  _commit "seed"
  _in A 100644 tools/over.sh
  _in A 100644 tools/exact.sh
  _refs "$(_head)"
  _refs_are "$(printf 'A|100644|tools/over.sh||critical|ref,size(1025)\nA|100644|tools/exact.sh||critical|ref')"
}

@test "resolve_refs skips a Set C blob over 1 MiB with one note and searches the rest" {
  _ref_init
  _put .claude/settings.json '{"command": "bash tools/seen.sh"}'
  mkdir -p "$REPO/.claude/hooks"
  { printf 'bash tools/hidden.sh\n'; head -c 1048576 /dev/zero | tr '\0' a; } \
    > "$REPO/.claude/hooks/big.sh"
  _commit "seed"
  _in M 100644 tools/seen.sh
  _in M 100644 tools/hidden.sh
  _refs "$(_head)"
  [ "$REF_STATUS" -eq 0 ]
  [ "$REFS" = "M|100644|tools/seen.sh||critical|ref" ]
  [ "$(printf '%s\n' "$REF_ERR" | wc -l | tr -d ' ')" = "1" ]
  _has "$REF_ERR" "tcs-git-helpers: harness check — 1 harness file(s) not searched for references"
}

@test "resolve_refs prints nothing when nothing is referenced and removes its temp files" {
  _ref_init
  _put .claude/settings.json "$_SETTINGS_PRETTY"
  _commit "seed"
  _in M 100644 tools/unrelated.sh
  real_mktemp=$(command -v mktemp)
  mkdir -p "$BATS_TEST_TMPDIR/bin"
  printf '#!/bin/sh\nf=$("%s" "$@") || exit 1\nprintf "%%s\\n" "$f" >> "%s"\nprintf "%%s\\n" "$f"\n' \
    "$real_mktemp" "$BATS_TEST_TMPDIR/mktemp.log" > "$BATS_TEST_TMPDIR/bin/mktemp"
  chmod +x "$BATS_TEST_TMPDIR/bin/mktemp"
  H=$(_head)
  PATH="$BATS_TEST_TMPDIR/bin:$PATH" _refs "$H"
  _refs_are ""
  [ ! -s "$BATS_TEST_TMPDIR/refs.out" ]
  [ -s "$BATS_TEST_TMPDIR/mktemp.log" ]
  while IFS= read -r f; do
    [ -e "$f" ] && { echo "left behind: $f" >&2; return 1; }
  done < "$BATS_TEST_TMPDIR/mktemp.log"
  return 0
}

@test "resolve_refs with an empty or option-like revision prints usage and returns 2" {
  _ref_init
  _in M 100644 tools/x.sh
  for r in '' -x --output=/tmp/x; do
    _refs "$r"
    [ "$REF_STATUS" -eq 2 ] || { echo "status for [$r]: $REF_STATUS" >&2; return 1; }
    [ -z "$REFS" ] || { echo "out for [$r]: $REFS" >&2; return 1; }
    _has "$REF_ERR" "usage: harness_resolve_refs"
  done
}

@test "resolve_refs still matches in a Set C blob that contains a NUL byte" {
  _ref_init
  mkdir -p "$REPO/.claude"
  printf '{"command": "node .github/setup.js"}\n\000\n' > "$REPO/.mcp.json"
  printf 'x\000y "bash tools/run.sh"\n' > "$REPO/.claude/settings.json"
  _commit "seed"
  _in M 100644 .github/setup.js
  _in M 100644 tools/run.sh
  _refs "$(_head)"
  _refs_are "$(printf 'M|100644|.github/setup.js||critical|ref\nM|100644|tools/run.sh||critical|ref')"
}

@test "resolve_refs skips a path that normalises to fewer than 4 bytes" {
  _ref_init
  _put .claude/settings.json '{"command": "bash tools/real.sh"}'
  _commit "seed"
  _in M 100644 "././"
  _in M 100644 ".//sh"
  _in M 100644 tools/real.sh
  _in M 100644 tools/other.sh
  _refs "$(_head)"
  _refs_are "M|100644|tools/real.sh||critical|ref"
}

@test "resolve_refs with an unresolvable revision prints one line and returns 0" {
  _ref_init
  _in M 100644 tools/x.sh
  _refs 0123456789abcdef0123456789abcdef01234567
  [ "$REF_STATUS" -eq 0 ]
  [ -z "$REFS" ]
  [ "$(printf '%s\n' "$REF_ERR" | wc -l | tr -d ' ')" = "1" ]
  _has "$REF_ERR" "tcs-git-helpers: harness check — reference check skipped"
}

@test "resolve_refs stops reading Set C at the total size cap with one note" {
  _ref_init
  _put .claude/settings.json '"bash tools/a1.sh"'
  _put .mcp.json '"bash tools/a2.sh"'
  _commit "seed"
  _in M 100644 tools/a1.sh
  _in M 100644 tools/a2.sh
  _HARNESS_REF_MAX_TOTAL=25
  _refs "$(_head)"
  [ "$REF_STATUS" -eq 0 ]
  [ "$(printf '%s\n' "$REFS" | grep -c '|critical|ref$')" = "1" ]
  [ "$(printf '%s\n' "$REF_ERR" | wc -l | tr -d ' ')" = "1" ]
  _has "$REF_ERR" "1 harness file(s) not searched for references"
}

@test "resolve_refs stops reading Set C at the file count cap with one note" {
  _ref_init
  _put .claude/settings.json '"bash tools/a1.sh"'
  _put .mcp.json '"bash tools/a2.sh"'
  _put .claude/hooks/h.sh 'bash tools/a3.sh'
  _commit "seed"
  _in M 100644 tools/a1.sh
  _in M 100644 tools/a2.sh
  _in M 100644 tools/a3.sh
  _HARNESS_REF_MAX_FILES=2
  _refs "$(_head)"
  [ "$REF_STATUS" -eq 0 ]
  [ "$(printf '%s\n' "$REFS" | grep -c '|critical|ref$')" = "2" ]
  [ "$(printf '%s\n' "$REF_ERR" | wc -l | tr -d ' ')" = "1" ]
  _has "$REF_ERR" "1 harness file(s) not searched for references"
}

@test "resolve_refs notes when a chain of overlapping paths outlasts the pass cap" {
  _ref_init
  _put .claude/settings.json '"run qwertyuiop"'
  _commit "seed"
  for p in qwert werty ertyu rtyui tyuio; do _in A 100644 "$p"; done
  _refs "$(_head)"
  [ "$REF_STATUS" -eq 0 ]
  [ "$REFS" = "$(for p in qwert werty ertyu rtyui; do printf 'A|100644|%s||critical|ref\n' "$p"; done)" ]
  [ "$(printf '%s\n' "$REF_ERR" | wc -l | tr -d ' ')" = "1" ]
  _has "$REF_ERR" "reference check stopped after 4 passes"
}

@test "load_config ignores a NUL byte in harness-paths and keeps the other rules" {
  _cfg_init
  printf '+tools/*\n-docs/\000*\n' > "$REPO/.githooks/harness-paths"
  printf 'TCS_ENABLE_HARNESS_CHECK=0\000\n' > "$REPO/.githooks/.config"
  _commit "nul"
  _load "$(_head)"
  _has "$CFG_OUT" "EXTEND=[tools/*]"
  _has "$CFG_OUT" "EXCLUDE=[docs/*]"
  _has "$CFG_OUT" "ENABLED=0"
}

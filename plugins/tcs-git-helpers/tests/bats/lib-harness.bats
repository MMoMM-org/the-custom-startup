#!/usr/bin/env bats
#
# tests/bats/lib-harness.bats
#
# Test suite for templates/githooks/lib-harness.sh (spec 028, T1.1):
# harness_classify and harness_sanitize.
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

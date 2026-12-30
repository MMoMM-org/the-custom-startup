#!/usr/bin/env bats
# Drift guard between the rule IDs the guards emit and the docs that name them
# (spec 031, SDD C3, issue #351).
#
#   T1  every emitted rule ID occurs in skills/git/SKILL.md
#   T2  every rule ID in the skill's action-table "Guard rule" column, and every
#       bracketed [RULE_ID] in references/*.md, is emitted (ASK_ family exempt)
#   T3  every CLAUDE_ALLOW_* name in SKILL.md and references/*.md is a valid
#       override
#   T4  the extractor itself finds the rules (non-empty, known members)
#   T5  every rule of block-bad-git-ops.sh has a refusal reference, and it is
#       one the skill's action table names for that rule (#390)
#
# The checks are functions that take paths, so the negative tests run them
# against temp copies and assert that they fail and name the offender.
#
# Extractor blind spot: a rule emitted through a fifth call form is not
# extracted and T4 still passes. Whoever adds a call form adds its grep line
# to _rules_emitted (and to SDD C3).
#
# bash 3.2: grep -E / sed -E / awk only.

load 'lib/helpers'

PLUGIN_ROOT="${BATS_TEST_DIRNAME}/../.."
SCRIPTS_DIR="${PLUGIN_ROOT}/scripts"
SKILL_MD="${PLUGIN_ROOT}/skills/git/SKILL.md"
REFS_DIR="${PLUGIN_ROOT}/references"

# Bracketed upper-case tokens in references that are documented placeholders,
# not rule IDs.
PLACEHOLDER_TOKENS=" RULE RULE_ID NAME "

# ---------------------------------------------------------------------------
# Extractor and checks
# ---------------------------------------------------------------------------

# Args: script files. Prints the rule IDs they emit, one per line, sorted.
_rules_in_files() {
  {
    grep -hoE '_maybe_deny [A-Z][A-Z_]+' "$@" | awk '{print $2}'
    grep -hoE '_maybe_check_setup_sentinel [A-Z][A-Z_]+' "$@" | awk '{print $2}'
    grep -hoE 'rule="[A-Z][A-Z_]+"' "$@" | sed -E 's/rule="([A-Z_]+)"/\1/'
    grep -hoE '_check_and_consume_override "[A-Z][A-Z_]+"' "$@" | sed -E 's/.*"([A-Z_]+)"/\1/'
  } | sort -u
}

# Args: scripts dir. Prints the emitted rule IDs, one per line, sorted.
_rules_emitted() {
  _rules_in_files "$1"/*.sh "$1"/lib/*.sh
}

# Args: emitted-IDs list, token. True when the token is an emitted ID.
_is_emitted() {
  printf '%s\n' "$1" | grep -qxF -- "$2"
}

# Args: scripts dir, SKILL.md. Prints "<skill>: missing <ID>" per emitted ID
# the skill does not name; fails when any is missing.
_check_skill_names_every_rule() {
  local rules id bad=0
  rules=$(_rules_emitted "$1")
  for id in $rules; do
    if grep -qE "(^|[^A-Z_])${id}([^A-Z_]|\$)" "$2"; then
      continue
    fi
    printf '%s: missing %s\n' "$2" "$id"
    bad=1
  done
  return "$bad"
}

# Args: SKILL.md. Prints the tokens of the action table's "Guard rule" column.
_action_table_rules() {
  awk -F'|' '
    /^\| *Action *\| *Guard rule *\|/ { in_table = 1; next }
    in_table && !/^\|/ { in_table = 0 }
    in_table && /^\|[-| ]+\|$/ { next }
    in_table { print $3 }
  ' "$1" | tr ',' '\n' | sed -E 's/^ +//; s/ +$//' | grep -v '^$'
}

# Args: references dir. Prints "<file>\t<token>" for every bracketed
# upper-case token that is not a Markdown link label.
_reference_bracket_tokens() {
  local f
  for f in "$1"/*.md; do
    grep -oE '\[[A-Z][A-Z_]{3,}\]\(?' "$f" \
      | grep -vE '\($' \
      | sed -E 's/^\[//; s/\]$//' \
      | awk -v f="$f" '{print f "\t" $0}'
  done
}

# Args: scripts dir, SKILL.md, references dir. Prints "<file>: unknown rule
# <ID>" per unknown rule token; fails when any is found.
_check_documented_rules_exist() {
  local rules tok file bad=0
  rules=$(_rules_emitted "$1")
  for tok in $(_action_table_rules "$2"); do
    case "$tok" in ASK_*) continue ;; esac
    _is_emitted "$rules" "$tok" && continue
    printf '%s: unknown rule %s\n' "$2" "$tok"
    bad=1
  done
  while IFS="$(printf '\t')" read -r file tok; do
    [ -n "$tok" ] || continue
    case "$tok" in ASK_*) continue ;; esac
    case "$PLACEHOLDER_TOKENS" in *" $tok "*) continue ;; esac
    _is_emitted "$rules" "$tok" && continue
    printf '%s: unknown rule %s\n' "$file" "$tok"
    bad=1
  done <<EOF
$(_reference_bracket_tokens "$3")
EOF
  return "$bad"
}

# Args: emitted-IDs list, override name (a trailing "<" marks a placeholder
# such as CLAUDE_ALLOW_<RULE>). True when the name is a valid override.
_is_valid_override() {
  local name="$2"
  case "$name" in
    CLAUDE_ALLOW_\<) return 0 ;;            # CLAUDE_ALLOW_<RULE>, <OP>, ...
    CLAUDE_ALLOW_ASK_*) return 0 ;;          # user-configured ASK_ family
    *\<) return 1 ;;                         # placeholder with a bogus prefix
    CLAUDE_ALLOW_GIT_BAD_OPS|CLAUDE_ALLOW_MAIN_EDITS) return 0 ;;
  esac
  _is_emitted "$1" "${name#CLAUDE_ALLOW_}"
}

# Args: scripts dir, SKILL.md, references dir. Prints "<file>: unknown
# override <NAME>" per invalid override name; fails when any is found.
_check_overrides_valid() {
  local rules f name bad=0
  rules=$(_rules_emitted "$1")
  for f in "$2" "$3"/*.md; do
    for name in $(grep -oE 'CLAUDE_ALLOW_[A-Z_]*<?' "$f" | sort -u); do
      _is_valid_override "$rules" "$name" && continue
      printf '%s: unknown override %s\n' "$f" "$name"
      bad=1
    done
  done
  return "$bad"
}

# Args: SKILL.md, rule ID. Prints the reference file name (no path, no
# anchor) of every action-table row whose Guard rule column names the rule.
_action_table_refs_for() {
  awk -F'|' -v rule="$2" '
    /^\| *Action *\| *Guard rule *\|/ { in_table = 1; next }
    in_table && !/^\|/ { in_table = 0 }
    in_table && /^\|[-| ]+\|$/ { next }
    in_table {
      n = split($3, ids, ",")
      for (i = 1; i <= n; i++) {
        gsub(/^ +| +$/, "", ids[i])
        if (ids[i] == rule && match($5, /references\/[^)#]+/))
          print substr($5, RSTART + 11, RLENGTH - 11)
      }
    }
  ' "$1"
}

# Args: guard script, SKILL.md. Prints "<rule>: ..." per rule the script
# emits whose refusal reference is missing or differs from every action-table
# row of that rule; fails when any is found (#390).
_check_refusal_references_match_skill() {
  local id ref table bad=0
  eval "$(awk '/^_reference_for\(\)/ { p = 1 } p { print } p && /^\}/ { exit }' "$1")"
  for id in $(_rules_in_files "$1"); do
    ref=$(_reference_for "$id")
    table=$(_action_table_refs_for "$2" "$id")
    if [ -z "$ref" ]; then
      printf '%s: no reference mapped (skill: %s)\n' "$id" "$(printf '%s' "$table" | tr '\n' ' ')"
      bad=1
    elif printf '%s\n' "$table" | grep -qxF -- "$ref"; then
      continue
    else
      printf '%s: refusal cites %s, skill: %s\n' "$id" "$ref" "$(printf '%s' "$table" | tr '\n' ' ')"
      bad=1
    fi
  done
  return "$bad"
}

# Copies SKILL.md and references into a temp tree for the negative cases.
_copy_docs() {
  TMP_SKILL="$BATS_TEST_TMPDIR/SKILL.md"
  TMP_REFS="$BATS_TEST_TMPDIR/references"
  cp "$SKILL_MD" "$TMP_SKILL"
  mkdir -p "$TMP_REFS"
  cp "$REFS_DIR"/*.md "$TMP_REFS"/
}

# ---------------------------------------------------------------------------
# T4 — the extractor
# ---------------------------------------------------------------------------

@test "T4: extractor finds the emitted rules, including both call-form edge cases" {
  run _rules_emitted "$SCRIPTS_DIR"
  [ "$status" -eq 0 ]
  [ -n "$output" ]
  _has "$output" "SANDBOX_CHAINED_GIT"
  _has "$output" "BRANCH_FROM_UNFINISHED"
  _has "$output" "HOOKSPATH_OVERRIDE"
  _has "$output" "WORKTREE_EXIT_WITH_CHANGES"
  _has "$output" "MERGE_WITH_FINDINGS"
  _lacks "$output" "ASK_"
  [ "${#lines[@]}" -ge 18 ]
}

# ---------------------------------------------------------------------------
# T1 — every emitted rule is in the skill
# ---------------------------------------------------------------------------

@test "T1: SKILL.md names every emitted rule ID" {
  run _check_skill_names_every_rule "$SCRIPTS_DIR" "$SKILL_MD"
  [ "$status" -eq 0 ] || { printf '%s\n' "$output" >&2; return 1; }
  [ -z "$output" ]
}

@test "T1 bites: a skill copy without RESET_HARD fails naming the ID" {
  _copy_docs
  sed -E 's/RESET_HARD/RESET/g' "$SKILL_MD" > "$TMP_SKILL"
  run _check_skill_names_every_rule "$SCRIPTS_DIR" "$TMP_SKILL"
  [ "$status" -ne 0 ]
  _has "$output" "missing RESET_HARD"
  _has "$output" "$TMP_SKILL"
}

# ---------------------------------------------------------------------------
# T2 — every documented rule is emitted
# ---------------------------------------------------------------------------

@test "T2: the action table and the references name only emitted rules" {
  run _check_documented_rules_exist "$SCRIPTS_DIR" "$SKILL_MD" "$REFS_DIR"
  [ "$status" -eq 0 ] || { printf '%s\n' "$output" >&2; return 1; }
  [ -z "$output" ]
}

@test "T2: the action-table parser reads the Guard rule column" {
  run _action_table_rules "$SKILL_MD"
  [ "$status" -eq 0 ]
  _has "$output" "SANDBOX_CHAINED_GIT"
  _has "$output" "PUSH_TO_CLOSED_PR"
  _has "$output" "ASK_<NAME>"
  _lacks "$output" "Guard rule"
  _lacks "$output" "---"
}

@test "T2 bites: a bogus rule in the action table fails naming it and the file" {
  _copy_docs
  sed -E 's/\| RESET_HARD \|/| RESET_HARD, RESET_BOGUS |/' "$SKILL_MD" > "$TMP_SKILL"
  run _check_documented_rules_exist "$SCRIPTS_DIR" "$TMP_SKILL" "$TMP_REFS"
  [ "$status" -ne 0 ]
  _has "$output" "$TMP_SKILL: unknown rule RESET_BOGUS"
}

@test "T2 bites: a bogus [RULE_ID] in a reference fails naming it and the file" {
  _copy_docs
  printf '\n- [FORCE_PUSHH] typo of a real rule\n' >> "$TMP_REFS/force-push-safety.md"
  run _check_documented_rules_exist "$SCRIPTS_DIR" "$SKILL_MD" "$TMP_REFS"
  [ "$status" -ne 0 ]
  _has "$output" "$TMP_REFS/force-push-safety.md: unknown rule FORCE_PUSHH"
}

@test "T2: placeholders, ASK_ tokens and link labels in references are not rule IDs" {
  _copy_docs
  printf '\n[RULE] [RULE_ID] [ASK_DEPLOY] [INDEX](INDEX.md) [FORCE_PUSH]\n' \
    >> "$TMP_REFS/force-push-safety.md"
  run _check_documented_rules_exist "$SCRIPTS_DIR" "$SKILL_MD" "$TMP_REFS"
  [ "$status" -eq 0 ] || { printf '%s\n' "$output" >&2; return 1; }
  [ -z "$output" ]
}

# ---------------------------------------------------------------------------
# T3 — every override name is valid
# ---------------------------------------------------------------------------

@test "T3: SKILL.md and the references name only valid overrides" {
  run _check_overrides_valid "$SCRIPTS_DIR" "$SKILL_MD" "$REFS_DIR"
  [ "$status" -eq 0 ] || { printf '%s\n' "$output" >&2; return 1; }
  [ -z "$output" ]
}

@test "T3 bites: an unknown override fails naming it and the file" {
  _copy_docs
  printf '\nUse CLAUDE_ALLOW_RESET_HARDER=1 here.\n' >> "$TMP_REFS/destructive-ops.md"
  run _check_overrides_valid "$SCRIPTS_DIR" "$TMP_SKILL" "$TMP_REFS"
  [ "$status" -ne 0 ]
  _has "$output" "$TMP_REFS/destructive-ops.md: unknown override CLAUDE_ALLOW_RESET_HARDER"
}

@test "T3: placeholders are accepted only as CLAUDE_ALLOW_<...> or CLAUDE_ALLOW_ASK_<...>" {
  run _is_valid_override "" "CLAUDE_ALLOW_<"
  [ "$status" -eq 0 ]
  run _is_valid_override "" "CLAUDE_ALLOW_ASK_<"
  [ "$status" -eq 0 ]
  run _is_valid_override "" "CLAUDE_ALLOW_ASK_"
  [ "$status" -eq 0 ]
  run _is_valid_override "" "CLAUDE_ALLOW_MAIN_EDITS"
  [ "$status" -eq 0 ]
  run _is_valid_override "" "CLAUDE_ALLOW_FOO_<"
  [ "$status" -ne 0 ]
}

# ---------------------------------------------------------------------------
# T5 — the refusal's References line agrees with the skill's action table
# ---------------------------------------------------------------------------

@test "T5: every block-bad-git-ops rule cites the reference its action-table row names" {
  run _check_refusal_references_match_skill "$SCRIPTS_DIR/block-bad-git-ops.sh" "$SKILL_MD"
  [ "$status" -eq 0 ] || { printf '%s\n' "$output" >&2; return 1; }
  [ -z "$output" ]
}

@test "T5: the action-table reference parser reads the Reference column" {
  run _action_table_refs_for "$SKILL_MD" "SANDBOX_CHAINED_GIT"
  [ "$status" -eq 0 ]
  _has "$output" "sandbox-and-git-config.md"
  _has "$output" "branch-lifecycle.md"
  _lacks "$output" "#"
}

@test "T5 bites: a skill row pointing FORCE_PUSH elsewhere fails naming the rule" {
  _copy_docs
  sed -i.bak -E '/^\| [^|]+\| FORCE_PUSH \|/ s/force-push-safety\.md/destructive-ops.md/' "$TMP_SKILL"
  run _check_refusal_references_match_skill "$SCRIPTS_DIR/block-bad-git-ops.sh" "$TMP_SKILL"
  [ "$status" -ne 0 ]
  _has "$output" "FORCE_PUSH: refusal cites force-push-safety.md, skill: destructive-ops.md"
}
